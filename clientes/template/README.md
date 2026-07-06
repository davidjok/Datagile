NOTAS PARA ADAPTAR ESTE TEMPLATE A UN NUEVO CLIENTE
===================================================

Archivos que SÍ o SÍ tenés que tocar:
──────────────────────────────────────

1. clientes/<cliente>/config/.env
   - ERP_URL, ERP_LOGIN_URL, ERP_USER, ERP_PASS
   - DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASS

2. clientes/<cliente>/config/config.py
   - URL_BASE, URL_LOGIN
   - SELECTORS (si el login del ERP es diferente)
   - TODAS_LAS_SUCURSALES (IDs de sucursales)
   - SUCURSALES_NOMBRES (mapa ID → nombre legible)
   - ID_EMPRESA
   - Endpoints de los reportes (cambian según ERP)
   - Parámetros extra de cada reporte (params_extra)

3. db/init.sql (opcional)
   - Si las columnas del ERP son diferentes, ajustar schema
   - Si los nombres de tablas son diferentes, cambiarlos

4. docker-compose.yml
   - container_name (cambiar "datalive" por el nombre del cliente)
   - POSTGRES_DB, DB_NAME

5. run_daily_pipeline.sh
   - Nombres de contenedores Docker

6. src/consolidador.py
   - tiendas_data (datos maestros de sucursales del cliente)
   - Patrones de nombre de archivo (si el ERP usa otro formato)
   - Mapeo de columnas si el Excel tiene otra estructura


Archivos que NO tocás (son 100% reusables):
─────────────────────────────────────────────

- core/browser.py           # Wrapper Playwright
- core/exceptions.py        # Jerarquía de errores
- core/logger.py            # Logger rotativo
- agents/orchestrator.py    # Coordinador
- agents/auth_agent.py      # Login (usa config.py)
- agents/report_agent.py    # Descarga de reportes
- agents/comprobantes_agent.py  # Comprobantes
- agents/anti_fraude_agent.py   # Anti-fraude
- agents/retry_agent.py     # Reintentos
- database.py               # Capa PostgreSQL
- requirements.txt          # Dependencias
- Dockerfile                # Build del contenedor
- .gitignore                # Exclusiones


Flujo para agregar un nuevo cliente:
─────────────────────────────────────

1. mkdir -p clientes/mi-cliente/{config,data}
2. cp clientes/template/config/.env.example clientes/mi-cliente/config/.env
3. cp clientes/template/config/config.py.example clientes/mi-cliente/config/config.py
4. Editar .env con credenciales reales
5. Editar config.py con URLs, sucursales, endpoints del ERP
6. Copiar db/init.sql y ajustar schema si hace falta
7. Copiar docker-compose.yml y cambiar nombres de contenedores
8. Ejecutar: python src/main.py reportes  # probar scrape
9. Ejecutar: python src/consolidador.py   # consolidar en DB