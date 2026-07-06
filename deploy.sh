#!/bin/bash
# Despliegue seguro vía SSH Key para AuditFlow

VPS_USER="root"
VPS_IP="145.223.81.127"
DEST_PATH="/root/scraper_datalive"

echo "🚀 Iniciando despliegue seguro hacia $VPS_IP..."

# 1. Sincronizar archivos usando rsync (Excluyendo basura, bases de datos y .env local)
# El archivo .env de producción debe vivir y editarse directamente en el VPS.
rsync -avz --delete \
    --exclude='.git' \
    --exclude='venv' \
    --exclude='__pycache__' \
    --exclude='.env' \
    --exclude='*.mv.db' \
    --exclude='*.exp' \
    --exclude='descargas/' \
    --exclude='debug_screenshots/' \
    ./ $VPS_USER@$VPS_IP:$DEST_PATH/

if [ $? -eq 0 ]; then
    echo "✅ Archivos sincronizados con éxito."
else
    echo "❌ Error en la sincronización."
    exit 1
fi

# 2. Reiniciar contenedores remotamente
echo "🔄 Reiniciando servicios Docker en producción..."
ssh $VPS_USER@$VPS_IP << 'EOF'
    cd /root/scraper_datalive
    docker compose down
    docker compose up -d --build
    echo "✅ Despliegue completado. Contenedores arriba."
EOF