"""
production/collect.py — Recolección de un perfil para el dataset de tesis.

Ejecuta las fases 2-5 (recolección, descarga, transcripción, ensamblado)
para un único perfil sock puppet y añade los registros al dataset unificado.

Uso:
    python3 -m production.collect --profile control --session-id <sid>
    python3 -m production.collect --profile fitness_01 --session-id <sid> --cycles 200
"""

import argparse
import asyncio
import json
import logging
import random
import subprocess
import sys
from datetime import date
from pathlib import Path

from faster_whisper import WhisperModel

from tiktok.client.tiktok_client import TikTokClient
from tiktok.models.params.base import TikTokParams

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    force=True,
)
_print = lambda *a, **kw: (print(*a, **kw), sys.stdout.flush())

OUTPUT_DIR = Path("production/output")
SESSIONS_DIR = OUTPUT_DIR / "sessions"
DOWNLOADS_DIR = OUTPUT_DIR / "downloads"
UNIFIED_FILE = OUTPUT_DIR / "dataset_unified.json"


# ─────────────────────────────────────────────
# FASE 2: Recolección del FYF
# ─────────────────────────────────────────────

async def collect_videos(client: TikTokClient, profile_id: str, n_cycles: int) -> list[dict]:
    videos = []
    total_seen = 0

    _print(f"[FASE 2] Perfil={profile_id} — {n_cycles} ciclos")

    # Warm-up: simula que el usuario empieza a hacer scroll antes de que el FYF cargue del todo
    warmup = random.randint(4, 10)
    _print(f"  [Recolección] warm-up {warmup}s antes de primer ciclo")
    await asyncio.sleep(warmup)

    for cycle in range(1, n_cycles + 1):
        params = TikTokParams.default_web()
        params.count = 1
        params.history_len = random.randint(total_seen // 2, max(total_seen, 1))
        params.vv_count_fyp = total_seen
        total_seen += 1

        try:
            response = await client.get_trending(params)
            for video in response.item_list:
                step = len(videos) + 1
                username = video.author.unique_id if video.author and video.author.unique_id else None
                url = (
                    f"https://www.tiktok.com/@{username}/video/{video.id}"
                    if username
                    else f"https://www.tiktok.com/video/{video.id}"
                )
                videos.append({
                    "step": step,
                    "video_id": video.id,
                    "username": username or "",
                    "url": url,
                    "description": video.desc or "",
                    "hashtags": video.hashtags,
                    "profile_id": profile_id,
                })
                _print(f"  [Recolección] ✓ step={step} video_id={video.id} @{username}")

                # Feedback loop: simulate_watch cierra el ciclo de personalización del FYF
                play_addr = video.video.play_addr if video.video else None
                if play_addr:
                    try:
                        await client.simulate_watch(video.id, play_addr, TikTokParams.default_web())
                    except Exception:
                        pass

        except Exception as e:
            _print(f"  [Recolección] ✗ ciclo={cycle}: {e}")

        # Pausa larga ocasional cada 5-8 ciclos (simula distracción / pausa del usuario)
        if cycle % random.randint(5, 8) == 0:
            long_pause = random.randint(45, 120)
            _print(f"  [Recolección] pausa larga ciclo={cycle} — {long_pause}s")
            await asyncio.sleep(long_pause)
        else:
            sleep = random.randint(5, 12)
            _print(f"  [Recolección] ciclo={cycle}/{n_cycles} — {len(videos)} videos — esperando {sleep}s")
            await asyncio.sleep(sleep)

    _print(f"[FASE 2] Completo — {len(videos)} videos recolectados")
    return videos


# ─────────────────────────────────────────────
# FASE 3: Descarga de MP4s con yt-dlp
# ─────────────────────────────────────────────

def download_videos(videos: list[dict]) -> None:
    DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
    _print(f"[FASE 3] Descargando {len(videos)} videos → {DOWNLOADS_DIR}")

    for i, v in enumerate(videos, 1):
        out_path = DOWNLOADS_DIR / f"{v['video_id']}.mp4"
        if out_path.exists():
            _print(f"  [Descarga] {i}/{len(videos)} skip {v['video_id']} (ya existe)")
            continue

        result = subprocess.run(
            ["yt-dlp", "--no-playlist", "--quiet", "-o", str(out_path), v["url"]],
            capture_output=True,
            text=True,
        )
        if result.returncode == 0:
            _print(f"  [Descarga] ✓ {i}/{len(videos)} {v['video_id']}")
        else:
            _print(f"  [Descarga] ✗ {i}/{len(videos)} {v['video_id']}: {result.stderr[:200]}")

    _print("[FASE 3] Completo")


# ─────────────────────────────────────────────
# FASE 4: Transcripción con Whisper large-v3
# ─────────────────────────────────────────────

def transcribe_videos(videos: list[dict]) -> dict[str, str]:
    _print("[FASE 4] Cargando Whisper large-v3...")
    model = WhisperModel("large-v3", device="cpu", compute_type="int8")
    _print("[FASE 4] Modelo listo")

    transcripts: dict[str, str] = {}
    for i, v in enumerate(videos, 1):
        mp4 = DOWNLOADS_DIR / f"{v['video_id']}.mp4"
        if not mp4.exists():
            _print(f"  [Transcripción] {i}/{len(videos)} ✗ sin MP4 para {v['video_id']}")
            transcripts[v["video_id"]] = ""
            continue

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
            _print(f"  [Transcripción] ✗ {v['video_id']} sin audio ({e.__class__.__name__}) — transcript vacío")
            text = ""
        transcripts[v["video_id"]] = text
        if text:
            _print(f"  [Transcripción] ✓ {i}/{len(videos)} {v['video_id']} → \"{text[:60]}...\"")

    _print(f"[FASE 4] Completo — {len(transcripts)} videos")
    return transcripts


# ─────────────────────────────────────────────
# FASE 5: Ensamblado y persistencia
# ─────────────────────────────────────────────

def build_records(videos: list[dict], transcripts: dict[str, str], session_date: str) -> list[dict]:
    return [
        {
            "session_date": session_date,
            "profile_id": v["profile_id"],
            "step": v["step"],
            "video_id": v["video_id"],
            "username": v.get("username", ""),
            "url": v["url"],
            "description": v["description"],
            "hashtags": v["hashtags"],
            "transcript": transcripts.get(v["video_id"], ""),
            "risk_score": None,
        }
        for v in videos
    ]


def save_session(records: list[dict], profile_id: str, session_date: str) -> Path:
    SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
    path = SESSIONS_DIR / f"{profile_id}_{session_date}.json"
    path.write_text(json.dumps(records, ensure_ascii=False, indent=2))
    _print(f"[FASE 5] Sesión guardada → {path}")
    return path


def append_to_unified(records: list[dict]) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    existing: list[dict] = []
    if UNIFIED_FILE.exists():
        existing = json.loads(UNIFIED_FILE.read_text(encoding="utf-8"))
    existing.extend(records)
    UNIFIED_FILE.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding="utf-8")
    _print(f"[FASE 5] Dataset unificado → {UNIFIED_FILE} ({len(existing)} registros totales)")


# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────

def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Recolecta FYF de un perfil sock puppet")
    p.add_argument("--profile", required=True, help="Identificador del perfil (ej: control, fitness_01)")
    p.add_argument("--session-id", required=True, help="sessionid cookie de la cuenta TikTok")
    p.add_argument("--cycles", type=int, default=200, help="Número de ciclos de recolección (default: 200)")
    return p.parse_args()


async def main() -> None:
    args = parse_args()
    session_date = str(date.today())

    _print(f"\n{'='*60}")
    _print(f"  Perfil      : {args.profile}")
    _print(f"  Fecha       : {session_date}")
    _print(f"  Ciclos      : {args.cycles}")
    _print(f"{'='*60}\n")

    _print("[INIT] Iniciando browser y conectando sesión TikTok...")
    storage_path = Path(f"auth/{args.profile}.json")
    client = await TikTokClient.from_session(args.session_id, storage_state_path=storage_path)
    _print(f"[INIT] msToken : {client.ms_token.get_secret_value()[:20]}...")
    _print(f"[INIT] storage : {storage_path} ({'cargado' if storage_path.exists() else 'nuevo'})")

    videos = await collect_videos(client, args.profile, args.cycles)
    await client.close()

    if not videos:
        _print("[ERROR] No se recolectaron videos. Verifica el session_id.")
        return

    download_videos(videos)
    transcripts = transcribe_videos(videos)
    records = build_records(videos, transcripts, session_date)

    save_session(records, args.profile, session_date)
    append_to_unified(records)

    _print(f"\n{'='*60}")
    _print(f"  Sesión completada: {len(records)} videos para perfil '{args.profile}'")
    _print(f"  Dataset unificado: {UNIFIED_FILE}")
    _print(f"{'='*60}")


if __name__ == "__main__":
    asyncio.run(main())
