#!/bin/bash
# deploy.sh — Instala y configura el dashboard Datalive en Ubuntu/Debian
# Uso: sudo bash deploy.sh /ruta/al/datalive.db [puerto]
set -euo pipefail

DB_PATH="${1:?Uso: sudo bash deploy.sh /ruta/al/datalive.db [puerto]}"
PORT="${2:-8501}"
APP_DIR="/opt/datalive-dashboard"
SERVICE="datalive-dashboard"
USER_APP="datalive"

echo "==> Instalando dependencias del sistema..."
apt-get update -qq
apt-get install -y -qq python3 python3-pip python3-venv nginx

echo "==> Creando usuario de servicio..."
id "$USER_APP" &>/dev/null || useradd -r -s /bin/false "$USER_APP"

echo "==> Copiando archivos..."
mkdir -p "$APP_DIR"
cp "$(dirname "$0")/app.py" "$APP_DIR/"
cp "$(dirname "$0")/requirements.txt" "$APP_DIR/"
chown -R "$USER_APP":"$USER_APP" "$APP_DIR"

echo "==> Creando entorno virtual e instalando paquetes..."
python3 -m venv "$APP_DIR/venv"
"$APP_DIR/venv/bin/pip" install -q --upgrade pip
"$APP_DIR/venv/bin/pip" install -q -r "$APP_DIR/requirements.txt"

echo "==> Creando servicio systemd..."
cat > "/etc/systemd/system/$SERVICE.service" <<EOF
[Unit]
Description=Datalive Dashboard (Streamlit)
After=network.target

[Service]
User=$USER_APP
WorkingDirectory=$APP_DIR
Environment="DATALIVE_DB=$DB_PATH"
ExecStart=$APP_DIR/venv/bin/gunicorn --workers 3 --bind 127.0.0.1:$PORT app:app
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable "$SERVICE"
systemctl restart "$SERVICE"

echo "==> Configurando Nginx como reverse proxy..."
cat > "/etc/nginx/sites-available/$SERVICE" <<EOF
server {
    listen 80;
    server_name _;        # reemplazá con tu dominio o IP

    location / {
        proxy_pass         http://127.0.0.1:$PORT;
        proxy_http_version 1.1;
        proxy_set_header   Upgrade \$http_upgrade;
        proxy_set_header   Connection "upgrade";
        proxy_set_header   Host \$host;
        proxy_read_timeout 86400;
    }
}
EOF

ln -sf "/etc/nginx/sites-available/$SERVICE" "/etc/nginx/sites-enabled/$SERVICE"
rm -f /etc/nginx/sites-enabled/default
nginx -t && systemctl reload nginx

echo ""
echo "✓ Dashboard desplegado (Flask/Gunicorn)."
echo "  Servicio: systemctl status $SERVICE"
echo "  URL:      http://$(hostname -I | awk '{print $1}')"
echo ""
echo "  Para ver logs:  journalctl -u $SERVICE -f"
echo "  Para actualizar la DB, el servicio la lee en tiempo real (caché 5 min)."
