-- ============================================================
-- 02_v_coverage_gaps.sql
-- View to detect missing report days for stores
-- ============================================================

SET search_path TO cliente_tde, public;

CREATE OR REPLACE VIEW v_coverage_gaps AS
WITH expected_days AS (
    SELECT
        t.nombre_datalive AS sucursal,
        df.fecha_iso::date AS fecha
    FROM tiendas t
    CROSS JOIN dim_fechas df
    WHERE df.fecha_iso::date BETWEEN CURRENT_DATE - 30 AND CURRENT_DATE - 1
      AND t.estado NOT IN ('TEST', 'INACTIVO')
      AND t.modelo NOT IN ('WAREHOUSE', 'TEST')
),
actual_reports AS (
    SELECT DISTINCT fecha::date AS fecha, sucursal
    FROM ventas
    WHERE fecha::date >= CURRENT_DATE - 30
)
SELECT
    e.sucursal,
    COUNT(*) FILTER (WHERE a.fecha IS NULL)  AS dias_sin_reporte,
    COUNT(*)                                  AS dias_esperados,
    ROUND(
        COUNT(*) FILTER (WHERE a.fecha IS NULL) * 100.0 / COUNT(*), 1
    )                                         AS pct_gap,
    ARRAY_AGG(e.fecha ORDER BY e.fecha) FILTER (WHERE a.fecha IS NULL) AS fechas_faltantes
FROM expected_days e
LEFT JOIN actual_reports a
    ON normalize_store_name(a.sucursal) = normalize_store_name(e.sucursal)
   AND a.fecha = e.fecha
GROUP BY e.sucursal
HAVING COUNT(*) FILTER (WHERE a.fecha IS NULL) > 0
ORDER BY dias_sin_reporte DESC;

-- Materialization Table
CREATE TABLE IF NOT EXISTS bi_coverage_gaps (
    sucursal TEXT,
    dias_sin_reporte BIGINT,
    dias_esperados BIGINT,
    pct_gap NUMERIC,
    fechas_faltantes DATE[]
);

-- Refresh snippet:
-- TRUNCATE bi_coverage_gaps;
-- INSERT INTO bi_coverage_gaps SELECT * FROM v_coverage_gaps;
