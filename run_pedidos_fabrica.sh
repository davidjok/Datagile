#!/usr/bin/env bash
# =============================================================================
# run_pedidos_fabrica.sh — Pipeline diario de Pedidos a Fábrica
#
# Descarga el reporte histórico, consolida en PostgreSQL y muestra resumen.
#
# Uso:
#   ./run_pedidos_fabrica.sh                          # fecha = ayer
#   FECHA_DESDE=01/03/2026 ./run_pedidos_fabrica.sh   # fecha manual
#
# Exit codes:
#   0 = todo OK
#   1 = warning (datos incompletos)
#   2 = error crítico
# =============================================================================

set -euo pipefail

BASE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$BASE_DIR"

VENV_DIR="$BASE_DIR/venv"
if [ -f "$VENV_DIR/bin/activate" ]; then
    source "$VENV_DIR/bin/activate"
fi

FECHA_DESDE="${FECHA_DESDE:-$(date -v-1d '+%d/%m/%Y' 2>/dev/null || date -d 'yesterday' '+%d/%m/%Y')}"
FECHA_ARCHIVO="$(echo "$FECHA_DESDE" | tr -d '/')"
LOG_DIR="$BASE_DIR/logs"
mkdir -p "$LOG_DIR"
LOG_FILE="$LOG_DIR/pedidos_fabrica_${FECHA_ARCHIVO}.log"

STATUS=0

log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" | tee -a "$LOG_FILE"; }

log "=== Pedidos a Fábrica — ${FECHA_DESDE} ==="

# 1. Scraping
log "📥 Descargando reporte..."
if FECHA_DESDE="$FECHA_DESDE" PYTHONPATH="$BASE_DIR" python scripts/pedidos_fabrica_sidebar.py >> "$LOG_FILE" 2>&1; then
    log "   ✅ Descarga OK"
else
    log "   ❌ Descarga falló"
    STATUS=2
fi

# 2. Consolidar en BD
log "🗄️  Consolidando en PostgreSQL..."
if PYTHONPATH="$BASE_DIR/src" python -c "
import sys; sys.path.insert(0, 'src')
from consolidador import conectar_db, procesar_carpeta, mostrar_resumen
conn = conectar_db()
procesar_carpeta(conn, './descargas')
conn.close()
" >> "$LOG_FILE" 2>&1; then
    log "   ✅ Consolidación OK"
else
    log "   ⚠️ Consolidación con errores"
    [ "$STATUS" -eq 0 ] && STATUS=1
fi

log "=== Finalizado (status=$STATUS) ==="
exit "$STATUS"
