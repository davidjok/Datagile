"""
bi_refresh.py - Actualiza tablas BI físicas desde las vistas dinámicas.
Corre después del scraper diario (via scheduler.py) para que Metabase
siempre tenga datos frescos en bi_kpis_diarios y bi_gastos_clasificados.

Causa raíz del problema detectado el 03-Jun-2026:
  Las tablas BI físicas no tenían datos de mayo/junio porque el cron del
  host (run_daily_pipeline.sh) fallaba, y el scheduler Docker no invocaba
  este refresh. Los datos fuente (ventas/gastos) sí se actualizaban, pero
  las vistas materializadas BI permanecían desactualizadas.
"""
import logging
from database import get_pg_connection

logger = logging.getLogger(__name__)

BACKFILL_SQL = """
DO $BIREFRESH$
DECLARE
    rows_ins INT;
BEGIN
    -- ── Refresh bi_kpis_diarios desde v_kpis_diarios ────────────────────────
    -- FIX 2026-06-17: Cambiado a lógica de UPSERT (ON CONFLICT DO UPDATE).
    -- La lógica anterior basada en fechas incrementales no propagaba los gastos históricos
    -- cuando se cargaban o reclasificaban retroactivamente, dejando meses vacíos o con datos erróneos.
    INSERT INTO bi_kpis_diarios (
        fecha, sucursal, modelo, supervisor, provincia,
        anio, mes, trimestre, semana, dia_semana, es_fin_semana,
        ventas_brutas, vtas_efectivo, vtas_online, comandas,
        cantidad_tickets, ticket_promedio, pct_efectivo, pct_online,
        registros_ventas, gastos_total, gastos_riesgo, gastos_fijos,
        cant_gastos, gastos_sin_clasificar, ratio_gasto_venta,
        ratio_gasto_riesgo, neto_estimado, gastos_sin_clasificar_pct,
        semaforo_gasto
    )
    SELECT
        fecha, sucursal, modelo, supervisor, provincia,
        anio, mes, trimestre, semana, dia_semana, es_fin_semana,
        ventas_brutas, vtas_efectivo, vtas_online, comandas,
        cantidad_tickets, ticket_promedio, pct_efectivo, pct_online,
        registros_ventas, gastos_total, gastos_riesgo, gastos_fijos,
        cant_gastos, gastos_sin_clasificar, ratio_gasto_venta,
        ratio_gasto_riesgo, neto_estimado, gastos_sin_clasificar_pct,
        semaforo_gasto
    FROM v_kpis_diarios
    ON CONFLICT (fecha, sucursal) DO UPDATE SET
        modelo = EXCLUDED.modelo,
        supervisor = EXCLUDED.supervisor,
        provincia = EXCLUDED.provincia,
        anio = EXCLUDED.anio,
        mes = EXCLUDED.mes,
        trimestre = EXCLUDED.trimestre,
        semana = EXCLUDED.semana,
        dia_semana = EXCLUDED.dia_semana,
        es_fin_semana = EXCLUDED.es_fin_semana,
        ventas_brutas = EXCLUDED.ventas_brutas,
        vtas_efectivo = EXCLUDED.vtas_efectivo,
        vtas_online = EXCLUDED.vtas_online,
        comandas = EXCLUDED.comandas,
        cantidad_tickets = EXCLUDED.cantidad_tickets,
        ticket_promedio = EXCLUDED.ticket_promedio,
        pct_efectivo = EXCLUDED.pct_efectivo,
        pct_online = EXCLUDED.pct_online,
        registros_ventas = EXCLUDED.registros_ventas,
        gastos_total = EXCLUDED.gastos_total,
        gastos_riesgo = EXCLUDED.gastos_riesgo,
        gastos_fijos = EXCLUDED.gastos_fijos,
        cant_gastos = EXCLUDED.cant_gastos,
        gastos_sin_clasificar = EXCLUDED.gastos_sin_clasificar,
        ratio_gasto_venta = EXCLUDED.ratio_gasto_venta,
        ratio_gasto_riesgo = EXCLUDED.ratio_gasto_riesgo,
        neto_estimado = EXCLUDED.neto_estimado,
        gastos_sin_clasificar_pct = EXCLUDED.gastos_sin_clasificar_pct,
        semaforo_gasto = EXCLUDED.semaforo_gasto;

    GET DIAGNOSTICS rows_ins = ROW_COUNT;
    RAISE NOTICE 'bi_kpis_diarios: % filas procesadas (insertadas/actualizadas)', rows_ins;

    -- ── Refresh bi_gastos_clasificados desde v_gastos_clasificados ─────────────────────
    -- FIX 2025-06-17: Cambiado de lógica incremental por MAX(fecha) a NOT EXISTS por id.
    -- El método anterior solo insertaba fechas posteriores al último registro, dejando
    -- huecos en medio de la serie temporal (Marzo, Junio) permanentemente sin datos.
    -- El nuevo método es verdaderamente idempotente y llena cualquier hueco.
    -- Eliminado: categoria_cfo (columna inexistente en bi_gastos_clasificados).
    INSERT INTO bi_gastos_clasificados (
        id, fecha, sucursal, descripcion, monto, turno,
        grupo_gasto, tipo_gasto, tipo_gasto_auto, categoria, es_riesgo,
        anio, mes, trimestre, semana, dia_semana, nombre_mes, es_fin_semana,
        modelo, supervisor, provincia, banner
    )
    SELECT
        v.id, v.fecha, v.sucursal, v.descripcion, v.monto, v.turno,
        v.grupo_gasto, v.tipo_gasto, v.tipo_gasto_auto, v.categoria, v.es_riesgo,
        v.anio, v.mes, v.trimestre, v.semana, v.dia_semana, v.nombre_mes, v.es_fin_semana,
        v.modelo, v.supervisor, v.provincia, v.banner
    FROM v_gastos_clasificados v
    WHERE NOT EXISTS (
        SELECT 1 FROM bi_gastos_clasificados b WHERE b.id = v.id
    );

    GET DIAGNOSTICS rows_ins = ROW_COUNT;
    IF rows_ins > 0 THEN
        RAISE NOTICE 'bi_gastos_clasificados: % filas nuevas insertadas', rows_ins;
    ELSE
        RAISE NOTICE 'bi_gastos_clasificados ya está al día (sin filas nuevas)';
    END IF;
END $BIREFRESH$;
"""


def refresh_bi_tables() -> bool:
    """
    Actualiza las tablas BI físicas (bi_kpis_diarios, bi_gastos_clasificados)
    insertando los registros faltantes desde las vistas dinámicas.
    
    Idempotente: solo inserta fechas posteriores al último registro existente.
    Llama a esta función desde scheduler.py después de cada scrape exitoso.
    """
    try:
        conn = get_pg_connection()
        cur  = conn.cursor()
        cur.execute(BACKFILL_SQL)
        conn.commit()
        cur.close()
        conn.close()
        logger.info("✅ BI tables refreshed successfully")
        return True
    except Exception as e:
        logger.error(f"❌ Error refreshing BI tables: {e}")
        return False


def snapshot_scoring_tables() -> bool:
    """
    Captura el snapshot diario de scoring de v_store_scoring a hist_store_scoring.
    """
    try:
        conn = get_pg_connection()
        cur  = conn.cursor()
        cur.execute("""
            INSERT INTO hist_store_scoring (fecha, sucursal, health_score, status, avg_ratio, risk_index)
            SELECT CURRENT_DATE, sucursal, health_score, status, ratio_7d, risk_index_7d
            FROM v_store_scoring
            ON CONFLICT (fecha, sucursal) DO UPDATE SET
                health_score = EXCLUDED.health_score,
                status       = EXCLUDED.status,
                avg_ratio    = EXCLUDED.avg_ratio,
                risk_index   = EXCLUDED.risk_index;
        """)
        conn.commit()
        cur.close()
        conn.close()
        logger.info("✅ Daily scoring snapshot captured successfully")
        return True
    except Exception as e:
        logger.error(f"❌ Error capturing daily scoring snapshot: {e}")
        return False


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s"
    )
    ok1 = refresh_bi_tables()
    ok2 = snapshot_scoring_tables()
    exit(0 if (ok1 and ok2) else 1)
