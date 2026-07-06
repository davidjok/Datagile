-- AuditFlow — Optimized Expression Indexes
-- Purpose: Speed up text-function joins between tiendas, ventas, and gastos in Metabase views
-- Target columns: tiendas.nombre_datalive, ventas.sucursal, gastos.sucursal
-- Executable command: docker exec -i postgres_datalive psql -U postgres -d datalive < sql/db/optimize_indexes.sql

CREATE INDEX IF NOT EXISTS idx_tiendas_normalized_nombre
    ON tiendas (normalize_store_name(nombre_datalive));

CREATE INDEX IF NOT EXISTS idx_ventas_normalized_sucursal
    ON ventas (normalize_store_name(sucursal));

CREATE INDEX IF NOT EXISTS idx_gastos_normalized_sucursal
    ON gastos (normalize_store_name(sucursal));
