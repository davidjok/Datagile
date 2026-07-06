-- AuditFlow — Índices Críticos para Performance de Metabase
-- Ejecutar: docker exec -i postgres_datalive psql -U postgres -d datalive < sql/indexes/01_indices_criticos.sql
-- Fecha: 2026-05-12
-- Impacto esperado: queries de Metabase de 2-5s → < 500ms

-- ventas: filtros más frecuentes en Metabase
CREATE INDEX IF NOT EXISTS idx_ventas_fecha
    ON ventas(fecha);

CREATE INDEX IF NOT EXISTS idx_ventas_sucursal
    ON ventas(sucursal);

CREATE INDEX IF NOT EXISTS idx_ventas_fecha_sucursal
    ON ventas(fecha, sucursal);

-- gastos: análisis anti-fraude (doble filtro más común)
CREATE INDEX IF NOT EXISTS idx_gastos_fecha_sucursal
    ON gastos(fecha, sucursal);

CREATE INDEX IF NOT EXISTS idx_gastos_tipo_auto
    ON gastos(tipo_gasto_auto);

CREATE INDEX IF NOT EXISTS idx_gastos_monto
    ON gastos(monto);

-- dim_fechas: JOINs de calendario (columna más usada)
CREATE INDEX IF NOT EXISTS idx_dim_fechas_iso
    ON dim_fechas(fecha_iso);

-- comandas: consultas por sucursal y fecha
CREATE INDEX IF NOT EXISTS idx_comandas_fecha_sucursal
    ON comandas(fecha, sucursal);

-- ventas_producto: filtros por producto y fecha
CREATE INDEX IF NOT EXISTS idx_vp_fecha_sucursal
    ON ventas_producto(fecha, sucursal);

CREATE INDEX IF NOT EXISTS idx_vp_cod_producto
    ON ventas_producto(cod_producto);

-- Verificar creación
SELECT indexname, tablename
FROM pg_indexes
WHERE schemaname = 'public'
  AND indexname LIKE 'idx_%'
ORDER BY tablename, indexname;
