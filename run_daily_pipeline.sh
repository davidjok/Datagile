#!/usr/bin/env bash
# =============================================================================
# run_daily_pipeline.sh — Pipeline diario Datalive
# Ejecuta scraping, clasificación y validación para la fecha objetivo (ayer).
#
# Uso:
#   ./run_daily_pipeline.sh                      # fecha = ayer
#   FECHA_OBJETIVO=2026-05-10 ./run_daily_pipeline.sh  # fecha manual
#
# Exit codes:
#   0 = todo OK
#   1 = uno o más WARNING (datos incompletos pero no críticos)
#   2 = uno o más FAILED (error crítico o etapa fallida)
# =============================================================================

set -euo pipefail

# ── Directorio base (siempre relativo al script) ─────────────────────────────
BASE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# ── Fecha objetivo ────────────────────────────────────────────────────────────
# Exportable externamente: FECHA_OBJETIVO=2026-05-10 ./run_daily_pipeline.sh
FECHA_OBJETIVO="${FECHA_OBJETIVO:-$(date -v-1d '+%Y-%m-%d' 2>/dev/null || date -d 'yesterday' '+%Y-%m-%d')}"
FECHA_LOG="$(echo "$FECHA_OBJETIVO" | tr -d '-')"   # YYYYMMDD sin guiones

# ── Logs ──────────────────────────────────────────────────────────────────────
LOG_DIR="$BASE_DIR/logs"
mkdir -p "$LOG_DIR"
LOG_FILE="$LOG_DIR/daily_pipeline_${FECHA_LOG}.log"

# ── Lock file (evita ejecuciones simultáneas) ─────────────────────────────────
LOCK_FILE="/tmp/datalive_pipeline.lock"

# ── Estado global ────────────────────────────────────────────────────────────
PIPELINE_STATUS=0   # 0=OK, 1=WARNING, 2=FAILED

# ── Utilidades ────────────────────────────────────────────────────────────────
ts() { date '+%Y-%m-%d %H:%M:%S'; }

log() {
    local level="$1"; shift
    local msg="$*"
    local line="[$(ts)] [$level] $msg"
    echo "$line"
    echo "$line" >> "$LOG_FILE"
}

log_stage() { log "STAGE" "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"; log "STAGE" "$*"; }

raise_status() {
    local new="$1"
    if [[ "$new" -gt "$PIPELINE_STATUS" ]]; then
        PIPELINE_STATUS="$new"
    fi
}

# -- Tabla de resultados (sustituido por variables simples para Bash 3.2) --
# STAGE_STATUS_STAGE_NAME, STAGE_DURATION_STAGE_NAME
record_stage() {
    local name="$1" status="$2" duration="$3"
    eval "STAGE_STATUS_${name}=\"${status}\""
    eval "STAGE_DURATION_${name}=\"${duration}s\""
}

# ── Trap para errores inesperados ─────────────────────────────────────────────
cleanup() {
    local exit_code=$?
    if [[ -f "$LOCK_FILE" ]]; then
        rm -f "$LOCK_FILE"
    fi
    if [[ "${NORMAL_EXIT:-false}" != "true" && $exit_code -ne 0 ]]; then
        log "ERROR" "Pipeline interrumpido inesperadamente (exit=$exit_code)"
    fi
}
trap cleanup EXIT

# ── Manejo de lock ────────────────────────────────────────────────────────────
acquire_lock() {
    if [[ -f "$LOCK_FILE" ]]; then
        local old_pid
        old_pid=$(cat "$LOCK_FILE" 2>/dev/null || echo "?")
        if kill -0 "$old_pid" 2>/dev/null; then
            log "ERROR" "Pipeline ya está corriendo (PID $old_pid). Saliendo."
            exit 2
        else
            log "WARN" "Lock file obsoleto (PID $old_pid ya no existe). Eliminando."
            rm -f "$LOCK_FILE"
        fi
    fi
    echo $$ > "$LOCK_FILE"
}

# ── Helpers de duración ───────────────────────────────────────────────────────
run_timed() {
    # run_timed STAGE_NAME CMD [ARGS...]
    local stage_name="$1"; shift
    local t_start t_end duration
    t_start=$(date +%s)

    log "INFO" "Iniciando: $stage_name"
    local exit_code=0
    "$@" >> "$LOG_FILE" 2>&1 || exit_code=$?
    t_end=$(date +%s)
    duration=$((t_end - t_start))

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
log "INFO" "  Datalive — Pipeline diario"
log "INFO" "  Fecha objetivo : $FECHA_OBJETIVO"
log "INFO" "  PID            : $$"
log "INFO" "  Log            : $LOG_FILE"
log "INFO" "============================================================"

# ── Etapa 0: Verificar contenedores Docker ────────────────────────────────────
log_stage "Etapa 0 — Verificar contenedores Docker"
t0=$(date +%s)
    CONTAINERS_OK=true
    # Detectar dinámicamente qué contenedores verificar (entorno local vs producción VPS)
    CONTAINERS_TO_CHECK=()
    if docker inspect postgres_cluster >/dev/null 2>&1; then
        CONTAINERS_TO_CHECK+=("postgres_cluster")
    else
        CONTAINERS_TO_CHECK+=("postgres_datalive" "scraper_datalive")
    fi

    for container in "${CONTAINERS_TO_CHECK[@]}"; do
        status=$(docker inspect --format='{{.State.Status}}' "$container" 2>/dev/null || echo "not_found")
        if [[ "$status" == "running" ]]; then
            log "OK" "Container $container: running"
        else
            log "WARN" "Container $container: $status (esperado: running)"
            CONTAINERS_OK=false
            raise_status 1
        fi
    done
t1=$(date +%s)
if $CONTAINERS_OK; then
    record_stage "docker_check" "OK" $((t1 - t0))
else
    record_stage "docker_check" "WARNING" $((t1 - t0))
fi

# ── Etapa 1: Activar venv ─────────────────────────────────────────────────────
log_stage "Etapa 1 — Activar entorno virtual"
VENV_PATH="$BASE_DIR/venv/bin/activate"
if [[ -f "$VENV_PATH" ]]; then
    # shellcheck source=/dev/null
    source "$VENV_PATH"
    log "OK" "venv activado: $VENV_PATH"
    record_stage "venv_activate" "OK" "0"
else
    log "WARN" "venv no encontrado en $VENV_PATH — usando Python del sistema"
    record_stage "venv_activate" "WARNING" "0"
    raise_status 1
fi

PYTHON="${BASE_DIR}/venv/bin/python"
if [[ ! -x "$PYTHON" ]]; then
    PYTHON=$(command -v python3 || command -v python)
fi
log "INFO" "Python: $PYTHON (\"$PYTHON\" --version 2>&1)"

# ── Etapa 2: Scraping principal ───────────────────────────────────────────────
log_stage "Etapa 2 — Scraping principal (src/main.py todos)"
t0=$(date +%s)
log "INFO" "Ejecutando python src/main.py todos ..."
set +e
(cd "$BASE_DIR" && PYTHONPATH="$BASE_DIR" FECHA_OBJETIVO="$FECHA_OBJETIVO" "$PYTHON" src/main.py todos >> "$LOG_FILE" 2>&1)
MAIN_EXIT=$?
set -e
t1=$(date +%s)

if [[ $MAIN_EXIT -eq 0 ]]; then
    log "OK" "src/main.py todos finalizado correctamente en $((t1-t0))s"
    record_stage "scraping_main" "OK" $((t1-t0))
else
    log "WARN" "src/main.py todos terminó con exit=$MAIN_EXIT en $((t1-t0))s — se intentará retry"
    record_stage "scraping_main" "WARNING" $((t1-t0))
    raise_status 1
fi

# ── Etapa 3: Retry de fallos ──────────────────────────────────────────────────
log_stage "Etapa 3 — Retry de reportes fallidos"
RETRY_QUEUE="$BASE_DIR/scratch/retry_queue.json"
t0=$(date +%s)
if [[ -f "$RETRY_QUEUE" ]] && [[ $(wc -c < "$RETRY_QUEUE") -gt 5 ]]; then
    log "INFO" "Retry queue no vacía — ejecutando python src/main.py retry"
    set +e
    (cd "$BASE_DIR" && PYTHONPATH="$BASE_DIR" "$PYTHON" src/main.py retry >> "$LOG_FILE" 2>&1)
    RETRY_EXIT=$?
    set -e
    t1=$(date +%s)
    if [[ $RETRY_EXIT -eq 0 ]]; then
        log "OK" "Retry completado en $((t1-t0))s"
        record_stage "retry" "OK" $((t1-t0))
    else
        log "WARN" "Retry terminó con exit=$RETRY_EXIT en $((t1-t0))s"
        record_stage "retry" "WARNING" $((t1-t0))
        raise_status 1
    fi
else
    log "INFO" "No hay retry_queue o está vacía — saltando"
    t1=$(date +%s)
    record_stage "retry" "OK (skipped)" $((t1-t0))
fi

# ── Etapa 4: Pedidos a Fábrica (descarga + consolidación) ────────────────────
log_stage "Etapa 4 — Pedidos a Fábrica"
t0=$(date +%s)
FECHA_PEDIDOS="$(echo "$FECHA_OBJETIVO" | awk -F- '{print $3"/"$2"/"$1}')"
PEDIDOS_FAILED=false
set +e
(cd "$BASE_DIR" && PYTHONPATH="$BASE_DIR" FECHA_DESDE="$FECHA_PEDIDOS" "$PYTHON" scripts/pedidos_fabrica_sidebar.py >> "$LOG_FILE" 2>&1)
PEDIDOS_EXIT=$?
set -e
if [[ $PEDIDOS_EXIT -ne 0 ]]; then
    log "FAIL" "Pedidos a Fábrica descarga falló (exit=$PEDIDOS_EXIT)"
    PEDIDOS_FAILED=true
    raise_status 2
else
    log "OK" "Pedidos a Fábrica descargado correctamente"
    log "INFO" "Consolidando pedidos_fabrica en DB..."
    set +e
    (cd "$BASE_DIR" && PYTHONPATH="$BASE_DIR" "$PYTHON" -c "
import sys; sys.path.insert(0, 'src')
from consolidador import conectar_db, procesar_carpeta
conn = conectar_db()
procesar_carpeta(conn, './descargas')
conn.close()
" >> "$LOG_FILE" 2>&1)
    CONS_EXIT=$?
    set -e
    if [[ $CONS_EXIT -ne 0 ]]; then
        log "FAIL" "Consolidación de pedidos_fabrica falló (exit=$CONS_EXIT)"
        PEDIDOS_FAILED=true
        raise_status 2
    else
        log "OK" "Pedidos a Fábrica consolidado en DB"
    fi
fi
t1=$(date +%s)
if $PEDIDOS_FAILED; then
    record_stage "pedidos_fabrica" "FAILED" $((t1-t0))
else
    record_stage "pedidos_fabrica" "OK" $((t1-t0))
fi

# ── Etapa 5: Clasificación de gastos ─────────────────────────────────────────
log_stage "Etapa 5 — Clasificación automática de gastos"
t0=$(date +%s)
set +e
(cd "$BASE_DIR" && PYTHONPATH="$BASE_DIR" "$PYTHON" src/clasificador.py --todos >> "$LOG_FILE" 2>&1)
CLAS_EXIT=$?
set -e
t1=$(date +%s)
if [[ $CLAS_EXIT -eq 0 ]]; then
    log "OK" "clasificador.py --todos completado en $((t1-t0))s"
    record_stage "clasificador" "OK" $((t1-t0))
else
    log "WARN" "clasificador.py terminó con exit=$CLAS_EXIT en $((t1-t0))s"
    record_stage "clasificador" "WARNING" $((t1-t0))
    raise_status 1
fi

# ── Etapa 6: Validación de carga ─────────────────────────────────────────────
log_stage "Etapa 6 — Validación de carga del día"
t0=$(date +%s)
VALIDATION_SCRIPT="$BASE_DIR/validate_daily_load.py"
if [[ -f "$VALIDATION_SCRIPT" ]]; then
    set +e
    (cd "$BASE_DIR" && PYTHONPATH="$BASE_DIR" "$PYTHON" validate_daily_load.py --fecha "$FECHA_OBJETIVO" >> "$LOG_FILE" 2>&1)
    VAL_EXIT=$?
    set -e
    t1=$(date +%s)
    if [[ $VAL_EXIT -eq 0 ]]; then
        log "OK" "Validación OK en $((t1-t0))s"
        record_stage "validation" "OK" $((t1-t0))
    elif [[ $VAL_EXIT -eq 1 ]]; then
        log "WARN" "Validación con WARNINGS en $((t1-t0))s"
        record_stage "validation" "WARNING" $((t1-t0))
        raise_status 1
    else
        log "FAIL" "Validación FAILED (exit=$VAL_EXIT) en $((t1-t0))s"
        record_stage "validation" "FAILED" $((t1-t0))
        raise_status 2
    fi
else
    log "WARN" "validate_daily_load.py no encontrado en $VALIDATION_SCRIPT"
    record_stage "validation" "WARNING" "0"
    raise_status 1
fi

# ── Etapa 7: Smoke Test de Base de Datos y Datos ───────────────────────────────────
log_stage "Etapa 7 — Smoke Test de Base de Datos y Carga"
t0=$(date +%s)
SMOKE_SCRIPT="$BASE_DIR/smoke_test.py"
if [[ -f "$SMOKE_SCRIPT" ]]; then
    set +e
    (cd "$BASE_DIR" && PYTHONPATH="$BASE_DIR" FECHA_OBJETIVO="$FECHA_OBJETIVO" "$PYTHON" smoke_test.py >> "$LOG_FILE" 2>&1)
    SMOKE_EXIT=$?
    set -e
    t1=$(date +%s)
    if [[ $SMOKE_EXIT -eq 0 ]]; then
        log "OK" "Smoke Test OK en $((t1-t0))s"
        record_stage "smoke_test" "OK" $((t1-t0))
    else
        log "FAIL" "Smoke Test FAILED (exit=$SMOKE_EXIT) en $((t1-t0))s"
        record_stage "smoke_test" "FAILED" $((t1-t0))
        raise_status 2
    fi
else
    log "WARN" "smoke_test.py no encontrado en $SMOKE_SCRIPT"
    record_stage "smoke_test" "WARNING" "0"
    raise_status 1
fi

# ── Etapa 7b: Actualización de BI y Snapshots de Auditoría ────────────────────────
log_stage "Etapa 7b — Actualización de BI y Snapshots"
t0=$(date +%s)
BI_REFRESH_FAILED=false
set +e
(cd "$BASE_DIR" && PYTHONPATH="$BASE_DIR" "$PYTHON" src/bi_refresh.py >> "$LOG_FILE" 2>&1)
BI_REFRESH_EXIT=$?
set -e
t1=$(date +%s)
if [[ $BI_REFRESH_EXIT -eq 0 ]]; then
    log "OK" "Sincronización de BI e Historial de Score completada en $((t1-t0))s"
    record_stage "bi_refresh" "OK" $((t1-t0))
else
    log "WARN" "Fallo en actualización de BI/Snapshots (exit=$BI_REFRESH_EXIT) en $((t1-t0))s"
    record_stage "bi_refresh" "WARNING" $((t1-t0))
    raise_status 1
fi

# ── Etapa 7c: Generar Reporte Excel y Enviar por Correo ────────────────────────
log_stage "Etapa 7c — Generar Reporte Excel y Enviar"
t0=$(date +%s)
set +e
(cd "$BASE_DIR" && PYTHONPATH="$BASE_DIR" "$PYTHON" src/generate_risk_excel.py >> "$LOG_FILE" 2>&1)
EXCEL_EXIT=$?
if [[ $EXCEL_EXIT -eq 0 ]]; then
    (cd "$BASE_DIR" && PYTHONPATH="$BASE_DIR" "$PYTHON" send_report_email.py >> "$LOG_FILE" 2>&1)
    EMAIL_EXIT=$?
else
    EMAIL_EXIT=1
fi
set -e
t1=$(date +%s)
if [[ $EMAIL_EXIT -eq 0 ]]; then
    log "OK" "Reporte de auditoría enviado por correo en $((t1-t0))s"
    record_stage "email_report" "OK" $((t1-t0))
else
    log "WARN" "Fallo el envío del reporte por correo (exit=$EMAIL_EXIT) en $((t1-t0))s"
    record_stage "email_report" "WARNING" $((t1-t0))
    raise_status 1
fi

# ── Resumen final ─────────────────────────────────────────────────────────────
T_TOTAL_END=$(date +%s)
T_TOTAL=$((T_TOTAL_END - T_TOTAL_START))

log "INFO" ""
log "INFO" "============================================================"
log "INFO" "  RESUMEN DEL PIPELINE — $FECHA_OBJETIVO"
log "INFO" "  Duración total: ${T_TOTAL}s"
log "INFO" "============================================================"

FINAL_LINE=""
for stage in "docker_check" "venv_activate" "scraping_main" "retry" "pedidos_fabrica" "clasificador" "validation" "smoke_test" "bi_refresh"; do
    status_var="STAGE_STATUS_${stage}"
    dur_var="STAGE_DURATION_${stage}"
    eval "status=\${$status_var:-N/A}"
    eval "dur=\${$dur_var:-?}"
    # Icono por estado
    icon="✓"
    [[ "$status" == *"WARNING"* ]] && icon="⚠"
    [[ "$status" == *"FAILED"* ]]  && icon="✗"
    line="  $icon  $(printf '%-24s' "$stage")  $(printf '%-12s' "$status")  $dur"
    log "INFO" "$line"
    FINAL_LINE+="$stage=$status "
done

log "INFO" "------------------------------------------------------------"
case $PIPELINE_STATUS in
    0) log "INFO" "  ESTADO FINAL: OK — pipeline completado sin errores" ;;
    1) log "INFO" "  ESTADO FINAL: WARNING — revisar logs para detalles" ;;
    2) log "INFO" "  ESTADO FINAL: FAILED — acción requerida" ;;
esac
log "INFO" "============================================================"
log "INFO" ""

# ── Etapa 8: Limpieza automática de archivos temporales ──────────────────────
log_stage "Etapa 8 — Limpieza automática de almacenamiento"

DESCARGAS_DIR="$BASE_DIR/descargas"
DESCARGAS_RETENTION_DAYS=15   # Conservar las últimas N días de descargas
LOG_RETENTION_DAYS=30          # Conservar logs diarios de las últimas N días

# 8a. Eliminar ficheros de descarga con más de DESCARGAS_RETENTION_DAYS días
if [[ -d "$DESCARGAS_DIR" ]]; then
    DELETED_COUNT=$(find "$DESCARGAS_DIR" -type f \
        \( -name "*.xlsx" -o -name "*.xls" -o -name "*.csv" \) \
        -mtime +"$DESCARGAS_RETENTION_DAYS" -print -delete 2>/dev/null | wc -l | tr -d ' ')
    log "INFO" "Descargas purgadas (+${DESCARGAS_RETENTION_DAYS}d): ${DELETED_COUNT} ficheros eliminados"
else
    log "WARN" "Directorio descargas/ no encontrado en $DESCARGAS_DIR — saltando purga"
fi

# 8b. Eliminar logs diarios del pipeline con más de LOG_RETENTION_DAYS días
# (scraper.log y scheduler.log se gestionan via RotatingFileHandler en Python)
DELETED_LOGS=$(find "$LOG_DIR" -maxdepth 1 -type f \
    -name "daily_pipeline_*.log" \
    -mtime +"$LOG_RETENTION_DAYS" -print -delete 2>/dev/null | wc -l | tr -d ' ')
log "INFO" "Logs diarios purgados (+${LOG_RETENTION_DAYS}d): ${DELETED_LOGS} ficheros eliminados"

# 8c. Eliminar logs de validación JSON con más de LOG_RETENTION_DAYS días
DELETED_JSONS=$(find "$LOG_DIR" -maxdepth 1 -type f \
    -name "validation_*.json" \
    -mtime +"$LOG_RETENTION_DAYS" -print -delete 2>/dev/null | wc -l | tr -d ' ')
log "INFO" "JSONs de validación purgados (+${LOG_RETENTION_DAYS}d): ${DELETED_JSONS} ficheros eliminados"

log "INFO" "Limpieza completada ✓"

# 8d. Ajustar propiedad y permisos de descargas y logs para el contenedor Docker (usuario 10001)
log "INFO" "Ajustando propiedad y permisos de descargas y logs..."
chown -R 10001:10001 "$DESCARGAS_DIR" "$LOG_DIR" 2>/dev/null || true
chmod -R 775 "$DESCARGAS_DIR" "$LOG_DIR" 2>/dev/null || true

# Quitar lock antes de salir
rm -f "$LOCK_FILE"

NORMAL_EXIT=true
exit $PIPELINE_STATUS
