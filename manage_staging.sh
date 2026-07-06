#!/bin/bash
# ══════════════════════════════════════════════════════════════════════════════
#  manage_staging.sh — Control del entorno de Staging en el VPS
# ══════════════════════════════════════════════════════════════════════════════

COMPOSE_FILE="/root/AuditFlow/docker-compose.staging.yml"
SERVICES="postgres-staging metabase-staging"

function show_usage() {
    echo "Uso: $0 {up|down|restart|logs|status}"
    echo "  up      : Levanta e inicializa los servicios de Staging"
    echo "  down    : Detiene los servicios de Staging"
    echo "  restart : Reinicia los servicios de Staging"
    echo "  logs    : Muestra los logs en tiempo real"
    echo "  status  : Muestra el estado de los contenedores de Staging"
    exit 1
}

if [ $# -lt 1 ]; then
    show_usage
fi

ACTION=$1

case "$ACTION" in
    up)
        echo "🚀 Levantando servicios de Staging..."
        docker compose -f "$COMPOSE_FILE" up -d $SERVICES
        ;;
    down)
        echo "🛑 Deteniendo servicios de Staging..."
        docker compose -f "$COMPOSE_FILE" stop $SERVICES
        ;;
    restart)
        echo "🔄 Reiniciando servicios de Staging..."
        docker compose -f "$COMPOSE_FILE" restart $SERVICES
        ;;
    logs)
        docker compose -f "$COMPOSE_FILE" logs -f $SERVICES
        ;;
    status)
        docker compose -f "$COMPOSE_FILE" ps $SERVICES
        ;;
    *)
        show_usage
        ;;
esac
