#!/bin/bash
# ══════════════════════════════════════════════════════════════════════════════
#  refresh_staging_data.sh — Sincronización de datos de Prod a Staging
# ══════════════════════════════════════════════════════════════════════════════
#  Este script realiza un dump de las tablas operacionales en producción (schemas
#  public y cliente_tde) y las restaura en la base de datos de staging.
#  Garantiza el aislamiento eliminando referencias a roles y permisos de prod.
# ══════════════════════════════════════════════════════════════════════════════

# Cargar variables de entorno del VPS
if [ -f /root/AuditFlow/.env ]; then
    source /root/AuditFlow/.env
else
    echo "❌ Error: No se encontró el archivo /root/AuditFlow/.env"
    exit 1
fi

# Variables por defecto
DB_USER=${DB_USER:-app_user}
DB_NAME_TDE=${DB_NAME_TDE:-postgres_datalive}
DB_USER_STAGING=${DB_USER_STAGING:-staging_user}
DB_NAME_STAGING=${DB_NAME_STAGING:-postgres_datalive_staging}

TEMP_DUMP="/tmp/tde_prod_to_staging_dump.sql"

echo "=========================================================="
echo " 🔄 INICIANDO REFRESH DE DATOS DE PROD A STAGING"
echo "=========================================================="
echo "Origen:  postgres_cluster -> DB: ${DB_NAME_TDE} (breakglass_admin)"
echo "Destino: postgres_staging -> DB: ${DB_NAME_STAGING} (staging_user)"
echo "=========================================================="

# 1. Ejecutar pg_dump en el contenedor de producción (postgres_cluster)
echo "📥 [1/4] Extrayendo schemas public y cliente_tde de producción..."
docker exec -t postgres_cluster pg_dump -U breakglass_admin -d "${DB_NAME_TDE}" \
    -n public -n cliente_tde \
    --no-owner --no-privileges \
    -O -x > "${TEMP_DUMP}"

if [ $? -ne 0 ]; then
    echo "❌ Error: Falló la extracción de datos desde producción."
    rm -f "${TEMP_DUMP}"
    exit 1
fi
echo "✅ Dump temporal generado exitosamente."

# 2. Recrear schemas en el contenedor de staging (postgres_staging) para limpieza total
echo "🧹 [2/4] Preparando base de datos de staging (limpieza de schemas)..."
docker exec -i postgres_staging psql -U staging_admin -d "${DB_NAME_STAGING}" -c "
DROP SCHEMA IF EXISTS cliente_tde CASCADE;
DROP SCHEMA IF EXISTS public CASCADE;
CREATE SCHEMA public;
ALTER SCHEMA public OWNER TO ${DB_USER_STAGING};
CREATE EXTENSION IF NOT EXISTS pg_trgm SCHEMA public;
CREATE EXTENSION IF NOT EXISTS unaccent SCHEMA public;
" > /dev/null

if [ $? -ne 0 ]; then
    echo "❌ Error: Falló la limpieza de base de datos de staging."
    rm -f "${TEMP_DUMP}"
    exit 1
fi
echo "✅ Base de datos de staging limpia y lista."

# 3. Restaurar los datos en el contenedor de staging (postgres_staging)
echo "📤 [3/4] Restaurando copia de datos en staging..."
docker exec -i postgres_staging psql -U staging_admin -d "${DB_NAME_STAGING}" < "${TEMP_DUMP}" > /dev/null

if [ $? -ne 0 ]; then
    echo "❌ Error: Falló la restauración en staging."
    rm -f "${TEMP_DUMP}"
    exit 1
fi
echo "✅ Copia de datos restaurada."

# 4. Asignar permisos y privilegios específicos para staging_user en staging
echo "🔑 [4/4] Configurando permisos de lectura/escritura para '${DB_USER_STAGING}'..."
docker exec -i postgres_staging psql -U staging_admin -d "${DB_NAME_STAGING}" -c "
-- Dar permisos de uso en schemas
GRANT USAGE ON SCHEMA public TO ${DB_USER_STAGING};
GRANT USAGE ON SCHEMA cliente_tde TO ${DB_USER_STAGING};

-- Dar permisos en tablas actuales
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO ${DB_USER_STAGING};
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA cliente_tde TO ${DB_USER_STAGING};

-- Dar permisos en secuencias actuales
GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO ${DB_USER_STAGING};
GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA cliente_tde TO ${DB_USER_STAGING};

-- Configurar permisos por defecto para futuras tablas
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO ${DB_USER_STAGING};
ALTER DEFAULT PRIVILEGES IN SCHEMA cliente_tde GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO ${DB_USER_STAGING};
" > /dev/null

if [ $? -ne 0 ]; then
    echo "❌ Error: Falló la asignación de permisos al rol de staging."
    rm -f "${TEMP_DUMP}"
    exit 1
fi

# Eliminar archivo dump temporal
rm -f "${TEMP_DUMP}"

echo "=========================================================="
echo " 🎉 PROCESO DE SINCRONIZACIÓN COMPLETADO CON ÉXITO"
echo "=========================================================="
