import json
import logging
import random
import urllib.parse
from pathlib import Path
from typing import Any, cast

from pydantic import SecretStr

from tiktok.client.bogus import XBogus
from tiktok.client.urls import Urls
from tiktok.models.apis.comment import CommentDiggResponse, CommentListResponse
from tiktok.models.apis.details import VideoDetailsResponse
from tiktok.models.apis.digg import DiggResponse
from tiktok.models.apis.follow import FollowResponse
from tiktok.models.apis.search import SearchResponse
from tiktok.models.apis.trending import SimulateWatchResponse, TrendingResponse
from tiktok.models.params.base import TikTokParams
from tiktok.models.params.comment import CommentDiggParams, CommentParams
from tiktok.models.params.details import VideoDetailsParams
from tiktok.models.params.digg import DiggParams
from tiktok.models.params.follow import FollowParams
from tiktok.models.params.search import SearchParams
from tiktok.models.types import AwemeId

_LOGGER = logging.getLogger(__name__)


class TikTokClient:
    """
    TikTok API client backed by a live Playwright browser page.

    All API requests are dispatched via page.evaluate(fetch(...)) so that TikTok's
    TLS fingerprinting and msToken binding checks see a real Chrome browser.
    The original code (Xue et al., 2025) used httpx; TikTok added TLS-level
    detection after publication. The page.evaluate approach is the minimal
    addition needed to preserve the rest of the original architecture intact.

    Usage:
        async with TikTokClient.from_session(session_id, storage_state_path="auth/profile.json") as client:
            response = await client.get_trending(params)
    """

    def __init__(self, page: Any, ms_token: SecretStr, session_id: str, csrf_token: str, *, _user_agent: str | None = None):
        self._page = page
        self.ms_token = ms_token
        self.session_id = session_id
        self.csrf_token = csrf_token
        self.user_agent = _user_agent or "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        self._storage_state_path: Path | None = None

    @classmethod
    async def from_session(
        cls,
        session_id: str,
        *,
        storage_state_path: str | Path | None = None,
        _user_agent: str | None = None,
    ) -> "TikTokClient":
        """
        Launches a headless Chromium and returns a client backed by that live browser page.

        If storage_state_path exists, loads the full cookie/localStorage state from that file
        so TikTok sees the same device context across sessions (preserves tt_webid, ttwid, etc.).
        After navigation, saves the updated state back to the file.

        On first run (no state file), injects only sessionid and lets TikTok generate
        all device cookies fresh, then saves them for future runs.
        """
        from playwright.async_api import async_playwright

        ua = _user_agent or "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        state_path = Path(storage_state_path) if storage_state_path else None

        pw = await async_playwright().__aenter__()
        browser = await pw.chromium.launch(headless=True)

        if state_path and state_path.exists():
            # Restore device context (tt_webid, ttwid, etc.) but always inject the
            # current sessionid so a rotated/re-logged-in session_id is picked up.
            context = await browser.new_context(
                user_agent=ua,
                locale="en-US",
                storage_state=str(state_path),
            )
            await context.add_cookies([
                {"name": "sessionid", "value": session_id, "domain": ".tiktok.com", "path": "/"},
            ])
            _LOGGER.info("Cargando estado de sesión desde %s (sessionid actualizado)", state_path)
        else:
            # First run: fresh context, inject only sessionid
            context = await browser.new_context(user_agent=ua, locale="en-US")
            await context.add_cookies([
                {"name": "sessionid", "value": session_id, "domain": ".tiktok.com", "path": "/"},
            ])
            _LOGGER.info("Primera sesión — generando contexto de dispositivo nuevo")

        page = await context.new_page()
        await page.goto("https://www.tiktok.com/", wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(random.randint(4000, 7000))

        # Simulate brief human interaction before any API call
        await page.mouse.move(random.randint(200, 900), random.randint(200, 700))
        await page.wait_for_timeout(random.randint(800, 1800))
        await page.evaluate("() => window.scrollBy(0, Math.floor(Math.random() * 250 + 80))")
        await page.wait_for_timeout(random.randint(1000, 2500))

        # Save/update storage state after TikTok's JS has set all cookies
        if state_path:
            state_path.parent.mkdir(parents=True, exist_ok=True)
            await context.storage_state(path=str(state_path))
            _LOGGER.info("Estado de sesión guardado en %s", state_path)

        cookies = await context.cookies("https://www.tiktok.com")
        cookie_map = {c["name"]: c["value"] for c in cookies}
        ms_token = cookie_map.get("msToken")
        csrf_token = cookie_map.get("tt_csrf_token", "")
        if not ms_token:
            raise RuntimeError("No se pudo obtener msToken — verifica que el sessionid sea válido.")

        client = cls(page=page, ms_token=SecretStr(ms_token), session_id=session_id, csrf_token=csrf_token, _user_agent=ua)
        client._pw = pw
        client._browser = browser
        client._context = context
        client._storage_state_path = state_path
        return client

    async def _refresh_tokens(self) -> None:
        """Re-read msToken and csrf_token from current page cookies after navigation."""
        cookies = await self._context.cookies("https://www.tiktok.com")
        cookie_map = {c["name"]: c["value"] for c in cookies}
        if cookie_map.get("msToken"):
            self.ms_token = SecretStr(cookie_map["msToken"])
        if cookie_map.get("tt_csrf_token"):
            self.csrf_token = cookie_map["tt_csrf_token"]

    async def close(self) -> None:
        # Persist updated cookies (msToken rotation, etc.) before closing
        if self._storage_state_path:
            await self._context.storage_state(path=str(self._storage_state_path))
        await self._browser.close()
        await self._pw.stop()

    async def __aenter__(self) -> "TikTokClient":
        return self

    async def __aexit__(self, *args: Any) -> None:
        await self.close()

    async def _execute_request(self, method: str, url: str, params: dict[str, Any] | None, **kwargs: Any) -> dict[str, Any]:
        if params is None:
            params = {}
        params["msToken"] = self.ms_token.get_secret_value()
        params |= XBogus.sign(urllib.parse.urlencode(params), self.user_agent)
        full_url = Urls.BASE_URL + url + "?" + urllib.parse.urlencode(params)

        result = await self._page.evaluate(
            """async ([url, method, csrfToken]) => {
                const resp = await fetch(url, {
                    method,
                    credentials: 'include',
                    headers: {'tt-csrf-token': csrfToken, 'accept': '*/*'},
                });
                const text = await resp.text();
                const newMsToken = document.cookie
                    .split('; ')
                    .find(r => r.startsWith('msToken='))
                    ?.split('=')[1] ?? null;
                return {status: resp.status, body: text, newMsToken};
            }""",
            [full_url, method, self.csrf_token],
        )

        if result.get("newMsToken"):
            self.ms_token = SecretStr(result["newMsToken"])

        body = result.get("body", "")
        status = result.get("status", 0)

        if not body:
            raise RuntimeError(f"TikTok devolvió body vacío para {url} (HTTP {status})")
        if status >= 400:
            raise RuntimeError(f"TikTok HTTP {status} para {url}: {body[:200]}")

        return cast(dict[str, Any], json.loads(body))

    async def get_trending(self, params: TikTokParams) -> TrendingResponse:
        response = await self._execute_request(method="GET", url=Urls.GET_TRENDING, params=params.model_dump(by_alias=True, exclude_unset=True))
        return TrendingResponse.model_validate(response)

    async def digg_video(self, video_id: AwemeId, params: TikTokParams) -> DiggResponse:
        digg_params = DiggParams.with_video_id(video_id, params)
        response = await self._execute_request(method="POST", url=Urls.DIGG, params=digg_params.model_dump(by_alias=True, exclude_unset=True))
        return DiggResponse.model_validate(response)

    async def list_comments(self, video_id: AwemeId, params: TikTokParams) -> CommentListResponse:
        comment_params = CommentParams.with_video_id(video_id, params)
        response = await self._execute_request(method="GET", url=Urls.GET_COMMENTS, params=comment_params.model_dump(by_alias=True, exclude_unset=True))
        return CommentListResponse.model_validate(response)

    async def search_keyword(self, keyword: str, params: TikTokParams) -> SearchResponse:
        search_params = SearchParams.with_keyword(keyword, params)
        search_params.from_page = "search"
        response = await self._execute_request(method="GET", url=Urls.FULL_SEARCH, params=search_params.model_dump(by_alias=True, exclude_unset=True))
        return SearchResponse.model_validate(response)

    async def bootstrap_follow_from_search(
        self,
        keyword: str,
        max_follows: int = 3,
        already_followed: set[str] | None = None,
    ) -> tuple[int, set[str]]:
        """
        Navigate to TikTok search, extract creator usernames, visit their profiles to
        get numeric user_ids, then follow each new creator (skipping already_followed).
        Returns (follows_made, updated_already_followed_set).
        """
        if already_followed is None:
            already_followed = set()

        search_url = f"https://www.tiktok.com/search?q={urllib.parse.quote(keyword)}"
        await self._page.goto(search_url, wait_until="domcontentloaded", timeout=30000)
        await self._page.wait_for_timeout(3000)

        # Extract usernames ONLY from video links (/@username/video/ID) — avoids
        # navigation links, sidebar accounts, and "people also search" suggestions.
        usernames: list[str] = await self._page.evaluate(
            "() => {"
            "  const links = Array.from(document.querySelectorAll('a[href*=\"/video/\"]'));"
            "  const names = links.map(a => { const m = a.href.match(/@([^/]+)\\/video\\//); return m ? m[1] : null; })"
            "    .filter(n => n && !n.match(/^\\d{15,}/));"
            "  return [...new Set(names)];"
            "}"
        )

        followed = 0
        for username in usernames:  # iterate all, skip known ones
            if followed >= max_follows:
                break
            if username in already_followed:
                continue
            try:
                await self._page.goto(f"https://www.tiktok.com/@{username}", wait_until="domcontentloaded", timeout=20000)
                await self._page.wait_for_timeout(2000)
                user_id: str | None = await self._page.evaluate(
                    "() => {"
                    "  const s = document.getElementById('__UNIVERSAL_DATA_FOR_REHYDRATION__');"
                    "  if (!s) return null;"
                    "  try { const d = JSON.parse(s.textContent);"
                    "    return d?.__DEFAULT_SCOPE__?.['webapp.user-detail']?.userInfo?.user?.id || null;"
                    "  } catch(e) { return null; }"
                    "}"
                )
                if user_id and user_id not in already_followed:
                    await self.follow_user(user_id, TikTokParams.default_web())
                    already_followed.add(username)
                    already_followed.add(user_id)
                    followed += 1
                    _LOGGER.info("[Bootstrap] Followed @%s (id=%s)", username, user_id)
                else:
                    already_followed.add(username)
            except Exception as e:
                _LOGGER.debug("[Bootstrap] skip @%s: %s", username, e)

        # Return to FYF and refresh tokens
        await self._page.goto("https://www.tiktok.com/foryou", wait_until="domcontentloaded", timeout=30000)
        await self._page.wait_for_timeout(3000)
        await self._refresh_tokens()
        return followed, already_followed

    async def follow_user(self, user_id: str, params: TikTokParams) -> FollowResponse:
        follow_params = FollowParams.with_user_id(user_id, params)
        response = await self._execute_request(method="POST", url=Urls.FOLLOW, params=follow_params.model_dump(by_alias=True, exclude_unset=True))
        return FollowResponse.model_validate(response)

    async def get_video_details(self, video_id: AwemeId, params: TikTokParams) -> VideoDetailsResponse:
        details_params = VideoDetailsParams.with_video_id(video_id, params)
        response = await self._execute_request(method="GET", url=Urls.GET_VIDEO_DETAIL, params=details_params.model_dump(by_alias=True, exclude_unset=True))
        return VideoDetailsResponse.model_validate(response)

    async def simulate_watch(self, video_id: AwemeId, play_adr: str, params: TikTokParams) -> SimulateWatchResponse:
        result = await self._page.evaluate(
            "async ([url]) => { const r = await fetch(url, {credentials: 'include'}); return r.status; }",
            [play_adr],
        )
        return SimulateWatchResponse.model_validate({"status_code": result})

    async def collect_from_web_fyf(
        self,
        n_videos: int = 20,
        keywords: list[str] | None = None,
        exclude_ids: set[str] | None = None,
    ) -> list[dict[str, Any]]:
        """
        Navigate to TikTok's web FYF (/foryou) and collect videos by intercepting
        the XHR responses TikTok's own JS makes to /api/recommend/item_list/.

        If `keywords` are provided, simulates niche-aware watch behavior:
        - Niche video (description/hashtags match a keyword): waits 15–45s before scrolling,
          mimicking a user who watches the video almost to completion.
        - Off-niche video: waits 2–5s before scrolling (quick skip).
        This sends real watch-time signals back to TikTok's recommendation engine.
        """
        kw_set = [k.lower() for k in (keywords or [])]
        skip_ids: set[str] = set(exclude_ids or [])
        collected: list[dict[str, Any]] = []
        seen_ids: set[str] = set(skip_ids)  # pre-seed with excluded so they're never added

        def _is_niche(desc: str, hashtags: list[str]) -> bool:
            if not kw_set:
                return False
            text = (desc + " " + " ".join(hashtags)).lower()
            return any(kw in text for kw in kw_set)

        async def _on_response(response: Any) -> None:
            if "/api/recommend/item_list/" not in response.url:
                return
            try:
                body = await response.json()
            except Exception:
                return
            for item in body.get("itemList", []) or []:
                vid_id = str(item.get("id") or item.get("awemeId") or "")
                if not vid_id or vid_id in seen_ids:
                    continue
                seen_ids.add(vid_id)
                author = item.get("author") or {}
                username = author.get("uniqueId") or author.get("unique_id") or ""
                desc = item.get("desc") or ""
                hashtags = [
                    e["hashtagName"]
                    for e in (item.get("textExtra") or [])
                    if e.get("hashtagName")
                ]
                video_meta = item.get("video") or {}
                play_addr = (
                    video_meta.get("playAddr")
                    or video_meta.get("play_addr")
                    or ""
                )
                duration_ms = int((video_meta.get("duration") or 0) * 1000)
                collected.append({
                    "video_id": vid_id,
                    "username": username,
                    "url": f"https://www.tiktok.com/@{username}/video/{vid_id}" if username else f"https://www.tiktok.com/video/{vid_id}",
                    "description": desc,
                    "hashtags": hashtags,
                    "play_addr": play_addr,
                    "duration_ms": duration_ms,
                    "niche": _is_niche(desc, hashtags),
                })

        self._page.on("response", _on_response)
        try:
            await self._page.goto("https://www.tiktok.com/foryou", wait_until="domcontentloaded", timeout=30000)
            # Wait for initial batch of videos to be intercepted
            await self._page.wait_for_timeout(random.randint(3000, 5000))

            await self._page.mouse.click(640, 400)
            await self._page.wait_for_timeout(500)

            display_idx = 0   # index of the video currently on screen
            nav_attempts = 0
            stall_count = 0
            prev_collected = 0

            while len(collected) < n_videos and nav_attempts < n_videos * 8:
                # Decide wait time based on the video currently on screen
                if display_idx < len(collected):
                    video = collected[display_idx]
                    if video["niche"]:
                        # Niche: simulate watching 60–90% of video, min 15s max 45s
                        dur = video["duration_ms"] or 30000
                        watch_ms = int(dur * random.uniform(0.60, 0.90))
                        watch_ms = max(15000, min(watch_ms, 45000))
                        label = "NICHE  "
                    else:
                        # Off-niche: quick skip 2–5s
                        watch_ms = random.randint(2000, 5000)
                        label = "skip   "
                    _LOGGER.info(
                        "[web_fyf] %s @%-22s | wait %.1fs | collected %d/%d",
                        label, video["username"], watch_ms / 1000, len(collected), n_videos,
                    )
                else:
                    # Video not captured yet (XHR delayed) — wait briefly
                    watch_ms = random.randint(3000, 5000)

                await self._page.wait_for_timeout(watch_ms)
                await self._page.keyboard.press("ArrowDown")
                display_idx += 1
                nav_attempts += 1

                # Every 3 presses also do a scroll to trigger pre-fetch
                if nav_attempts % 3 == 0:
                    await self._page.evaluate("window.scrollBy(0, window.innerHeight * 2)")
                    await self._page.wait_for_timeout(random.randint(800, 1500))

                if len(collected) != prev_collected:
                    prev_collected = len(collected)
                    stall_count = 0
                else:
                    stall_count += 1
                    if stall_count >= 12:
                        _LOGGER.info("[web_fyf] Sin nuevos videos tras %d intentos — recargando /foryou", stall_count)
                        await self._page.goto("https://www.tiktok.com/foryou", wait_until="domcontentloaded", timeout=30000)
                        await self._page.wait_for_timeout(3000)
                        await self._page.mouse.click(640, 400)
                        await self._page.wait_for_timeout(500)
                        display_idx = len(collected)
                        stall_count = 0
        finally:
            self._page.remove_listener("response", _on_response)

        await self._refresh_tokens()
        _LOGGER.info("[web_fyf] Recolección DOM completa — %d videos únicos", len(collected))
        return collected[:n_videos]
