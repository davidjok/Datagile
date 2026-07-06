#!/bin/bash
cd /root/AuditFlow

echo "=== 1. Instalando Docker y Docker Compose ==="
apt-get update
apt-get install -y ca-certificates curl gnupg
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | gpg --dearmor -o /etc/apt/keyrings/docker.gpg || true
chmod a+r /etc/apt/keyrings/docker.gpg

echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \
  $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | \
  tee /etc/apt/sources.list.d/docker.list > /dev/null

apt-get update
apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin

echo "=== 1.5. Configurando UFW Firewall ==="
ufw default deny incoming
ufw default allow outgoing
ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443/tcp
ufw --force enable

echo "=== 2. Creando archivo .env ==="
cp .env.staging .env

echo "=== 3. Levantando infraestructura ==="
docker compose -f docker-compose.staging.yml up -d

echo "=== 4. Esperando 15 segundos a que Postgres esté Healthy ==="
sleep 15

echo "=== 5. Creando las dos bases de datos ==="
docker exec -i postgres_cluster psql -U app_user -d postgres -c "CREATE DATABASE postgres_datalive;"
docker exec -i postgres_cluster psql -U app_user -d postgres -c "CREATE DATABASE metabase_tde_internal;"

echo "=== 6. Inyectando registros operativos y Dashboard ==="
docker exec -i postgres_cluster psql -U app_user -d postgres_datalive < /root/AuditFlow/migration_package/tde_prod_data_backup.sql
docker exec -i postgres_cluster psql -U app_user -d metabase_tde_internal < /root/AuditFlow/migration_package/metabase_tde_system_backup.sql

echo "=== INICIALIZACIÓN COMPLETADA EXITOSAMENTE ==="
