#!/bin/bash
# Reusable script to push ./descargas/anti_fraude/ to VPS and trigger consolidation

HOST="145.223.81.127"
USER="root"
PASS="CanarioJujuy2026."

echo "=========================================================="
echo " SYNCING DEPOSIT DATA TO HOSTINGER VPS"
echo "=========================================================="

echo "[1/2] Syncing ./descargas/ (rsync)..."
expect -c "
set timeout -1
spawn rsync -avz --progress --exclude=\"logs\" -e \"ssh -o StrictHostKeyChecking=no\" ./descargas/ ${USER}@${HOST}:/root/AuditFlow/descargas/
expect \"*?assword:*\" { send \"${PASS}\r\" }
expect eof
"

echo "[2/2] Running consolidator on VPS..."
expect -c "
set timeout -1
spawn ssh -o StrictHostKeyChecking=no ${USER}@${HOST} \"docker exec -i scraper_datalive python src/consolidador.py\"
expect \"*?assword:*\" { send \"${PASS}\r\" }
expect eof
"

echo "=========================================================="
echo " SYNC AND CONSOLIDATION INITIATED"
echo "=========================================================="
