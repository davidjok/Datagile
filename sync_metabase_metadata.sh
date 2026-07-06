#!/bin/bash
# ══════════════════════════════════════════════════════════════════════════════
#  sync_metabase_metadata.sh — Clonado de dashboards y configuración de Metabase
# ══════════════════════════════════════════════════════════════════════════════

# Cargar variables de entorno del VPS
if [ -f /root/AuditFlow/.env ]; then
    source /root/AuditFlow/.env
else
    echo "❌ Error: No se encontró el archivo /root/AuditFlow/.env"
    exit 1
fi

# Variables por defecto
DB_PASSWORD_STAGING=${DB_PASSWORD_STAGING}
TEMP_MB_DUMP="/tmp/metabase_prod_dump.sql"

echo "=========================================================="
echo " 🔄 INICIANDO CLONADO DE CONFIGURACIÓN DE METABASE (PROD -> STAGING)"
echo "=========================================================="

# 1. Detener Metabase Staging temporalmente
echo "🛑 [1/5] Deteniendo Metabase Staging temporalmente..."
docker compose -f /root/AuditFlow/docker-compose.staging.yml stop metabase-staging

# 2. Dump de metabase_tde_internal en producción
echo "📥 [2/5] Extrayendo metadatos de Metabase Producción..."
docker exec -t postgres_cluster pg_dump -U breakglass_admin -d metabase_tde_internal \
    --no-owner --no-privileges \
    -O -x > "${TEMP_MB_DUMP}"

if [ $? -ne 0 ]; then
    echo "❌ Error: Falló el dump de Metabase Producción."
    docker compose -f /root/AuditFlow/docker-compose.staging.yml start metabase-staging
    rm -f "${TEMP_MB_DUMP}"
    exit 1
fi

# 3. Limpiar y recrear base de datos de metadatos en Staging
echo "🧹 [3/5] Recreando base de datos metabase_staging_internal..."
docker exec -i postgres_staging psql -U staging_admin -d postgres -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = 'metabase_staging_internal' AND pid <> pg_backend_pid();"
docker exec -i postgres_staging psql -U staging_admin -d postgres -c "DROP DATABASE IF EXISTS metabase_staging_internal;"
docker exec -i postgres_staging psql -U staging_admin -d postgres -c "CREATE DATABASE metabase_staging_internal;"
docker exec -i postgres_staging psql -U staging_admin -d postgres -c "ALTER DATABASE metabase_staging_internal OWNER TO metabase_staging_owner;"

if [ $? -ne 0 ]; then
    echo "❌ Error: Falló la recreación de la base de datos de metadatos en Staging."
    docker compose -f /root/AuditFlow/docker-compose.staging.yml start metabase-staging
    rm -f "${TEMP_MB_DUMP}"
    exit 1
fi

# 4. Restaurar el dump en Staging
echo "📤 [4/5] Restaurando metadatos en Staging..."
docker exec -i postgres_staging psql -U staging_admin -d metabase_staging_internal < "${TEMP_MB_DUMP}" > /dev/null

if [ $? -ne 0 ]; then
    echo "❌ Error: Falló la restauración de metadatos en Staging."
    docker compose -f /root/AuditFlow/docker-compose.staging.yml start metabase-staging
    rm -f "${TEMP_MB_DUMP}"
    exit 1
fi

# 5. Modificar la conexión de base de datos para que apunte a Staging
echo "🔧 [5/5] Reconfigurando conexión de datos interna para apuntar a Staging..."
DETAILS_JSON="{\"ssl\":false,\"db\":\"/data/datalive.db\",\"password\":\"${DB_PASSWORD_STAGING}\",\"write-data-connection\":false,\"destination-database\":false,\"port\":5432,\"advanced-options\":false,\"schema-filters-type\":\"all\",\"dbname\":\"postgres_datalive_staging\",\"host\":\"postgres-staging\",\"tunnel-enabled\":false,\"tunnel\":false,\"user\":\"staging_user\"}"

docker exec -i postgres_staging psql -U staging_admin -d metabase_staging_internal -c "
UPDATE metabase_database
SET details = '${DETAILS_JSON}',
    name = 'Audit Flow - Staging'
WHERE id = 2;
" > /dev/null

if [ $? -ne 0 ]; then
    echo "❌ Error: Falló la reconfiguración de la conexión de datos."
fi

# Iniciar Metabase Staging
echo "🚀 Iniciando Metabase Staging..."
docker compose -f /root/AuditFlow/docker-compose.staging.yml start metabase-staging

# Limpiar dump temporal
rm -f "${TEMP_MB_DUMP}"

echo "=========================================================="
echo " 🎉 CLONADO Y RECONFIGURACIÓN DE METABASE COMPLETADOS"
echo "=========================================================="
