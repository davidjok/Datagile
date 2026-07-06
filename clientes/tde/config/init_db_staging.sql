-- ══════════════════════════════════════════════════════════════════════════════
-- init_db_staging.sql — Inicialización del entorno PostgreSQL para Staging
-- Se ejecuta automáticamente al crear el contenedor postgres_staging
-- ══════════════════════════════════════════════════════════════════════════════

-- 1. Crear Base de Datos Operacional de Staging
SELECT 'CREATE DATABASE "postgres_datalive_staging" 
        ENCODING ''UTF8''
        LC_COLLATE ''es_ES.utf8''
        LC_CTYPE ''es_ES.utf8''
        TEMPLATE template0'
WHERE NOT EXISTS (
    SELECT FROM pg_database WHERE datname = 'postgres_datalive_staging'
)\gexec

-- 2. Crear Base de Datos Interna de Metabase Staging
SELECT 'CREATE DATABASE "metabase_staging_internal"
        ENCODING ''UTF8''
        LC_COLLATE ''es_ES.utf8''
        LC_CTYPE ''es_ES.utf8''
        TEMPLATE template0'
WHERE NOT EXISTS (
    SELECT FROM pg_database WHERE datname = 'metabase_staging_internal'
)\gexec

-- 3. Crear roles de staging si no existen
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'staging_user') THEN
        CREATE ROLE staging_user WITH LOGIN PASSWORD '1xdtdzNRzqHc2S2QQpC56aV3oKyoA-ob';
    END IF;
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'metabase_staging_owner') THEN
        CREATE ROLE metabase_staging_owner WITH LOGIN PASSWORD 'v4jU7Vp3IO5RgXyeyN79fDneOxa5Ln4B';
    END IF;
END
$$;

-- 4. Asignar propiedad de base de datos
ALTER DATABASE postgres_datalive_staging OWNER TO staging_user;
ALTER DATABASE metabase_staging_internal OWNER TO metabase_staging_owner;

COMMENT ON DATABASE postgres_datalive_staging IS 
    'Base de datos operacional Staging — AuditFlow / TDE Control Tower';
COMMENT ON DATABASE metabase_staging_internal IS 
    'Base de datos interna de Metabase Staging';
