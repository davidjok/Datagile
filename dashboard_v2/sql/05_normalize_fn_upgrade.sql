-- ============================================================
-- 05_normalize_fn_upgrade.sql
-- Replace PL/pgSQL function with SQL IMMUTABLE PARALLEL SAFE
-- NOTE: This replaces the existing function. Existing views
-- and materialized views will use the new version automatically.
-- ============================================================

SET search_path TO cliente_tde, public;

CREATE OR REPLACE FUNCTION normalize_store_name(t TEXT) RETURNS TEXT AS $$
    SELECT REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(
           REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(
           REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(
               LOWER(TRIM(COALESCE(t, ''))),
               'ã©', 'e'), 'ã¡', 'a'), 'ã­', 'i'), 'ã³', 'o'), 'ãº', 'u'), 'ã±', 'n'),
               'á', 'a'), 'é', 'e'), 'í', 'i'), 'ó', 'o'), 'ú', 'u'), 'ñ', 'n'),
               '.', ''), '-', ''), '_', ''), ' ', '')
$$ LANGUAGE SQL IMMUTABLE PARALLEL SAFE;
