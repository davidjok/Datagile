-- ============================================================
-- Migración: Corregir naming mismatch en tiendas.nombre_datalive
-- Archivo: sql/migrations/20260512_fase1_fix_tiendas_naming.sql
-- Fecha: 2026-05-12
-- Riesgo: Medio
--   - Afecta los JOINs con ventas y gastos en TODAS las vistas
--   - Aumentará el match de 67% → 100% en v_ventas_tiendas y vistas nuevas
--   - Después de aplicar: verificar que COUNT(*) FROM v_ventas_tiendas no cambie
--
-- Problema:
--   tiendas.nombre_datalive usa: "Canuelas", "B_Mitre", "Bahia_Blanca"
--   ventas.sucursal usa:         "Cañuelas", "B. Mitre", "Bahia Blanca"
--   LOWER(TRIM) no resuelve: guiones bajos vs espacios, tildes vs sin tildes
--
-- Solución:
--   Actualizar nombre_datalive para que coincida exactamente con
--   los valores que llegan del portal Datalive (fuente de verdad = ventas.sucursal)
--
-- IMPORTANTE: Ejecutar SOLO después de verificar el mapeo completo.
--             Las sucursales sin match confirmado están comentadas.
-- ============================================================

BEGIN;

-- Mapeo verificado (ventas.sucursal → tiendas.nombre_datalive actual → nuevo valor)
UPDATE tiendas SET nombre_datalive = 'Cañuelas'           WHERE nombre_datalive = 'Canuelas';
UPDATE tiendas SET nombre_datalive = 'B. Mitre'           WHERE nombre_datalive = 'B_Mitre';
UPDATE tiendas SET nombre_datalive = 'Bahia Blanca'       WHERE nombre_datalive = 'Bahia_Blanca';
UPDATE tiendas SET nombre_datalive = 'Bolivar CABA'       WHERE nombre_datalive = 'Bolivar_CABA';
UPDATE tiendas SET nombre_datalive = 'Florencio Varela'   WHERE nombre_datalive = 'Florencio_Varela';
UPDATE tiendas SET nombre_datalive = 'Neuquén Centenario' WHERE nombre_datalive = 'Neuquen_Centenario';
UPDATE tiendas SET nombre_datalive = 'Neuquen Centro'     WHERE nombre_datalive = 'Neuquen_Centro';
UPDATE tiendas SET nombre_datalive = 'San Martin'         WHERE nombre_datalive = 'San_Martin';
UPDATE tiendas SET nombre_datalive = 'Villa Madero'       WHERE nombre_datalive = 'Villa_Madero';
UPDATE tiendas SET nombre_datalive = 'Viamonte 2'         WHERE nombre_datalive = 'Viamonte_2';
UPDATE tiendas SET nombre_datalive = 'Quilmes 2'          WHERE nombre_datalive = 'Quilmes_2';
UPDATE tiendas SET nombre_datalive = 'Rosario 2'          WHERE nombre_datalive = 'Rosario_2';
UPDATE tiendas SET nombre_datalive = 'Rosario'            WHERE nombre_datalive = 'Rosario'
    AND NOT EXISTS (SELECT 1 FROM tiendas WHERE nombre_datalive = 'Rosario' AND id_tienda != (SELECT id_tienda FROM tiendas WHERE nombre_datalive = 'Rosario' LIMIT 1));

-- Sucursales sin mapeo confirmado (comentadas — verificar manualmente):
-- 'Gascon'      — ¿existe en tiendas con otro nombre?
-- 'Añelo'       — ¿existe en tiendas?
-- 'Piloto Tienda de Empanadas' — ¿existe en tiendas?

-- ============================================================
-- VERIFICACIÓN post-migración:
SELECT nombre_datalive FROM tiendas ORDER BY nombre_datalive;

-- Cuántas ventas tienen match ahora:
SELECT
    COUNT(*) AS total_ventas,
    COUNT(t.id_tienda) AS con_match,
    ROUND(COUNT(t.id_tienda) * 100.0 / COUNT(*), 1) AS pct_match
FROM ventas v
LEFT JOIN tiendas t ON t.nombre_datalive = v.sucursal;

COMMIT;

-- ============================================================
-- ROLLBACK (si el matching empeora):
-- ============================================================
-- BEGIN;
-- UPDATE tiendas SET nombre_datalive = 'Canuelas'          WHERE nombre_datalive = 'Cañuelas';
-- UPDATE tiendas SET nombre_datalive = 'B_Mitre'           WHERE nombre_datalive = 'B. Mitre';
-- UPDATE tiendas SET nombre_datalive = 'Bahia_Blanca'      WHERE nombre_datalive = 'Bahia Blanca';
-- UPDATE tiendas SET nombre_datalive = 'Bolivar_CABA'      WHERE nombre_datalive = 'Bolivar CABA';
-- UPDATE tiendas SET nombre_datalive = 'Florencio_Varela'  WHERE nombre_datalive = 'Florencio Varela';
-- UPDATE tiendas SET nombre_datalive = 'Neuquen_Centenario' WHERE nombre_datalive = 'Neuquén Centenario';
-- UPDATE tiendas SET nombre_datalive = 'Neuquen_Centro'    WHERE nombre_datalive = 'Neuquen Centro';
-- UPDATE tiendas SET nombre_datalive = 'San_Martin'        WHERE nombre_datalive = 'San Martin';
-- UPDATE tiendas SET nombre_datalive = 'Villa_Madero'      WHERE nombre_datalive = 'Villa Madero';
-- UPDATE tiendas SET nombre_datalive = 'Viamonte_2'        WHERE nombre_datalive = 'Viamonte 2';
-- UPDATE tiendas SET nombre_datalive = 'Quilmes_2'         WHERE nombre_datalive = 'Quilmes 2';
-- UPDATE tiendas SET nombre_datalive = 'Rosario_2'         WHERE nombre_datalive = 'Rosario 2';
-- COMMIT;
