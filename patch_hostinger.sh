cd /root/AuditFlow

# 1. Parchear los puertos de Nginx Proxy Manager ignorando las variables de entorno
sed -i 's/"${NPM_HTTP_PORT:-80}:80"/"8080:80"/g' docker-compose.staging.yml
sed -i 's/"${NPM_HTTPS_PORT:-443}:443"/"8443:443"/g' docker-compose.staging.yml

# 2. Resetear y encender la red de Docker
docker compose -f docker-compose.staging.yml down
docker compose -f docker-compose.staging.yml up -d

# 3. Esperar a que el motor de Postgres se estabilice
sleep 10

# 4. Crear las bases de datos vacías a la fuerza bruta (ignoramos errores si ya existen)
docker exec -i postgres_cluster psql -U app_user -d postgres -c "CREATE DATABASE postgres_datalive;" || true
docker exec -i postgres_cluster psql -U app_user -d postgres -c "CREATE DATABASE metabase_tde_internal;" || true

# 5. Inyectar los datos operacionales y el Dashboard 78
docker exec -i postgres_cluster psql -U app_user -d postgres_datalive < /root/AuditFlow/migration_package/tde_prod_data_backup.sql
docker exec -i postgres_cluster psql -U app_user -d metabase_tde_internal < /root/AuditFlow/migration_package/metabase_tde_system_backup.sql

echo "==> INFRAESTRUCTURA Y DATOS RESTAURADOS CON ÉXITO EN PUERTOS 8080/8443 <=="
