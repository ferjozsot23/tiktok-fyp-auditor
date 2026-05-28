import json
import os
from pathlib import Path
from faster_whisper import WhisperModel

# Configuración
DOWNLOADS_DIR = "scripts/downloads"
OUTPUT_FILE = "scripts/transcripts.json"
MODEL_SIZE = "large-v3"
LANGUAGE = "es"

def transcribe_video(model, video_path: str, video_id: str) -> dict:
    print(f"⏳ Transcribiendo: {video_id}")
    
    segments, info = model.transcribe(
        video_path,
        language=LANGUAGE,
        beam_size=5,
        vad_filter=True,          # filtra silencio
        vad_parameters=dict(min_silence_duration_ms=500)
    )
    
    full_text = " ".join([seg.text.strip() for seg in segments])
    
    return {
        "video_id": video_id,
        "transcript": full_text,
        "language": info.language,
        "language_probability": round(info.language_probability, 3),
        "duration_seconds": round(info.duration, 1)
    }

def main():
    # Cargar modelo (se descarga automáticamente la primera vez ~3GB)
    print(f"🔧 Cargando modelo {MODEL_SIZE}...")
    model = WhisperModel(MODEL_SIZE, device="cpu", compute_type="int8")
    print("✅ Modelo listo")
    
    # Cargar transcripts existentes (para no re-procesar)
    existing = {}
    if os.path.exists(OUTPUT_FILE):
        with open(OUTPUT_FILE, "r") as f:
            records = json.load(f)
            existing = {r["video_id"]: r for r in records}
        print(f"📂 {len(existing)} transcripts existentes cargados")
    
    # Encontrar MP4s a procesar
    videos = list(Path(DOWNLOADS_DIR).glob("*.mp4"))
    print(f"🎬 {len(videos)} videos encontrados")
    
    results = list(existing.values())
    
    for video_path in videos:
        video_id = video_path.stem
        
        if video_id in existing:
            print(f"⏭️  Saltando {video_id} (ya transcrito)")
            continue
        
        try:
            record = transcribe_video(model, str(video_path), video_id)
            results.append(record)
            print(f"✅ {video_id}: \"{record['transcript'][:80]}...\"")
        except Exception as e:
            print(f"❌ Error en {video_id}: {e}")
        
        # Guardar progresivamente (no perder trabajo si se cae)
        with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=2)
    
    print(f"\n🎉 Listo. {len(results)} transcripts guardados en {OUTPUT_FILE}")

if __name__ == "__main__":
    main()
