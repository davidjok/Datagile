-- ============================================================
-- 04_v_indice_estacionalidad.sql
-- Seasonality index and alerts
-- ============================================================

SET search_path TO cliente_tde, public;

CREATE OR REPLACE VIEW v_indice_estacionalidad AS
WITH daily_avg AS (
    SELECT sucursal, dia_semana,
        AVG(ventas_brutas) AS avg_ventas_dia_semana,
        STDDEV(ventas_brutas) AS stddev_ventas
    FROM v_kpis_diarios WHERE fecha >= CURRENT_DATE - 90
    GROUP BY sucursal, dia_semana
)
SELECT
    k.fecha, k.sucursal, k.dia_semana, k.ventas_brutas,
    d.avg_ventas_dia_semana,
    ROUND((k.ventas_brutas / NULLIF(d.avg_ventas_dia_semana, 0) * 100)::numeric, 1) AS indice_estacionalidad,
    CASE WHEN d.avg_ventas_dia_semana > 0 AND k.ventas_brutas < (d.avg_ventas_dia_semana * 0.7) THEN TRUE ELSE FALSE END AS alerta_venta_baja_ajustada,
    CASE WHEN d.stddev_ventas > 0 THEN ROUND(((k.ventas_brutas - d.avg_ventas_dia_semana) / d.stddev_ventas)::numeric, 2) ELSE 0 END AS z_score
FROM v_kpis_diarios k
LEFT JOIN daily_avg d ON d.sucursal = k.sucursal AND d.dia_semana = k.dia_semana
WHERE k.fecha >= CURRENT_DATE - 30;

-- Materialization Table
CREATE TABLE IF NOT EXISTS bi_indice_estacionalidad (
    fecha DATE,
    sucursal TEXT,
    dia_semana TEXT,
    ventas_brutas NUMERIC,
    avg_ventas_dia_semana NUMERIC,
    indice_estacionalidad NUMERIC,
    alerta_venta_baja_ajustada BOOLEAN,
    z_score NUMERIC
);

-- Refresh snippet:
-- TRUNCATE bi_indice_estacionalidad;
-- INSERT INTO bi_indice_estacionalidad SELECT * FROM v_indice_estacionalidad;
