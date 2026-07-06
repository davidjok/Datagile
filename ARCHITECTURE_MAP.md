# 🗺️ ARCHITECTURE_MAP — AuditFlow Platform
Esta es la auditoría y mapeo técnico completo del repositorio `scraper_datalive`. El entorno de producción actual corre en **Hostinger KVM**.

---

## 🏗️ Estructura General de Componentes

```
scraper_datalive/
├── ⚙️ Configuración & Orquestación (Raíz)
│   ├── config.py, database.py, audit_pipeline.py, validate_daily_load.py
│   └── run_daily_pipeline.sh (Orquestador principal Bash)
├── 🤖 Agentes de Extracción (agents/)
│   ├── auth_agent.py (Login/Sesión), report_agent.py (AJAX Ventas/Gastos)
│   ├── anti_fraude_agent.py (Decomisos/Ingresos), comprobantes_agent.py
│   └── orchestrator.py (Coordinación de agentes)
├── 🗃️ ETL & Lógica de Negocio (src/ & db/)
│   ├── src/consolidador.py (Ingesta e integridad), src/clasificador.py (NIIF Auto)
│   └── db/init.sql (DDL PostgreSQL y Vistas core)
├── 📊 Capa Semántica & Negocio (sql/)
│   └── sql/views/ (Vistas de control de fraude, nóminas, KPIs diarios y scores)
└── 🖥️ Visualización & BI (dashboard/ & looker_studio/)
    ├── dashboard/app.py (Streamlit Premium UI)
    └── looker_studio/ (Datasets CSV exportados para Google Looker Studio)
```

---

## 📋 Manifiesto Exhaustivo de Archivos

### 1. Directorio Raíz (`/`)
Componentes críticos de configuración, inicialización del pipeline diario y auditoría de integridad.

| Ruta del Archivo | Tecnología / Lenguaje | Propósito Forense / Operativo | Criticidad |
| :--- | :--- | :--- | :--- |
| `config.py` | Python 3.10 | Mapa maestro de IDs de sucursales (48), credenciales, endpoints de Datalive y selectores de UI. | **ALTA** |
| `database.py` | Python 3.10 / Psycopg2 | Módulo de conexión y abstracción PostgreSQL. Maneja ejecuciones por lotes idempotentes (`execute_batch`). | **ALTA** |
| `run_daily_pipeline.sh` | Bash / Shell script | Wrapper que ejecuta el ciclo de vida diario: chequeo Docker, venv, scraping, reintentos, clasificación y validación. | **ALTA** |
| `audit_pipeline.py` | Python 3.10 / Docker CLI | Diagnostica la salud del pipeline sin modificar datos. Analiza archivos, comprueba la base de datos y genera reportes en `docs/`. | **MEDIA** |
| `validate_daily_load.py` | Python 3.10 / Docker CLI | Verifica la consistencia de la carga diaria (nulos, duplicados, gaps y vistas). Devuelve códigos de salida para el script Bash. | **ALTA** |
| `cargar_clasificacion_niif_excel.py` | Python 3.10 / OpenPyXL | Carga y mapea las clasificaciones NIIF desde Excel a la base de datos, además de generar reglas y vistas NIIF en Metabase. | **MEDIA** |
| `Dockerfile` | Dockerfile | Define el contenedor para ejecutar el scraper de forma aislada, instalando Python 3.10 y Playwright. | **ALTA** |
| `docker-compose.yml` | Docker Compose (YAML) | Levanta el entorno local/producción exponiendo la base de datos PostgreSQL (puerto 5433) y el contenedor del scraper. | **ALTA** |
| `docker-compose.staging.yml` | Docker Compose (YAML) | Configuración de red y bases de datos para el despliegue multi-tenant en staging (Hostinger KVM). | **ALTA** |
| `requirements.txt` | Python Pip | Dependencias del core del scraper (Playwright, Pandas, OpenPyXL, Psycopg2-binary). | **ALTA** |
| `PROJECT.md` | Markdown | Documentación general de alto nivel sobre la arquitectura y la cobertura de sucursales. | **BAJA** |
| `README.md` | Markdown | Guía rápida de configuración local, Docker y comandos de Streamlit. | **BAJA** |
| `CLAUDE.md` | Markdown | Directrices del asistente de desarrollo AI, convenciones de código y comandos de ejecución. | **BAJA** |
| `.env.example` | Environment Template | Plantilla de credenciales necesarias para Datalive y la base de datos. | **ALTA** |
| `.env` | Environment Config | Archivo local con credenciales reales. **No debe subirse a repositorios públicos.** | **ALTA** |
| `.gitignore` | Git Config | Excluye directorios temporales (`descargas/`, `logs/`, base de datos SQLite y entornos virtuales). | **MEDIA** |
| `.dockerignore` | Docker Config | Evita incluir datos innecesarios de desarrollo en la construcción de imágenes del contenedor. | **MEDIA** |
| `.claudeignore` | Claude Config | Filtra archivos para el contexto del asistente local. | **BAJA** |

---

### 2. Agentes de Extracción (`agents/`)
Robots automatizados de Playwright especializados en la simulación de navegación e interacción web.

| Ruta del Archivo | Tecnología / Lenguaje | Propósito Forense / Operativo | Criticidad |
| :--- | :--- | :--- | :--- |
| `agents/__init__.py` | Python 3.10 | Inicializador del paquete de agentes. | **BAJA** |
| `agents/auth_agent.py` | Python 3.10 / Playwright | Realiza el login simulado y gestiona cookies de sesión activas para eludir el control de acceso del portal. | **ALTA** |
| `agents/report_agent.py` | Python 3.10 / Playwright | Descarga los archivos consolidados de Ventas y Comandas simulando llamadas AJAX directas. | **ALTA** |
| `agents/anti_fraude_agent.py` | Python 3.10 / Playwright | Descarga los 6 reportes de auditoría de fraude en formato XLS (las tablas HTML camufladas del portal). | **ALTA** |
| `agents/comprobantes_agent.py` | Python 3.10 / Playwright | Extrae información de facturación y comprobantes de IVA de cada sucursal de manera secuencial. | **ALTA** |
| `agents/retry_agent.py` | Python 3.10 / JSON | Cola persistente que reintenta descargas fallidas aplicando un algoritmo de backoff exponencial. | **MEDIA** |
| `agents/orchestrator.py` | Python 3.10 | Orquestador principal que levanta el browser Chromium, ejecuta los agentes e inicia el proceso ETL. | **ALTA** |

---

### 3. ETL y Base de Datos (`src/` & `db/`)
Capa de ingesta, transformación, limpieza y definición de esquemas SQL.

| Ruta del Archivo | Tecnología / Lenguaje | Propósito Forense / Operativo | Criticidad |
| :--- | :--- | :--- | :--- |
| `src/main.py` | Python 3.10 | Punto de entrada del script Python. Lanza el orquestador en base al modo seleccionado en consola. | **ALTA** |
| `src/consolidador.py` | Python 3.10 / Pandas | Limpia, elimina duplicados por hash, normaliza nombres de sucursales y carga los Excels en PostgreSQL de forma idempotente. | **ALTA** |
| `src/clasificador.py` | Python 3.10 | Motor de clasificación que asigna de forma automática categorías de gasto (`tipo_gasto_auto`) usando keywords. | **ALTA** |
| `src/exporter_looker.py` | Python 3.10 / Pandas | Genera y normaliza los ficheros CSV ubicados en `looker_studio/` para la sincronización del BI. | **MEDIA** |
| `src/scheduler.py` | Python 3.10 | Bucle de tiempo continuo que ejecuta el pipeline diariamente a las 06:00 Madrid (dentro del contenedor). | **ALTA** |
| `src/descarga_historica.py` | Python 3.10 | Script utilitario para la descarga masiva de datos correspondientes a meses anteriores. | **MEDIA** |
| `src/descargar_gastos_historicos.py` | Python 3.10 | Descarga especializada de gastos antiguos. | **MEDIA** |
| `src/radiografia_gastos.py` | Python 3.10 | Script utilitario de análisis estadístico sobre la distribución de las categorías de gastos. | **BAJA** |
| `db/init.sql` | PostgreSQL SQL | Archivo DDL central. Define las tablas base, tipos de datos, índices, normalizadores y vistas iniciales. | **ALTA** |
| `db/fix_db_fechas.py` | Python 3.10 / Psycopg2 | Corrige y convierte campos de fecha mal formateados en PostgreSQL. | **MEDIA** |
| `db/migrar_datos.py` | Python 3.10 / Psycopg2 | Ejecuta scripts de migración de datos y re-esquematización rápida. | **MEDIA** |

---

### 4. Capa Semántica y SQL (`sql/`)
Vistas lógicas de negocio optimizadas y migraciones incrementales.

| Ruta del Archivo | Tecnología / Lenguaje | Propósito Forense / Operativo | Criticidad |
| :--- | :--- | :--- | :--- |
| `sql/views/v_ventas_enriquecidas.sql` | PostgreSQL SQL | Vista base de ventas unida a tiendas y fechas, recalculando el gasto real diario y el mix de cobro (efectivo/online). | **MEDIA** |
| `sql/views/v_gastos_clasificados.sql` | PostgreSQL SQL | Resuelve la categoría final del gasto y expone banderas de riesgo de fraude para Metabase. | **MEDIA** |
| `sql/views/v_kpis_diarios.sql` | PostgreSQL SQL | Agrega los principales ratios económicos por sucursal y día. Es la fuente para las tarjetas principales de Metabase. | **MEDIA** |
| `sql/views/v_anomalias_operativas.sql` | PostgreSQL SQL | Detecta de forma continua gastos outliers (>p95 de categoría), deterioros y ratios de gasto críticos (>60%). | **MEDIA** |
| `sql/views/v_auditoria_nominas.sql` | PostgreSQL SQL | Compara y detecta fraudes salariales extrayendo el nombre del empleado de los comentarios de gastos. | **MEDIA** |
| `sql/views/v_store_scoring.sql` | PostgreSQL SQL | Genera el scoring de riesgo operativo de las sucursales (0-100) según sus ratios, anomalías e ingresos en efectivo. | **MEDIA** |
| `sql/views/v_productos_clasificados.sql` | PostgreSQL SQL | Mapea las ventas de productos a categorías y subcategorías para control de stock. | **MEDIA** |
| `sql/indexes/01_indices_criticos.sql` | PostgreSQL SQL | Crea índices sobre `fecha` y `sucursal` para agilizar los joins pesados de la base de datos. | **ALTA** |
| `sql/migrations/20260512_fase1_fix_tiendas_naming.sql` | PostgreSQL SQL | Corrige inconsistencias y espacios en el nombre de sucursales en la base de datos. | **ALTA** |
| `sql/migrations/20260512_fase1_fix_v_ventas_tiendas.sql` | PostgreSQL SQL | Corrige el fan-out de la vista principal al relacionarse con gastos. | **ALTA** |
| `sql/migrations/20260512_fase1_indices_performance.sql` | PostgreSQL SQL | Índices adicionales de rendimiento para agilizar la navegación en Metabase. | **ALTA** |
| `sql/migrations/20260513_fase2_materialized_kpis.sql` | PostgreSQL SQL | Prepara la estructura para materializar KPIs. | **ALTA** |
| `sql/migrations/20260516_robust_store_join.sql` | PostgreSQL SQL | Robustece las uniones con tiendas ignorando mayúsculas/minúsculas y guiones. | **ALTA** |
| `sql/migrations/20260516_ultra_robust_normalization.sql` | PostgreSQL SQL | Corrige la codificación de caracteres acentuados (UTF-8 roto) en nombres de tiendas. | **ALTA** |
| `sql/migrations/20260516_update_all_views.sql` | PostgreSQL SQL | Script de actualización global de vistas. | **ALTA** |
| `sql/migrations/20260523_create_comprobantes_iva.sql` | PostgreSQL SQL | Agrega la tabla de facturación y comprobantes de IVA al esquema PostgreSQL. | **ALTA** |

---

### 5. Configuración Multi-tenant (`clientes/`)
Definiciones de despliegue y scripts de arranque para inquilinos individuales.

| Ruta del Archivo | Tecnología / Lenguaje | Propósito Forense / Operativo | Criticidad |
| :--- | :--- | :--- | :--- |
| `clientes/tde/config/.env.tde.example` | Configuración | Plantilla de configuración ambiental exclusiva para la instancia de TDE. | **ALTA** |
| `clientes/tde/config/init_db_tde.sql` | PostgreSQL SQL | Script automático para inicializar la base de datos de producción y la de Metabase para TDE. | **ALTA** |
| `clientes/tde/data/README.txt` | Texto descriptivo | Define las políticas de limpieza de datos crudos (72h) y retención (90 días) en el servidor. | **BAJA** |

---

### 6. Herramientas de Metabase (`metabase_tools/`)
Scripts de automatización que interactúan directamente con la API REST de Metabase.

| Ruta del Archivo | Tecnología / Lenguaje | Propósito Forense / Operativo | Criticidad |
| :--- | :--- | :--- | :--- |
| `metabase_tools/metabase_db_manager.py` | Python 3.10 / Requests | Conecta a la API REST de Metabase, elimina las bases de datos de prueba y re-configura el host de producción a `db`. | **MEDIA** |
| `metabase_tools/metabase_audit_agent.py` | Python 3.10 / Requests | Escanea tarjetas y reportes de Metabase detectando inconsistencias y SQL roto. | **MEDIA** |
| `metabase_tools/arreglar_filtros.py` | Python 3.10 / Requests | Repara y mapea los filtros de fecha y tienda en el Dashboard 78. | **MEDIA** |
| `metabase_tools/dropdown_nuclear_fix.py` | Python 3.10 / Requests | Solución directa por API para forzar la visualización de nombres de tiendas en los dropdowns de filtrado. | **MEDIA** |
| `metabase_tools/fix_card86_and_dashboards.py` | Python 3.10 / Requests | Modifica el SQL de la tarjeta 86 reemplazando funciones de SQLite por sintaxis PostgreSQL. | **MEDIA** |
| `metabase_tools/build_forensic_dashboard.py` | Python 3.10 / Requests | Crea de forma automatizada las cards para el análisis de fraude operativo. | **MEDIA** |
| `metabase_tools/clean_data_model.py` | Python 3.10 / Requests | Fuerza el refresco de tablas y borra caché del modelo de datos de Metabase. | **MEDIA** |
| `metabase_tools/create_executive_dashboard.py` | Python 3.10 / Requests | Despliega un panel directivo con la estructura visual de AuditFlow. | **MEDIA** |
| `metabase_tools/apply_ux_repairs.py` | Python 3.10 / Requests | Ajusta las dimensiones de las tarjetas y los estilos UX por defecto. | **MEDIA** |
| `metabase_tools/card_sql_fix.py` | Python 3.10 / Requests | Corrige consultas SQL inline en las tarjetas de Metabase. | **MEDIA** |
| `metabase_tools/card_dimension_fix.py` | Python 3.10 / Requests | Mapea correctamente los campos numéricos y de fecha del modelo de datos. | **MEDIA** |
| `metabase_tools/configurar_click_behavior.py` | Python 3.10 / Requests | Define las interacciones click-behavior de Metabase (drill-down). | **MEDIA** |
| `metabase_tools/crear_grafico_gastos.py` | Python 3.10 / Requests | Genera gráficos de distribución e histogramas de gastos vía API. | **MEDIA** |
| `metabase_tools/dimension_mapping_fix.py` | Python 3.10 / Requests | Repara relaciones lógicas entre las dimensiones de tiempo y hechos. | **MEDIA** |
| `metabase_tools/executive_redesign.py` | Python 3.10 / Requests | Ejecuta un rediseño del layout de paneles ejecutivos. | **MEDIA** |
| `metabase_tools/expenses_center.py` | Python 3.10 / Requests | Genera cards del centro de control de gastos. | **MEDIA** |
| `metabase_tools/fix_dashboard77.py` | Python 3.10 / Requests | Repara filtros rotos en el panel 77. | **MEDIA** |
| `metabase_tools/fix_forensic_charts.py` | Python 3.10 / Requests | Ajusta visualizaciones de anomalías financieras. | **MEDIA** |
| `metabase_tools/fix_locale.py` | Python 3.10 / Requests | Fuerza a Metabase a usar el locale local (separadores de miles y moneda). | **MEDIA** |
| `metabase_tools/fix_metabase_reports.py` | Python 3.10 / Requests | Parche de recuperación ante reportes caídos. | **MEDIA** |
| `metabase_tools/materialize_bi_views.py` | Python 3.10 / Psycopg2 | Fuerza la actualización de tablas físicas agregadas. | **MEDIA** |
| `metabase_tools/reorganizar_metabase.py` | Python 3.10 / Requests | Mueve tarjetas sueltas a la carpeta de TDE. | **MEDIA** |
| `metabase_tools/store_360_upgrade.py` | Python 3.10 / Requests | Añade pestañas de vista 360 para supervisores de sucursales. | **MEDIA** |
| `metabase_tools/upgrade_metabase_ui.py` | Python 3.10 / Requests | Aplica mejoras estéticas y modo oscuro a través de la API. | **MEDIA** |
| `metabase_tools/upgrade_navigation.py` | Python 3.10 / Requests | Configura links cruzados y navegación entre dashboards. | **MEDIA** |
| `metabase_tools/archive_all.py` | Python 3.10 / Requests | Permite archivar elementos obsoletos en lote. | **BAJA** |
| `metabase_tools/backup_dash78/card_*.json` | JSON | Estructura exportada de las tarjetas 237, 239, 245 y 246. | **BAJA** |
| `metabase_tools/backup_dash78/dashboard_78_orig.json` | JSON | Respaldo completo del Dashboard 78 antes de los repairs. | **BAJA** |

---

### 7. Monitoreo y Pipelines de Integridad (`monitoring/` & `.github/`)
Servicios de alerta, control continuo e integración/despliegue continuo (CI/CD).

| Ruta del Archivo | Technology / Lenguaje | Propósito Forense / Operativo | Criticidad |
| :--- | :--- | :--- | :--- |
| `monitoring/audit_yesterday.py` | Python 3.10 / urllib | Genera un reporte de auditoría diaria evaluando ingresos y anomalías del día anterior. | **MEDIA** |
| `.github/workflows/deploy.yml` | GitHub Actions (YAML) | Pipeline de despliegue continuo hacia el VPS Hostinger. | **MEDIA** |
| `.github/workflows/scheduled_scraper.yml` | GitHub Actions (YAML) | Trigger programado de GitHub para lanzar el scraper de forma remota en caso de fallos del cron local. | **MEDIA** |

---

### 8. Archivos de Presentación Visual y Datos de Reporte (`dashboard/` & `looker_studio/`)
Capa visual directa para supervisores y directores.

| Ruta del Archivo | Technology / Lenguaje | Propósito Forense / Operativo | Criticidad |
| :--- | :--- | :--- | :--- |
| `dashboard/app.py` | Python 3.10 / Streamlit | Aplicación web interactiva local con estética premium (AuditFlow). | **MEDIA** |
| `dashboard/deploy.sh` | Bash | Script automático para compilar la aplicación localmente. | **MEDIA** |
| `dashboard/templates/*.html` | HTML / CSS / JS | Plantillas estáticas para despliegue y previsualización. | **BAJA** |
| `looker_studio/*.csv` | CSV | Ficheros exportados diariamente con los datos normalizados para Google Looker Studio. | **MEDIA** |

---

## 🗑️ Archivos Candidatos a Deprecación

Con la migración completa a **PostgreSQL** y la estandarización de las rutas del sistema en Linux/macOS, se han identificado **19 archivos** dentro del directorio `scratch/` que han quedado obsoletos.

### Razón de obsolescencia:
* **Dependencia de SQLite3 (`datalive.db`):** El sistema legacy de doble escritura está deprecado. La base de datos local `datalive.db` ya no se mantendrá. Los scripts que leen o escriben de ella no tienen utilidad operativa.
* **Cadenas de credenciales antiguas (`_vps_config.py`):** Contiene contraseñas y IPs del VPS antiguo.
* **Rutas de archivos de Windows:** El script `local_git_find.py` referencia rutas locales absolutas de Windows (`C:\Users\DKouyoumd\...`) que fallarán en entornos Unix.

### Tabla de Archivos a Eliminar antes de Hostinger:

| Ruta del Archivo | Tecnología / Lenguaje | Razón de Deprecación |
| :--- | :--- | :--- |
| `scratch/_vps_config.py` | Python | Contiene IPs y credenciales en texto plano del VPS antiguo. **Riesgo de seguridad.** |
| `scratch/migrate_sqlite_to_postgres.py` | Python / SQLite3 | Script de migración inicial de SQLite a PostgreSQL en el VPS. Ya completado. |
| `scratch/find_sqlite_db.py` | Python / Paramiko | Utilidad de escaneo por SSH para ubicar bases de datos `.db` en el VPS antiguo. |
| `scratch/find_sqlite_files.py` | Python / Paramiko | Utilidad de escaneo de ficheros SQLite en `/root` del VPS antiguo. |
| `scratch/migrate_archivos_pg.py` | Python / SQLite3 | Migra el historial de Excels procesados de `datalive.db` a PostgreSQL. Ya completado. |
| `scratch/migrate_rules_pg.py` | Python / SQLite3 | Migra las reglas de clasificación de `datalive.db` a PostgreSQL. Ya completado. |
| `scratch/sync_march_to_pg.py` | Python / SQLite3 | Sincronizador temporal de gastos históricos del mes de marzo de SQLite a PostgreSQL. |
| `scratch/local_git_find.py` | Python | Escanea directorios locales con rutas absolutas de Windows (`C:\Users\DKouyoumd\Downloads`). |
| `scratch/apply_niif.py` | Python / SQLite3 | Aplica clasificaciones NIIF leyendo la base de datos local legacy `datalive.db`. |
| `scratch/update_reglas.py` | Python / SQLite3 | Inserta reglas directamente a la base de datos local legacy `datalive.db`. |
| `scratch/update_schemas_niif.py` | Python / SQLite3 | Actualiza esquemas NIIF locales sobre `datalive.db`. |
| `scratch/audit_all.py` | Python / SQLite3 | Compara la base de datos SQLite legacy con PostgreSQL. |
| `scratch/audit_gaps.py` | Python / SQLite3 | Compara gaps de cobertura de sucursales entre SQLite legacy y PostgreSQL. |
| `scratch/export_expenses_excel.py` | Python / SQLite3 | Exporta gastos desde SQLite legacy a un fichero Excel temporal. |
| `scratch/manual_import_gastos.py` | Python / SQLite3 | Importador manual utilitario de gastos sobre SQLite legacy. |
| `scratch/get_expenses.py` | Python / SQLite3 | Consulta gastos desde la base de datos local legacy. |
| `scratch/temp_ventas.csv` | CSV | Dataset de ventas temporal creado en macOS para debug. |
| `scratch/remote_ls_datalive.py` | Python / Paramiko | Hace un `ls` del SQLite legacy del VPS de forma remota. |
| `scratch/remote_ls_datalive_dir.py` | Python / Paramiko | Diagnóstico remoto del directorio del SQLite legacy. |

---
> 🛡️ **Nota del Arquitecto:** Mantener limpio el repositorio reduciendo el número de scripts en `scratch/` asegura un despliegue multi-tenant mucho más óptimo y reduce el tamaño de las imágenes Docker al compilar la plataforma en producción.
