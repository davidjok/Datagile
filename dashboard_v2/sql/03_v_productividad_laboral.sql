-- ============================================================
-- 03_v_productividad_laboral.sql
-- Labor productivity: Revenue per payroll peso
-- ============================================================

SET search_path TO cliente_tde, public;

CREATE OR REPLACE VIEW v_productividad_laboral AS
SELECT
    k.sucursal,
    DATE_TRUNC('month', k.fecha)::date AS mes,
    k.modelo,
    k.supervisor,
    SUM(k.ventas_brutas) AS ventas_mes,
    COALESCE(SUM(s.monto_sueldos), 0) AS sueldos_mes,
    CASE
        WHEN COALESCE(SUM(s.monto_sueldos), 0) > 0
        THEN ROUND((SUM(k.ventas_brutas) / SUM(s.monto_sueldos))::numeric, 2)
        ELSE NULL
    END AS ratio_productividad,
    CASE
        WHEN COALESCE(SUM(s.monto_sueldos), 0) = 0 THEN 'SIN DATOS'
        WHEN SUM(k.ventas_brutas) / NULLIF(SUM(s.monto_sueldos), 0) < 3 THEN 'CRÍTICO'
        WHEN SUM(k.ventas_brutas) / NULLIF(SUM(s.monto_sueldos), 0) < 5 THEN 'BAJO'
        WHEN SUM(k.ventas_brutas) / NULLIF(SUM(s.monto_sueldos), 0) < 8 THEN 'NORMAL'
        ELSE 'EFICIENTE'
    END AS semaforo_productividad
FROM v_kpis_diarios k
LEFT JOIN (
    SELECT fecha::date AS fecha, sucursal, SUM(monto) AS monto_sueldos
    FROM v_gastos_clasificados
    WHERE categoria ILIKE '%sueldo%' OR categoria ILIKE '%jornal%' OR categoria_cfo = 'Nómina y Cargas Sociales'
    GROUP BY fecha::date, sucursal
) s ON s.fecha = k.fecha AND normalize_store_name(s.sucursal) = normalize_store_name(k.sucursal)
GROUP BY k.sucursal, DATE_TRUNC('month', k.fecha), k.modelo, k.supervisor;

-- Materialization Table
CREATE TABLE IF NOT EXISTS bi_productividad_laboral (
    sucursal TEXT,
    mes DATE,
    modelo TEXT,
    supervisor TEXT,
    ventas_mes NUMERIC,
    sueldos_mes NUMERIC,
    ratio_productividad NUMERIC,
    semaforo_productividad TEXT
);

-- Refresh snippet:
-- TRUNCATE bi_productividad_laboral;
-- INSERT INTO bi_productividad_laboral SELECT * FROM v_productividad_laboral;
