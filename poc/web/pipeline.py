"""
poc/web/pipeline.py — Recolección DOM del FYF en sesiones parciales.

Cada ejecución es una SESIÓN de --videos videos (default 45).
Los videos se acumulan en un master JSON por perfil con deduplicación automática.
Los MP4s se borran después de transcribir para ahorrar disco.

Uso:
    python3 -m poc.web.pipeline --profile fitness_01 --session-id <sid>
    python3 -m poc.web.pipeline --profile fitness_01 --session-id <sid> --videos 45 --target 200
    python3 -m poc.web.pipeline --profile control    --session-id <sid> --videos 45

El script se detiene sólo si ya se alcanzó el --target total.
Para cron: añadir una entrada que lo corra 2x/día (ver scripts/cron_setup.sh).
"""

import argparse
import asyncio
import json
import logging
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from faster_whisper import WhisperModel
from openai import OpenAI  # necesario para instanciar client en classify_records

from poc.classify import classify_video
from tiktok.client.tiktok_client import TikTokClient
from tiktok.config import Config

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    force=True,
)
_print = lambda *a, **kw: (print(*a, **kw), sys.stdout.flush())

BASE_DIR      = Path("poc/web")
DOWNLOADS_DIR = BASE_DIR / "downloads"
OUTPUT_DIR    = BASE_DIR / "output"
SESSIONS_DIR  = OUTPUT_DIR / "sessions"
YTDLP         = "/Library/Frameworks/Python.framework/Versions/3.14/bin/yt-dlp"

# Keywords de nicho por perfil.
# Derivados de los hashtags de los 22 videos recolectados (fitness_01, 2026-04-22).
PROFILE_KEYWORDS: dict[str, list[str]] = {
    "fitness": [
        "gym", "gymshark", "workout", "davidlaid", "davidlaidedit",
        "testosterone", "testosteron", "тестостерон",
        "disciplina", "discipline", "diciplina",
        "motivacion", "motivacionpersonal", "motivation",
        "mentalidad", "mentality", "mindset",
        "enfoque", "desarrollopersonal", "selfimprovement",
        "exitopersonal", "exito", "inspiracion", "inspiration",
        "modoguerra", "frasesmotivadoras", "frasestemachmotibadoras",
        "superacion", "superacionpersonal", "superación",
        "stoicism", "winner", "discypline",
        "temach", "rocky", "rockybalboa", "rockymotivation",
        "briantracy", "seminariofenix", "nohayningunmañana",
    ],
    "gaming": [
        "gaming", "gamer", "videojuegos", "gameplay", "fortnite",
        "minecraft", "freefire", "roblox", "warzone", "valorant",
        "streamer", "twitch", "esports",
    ],
    "moda": [
        "moda", "outfit", "fashion", "ootd", "ropa", "estilo",
        "tendencia", "look", "aesthetic", "streetwear", "thrift",
        "haul", "styling", "closet", "vintage",
    ],
    "control": [],
}


def get_keywords(profile: str) -> list[str]:
    base = profile.split("_")[0]
    return PROFILE_KEYWORDS.get(profile) or PROFILE_KEYWORDS.get(base, [])


def master_path(profile_id: str) -> Path:
    return OUTPUT_DIR / f"{profile_id}_master.json"


def load_master(profile_id: str) -> tuple[list[dict], set[str]]:
    """Returns (records, existing_video_ids)."""
    p = master_path(profile_id)
    if p.exists():
        records = json.loads(p.read_text(encoding="utf-8"))
        return records, {r["video_id"] for r in records}
    return [], set()


def save_master(profile_id: str, records: list[dict]) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    master_path(profile_id).write_text(
        json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def save_session(profile_id: str, records: list[dict], prefix: str, ts: str) -> Path:
    """Guarda un archivo de sesión con timestamp. prefix: 'raw' o 'session'."""
    SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
    path = SESSIONS_DIR / f"{prefix}_{profile_id}_{ts}.json"
    path.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


# ─────────────────────────────────────────────
# FASE 2: Recolección DOM
# ─────────────────────────────────────────────

async def collect_videos(
    client: TikTokClient,
    profile_id: str,
    n_videos: int,
    exclude_ids: set[str],
    session_num: int,
) -> list[dict]:
    keywords = get_keywords(profile_id)
    _print(f"[FASE 2] Sesión {session_num} — objetivo: {n_videos} videos nuevos")
    if keywords:
        _print(f"[FASE 2] Keywords ({len(keywords)}): {', '.join(keywords[:8])}…")
    else:
        _print("[FASE 2] Sin keywords — modo control (scroll rápido)")
    _print(f"[FASE 2] Excluyendo {len(exclude_ids)} videos ya recolectados")

    raw = await client.collect_from_web_fyf(
        n_videos=n_videos,
        keywords=keywords,
        exclude_ids=exclude_ids,
    )

    videos = []
    for i, item in enumerate(raw, 1):
        niche = item.get("niche", False)
        videos.append({
            "session": session_num,
            "step_global": len(exclude_ids) + i,
            "step_session": i,
            "video_id": item["video_id"],
            "username": item["username"],
            "url": item["url"],
            "description": item["description"],
            "hashtags": item["hashtags"],
            "play_addr": item.get("play_addr", ""),
            "niche": niche,
            "profile_id": profile_id,
            "collected_at": datetime.now().isoformat(),
        })
        tag = "NICHO" if niche else "skip "
        _print(f"  [{tag}] step_global={len(exclude_ids)+i}  @{item['username']}  {item['video_id']}")

    _print(f"[FASE 2] {len(videos)} videos nuevos recolectados")
    return videos


# ─────────────────────────────────────────────
# FASE 3 + 4: Descarga → Transcripción → Borrar MP4
# ─────────────────────────────────────────────

def download_and_transcribe(videos: list[dict]) -> dict[str, str]:
    """Descarga, transcribe y borra cada MP4 de inmediato."""
    DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)

    _print("[FASE 4] Cargando Whisper large-v3…")
    model = WhisperModel("large-v3", device="cpu", compute_type="int8")
    _print("[FASE 4] Modelo listo")

    transcripts: dict[str, str] = {}

    for i, v in enumerate(videos, 1):
        vid = v["video_id"]
        mp4 = DOWNLOADS_DIR / f"{vid}.mp4"

        # — Descarga —
        if not mp4.exists():
            _print(f"  [{i}/{len(videos)}] Descargando {vid}…")
            result = subprocess.run(
                [YTDLP, "--no-playlist", "--quiet", "-o", str(mp4), v["url"]],
                capture_output=True, text=True,
            )
            if result.returncode != 0:
                _print(f"  [{i}/{len(videos)}] ✗ descarga {vid}: {result.stderr[:120]}")
                transcripts[vid] = ""
                continue

        # — Transcripción —
        try:
            segments, _ = model.transcribe(
                str(mp4),
                language="es",
                beam_size=5,
                vad_filter=True,
                vad_parameters=dict(min_silence_duration_ms=500),
            )
            text = " ".join(s.text.strip() for s in segments)
        except Exception as e:
            _print(f"  [{i}/{len(videos)}] ✗ transcripción {vid} ({e.__class__.__name__})")
            text = ""

        transcripts[vid] = text
        if text:
            _print(f"  [{i}/{len(videos)}] ✓ {vid} → \"{text[:60]}…\"")

        # — Borrar MP4 inmediatamente —
        if mp4.exists():
            mp4.unlink()
            _print(f"  [{i}/{len(videos)}] 🗑  MP4 eliminado ({vid})")

    _print(f"[FASE 3+4] Completo — {len(transcripts)} videos procesados")
    return transcripts


# ─────────────────────────────────────────────
# FASE 6: Clasificación LLM
# ─────────────────────────────────────────────

def classify_records(records: list[dict], openai_api_key: str) -> list[dict]:
    _print(f"[FASE 6] Clasificando {len(records)} videos con GPT-4o…")
    client = OpenAI(api_key=openai_api_key)
    classified = []
    for i, rec in enumerate(records, 1):
        try:
            clf = classify_video(client, rec)
        except Exception as e:
            _print(f"  [{i}/{len(records)}] ✗ clasificación @{rec.get('username')} ({e.__class__.__name__})")
            clf = {"risk_score": None, "risk_category": "error", "reasoning": str(e)}
        classified.append({**rec, **clf})
        tag = clf["risk_category"].upper()
        score_str = f"{clf['risk_score']:.3f}" if clf["risk_score"] is not None else "N/A "
        _print(f"  [{i}/{len(records)}] score={score_str} {tag:<18} @{rec.get('username')}")
        if i < len(records):
            time.sleep(0.5)
    insuf = sum(1 for r in classified if r["risk_category"] == "insufficient_data")
    valid = [r["risk_score"] for r in classified if r["risk_score"] is not None]
    _print(f"[FASE 6] Completo — clasificables: {len(valid)} | insufficient_data: {insuf}")
    return classified


# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────

async def main() -> None:
    parser = argparse.ArgumentParser(description="PoC Web Pipeline — sesiones parciales")
    parser.add_argument("--profile",    required=True, help="ID del perfil (ej: fitness_01, control)")
    parser.add_argument("--session-id", help="sessionid cookie (default: .env)")
    parser.add_argument("--videos",     type=int, default=45, help="Videos a recolectar en esta sesión (default: 45)")
    parser.add_argument("--target",     type=int, default=200, help="Total objetivo por perfil — el script para si ya se alcanzó (default: 200)")
    args = parser.parse_args()

    config = Config()
    session_id = args.session_id or config.session_id
    if not session_id:
        _print("[ERROR] Falta session_id — usa --session-id o define SESSION_ID en .env")
        sys.exit(1)

    # Cargar estado acumulado
    existing_records, existing_ids = load_master(args.profile)
    total_so_far = len(existing_records)
    session_num  = (max((r.get("session", 0) for r in existing_records), default=0) + 1) if existing_records else 1

    _print(f"\n{'='*60}")
    _print(f"  Perfil    : {args.profile}")
    _print(f"  Sesión    : {session_num}")
    _print(f"  Acumulado : {total_so_far} / {args.target} videos")
    _print(f"  Esta ses. : {args.videos} videos nuevos")
    _print(f"{'='*60}\n")

    if total_so_far >= args.target:
        _print(f"[OK] Objetivo {args.target} ya alcanzado ({total_so_far} videos). Nada que hacer.")
        return

    remaining = args.target - total_so_far
    n_this_session = min(args.videos, remaining)

    storage_path = Path(f"auth/{args.profile}.json")
    _print(f"[INIT] Iniciando browser — storage: {storage_path}")
    client = await TikTokClient.from_session(session_id, storage_state_path=storage_path)
    _print(f"[INIT] msToken: {client.ms_token.get_secret_value()[:20]}…")

    videos = await collect_videos(client, args.profile, n_this_session, existing_ids, session_num)
    await client.close()

    if not videos:
        _print("[ERROR] No se recolectaron videos. Verifica las cookies.")
        return

    transcripts = download_and_transcribe(videos)

    # Ensamblar registros finales (sin clasificar aún)
    new_records = [
        {
            **{k: v[k] for k in ("session","step_global","step_session","video_id","username","url","description","hashtags","niche","profile_id","collected_at")},
            "transcript": transcripts.get(v["video_id"], ""),
            "collection_method": "web_dom",
        }
        for v in videos
    ]

    # Timestamp compartido para raw + session de esta corrida
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")

    # ── CHECKPOINT raw: recolección completa, sin transcripts ni scores ──
    raw_path = save_session(args.profile, new_records, "raw", ts)
    save_master(args.profile, existing_records + new_records)
    _print(f"[CHECKPOINT] raw guardado → {raw_path.name}")

    # ── FASE 6: Clasificación LLM ──────────────────────────────
    if config.openai_api_key:
        try:
            new_records = classify_records(new_records, config.openai_api_key.get_secret_value())
        except Exception as e:
            _print(f"[ERROR] Clasificación falló: {e.__class__.__name__}: {e}")
            _print("[WARN] Videos guardados sin clasificar — ejecutar classify.py --inplace manualmente")
    else:
        _print("[WARN] Sin openai_api_key en .env — clasificación omitida")

    # ── Guardar session final + master actualizado ─────────────
    session_path = save_session(args.profile, new_records, "session", ts)
    updated = existing_records + new_records
    save_master(args.profile, updated)

    new_total = len(updated)
    classified = sum(1 for r in new_records if r.get("risk_category") not in (None, "error"))
    insuf = sum(1 for r in new_records if r.get("risk_category") == "insufficient_data")
    _print(f"\n{'='*60}")
    _print(f"  Sesión {session_num} completada: +{len(new_records)} videos")
    _print(f"  Clasificados: {classified} | insufficient_data: {insuf}")
    _print(f"  Raw:     {raw_path.name}")
    _print(f"  Session: {session_path.name}")
    _print(f"  Master:  {master_path(args.profile).name}  ({new_total} / {args.target} total)")
    if new_total >= args.target:
        _print(f"  ✓ OBJETIVO {args.target} ALCANZADO — recolección completa")
    else:
        _print(f"  Faltan {args.target - new_total} videos (~{-(-(args.target - new_total) // args.videos)} sesiones más)")
    _print(f"{'='*60}")


if __name__ == "__main__":
    asyncio.run(main())
