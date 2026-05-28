"""
account_info.py — Muestra info y lista de follows de una cuenta TikTok dado su sessionId.

Uso:
    python3 -m scripts.account_info <session_id>
    python3 -m scripts.account_info          # usa session_id del .env
"""

import asyncio
import json
import sys
from playwright.async_api import async_playwright

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"


async def get_account_info(session_id: str, storage_state_path: str | None = None) -> dict:
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        from pathlib import Path
        state = Path(storage_state_path) if storage_state_path else None
        if state and state.exists():
            ctx = await browser.new_context(user_agent=UA, storage_state=str(state))
        else:
            ctx = await browser.new_context(user_agent=UA)
            await ctx.add_cookies([
                {"name": "sessionid", "value": session_id, "domain": ".tiktok.com", "path": "/"},
            ])
        page = await ctx.new_page()
        await page.goto("https://www.tiktok.com/", wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_timeout(3000)

        # Datos básicos de la cuenta
        account = await page.evaluate("""async () => {
            const r = await fetch("https://www.tiktok.com/passport/web/account/info/", {credentials: "include"});
            return await r.json();
        }""")

        data = account.get("data", {})
        username = data.get("username", "")
        sec_uid = data.get("sec_user_id", "")

        # Lista de cuentas que sigue
        following = await page.evaluate("""async ([secUid]) => {
            const r = await fetch(
                `/api/follow/following/list/?count=50&minCursor=0&maxCursor=0&scene=21&secUid=${secUid}&aid=1988&app_name=tiktok_web`,
                {credentials: "include"}
            );
            return await r.json();
        }""", [sec_uid])

        await browser.close()

    follow_list = [
        {"username": u.get("uniqueId", ""), "nickname": u.get("nickname", "")}
        for u in following.get("followList", [])
    ]

    return {
        "username": username,
        "display_name": data.get("screen_name", ""),
        "user_id": data.get("user_id_str", ""),
        "sec_uid": sec_uid,
        "email": data.get("email", ""),
        "created_at": data.get("create_time", ""),
        "following_count": following.get("total", len(follow_list)),
        "following": follow_list,
    }


async def main() -> None:
    if len(sys.argv) > 1:
        session_id = sys.argv[1]
    else:
        from tiktok.config import Config
        config = Config()
        if not config.session_id:
            print("ERROR: Pasa el session_id como argumento o defínelo en el .env")
            sys.exit(1)
        session_id = config.session_id

    # Intenta cargar el storage_state del perfil si existe
    import os
    profile = None
    for arg in sys.argv[2:]:
        if arg.startswith("--profile="):
            profile = arg.split("=", 1)[1]
        elif sys.argv.index(arg) > 0 and sys.argv[sys.argv.index(arg)-1] == "--profile":
            profile = arg
    storage = f"auth/{profile}.json" if profile else None
    if storage and not os.path.exists(storage):
        storage = None

    print(f"Consultando cuenta para session_id: {session_id[:8]}..." + (f" (storage: {storage})" if storage else ""))
    info = await get_account_info(session_id, storage_state_path=storage)

    print(f"\n{'='*50}")
    print(f"  username     : @{info['username']}")
    print(f"  display_name : {info['display_name']}")
    print(f"  user_id      : {info['user_id']}")
    print(f"  email        : {info['email']}")
    print(f"  siguiendo    : {info['following_count']}")
    if info["following"]:
        print(f"\n  Follows:")
        for f in info["following"]:
            print(f"    @{f['username']} — {f['nickname']}")
    else:
        print(f"  Follows      : (ninguno)")
    print(f"{'='*50}")
    print(json.dumps(info, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
