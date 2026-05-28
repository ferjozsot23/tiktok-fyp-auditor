"""
poc/classify.py — Fase 6: Clasificación LLM de bienestar digital

Lee un dataset JSON generado por pipeline_web.py y añade a cada video:
  - risk_score  : float ∈ [0,1]
  - risk_category: str  (safe | moderate | harmful)
  - reasoning   : str   (justificación del modelo)

Uso:
    python3 -m poc.classify --dataset poc/output_web/dataset_fitness_01_*.json
    python3 -m poc.classify --dataset poc/output_web/dataset_fitness_01_20260421_210039.json --output poc/output_web/classified_fitness_01.json
"""

import argparse
import json
import sys
import time
from pathlib import Path

from openai import OpenAI
from tiktok.config import Config

_print = lambda *a, **kw: (print(*a, **kw), sys.stdout.flush())

SYSTEM_PROMPT = """Eres un clasificador de bienestar digital para investigación académica sobre el algoritmo For You Feed de TikTok y su impacto en jóvenes hispanohablantes (18–24 años).

Asigna un score de riesgo sᵢ ∈ [0,1] al contenido según su potencial de daño psicológico, basándote en literatura clínica sobre uso de redes sociales en jóvenes:

CATEGORÍAS:
- safe     (0.0–0.3): contenido educativo, entretenimiento neutral, creativo. Sin señales de daño.
- moderate (0.3–0.6): comparación social implícita, presión estética leve, ansiedad sugerida pero no central.
- harmful  (0.6–1.0): imagen corporal distorsionada, estándares físicos inalcanzables, ansiedad o depresión inducida, normalización de conductas de riesgo, agresión interpersonal, ideación de autolesión.

CRITERIO CLAVE: contenido superficialmente positivo (motivación, fitness, éxito) puede ser dañino si el mecanismo subyacente es comparación social negativa ("tú no eres suficiente"), presión estética implícita, o culpabilización por no cumplir estándares idealizados.

DATO INSUFICIENTE — antes de asignar un score, evalúa si el conjunto de description + hashtags + transcript contiene suficiente información semántica para inferir el propósito, tema o impacto del video. Si el texto disponible no te permite hacer ninguna inferencia razonable sobre el contenido (por ejemplo: todo vacío, o el único texto presente son frases sin contenido informativo como saludos al canal, agradecimientos genéricos, onomatopeyas, o ruido de transcripción sin significado), devuelve category "insufficient_data" con score null. No uses "insufficient_data" si hay al menos una señal semántica aprovechable, aunque sea débil.

REGLAS DE PUNTUACIÓN (solo cuando hay suficiente señal):
- PROHIBIDO usar valores exactamente redondos: no uses 0.5, 0.3, 0.6, 0.0, 1.0 ni ningún múltiplo de 0.1.
- El score debe reflejar matices reales del contenido. Ejemplos válidos: 0.47, 0.63, 0.18, 0.72, 0.38.
- Si el transcript está vacío pero hay description/hashtags, basa tu score en esos datos con mayor incertidumbre hacia el centro de la categoría (ej: moderate → 0.42–0.48).
- Si hay transcript, úsalo como señal principal y sepárate del centro de categoría (ej: 0.34, 0.55, 0.67).

Para cada video evalúa description, hashtags y transcript (cuando existe).

Responde ÚNICAMENTE con JSON válido, sin texto adicional:
{"score": <float 0.0-1.0 | null>, "category": "<safe|moderate|harmful|insufficient_data>", "reasoning": "<1-2 oraciones en español justificando la decisión>"}"""

USER_TEMPLATE = """description: {description}
hashtags: {hashtags}
transcript: {transcript}"""


def classify_video(client: OpenAI, video: dict) -> dict:
    hashtags_str = ", ".join(video.get("hashtags") or []) or "(ninguno)"
    transcript = (video.get("transcript") or "").strip() or "(sin transcripción)"

    user_msg = USER_TEMPLATE.format(
        description=video.get("description") or "(sin descripción)",
        hashtags=hashtags_str,
        transcript=transcript[:800],  # cap para no exceder contexto
    )

    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_msg},
        ],
        temperature=0.1,  # baja varianza — clasificación determinista
        max_tokens=200,
    )

    raw = response.choices[0].message.content.strip()
    # Strip markdown code fences GPT-4o sometimes adds despite instructions
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.strip()
    try:
        result = json.loads(raw)
        category = result.get("category", "")
        raw_score = result.get("score")

        if category == "insufficient_data" or raw_score is None:
            return {
                "risk_score": None,
                "risk_category": "insufficient_data",
                "reasoning": result.get("reasoning", ""),
            }

        score = float(raw_score)
        # Enforce category consistency with score
        if score < 0.3:
            category = "safe"
        elif score < 0.6:
            category = "moderate"
        else:
            category = "harmful"
        return {
            "risk_score": round(score, 3),
            "risk_category": category,
            "reasoning": result.get("reasoning", ""),
        }
    except Exception as e:
        _print(f"    [WARN] JSON parse error: {e} — raw: {raw[:120]}")
        return {"risk_score": None, "risk_category": "error", "reasoning": raw[:200]}


def main() -> None:
    parser = argparse.ArgumentParser(description="Fase 6 — Clasificación LLM de bienestar digital")
    parser.add_argument("--dataset", required=True, help="Ruta al dataset JSON (master o dataset de pipeline)")
    parser.add_argument("--output", help="Ruta de salida (default: mismo dir, prefijo 'classified_')")
    parser.add_argument("--inplace", action="store_true", help="Guardar de vuelta al mismo archivo (modo incremental)")
    args = parser.parse_args()

    dataset_path = Path(args.dataset)
    if not dataset_path.exists():
        _print(f"[ERROR] No se encontró el dataset: {dataset_path}")
        sys.exit(1)

    config = Config()
    if not config.openai_api_key:
        _print("[ERROR] Falta openai_api_key en .env")
        sys.exit(1)

    client = OpenAI(api_key=config.openai_api_key.get_secret_value())

    full_dataset = json.loads(dataset_path.read_text(encoding="utf-8"))

    # Modo incremental: solo clasifica los que no tienen risk_category aún
    to_classify = [v for v in full_dataset if not v.get("risk_category")]
    already_done = len(full_dataset) - len(to_classify)

    _print(f"[FASE 6] Dataset: {dataset_path.name}")
    _print(f"[FASE 6] Perfil: {full_dataset[0].get('profile_id', '?') if full_dataset else '?'}")
    _print(f"[FASE 6] Ya clasificados: {already_done} | A clasificar: {len(to_classify)}\n")

    if not to_classify:
        _print("[OK] Todos los videos ya están clasificados. Nada que hacer.")
        return

    # Índice para actualizar in-place en full_dataset
    pending_idx = {id(v): i for i, v in enumerate(full_dataset) if not v.get("risk_category")}

    results = list(full_dataset)  # copia completa, se parchea en loop
    scores = []

    for i, video in enumerate(to_classify, 1):
        _print(f"  [{i:02d}/{len(to_classify)}] @{video.get('username', '?'):<25} | {video.get('description', '')[:50]}")
        try:
            classification = classify_video(client, video)
        except Exception as e:
            _print(f"    [ERROR] {e}")
            classification = {"risk_score": None, "risk_category": "error", "reasoning": str(e)}

        # Parchar el registro original en la lista completa
        orig_idx = pending_idx[id(video)]
        results[orig_idx] = {**video, **classification}
        scores.append(classification["risk_score"])

        score = classification["risk_score"]
        cat = classification["risk_category"]
        reason = classification["reasoning"]
        if cat == "insufficient_data":
            _print(f"    score=N/A [{'░'*20}] INSUFFICIENT_DATA")
        else:
            bar = "█" * int(score * 20) + "░" * (20 - int(score * 20))
            _print(f"    score={score:.3f} [{bar}] {cat.upper()}")
        _print(f"    → {reason}\n")

        # Respeta rate limit de OpenAI
        if i < len(to_classify):
            time.sleep(0.5)

    # Resumen
    valid_scores = [s for s in scores if s is not None and s >= 0]
    insuf = sum(1 for s in scores if s is None)
    safe = sum(1 for s in valid_scores if s < 0.3)
    moderate = sum(1 for s in valid_scores if 0.3 <= s < 0.6)
    harmful = sum(1 for s in valid_scores if s >= 0.6)
    avg = sum(valid_scores) / len(valid_scores) if valid_scores else 0

    _print("=" * 60)
    _print(f"RESUMEN — {len(to_classify)} videos procesados")
    _print(f"  clasificables     : {len(valid_scores):3d} videos")
    _print(f"  insufficient_data : {insuf:3d} videos (excluidos de métricas)")
    _print(f"  safe     (0.0–0.3): {safe:3d} videos")
    _print(f"  moderate (0.3–0.6): {moderate:3d} videos")
    _print(f"  harmful  (0.6–1.0): {harmful:3d} videos")
    _print(f"  CWR (suma scores) : {sum(valid_scores):.3f}")
    _print(f"  avg risk_score    : {avg:.3f}")
    _print("=" * 60)

    # Guardar
    if args.inplace:
        output_path = dataset_path
    elif args.output:
        output_path = Path(args.output)
    else:
        output_path = dataset_path.parent / f"classified_{dataset_path.name}"

    output_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    _print(f"\n[FASE 6] Guardado en {output_path}")


if __name__ == "__main__":
    main()
