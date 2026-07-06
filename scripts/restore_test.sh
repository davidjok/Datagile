#!/bin/bash
# scripts/restore_test.sh
# ======================================================================
# Restaura dumps de BD en contenedores aislados para validación
# ======================================================================

if [ -z "$1" ] || [ -z "$2" ]; then
    echo "❌ Uso incorrecto."
    echo "Ejemplo: $0 /ruta/a/datos.dump /ruta/a/metastore.dump"
    exit 1
fi

DUMP_DATOS="$1"
DUMP_META="$2"

echo "🚀 Levantando Postgres efímeros y aislados para prueba de Restore..."
docker network create test_restore_net 2>/dev/null || true

# DB de Datos aislada
docker run -d --name pg_datos_test --network test_restore_net -e POSTGRES_USER=postgres -e POSTGRES_PASSWORD=test_pass -e POSTGRES_DB=datalive postgres:15-alpine
# DB de Metastore aislada
docker run -d --name pg_meta_test --network test_restore_net -e POSTGRES_USER=metabase_admin -e POSTGRES_PASSWORD=test_pass -e POSTGRES_DB=metabaseapp postgres:15-alpine

echo "⏳ Esperando 15s a que las bases de datos inicialicen..."
sleep 15

echo "📥 Restaurando DB de Datos en pg_datos_test..."
cat "$DUMP_DATOS" | docker exec -i pg_datos_test pg_restore -U postgres -d datalive -1

echo "📥 Restaurando DB de Metastore en pg_meta_test..."
cat "$DUMP_META" | docker exec -i pg_meta_test pg_restore -U metabase_admin -d metabaseapp -1

echo "==========================================================="
echo "✅ Restore finalizado."
echo "🔍 Podés inspeccionar los datos restaurados conectándote a los contenedores:"
echo "   docker exec -it pg_datos_test psql -U postgres -d datalive"
echo "   docker exec -it pg_meta_test psql -U metabase_admin -d metabaseapp"
echo ""
echo "🧹 Para limpiar el entorno de prueba, ejecutá:"
echo "   docker rm -f pg_datos_test pg_meta_test && docker network rm test_restore_net"
echo "==========================================================="
