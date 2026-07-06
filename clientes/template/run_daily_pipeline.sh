#!/usr/bin/env bash
# =============================================================================
# run_daily_pipeline.sh — Pipeline diario genérico
# Ejecuta: scraping → clasificación → validación
#
# Uso:
#   ./run_daily_pipeline.sh                          # fecha = ayer
#   FECHA_OBJETIVO=2026-05-10 ./run_daily_pipeline.sh
#
# Exit codes:
#   0 = OK    1 = WARNING    2 = FAILED
# =============================================================================

set -euo pipefail

BASE_DIR="$(cd "$( dirname "${BASH_SOURCE[0]}")" && pwd)"
FECHA_OBJETIVO="${FECHA_OBJETIVO:-$(date -v-1d '+%Y-%m-%d' 2>/dev/null || date - d 'yesterday' '+%Y-%m-%d')}"
FECHA_LOG="$(echo "$FECHA_OBJETIVO" | tr - d '-')"

LOG_DIR="$BASE_DIR/logs"
mkdir -p "$LOG_DIR"
LOG_FILE="$LOG_DIR/daily_pipeline_${FECHA_LOG}.log"

LOCK_FILE="/tmp/$(basename "$BASE_DIR")_ipeline.lock"
PIPELINE_STATUS=0

# ── Utilidades ──
tS() { date '+%Y-%m-%d %H:%M:%S'; }

log() {
    local level="$1"; shift
    local msg="$*"
    echo "[$(ts)] [$level] $msg" | tee -a "$LOG_FILE"
}

log_stage() { log "STAGE" "━━━ $*"; }

raise_status() {
    [[ "$1" -gt "$PIPELINE_STATUS" ]] && PIPELINE_STATUS="$1"
}

record_stage() {
    local name="$1" status="$2" duration="$3"
}

acquire_lock() {
    if [[ -f "$LOCK_FILE" ]]; then
        local old_pid=$(cat "$LOCK_FILE" 2>/dev/null || echo "?")
        if kill -0 "$old_pid" 2>/dev/null; then
            log "ERROR" "Pipeline ya está corriendo (PID $old_pid). Saliendo."
            exit 2
        fi
        rm -f "$LOCK_FILE"
    fi
    echo $$ > "$LOCK_FILE"
}

cleanup() {
    local exit_code=$?
    rm -f "$LOCK_FILE"
    [[ $exit_code -ne 0 ]] && log "ERROR" "Pipeline interrumpido (exit=$exit_code)"
}
trap cleanup EXIT

run_timed() {
    local stage_name="$1"; shift
    local t_start=$(date +%s)
    log "INFO" "Iniciando: $stage_name"
    local exit_code=0
    "$@" >> "$LOG_FILE" 2>&1 || exit_code=$?
    local duration=$(( $(date +%s) - t_start ))
    if [[ $exit_code -eq 0 ]]; then
        log "OK" "$stage_name completado en ${duration}s"
        record_stage "$stage_name" "OK" "$duration"
    else
        log "FAIL" "$stage_name falló (exit=$exit_code) en ${duration}s"
        record_stage "$stage_name" "FAILED" "$duration"
        raise_status 2
    fi
    return $exit_code
}

# =============================================================================
# INICIO
# =============================================================================
acquire_lock
T_TOTAL_START=$(date +%s)

log "INFO" "============================================================"
log "INFO" "  Pipeline diario — $(basename "$BASE_DIR")"
log "INFO" "  Fecha : $FECHA_OBJETIVO"
log "INFO" "============================================================"

# ── Etapa 1: Verificar Docker ──
log_stage "Verificar contenedores Docker"
for container in "postgres_$(basename "$BASE_DIR")" "scraper_$(basename "$BASE_DIR")"; do
    status=$(docker inspect --format='{{.State.Status}}' "$container" 2>/dev/null || echo "not_found")
    [[ "$status" == "running" ]] && log "OK" "Container $container: running" || { log "WARN" "Container $container: $status"; raise_status 1; }
done

# ── Etapa 2: Activar entorno ──
log_stage "Activar entorno virtual"
VENV_PATH="$BASE_DIR/venv/bin/activate"
if [[ -f "$VENV_PATH" ]]; then
    source "$VENV_PATH"
    PYTHON="$BASE_DIR/venv/bin/python"
else
    log "WARN" "venv no encontrado — usando Python del sistema"
    PYTHON=$(command -v python3 || command -v python)
fi

# ── Etapa 3: Scraping ──
log_stage "Scraping principal (src/main.py todos)"
run_timed "scraping" $PYTHON src/main.py todos

# ── Etapa 4: Retry ──
log_stage "Retry de fallos"
RETRY_QUEUE="$BASE_DIR/scratch/retry_queue.json"
[[ -f "$RETRY_QUEUE" ]] && [[ $(wc -c < "$RETRY_QUEUE") -gt 5 ]] && \
    run_timed "retry" $PYTHON src/main.py retry || \
    log "INFO" "Sin retry queue"

# ── Etapa 5: Clasificación ──
log_stage "Clasificación automática de gastos"
run_timed "clasificador" $PYTHON src/clasificador.py --todos

# ── Etapa 6: Validación ──
log_stage "Validación de carga"
if [[ -f "$BASE_DIR/validate_daily_load.py" ]]; then
    run_timed "validation" $PYTHON validate_daily_load.py --fecha "$FECHA_OBJETIVO"
fi

# ── Resumen ──
T_TOTAL=$(( $(date +%s) - T_TOTAL_START ))
log "INFO" "Duración total: ${T_TOTAL}s"
case $PIPELINE_STATUS in
    0) log "INFO" "ESTADO: OK" ;;
    1) log "INFO" "ESTADO: WARNING" ;;
    2) log "INFO" "ESTADO: FAILED" ;;
esac

rm -f "$LOCK_FILE"
exit $PIPELINE_STATUS