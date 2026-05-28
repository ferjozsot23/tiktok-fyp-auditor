#!/bin/bash
# ──────────────────────────────────────────────────────────────
# cron_setup.sh — Configura las sesiones automáticas de recolección
#
# Estrategia: 2 sesiones/día de 45 videos c/u → ~200 videos en 2-3 días
#   Sesión 1: 09:20  (mañana)
#   Sesión 2: 18:30  (tarde)
#
# Uso:
#   1. Edita SESSION_ID y PROFILE abajo
#   2. bash scripts/cron_setup.sh
#   3. Verifica con: crontab -l
#   4. Logs en: poc/web/output/cron_<profile>.log
# ──────────────────────────────────────────────────────────────

PROJECT_DIR="/Users/fernandosoto/Documents/tiktok_prove_concept/tiktok-scraper"
PYTHON="/Library/Frameworks/Python.framework/Versions/3.14/bin/python3"

# ── CONFIGURA AQUÍ ───────────────────────────────────────────
PROFILE="fitness_01"
SESSION_ID="2e2485621cdcf779e8191b0cd0bcf0a2"   # actualizar si caduca
VIDEOS_PER_SESSION=45
TARGET=200
# ─────────────────────────────────────────────────────────────

LOG_FILE="$PROJECT_DIR/poc/web/output/cron_${PROFILE}.log"

CMD="cd $PROJECT_DIR && $PYTHON -m poc.web.pipeline --profile $PROFILE --session-id $SESSION_ID --videos $VIDEOS_PER_SESSION --target $TARGET >> $LOG_FILE 2>&1; echo \"[CRON] exit_code=\$? $(date)\" >> $LOG_FILE"

# Añadir las dos entradas al crontab (mañana + tarde)
(crontab -l 2>/dev/null | grep -v "poc.web.pipeline.*$PROFILE"; \
 echo "20 9 * * * $CMD"; \
 echo "30 18 * * * $CMD") | crontab -

echo "Crontab configurado para perfil: $PROFILE"
echo ""
echo "Sesiones programadas:"
echo "  09:20 diario — $VIDEOS_PER_SESSION videos"
echo "  18:30 diario — $VIDEOS_PER_SESSION videos"
echo "  Objetivo total: $TARGET videos"
echo "  Logs: $LOG_FILE"
echo ""
echo "Crontab actual:"
crontab -l | grep poc.web.pipeline
echo ""
echo "Para detener: crontab -e  (borrar las líneas de poc.web.pipeline)"
echo "Para verificar progreso:"
echo "  python3 -c \\"
echo "    import json; d=json.load(open('poc/web/output/${PROFILE}_master.json')); print(len(d), 'videos acumulados')\\"
