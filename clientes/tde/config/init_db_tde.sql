-- ══════════════════════════════════════════════════════════════════════════════
-- init_db_tde.sql — Inicialización del entorno PostgreSQL para el cliente TDE
-- Se ejecuta automáticamente al crear el contenedor postgres-cluster
-- ══════════════════════════════════════════════════════════════════════════════

-- 1. Base de datos de datos operacionales TDE (ventas, gastos, auditoría)
SELECT 'CREATE DATABASE "' || :'DB_NAME_TDE' || '" 
        ENCODING ''UTF8''
        LC_COLLATE ''es_ES.utf8''
        LC_CTYPE ''es_ES.utf8''
        TEMPLATE template0'
WHERE NOT EXISTS (
    SELECT FROM pg_database WHERE datname = :'DB_NAME_TDE'
)\gexec

-- 2. Base de datos interna de Metabase TDE (preguntas, dashboards, usuarios BI)
SELECT 'CREATE DATABASE "' || :'DB_NAME_METABASE_TDE' || '"
        ENCODING ''UTF8''
        LC_COLLATE ''es_ES.utf8''
        LC_CTYPE ''es_ES.utf8''
        TEMPLATE template0'
WHERE NOT EXISTS (
    SELECT FROM pg_database WHERE datname = :'DB_NAME_METABASE_TDE'
)\gexec

-- 3. Permisos explícitos al usuario de la aplicación
GRANT ALL PRIVILEGES ON DATABASE :"DB_NAME_TDE"          TO :"DB_USER";
GRANT ALL PRIVILEGES ON DATABASE :"DB_NAME_METABASE_TDE" TO :"DB_USER";

-- Comentario de auditoría
COMMENT ON DATABASE :"DB_NAME_TDE" IS 
    'Base de datos operacional TDE — AuditFlow / TDE Control Tower';
COMMENT ON DATABASE :"DB_NAME_METABASE_TDE" IS 
    'Base de datos interna de Metabase — Instancia exclusiva TDE';
