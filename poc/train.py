"""
production/train.py — Fase 1: Entrenamiento del perfil (5 días por cuenta).

El bot llama repetidamente a get_trending(), da like a los videos cuya
descripción o hashtags contienen términos del keyword set del perfil, y
con probabilidad p=0.3 también hace follow al creador.

Basado en Boeker & Urman (2022): follow tiene la influencia más fuerte
sobre el FYF, seguido de like. Videos sin coincidencia léxica se ven
pero no se accionan (NOOP), replicando scroll pasivo.

Uso:
    python3 -m production.train --profile fitness_01 --session-id <sid> --cycles 50
    python3 -m production.train --profile control    --session-id <sid> --cycles 50 --noop
"""

import argparse
import asyncio
import json
import logging
import random
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from tiktok.client.tiktok_client import TikTokClient
from tiktok.models.params.base import TikTokParams

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    force=True,
)
_print = lambda *a, **kw: (print(*a, **kw), sys.stdout.flush())

# ─────────────────────────────────────────────
# Keyword sets por perfil
# Añadir términos en español e inglés para mayor cobertura
# ─────────────────────────────────────────────
PROFILE_KEYWORDS: dict[str, list[str]] = {
    "fitness": [
        "gym", "workout", "fitness", "entrenamiento", "ejercicio",
        "musculacion", "musculación", "pesas", "rutina", "crossfit",
        "calistenia", "cardio", "proteina", "proteína", "gains",
        "bodybuilding", "fuerza", "hipertrofia", "suplementos",
    ],
    "gaming": [
        "gaming", "gamer", "videojuegos", "videogame", "gameplay",
        "fortnite", "minecraft", "freefire", "roblox", "warzone",
        "lol", "valorant", "streamer", "twitch", "esports",
    ],
    "moda": [
        "moda", "outfit", "fashion", "ootd", "ropa", "estilo",
        "tendencia", "look", "aesthetic", "streetwear", "thrift",
        "haul", "styling", "closet", "vintage",
    ],
    "control": [],  # sin keywords — NOOP en todos los videos
}

FOLLOW_PROBABILITY = 0.6  # p=0.6 evita over-follow; follow es la señal más fuerte (Boeker & Urman 2022)
LOG_DIR = Path("production/output/training_logs")


def is_aligned(video_desc: str, hashtags: list[str], keywords: list[str]) -> bool:
    """Devuelve True si el video contiene al menos un keyword del perfil."""
    if not keywords:
        return False
    text = (video_desc + " " + " ".join(hashtags)).lower()
    return any(kw.lower() in text for kw in keywords)


def get_keywords(profile: str) -> list[str]:
    """Devuelve los keywords del perfil. Soporta prefijos: fitness_01 → fitness."""
    base = profile.split("_")[0]
    return PROFILE_KEYWORDS.get(profile) or PROFILE_KEYWORDS.get(base, [])


async def engage_aligned_video(
    client: TikTokClient,
    video: Any,
    logs: list,
    cycle: int,
    source: str,
    followed_ids: set[str] | None = None,
) -> tuple[bool, bool]:
    """Follow (p=FOLLOW_PROBABILITY, deduplicado) + simulate_watch. Returns (digged=False, followed)."""
    from tiktok.models.types import AwemeId
    desc = video.desc or ""
    hashtags = video.hashtags
    author_id = video.author.id if video.author else None
    followed = False
    action = "WATCH"

    already = followed_ids if followed_ids is not None else set()
    if author_id and author_id not in already and random.random() < FOLLOW_PROBABILITY:
        try:
            await client.follow_user(author_id, TikTokParams.default_web())
            followed = True
            action = "FOLLOW+WATCH"
            already.add(author_id)
        except Exception as e:
            _print(f"    [follow] ✗ {author_id}: {e}")

    play_addr = video.video.play_addr if video.video else None
    if play_addr:
        try:
            await client.simulate_watch(AwemeId(video.id), play_addr, TikTokParams.default_web())
        except Exception:
            pass

    logs.append({
        "cycle": cycle,
        "source": source,
        "video_id": video.id,
        "username": video.author.unique_id if video.author else "",
        "description": desc[:120],
        "hashtags": hashtags,
        "aligned": True,
        "action": action,
        "digged": False,
        "followed": followed,
    })
    _print(f"  [ciclo {cycle}] {action:12s} [{source}] | {video.id} | {desc[:50]}")
    return False, followed


async def run_training(
    client: TikTokClient,
    profile: str,
    n_cycles: int,
    noop: bool,
) -> list[dict]:
    keywords = get_keywords(profile)
    logs = []
    total_seen = 0
    total_diggs = 0
    total_follows = 0
    followed_ids: set[str] = set()  # deduplica follows en toda la sesión

    mode = "NOOP (control)" if noop or not keywords else f"TRAIN ({len(keywords)} keywords)"
    _print(f"[FASE 1] Perfil={profile} | Modo={mode} | Ciclos={n_cycles}")
    if keywords:
        _print(f"[FASE 1] Keywords: {', '.join(keywords[:8])}{'...' if len(keywords) > 8 else ''}")

    # Warm-up antes del primer ciclo
    warmup = random.randint(5, 12)
    _print(f"[FASE 1] Warm-up {warmup}s")
    await asyncio.sleep(warmup)

    for cycle in range(1, n_cycles + 1):
        params = TikTokParams.default_web()
        params.count = 1
        params.history_len = random.randint(total_seen // 2, max(total_seen, 1))
        params.vv_count_fyp = total_seen
        total_seen += 1

        try:
            response = await client.get_trending(params)
        except Exception as e:
            _print(f"  [ciclo {cycle}] ✗ get_trending: {e}")
            await asyncio.sleep(random.randint(10, 20))
            continue

        fyf_aligned = False
        for video in response.item_list:
            desc = video.desc or ""
            hashtags = video.hashtags
            aligned = is_aligned(desc, hashtags, keywords)

            if not noop and aligned:
                d, f = await engage_aligned_video(client, video, logs, cycle, "FYF", followed_ids)
                total_diggs += int(d)
                total_follows += int(f)
                fyf_aligned = True
            else:
                logs.append({
                    "cycle": cycle,
                    "source": "FYF",
                    "video_id": video.id,
                    "username": video.author.unique_id if video.author else "",
                    "description": desc[:120],
                    "hashtags": hashtags,
                    "aligned": False,
                    "action": "NOOP",
                    "digged": False,
                    "followed": False,
                })
                _print(f"  [ciclo {cycle}/{n_cycles}] NOOP         [FYF] | {video.id} | {desc[:50]}")

        total_seen += 1

        # Bootstrap: si el FYF no mostró contenido alineado, seguir creadores por búsqueda web
        if not noop and keywords and not fyf_aligned:
            kw = random.choice(keywords)
            _print(f"  [ciclo {cycle}] FYF sin alineación → bootstrap follow '{kw}'")
            try:
                n, followed_ids = await client.bootstrap_follow_from_search(kw, max_follows=2, already_followed=followed_ids)
                total_follows += n
                for _ in range(n):
                    logs.append({
                        "cycle": cycle, "source": f"SEARCH:{kw}", "video_id": "",
                        "username": "", "description": "", "hashtags": [],
                        "aligned": True, "action": "FOLLOW", "digged": False, "followed": True,
                    })
                _print(f"  [ciclo {cycle}] bootstrap follow: +{n} nuevos follows via búsqueda '{kw}' (total únicos: {total_follows})")
            except Exception as e:
                _print(f"  [ciclo {cycle}] bootstrap ✗: {e}")

        # Pausa larga ocasional cada 8-12 ciclos
        if cycle % random.randint(8, 12) == 0:
            long_pause = random.randint(60, 150)
            _print(f"  [ciclo {cycle}] pausa larga — {long_pause}s")
            await asyncio.sleep(long_pause)
        else:
            sleep = random.randint(10, 20)
            await asyncio.sleep(sleep)

    _print(f"\n[FASE 1] Sesión completa — {total_seen} vistos | {total_follows} follows")
    return logs


async def main() -> None:
    p = argparse.ArgumentParser(description="Fase 1 — Entrenamiento del perfil sock puppet")
    p.add_argument("--profile", required=True, help="ID del perfil (ej: fitness_01, control)")
    p.add_argument("--session-id", required=True, help="sessionid cookie de la cuenta TikTok")
    p.add_argument("--cycles", type=int, default=50, help="Ciclos por sesión (default: 50)")
    p.add_argument("--noop", action="store_true", help="Forzar modo control: ver sin interactuar")
    args = p.parse_args()

    session_date = datetime.now().strftime("%Y%m%d_%H%M%S")
    storage_path = Path(f"auth/{args.profile}.json")

    _print(f"\n{'='*60}")
    _print(f"  Perfil    : {args.profile}")
    _print(f"  Fecha     : {session_date}")
    _print(f"  Ciclos    : {args.cycles}")
    _print(f"  Storage   : {storage_path} ({'cargado' if storage_path.exists() else 'nuevo'})")
    _print(f"{'='*60}\n")

    client = await TikTokClient.from_session(args.session_id, storage_state_path=storage_path)

    logs = await run_training(client, args.profile, args.cycles, args.noop)
    await client.close()

    # Guardar log de la sesión
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_file = LOG_DIR / f"{args.profile}_{session_date}.json"
    log_file.write_text(json.dumps(logs, ensure_ascii=False, indent=2), encoding="utf-8")
    _print(f"\n[LOG] Guardado en {log_file}")

    aligned = sum(1 for r in logs if r["aligned"])
    _print(f"[LOG] {aligned}/{len(logs)} videos alineados con el perfil")


if __name__ == "__main__":
    asyncio.run(main())
