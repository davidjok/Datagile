#!/bin/bash
cd /root/AuditFlow

# Usar el .env con variables exclusivas para docker-compose.staging.yml
if [ -f .env.staging ]; then
    mv .env.staging .env
fi

echo "==> Verificando instalación de Docker..."
if ! command -v docker > /dev/null; then
    echo "    Instalando Docker y Docker Compose..."
    apt-get update
    apt-get install -y ca-certificates curl gnupg lsb-release
    mkdir -p /etc/apt/keyrings
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg | gpg --dearmor -o /etc/apt/keyrings/docker.gpg
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu $(lsb_release -cs) stable" | tee /etc/apt/sources.list.d/docker.list > /dev/null
    apt-get update
    apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
fi

echo "==> Ajustando permisos para contenedores non-root..."
mkdir -p /var/lib/docker/volumes/metabase_tde_data/_data
chown -R 1000:1000 /var/lib/docker/volumes/metabase_tde_data/
mkdir -p /var/lib/docker/volumes/metabase_staging_data/_data
chown -R 1000:1000 /var/lib/docker/volumes/metabase_staging_data/

echo "==> Asegurando permisos de ejecución para scripts..."
chmod +x /root/AuditFlow/refresh_staging_data.sh /root/AuditFlow/manage_staging.sh /root/AuditFlow/sync_metabase_metadata.sh

echo "==> Levantando servicios (PostgreSQL, Metabase, NPM)..."
docker compose -f docker-compose.staging.yml up -d

echo "==> Esperando 20 segundos para inicialización de BD..."
sleep 20

echo "==> Restaurando dumps de datos (operacional y metabase)..."
# ATENCIÓN: Desactivado para evitar sobreescribir producción durante upgrades
# docker exec -i postgres_cluster psql -U auditflow_admin -d postgres_datalive < migration_package/tde_prod_data_backup.sql
# docker exec -i postgres_cluster psql -U auditflow_admin -d metabase_tde_internal < migration_package/metabase_tde_system_backup.sql

echo "==> Despliegue inicial completado con éxito."
