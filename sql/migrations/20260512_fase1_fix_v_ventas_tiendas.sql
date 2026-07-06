-- ============================================================
-- Migración: Corregir bug de doble conteo en v_ventas_tiendas
-- Archivo: sql/migrations/20260512_fase1_fix_v_ventas_tiendas.sql
-- Fecha: 2026-05-12
-- Riesgo: Bajo
--   - No hay cards de Metabase conectados a PostgreSQL (auditado 2026-05-12)
--   - exporter_looker.py usa SQLite, no PostgreSQL — no afectado
--   - El resultado numérico es idéntico porque ventas.total_gastos = 0 siempre
--   - Backward compatible: mismas columnas, mismo orden, mismos tipos
--
-- Bug corregido:
--   ANTES: total_gastos = COALESCE(v.total_gastos, 0) + COALESCE(g.total_detailed, 0)
--          Si el scraper alguna vez popula ventas.total_gastos, el valor se duplica.
--   DESPUÉS: total_gastos = solo la suma real de la tabla gastos
--
-- Dependencias a preservar:
--   v_metabase_rentabilidad depende de v_ventas_tiendas.
--   Se recrea en el mismo bloque.
-- ============================================================

BEGIN;

-- 1. Bajar la vista dependiente primero
DROP VIEW IF EXISTS v_metabase_rentabilidad;
DROP VIEW IF EXISTS v_ventas_tiendas;

-- 2. Recrear v_ventas_tiendas corregida
--    Mismas columnas, mismo orden, mismo naming que antes.
--    Eliminado: v.total_gastos del COALESCE (fuente del bug)
CREATE VIEW v_ventas_tiendas AS
WITH detailed_gastos AS (
    SELECT
        fecha,
        sucursal,
        SUM(monto) AS total_detailed
    FROM gastos
    GROUP BY fecha, sucursal
)
SELECT
    v.fecha,
    v.sucursal,
    t.id_tienda,
    t.modelo,
    t.supervisor,
    t.barrio,
    t.provincia,
    t.tiene_pedidosya,
    t.tiene_rappi,
    v.tot_comandas,
    v.total_vtas,
    v.vtas_efectivo,
    v.vtas_online,
    -- FIX: solo gastos reales de la tabla gastos (eliminado v.total_gastos del COALESCE)
    COALESCE(g.total_detailed, 0)                                        AS total_gastos,
    v.total_vtas - COALESCE(g.total_detailed, 0)                        AS neto_dia
FROM ventas v
LEFT JOIN detailed_gastos g
       ON v.fecha = g.fecha
      AND LOWER(TRIM(v.sucursal)) = LOWER(TRIM(g.sucursal))
LEFT JOIN tiendas t
       ON LOWER(TRIM(v.sucursal)) = LOWER(TRIM(t.nombre_datalive));

-- 3. Recrear v_metabase_rentabilidad (dependiente — sin cambios)
CREATE VIEW v_metabase_rentabilidad AS
SELECT
    fecha,
    sucursal,
    supervisor,
    modelo,
    total_vtas,
    total_gastos,
    neto_dia,
    ROUND(
        (neto_dia / NULLIF(total_vtas, 0) * 100)::numeric, 2
    ) AS margen_operativo_porc
FROM v_ventas_tiendas
WHERE total_vtas > 0;

COMMIT;

-- ============================================================
-- VERIFICACIÓN:
-- ============================================================
-- SELECT fecha, sucursal, total_vtas, total_gastos, neto_dia
-- FROM v_ventas_tiendas
-- WHERE fecha >= CURRENT_DATE - 7
-- ORDER BY fecha DESC, total_vtas DESC
-- LIMIT 10;
--
-- SELECT * FROM v_metabase_rentabilidad
-- WHERE fecha >= CURRENT_DATE - 7
-- ORDER BY fecha DESC LIMIT 5;
--
-- ROLLBACK: si es necesario, correr el CREATE VIEW original de consolidador.py
-- ============================================================
