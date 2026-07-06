-- ============================================================
-- 20260605_fase2_enable_pg_trgm.sql
-- Habilitar la extensión pg_trgm en producción
-- Requerida por v_triangulacion_merma para fuzzy matching
-- Ejecutar PRIMERO (antes que los otros scripts de Fase 2)
-- ============================================================

-- Solo requiere permisos de superuser (postgres)
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS unaccent;

-- Verificar
SELECT extname, extversion
FROM pg_extension
WHERE extname IN ('pg_trgm', 'unaccent');

DO $$ BEGIN
    RAISE NOTICE '✓ Extensiones pg_trgm y unaccent habilitadas en producción';
END $$;
