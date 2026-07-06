-- ============================================================
-- 01_mv_tiendas_canonical.sql
-- Materialized view to replace the repeated tiendas_dedup CTE
-- ============================================================

SET search_path TO cliente_tde, public;

CREATE MATERIALIZED VIEW IF NOT EXISTS mv_tiendas_canonical AS
SELECT DISTINCT ON (normalize_store_name(nombre_datalive))
    id_tienda,
    normalize_store_name(nombre_datalive) AS store_key,
    nombre_datalive,
    modelo,
    supervisor,
    provincia,
    banner,
    estado,
    barrio,
    tiene_pedidosya,
    tiene_rappi
FROM tiendas
ORDER BY normalize_store_name(nombre_datalive),
         CASE WHEN id_tienda LIKE 'AUTO-%' THEN 1 ELSE 0 END ASC,
         id_tienda DESC;

CREATE UNIQUE INDEX IF NOT EXISTS idx_mv_tiendas_store_key ON mv_tiendas_canonical(store_key);

-- Refresh helper
-- REFRESH MATERIALIZED VIEW CONCURRENTLY mv_tiendas_canonical;
