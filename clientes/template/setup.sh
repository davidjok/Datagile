#!/usr/bin/env bash
set -euo pipefail

# =============================================================================
# setup.sh — Crea un nuevo cliente a partir del template
# Uso: ./setup.sh mi-cliente
# =============================================================================

CLIENTE="${1:?Uso: ./setup.sh nombre-del-cliente}"

TEMPLATE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CLIENTE_DIR="$TEMPLATE_DIR/../$CLIENTE"

if [[ -d "$CLIENTE_DIR" ]]; then
    echo "❌ El cliente '$CLIENTE' ya existe en $CLIENTE_DIR"
    exit 1
fi

mkdir -p "$CLIENTE_DIR"/{config,data}
chmod 750 "$CLIENTE_DIR/data"

cp "$TEMPLATE_DIR/config/.env.example" "$CLIENTE_DIR/config/.env"
cp "$TEMPLATE_DIR/config/config.py.example" "$CLIENTE_DIR/config/config.py"

echo "✅ Cliente '$CLIENTE' creado en $CLIENTE_DIR"
echo ""
echo "   Próximos pasos:"
echo "   1. Editar $CLIENTE_DIR/config/.env   (credenciales reales)"
echo "   2. Editar $CLIENTE_DIR/config/config.py (URLs, sucursales, endpoints)"
echo "   3. Revisar db/init.sql si el schema necesita cambios"
echo "   4. Probar: python src/main.py reportes"
echo "   5. Para usar con este cliente, ejecutar:"
echo "      CLIENTE=$CLIENTE python src/main.py"