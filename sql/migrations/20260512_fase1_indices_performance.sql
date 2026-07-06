-- ============================================================
-- Migración: Índices de performance — Fase 1
-- Archivo: sql/migrations/20260512_fase1_indices_performance.sql
-- Fecha: 2026-05-12
-- Riesgo: Bajo — CREATE CONCURRENTLY no bloquea escrituras
-- Tablas afectadas: dim_fechas, gastos, ventas
-- Reversible: Sí — DROP INDEX IF EXISTS idx_nombre
-- ============================================================
-- NOTA: CONCURRENTLY requiere ejecutarse FUERA de transacción.
-- Ejecutar cada comando por separado en psql.
-- ============================================================

-- 1. dim_fechas: fecha_iso es la columna de JOIN en todas las nuevas vistas
--    (la PK es fecha_ddmmyyyy, fecha_iso no tiene índice)
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_dim_fechas_iso
    ON dim_fechas(fecha_iso);

-- 2. gastos: filtros de fecha y sucursal son los más frecuentes en Metabase
--    El UNIQUE (fecha, sucursal, descripcion, monto) cubre fecha pero con baja selectividad
--    Un índice (fecha, sucursal) es mucho más eficiente para GROUP BY (fecha, sucursal)
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_gastos_fecha_sucursal
    ON gastos(fecha, sucursal);

-- 3. gastos: tipo_gasto_auto para filtros de categoría
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_gastos_tipo_auto
    ON gastos(tipo_gasto_auto);

-- 4. ventas: fecha standalone para queries que filtran solo por fecha
--    El UNIQUE (fecha, sucursal, cod_caja) ya actúa como índice en fecha,
--    pero un índice puro en fecha es más selectivo para rangos
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_ventas_fecha
    ON ventas(fecha);

-- 5. ventas: (fecha, sucursal) para JOINs con gastos en v_kpis_diarios
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_ventas_fecha_sucursal
    ON ventas(fecha, sucursal);

-- ============================================================
-- VERIFICACIÓN post-ejecución:
-- ============================================================
-- SELECT indexname, tablename, indexdef
-- FROM pg_indexes
-- WHERE indexname IN (
--     'idx_dim_fechas_iso',
--     'idx_gastos_fecha_sucursal',
--     'idx_gastos_tipo_auto',
--     'idx_ventas_fecha',
--     'idx_ventas_fecha_sucursal'
-- );

-- ============================================================
-- ROLLBACK (si es necesario):
-- ============================================================
-- DROP INDEX CONCURRENTLY IF EXISTS idx_dim_fechas_iso;
-- DROP INDEX CONCURRENTLY IF EXISTS idx_gastos_fecha_sucursal;
-- DROP INDEX CONCURRENTLY IF EXISTS idx_gastos_tipo_auto;
-- DROP INDEX CONCURRENTLY IF EXISTS idx_ventas_fecha;
-- DROP INDEX CONCURRENTLY IF EXISTS idx_ventas_fecha_sucursal;
