#!/bin/bash
HOST="145.223.81.127"
USER="root"

echo "=========================================================="
echo " INICIANDO DESPLIEGUE EN HOSTINGER (TDE Control Tower)"
echo "=========================================================="
echo " NOTA: Asegúrate de tener tu clave SSH configurada (ssh-copy-id root@145.223.81.127)"
echo "=========================================================="

echo "[1/4] Creando directorio AuditFlow y respaldos de seguridad en Hostinger..."
ssh -o StrictHostKeyChecking=no ${USER}@${HOST} "mkdir -p /root/AuditFlow/backups && docker exec postgres_cluster pg_dump -U breakglass_admin -d postgres_datalive > /root/AuditFlow/backups/postgres_datalive_\$(date +%Y%m%d_%H%M%S).sql || true && docker exec postgres_cluster pg_dump -U breakglass_admin -d metabase_tde_internal > /root/AuditFlow/backups/metabase_tde_internal_\$(date +%Y%m%d_%H%M%S).sql || true"

echo "[2/4] Subiendo paquete de migración y configuración (SCP)..."
scp -o StrictHostKeyChecking=no -r migration_package/ docker-compose.staging.yml .env.staging clientes/ remote_setup.sh refresh_staging_data.sh manage_staging.sh sync_metabase_metadata.sh docs/ ${USER}@${HOST}:/root/AuditFlow/

echo "[3/4] Ejecutando aprovisionamiento en Hostinger (SSH)..."
ssh -o StrictHostKeyChecking=no ${USER}@${HOST} "bash /root/AuditFlow/remote_setup.sh"

echo "=========================================================="
echo " DESPLIEGUE FINALIZADO EXITOSAMENTE"
echo "=========================================================="
