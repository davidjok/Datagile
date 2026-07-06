#!/usr/bin/env bash
# ══════════════════════════════════════════════════════════════════════════════
#  run_tests.sh — Orquestador del Entorno de Test AuditFlow v2.0
#
#  Uso:
#    bash test/run_tests.sh              # Flujo completo (levantar + cargar + validar)
#    bash test/run_tests.sh --validate   # Solo validar (DB ya cargada)
#    bash test/run_tests.sh --teardown   # Destruir entorno de test
#
#  Exit codes:
#    0 = Todos los tests PASS
#    1 = Algún test FAIL o error de entorno
# ══════════════════════════════════════════════════════════════════════════════

set -euo pipefail

# ── Colores ──────────────────────────────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
CYAN='\033[0;36m'; BOLD='\033[1m'; RESET='\033[0m'

# ── Configuración ─────────────────────────────────────────────────────────────
COMPOSE_FILE="docker-compose.test.yml"
DB_CONTAINER="postgres_auditflow_test"
DB_HOST="localhost"
DB_PORT="5435"
DB_NAME="datalive_test"
DB_USER="test_user"
DB_PASS="test_pass_2026"
# Ejecutar psql DENTRO del contenedor (no requiere psql local)
PSQL="docker exec -i $DB_CONTAINER psql -U $DB_USER -d $DB_NAME"

# ── Helpers ───────────────────────────────────────────────────────────────────
log()     { echo -e "${CYAN}[AuditFlow Test]${RESET} $*"; }
success() { echo -e "${GREEN}✓${RESET} $*"; }
warn()    { echo -e "${YELLOW}⚠${RESET} $*"; }
error()   { echo -e "${RED}✗${RESET} $*"; }
sep()     { echo -e "${BOLD}──────────────────────────────────────────────────${RESET}"; }

# ── Funciones ─────────────────────────────────────────────────────────────────

check_dependencies() {
    log "Verificando dependencias..."
    if ! command -v docker &>/dev/null; then
        error "Docker no encontrado. Instalar Docker Desktop."
        exit 1
    fi
    success "Dependencias OK (docker — psql se ejecuta dentro del contenedor)"
}

start_test_db() {
    sep
    log "Levantando entorno de test (puerto $DB_PORT)..."

    if docker ps --format '{{.Names}}' | grep -q "^${DB_CONTAINER}$"; then
        warn "Contenedor $DB_CONTAINER ya está corriendo. Saltando inicio."
    else
        docker compose -f "$COMPOSE_FILE" up -d
        log "Esperando que PostgreSQL esté listo..."
        local max_wait=60
        local waited=0
        until docker exec "$DB_CONTAINER" pg_isready -U "$DB_USER" -d "$DB_NAME" &>/dev/null; do
            sleep 2
            waited=$((waited + 2))
            if [[ $waited -ge $max_wait ]]; then
                error "PostgreSQL no respondió en ${max_wait}s"
                docker compose -f "$COMPOSE_FILE" logs postgres-test
                exit 1
            fi
        done
        success "PostgreSQL test listo en localhost:$DB_PORT"
    fi
}

load_schema() {
    sep
    log "Cargando schema (00_schema_test.sql)..."
    docker exec -i "$DB_CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" \
        < test/00_schema_test.sql 2>&1 | grep -E "NOTICE|ERROR|✓" || true
    success "Schema cargado"
}

load_seed_data() {
    sep
    log "Cargando datos sintéticos con patrones de fraude (01_seed_data.sql)..."
    docker exec -i "$DB_CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" \
        < test/01_seed_data.sql 2>&1 | grep -E "NOTICE|ERROR|✓" || true
    success "Datos sintéticos cargados (5 patrones de fraude embebidos)"
}

create_views() {
    sep
    log "Creando vistas Fase 2 (02_views_fase2.sql)..."
    docker exec -i "$DB_CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" \
        < test/02_views_fase2.sql 2>&1 | grep -E "NOTICE|ERROR|✓" || true
    success "6 vistas Fase 2 creadas"
}

run_validation() {
    sep
    log "Ejecutando suite de validación (03_validate_views.sql)..."
    echo ""

    # Ejecutar y capturar output
    local output
    output=$(docker exec -i "$DB_CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" \
        --no-align --tuples-only --field-separator='|' \
        -c "
        WITH resultados AS (
            SELECT 'T01_brecha_critica_norte' AS test,
                   CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END AS resultado,
                   'v_reconciliacion_caja detecta CRÍTICO en TIENDA NORTE' AS descripcion
            FROM v_reconciliacion_caja
            WHERE normalize_store_name(sucursal) = normalize_store_name('TIENDA NORTE') AND flag_brecha = 'CRÍTICO'
            UNION ALL
            SELECT 'T02_brecha_valor_correcto',
                   CASE WHEN MAX(brecha_pct) BETWEEN 5 AND 15 THEN 'PASS' ELSE 'FAIL' END,
                   'Brecha de TIENDA NORTE entre 5 y 15%%'
            FROM v_reconciliacion_caja WHERE normalize_store_name(sucursal) = normalize_store_name('TIENDA NORTE')
            UNION ALL
            SELECT 'T03_otras_tiendas_normal',
                   CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END,
                   'TIENDA SUR y CENTRO no son CRÍTICO'
            FROM v_reconciliacion_caja WHERE normalize_store_name(sucursal) IN (normalize_store_name('TIENDA SUR'), normalize_store_name('TIENDA CENTRO')) AND flag_brecha = 'CRÍTICO'
            UNION ALL
            SELECT 'T04_exposicion_acumulada',
                   CASE WHEN SUM(brecha_caja) > 0 THEN 'PASS' ELSE 'FAIL' END,
                   'Exposición acumulada positiva TIENDA NORTE'
            FROM v_reconciliacion_caja WHERE normalize_store_name(sucursal) = normalize_store_name('TIENDA NORTE')
            UNION ALL
            SELECT 'T05_ghost_detectado',
                   CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END,
                   'FANTASMA JUAN detectado como ghost employee'
            FROM v_auditoria_nominas_v2 WHERE colaborador ILIKE '%FANTASMA%' AND es_ghost_employee = TRUE
            UNION ALL
            SELECT 'T06_ghost_semaforo_ghost',
                   CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END,
                   'semaforo_nomina de FANTASMA JUAN = GHOST'
            FROM v_auditoria_nominas_v2 WHERE colaborador ILIKE '%FANTASMA%' AND semaforo_nomina = 'GHOST'
            UNION ALL
            SELECT 'T07_no_falsos_positivos',
                   CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END,
                   'GARCIA MARIO no marcado como ghost'
            FROM v_auditoria_nominas_v2 WHERE colaborador ILIKE '%GARCIA, MARIO%' AND es_ghost_employee = TRUE
            UNION ALL
            SELECT 'T08_omega_drift_detectado',
                   CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END,
                   'DISTRIBUIDORA OMEGA con WARNING_DRIFT en mayo'
            FROM v_auditoria_proveedores WHERE razon_social ILIKE '%OMEGA%' AND flag_proveedor IN ('WARNING_DRIFT','DRIFT_AISLADO') AND mes = '2026-05-01'
            UNION ALL
            SELECT 'T09_omega_drift_pct_gt8',
                   CASE WHEN MAX(drift_pct) > 8 THEN 'PASS' ELSE 'FAIL' END,
                   'Drift de OMEGA > 8%% en mayo'
            FROM v_auditoria_proveedores WHERE razon_social ILIKE '%OMEGA%' AND mes = '2026-05-01'
            UNION ALL
            SELECT 'T10_gap_centro_detectado',
                   CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END,
                   'TIENDA CENTRO tiene gap en EMPANADA DE CARNE'
            FROM v_triangulacion_merma WHERE normalize_store_name(sucursal) = normalize_store_name('TIENDA CENTRO') AND gap_unidades > 0
            UNION ALL
            SELECT 'T11_gap_flag_activo',
                   CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END,
                   'Gap de TIENDA CENTRO flaggeado como WARNING o CRÍTICO'
            FROM v_triangulacion_merma WHERE normalize_store_name(sucursal) = normalize_store_name('TIENDA CENTRO') AND flag_gap IN ('WARNING','CRÍTICO')
            UNION ALL
            SELECT 'T12_gap_monetario_positivo',
                   CASE WHEN SUM(gap_valor_costo) > 0 THEN 'PASS' ELSE 'FAIL' END,
                   'Gap de TIENDA CENTRO tiene valor monetario positivo'
            FROM v_triangulacion_merma WHERE normalize_store_name(sucursal) = normalize_store_name('TIENDA CENTRO') AND gap_unidades > 0
            UNION ALL
            SELECT 'T13_sur_deteriorando',
                   CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END,
                   'TIENDA SUR con momentum DETERIORANDO'
            FROM v_store_scoring_v2 WHERE normalize_store_name(sucursal) = normalize_store_name('TIENDA SUR') AND momentum = 'DETERIORANDO'
            UNION ALL
            SELECT 'T14_alerta_mensual_activa',
                   CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END,
                   'TIENDA SUR con alerta_deterioro_mensual = TRUE'
            FROM v_store_scoring_v2 WHERE normalize_store_name(sucursal) = normalize_store_name('TIENDA SUR') AND alerta_deterioro_mensual = TRUE
            UNION ALL
            SELECT 'T15_ebitda_3_tiendas',
                   CASE WHEN COUNT(DISTINCT sucursal) = 3 THEN 'PASS' ELSE 'FAIL' END,
                   '3 tiendas en v_ebitda_operativo'
            FROM v_ebitda_operativo
        )
        SELECT test, resultado, descripcion FROM resultados ORDER BY test;
        " 2>&1)

    local pass_count=0
    local fail_count=0

    while IFS='|' read -r test resultado descripcion; do
        test=$(echo "$test" | xargs)
        resultado=$(echo "$resultado" | xargs)
        descripcion=$(echo "$descripcion" | xargs)
        if [[ "$resultado" == "PASS" ]]; then
            echo -e "  ${GREEN}✓ PASS${RESET}  ${BOLD}${test}${RESET}  — ${descripcion}"
            pass_count=$((pass_count + 1))
        elif [[ "$resultado" == "FAIL" ]]; then
            echo -e "  ${RED}✗ FAIL${RESET}  ${BOLD}${test}${RESET}  — ${descripcion}"
            fail_count=$((fail_count + 1))
        fi
    done <<< "$output"

    sep
    echo ""
    if [[ $fail_count -eq 0 ]]; then
        success "${BOLD}SUITE COMPLETA: ${pass_count}/${pass_count} tests PASS${RESET}"
        success "✓ LISTO PARA MIGRAR A PRODUCCIÓN"
        echo ""
        log "Próximo paso: ejecutar sql/migrations/20260605_fase2_*.sql en el VPS de Hostinger"
    else
        error "${BOLD}SUITE INCOMPLETA: ${pass_count} PASS / ${fail_count} FAIL${RESET}"
        error "Revisar las vistas con fallos antes de migrar a producción"
        echo ""
        return 1
    fi
}

teardown() {
    sep
    log "Destruyendo entorno de test..."
    docker compose -f "$COMPOSE_FILE" down -v
    success "Entorno de test eliminado (volumen pgdata_auditflow_test borrado)"
}

print_summary() {
    sep
    echo ""
    echo -e "${BOLD}  Conexión directa al test DB:${RESET}"
    echo -e "  ${CYAN}PGPASSWORD=test_pass_2026 psql -h localhost -p 5435 -U test_user -d datalive_test${RESET}"
    echo ""
    echo -e "${BOLD}  Queries de exploración rápida:${RESET}"
    echo "  SELECT * FROM v_reconciliacion_caja ORDER BY brecha_pct DESC LIMIT 5;"
    echo "  SELECT * FROM v_auditoria_nominas_v2 WHERE es_ghost_employee = TRUE;"
    echo "  SELECT * FROM v_auditoria_proveedores WHERE flag_proveedor != 'NORMAL';"
    echo "  SELECT * FROM v_triangulacion_merma WHERE flag_gap != 'NORMAL';"
    echo "  SELECT * FROM v_store_scoring_v2 ORDER BY health_score ASC;"
    echo "  SELECT * FROM v_ebitda_operativo ORDER BY ebitda_margen_pct ASC;"
    echo ""
    sep
}

# ── Main ──────────────────────────────────────────────────────────────────────
MODE="${1:-}"

case "$MODE" in
    --teardown)
        teardown
        ;;
    --validate)
        log "Modo: Solo validación (asumiendo DB ya cargada)"
        run_validation
        ;;
    *)
        sep
        echo -e "${BOLD}  AuditFlow v2.0 — Test Suite${RESET}"
        echo -e "  Patrones de fraude: 5 | Tests: 15 | Vistas: 6"
        sep
        check_dependencies
        start_test_db
        load_schema
        load_seed_data
        create_views
        run_validation
        print_summary
        ;;
esac
