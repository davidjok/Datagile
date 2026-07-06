-- ============================================================
-- Migración: 20260513_fase2_materialized_kpis
-- Crea mv_kpis_diarios — snapshot materializado de v_kpis_diarios
-- ============================================================
-- Motivación: v_kpis_diarios es la vista más consultada (todas las
-- cards ejecutivas del dashboard 68). Sin materialización, cada card
-- ejecuta: scan ventas → subquery gastos → join dim_fechas → join tiendas
-- → join v_gastos_clasificados (que repite el ciclo) → GROUP BY.
-- Con 48 sucursales y 365+ días esto tarda 3-8s por card.
-- mv_kpis_diarios pre-computa el resultado y lo congela hasta el próximo
-- refresh (post-pipeline diario).
--
-- Uso:
--   Aplicar una sola vez:
--     docker exec -i postgres_datalive psql -U postgres -d datalive \
--       < sql/migrations/20260513_fase2_materialized_kpis.sql
--
--   Refresh diario (agregar al final de run_daily_pipeline.sh):
--     docker exec postgres_datalive psql -U postgres -d datalive \
--       -c "SELECT refresh_mv_kpis();"
--
--   Para que Metabase use la MV en lugar de la vista, cambiar las
--   queries de las cards de "FROM v_kpis_diarios" → "FROM mv_kpis_diarios".
--   Se puede migrar card por card para validar speedup antes de migrar todas.
-- ============================================================

BEGIN;

-- Crear la materialized view poblada con datos actuales
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_kpis_diarios AS
    SELECT * FROM v_kpis_diarios
WITH DATA;

-- Índice único requerido para REFRESH CONCURRENTLY (no bloquea lecturas)
CREATE UNIQUE INDEX IF NOT EXISTS idx_mv_kpis_fecha_sucursal
    ON mv_kpis_diarios(fecha, sucursal);

-- Índices de filtro frecuentes en Metabase
CREATE INDEX IF NOT EXISTS idx_mv_kpis_fecha
    ON mv_kpis_diarios(fecha);
CREATE INDEX IF NOT EXISTS idx_mv_kpis_modelo
    ON mv_kpis_diarios(modelo);
CREATE INDEX IF NOT EXISTS idx_mv_kpis_supervisor
    ON mv_kpis_diarios(supervisor);
CREATE INDEX IF NOT EXISTS idx_mv_kpis_provincia
    ON mv_kpis_diarios(provincia);
CREATE INDEX IF NOT EXISTS idx_mv_kpis_semaforo
    ON mv_kpis_diarios(semaforo_gasto);

-- Función de refresh: usar CONCURRENTLY para no bloquear lecturas durante el refresh
-- Requiere el índice único idx_mv_kpis_fecha_sucursal
CREATE OR REPLACE FUNCTION refresh_mv_kpis()
RETURNS void
LANGUAGE plpgsql AS $$
BEGIN
    REFRESH MATERIALIZED VIEW CONCURRENTLY mv_kpis_diarios;
END;
$$;

COMMIT;

-- Verificación post-aplicación
SELECT
    'mv_kpis_diarios' AS vista,
    COUNT(*)          AS filas,
    MIN(fecha)        AS fecha_min,
    MAX(fecha)        AS fecha_max,
    COUNT(DISTINCT sucursal) AS sucursales
FROM mv_kpis_diarios;
