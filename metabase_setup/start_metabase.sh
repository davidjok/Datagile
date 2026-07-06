#!/bin/bash
echo "🚀 Iniciando Metabase para Datalive (PostgreSQL Edition)..."
cd "$(dirname "$0")"
docker-compose up -d
echo "✅ Metabase está corriendo en: http://localhost:3001"
echo "-------------------------------------------------------"
echo "Para conectar la nueva base de datos PostgreSQL en Metabase:"
echo "1. Ve a Configuración -> Admin -> Databases -> Add Database"
echo "2. Database type: PostgreSQL"
echo "3. Name: Datalive"
echo "4. Host: db"
echo "5. Port: 5432"
echo "6. Database name: datalive"
echo "7. Database username: postgres"
echo "8. Database password: tu_password_seguro"
echo "9. ¡Listo! Ya puedes usar las tablas y las vistas v_metabase_*"
echo "-------------------------------------------------------"

