#!/bin/bash
# scripts/backup_postgres.sh
# ======================================================================
# Backup automatizado para PostgreSQL (Datos y Metastore) con retención
# 7 backups diarios, 30 backups semanales.
# ======================================================================

BACKUP_DIR="/root/AuditFlow/backups" 
mkdir -p "$BACKUP_DIR/daily" "$BACKUP_DIR/weekly"

# Día de la semana (0 = Domingo) para rotación semanal
DAY_OF_WEEK=$(date +%w)
TIMESTAMP=$(date +%Y%m%d_%H%M%S)

echo "🔄 Iniciando backup de bases de datos ($TIMESTAMP)..."

# 1. Backup de Datos Transaccionales (Ventas/Gastos)
docker exec postgres_datalive pg_dump -U postgres -F c -d datalive > "$BACKUP_DIR/daily/datos_$TIMESTAMP.dump"

# 2. Backup del Metastore (Metabase Nuevo)
docker exec postgres_metastore_new pg_dump -U metabase_admin -F c -d metabaseapp > "$BACKUP_DIR/daily/metastore_$TIMESTAMP.dump"

# Copiar a 'weekly' si es domingo
if [ "$DAY_OF_WEEK" -eq 0 ]; then
  echo "📅 Domingo detectado: Guardando copia en retención semanal."
  cp "$BACKUP_DIR/daily/datos_$TIMESTAMP.dump" "$BACKUP_DIR/weekly/datos_$TIMESTAMP.dump"
  cp "$BACKUP_DIR/daily/metastore_$TIMESTAMP.dump" "$BACKUP_DIR/weekly/metastore_$TIMESTAMP.dump"
fi

# ======================================================================
# ROTACIÓN Y LIMPIEZA
# ======================================================================
echo "🧹 Ejecutando limpieza de retención..."

# Retención diaria (7 días)
find "$BACKUP_DIR/daily" -type f -name "*.dump" -mtime +7 -exec rm {} \;

# Retención semanal (210 días = ~30 semanas)
find "$BACKUP_DIR/weekly" -type f -name "*.dump" -mtime +210 -exec rm {} \;

echo "✅ Backups completados exitosamente."
