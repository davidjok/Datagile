# Pipeline Audit — 2026-06-03 08:13:56

_Generado automáticamente por `audit_pipeline.py`. No modificar manualmente._

# Pipeline Audit — 2026-06-03 08:13:56

_Generado por audit_pipeline.py | Solo lectura_

──────────────────────────────────────────────────────────────────────

## 1. Mapa del Pipeline

```
┌─────────────────────────────────────────────────────────────────┐
│                    DATALIVE PIPELINE                           │
└─────────────────────────────────────────────────────────────────┘

 RAW SCRAPING
  └─ src/main.py (Orchestrator)
       ├─ AuthAgent        → login + cookie session
       ├─ ReportAgent      → AJAX POST  RP/*_datos.php
       │                     fallback: Playwright browser
       ├─ ComprobantesAgent→ comprobantes por sucursal (.xlsx)
       └─ AntiFraudeAgent  → 6 reportes .xls (HTML tables)

         ↓  ./descargas/*.xlsx   ./descargas/anti_fraude/*.xls

 TRANSFORM / CONSOLIDATE
  └─ src/consolidador.py  (idempotente — archivos_procesados)
       └─ src/clasificador.py  (tipo_gasto_auto via reglas_clasificacion)

         ↓  dual-write via database.py

 STORAGE
  └─ PostgreSQL postgres_datalive:5433   (Docker / producción)
               ventas.fecha   DATE
               gastos.fecha   DATE
               decomisos.fecha TEXT  ← aún no migrado

 VIEWS (PostgreSQL)
  ├─ v_ventas_enriquecidas   (ventas + tiendas + dim_fechas)
  ├─ v_gastos_clasificados   (gastos + reglas_clasificacion)
  ├─ v_kpis_diarios          (KPIs por fecha/sucursal)
  ├─ v_ventas_tiendas        (ventas + tiendas + gastos)
  └─ v_metabase_rentabilidad (depende de v_ventas_tiendas)

 BI / REPORTING
  ├─ Metabase  localhost:3000  (4 dashboards, 26+ cards)
  └─ Looker Studio  ← src/exporter_looker.py → looker_studio/*.csv
```

## 2. Inventario de Scripts ETL

  Script                                             Zona               Estado
  ────────────────────────────────────────────────── ────────────────── ────────────
  src/auditor.py                                     src/               ACTIVO
  src/clasificador.py                                src/               ACTIVO
  src/consolidador.py                                src/               ACTIVO
  src/descarga_historica.py                          src/               ACTIVO
  src/descargar_gastos_historicos.py                 src/               ACTIVO
  src/exporter_looker.py                             src/               ACTIVO
  src/main.py                                        src/               ACTIVO
  src/radiografia_gastos.py                          src/               SIN REFERENCIA
  src/scheduler.py                                   src/               ACTIVO
  src/upload_precios.py                              src/               SIN REFERENCIA
  agents/anti_fraude_agent.py                        agents/            SIN REFERENCIA
  agents/auth_agent.py                               agents/            SIN REFERENCIA
  agents/comprobantes_agent.py                       agents/            SIN REFERENCIA
  agents/orchestrator.py                             agents/            SIN REFERENCIA
  agents/pedidos_fabrica_agent.py                    agents/            SIN REFERENCIA
  agents/report_agent.py                             agents/            ACTIVO
  agents/retry_agent.py                              agents/            ACTIVO
  core/browser.py                                    core/              ACTIVO
  core/exceptions.py                                 core/              ACTIVO
  core/logger.py                                     core/              ACTIVO
  metabase_tools/add_stock_card_to_dash77.py         metabase_tools/    SIN REFERENCIA
  metabase_tools/apply_ux_repairs.py                 metabase_tools/    SIN REFERENCIA
  metabase_tools/archive_all.py                      metabase_tools/    ACTIVO
  metabase_tools/arreglar_filtros.py                 metabase_tools/    SIN REFERENCIA
  metabase_tools/build_forensic_dashboard.py         metabase_tools/    ACTIVO
  metabase_tools/card_dimension_fix.py               metabase_tools/    SIN REFERENCIA
  metabase_tools/card_sql_fix.py                     metabase_tools/    SIN REFERENCIA
  metabase_tools/clean_data_model.py                 metabase_tools/    ACTIVO
  metabase_tools/configurar_click_behavior.py        metabase_tools/    SIN REFERENCIA
  metabase_tools/crear_grafico_gastos.py             metabase_tools/    SIN REFERENCIA
  metabase_tools/create_executive_dashboard.py       metabase_tools/    SIN REFERENCIA
  metabase_tools/create_new_cards.py                 metabase_tools/    SIN REFERENCIA
  metabase_tools/dashboard_param_fix.py              metabase_tools/    SIN REFERENCIA
  metabase_tools/dimension_mapping_fix.py            metabase_tools/    SIN REFERENCIA
  metabase_tools/dropdown_nuclear_fix.py             metabase_tools/    SIN REFERENCIA
  metabase_tools/executive_redesign.py               metabase_tools/    SIN REFERENCIA
  metabase_tools/expenses_center.py                  metabase_tools/    SIN REFERENCIA
  metabase_tools/final_metabase_fix.py               metabase_tools/    SIN REFERENCIA
  metabase_tools/final_metabase_fix_v2.py            metabase_tools/    SIN REFERENCIA
  metabase_tools/final_metabase_fix_v3.py            metabase_tools/    SIN REFERENCIA
  metabase_tools/final_metabase_fix_v4.py            metabase_tools/    SIN REFERENCIA
  metabase_tools/fix_card86_and_dashboards.py        metabase_tools/    SIN REFERENCIA
  metabase_tools/fix_dashboard77.py                  metabase_tools/    SIN REFERENCIA
  metabase_tools/fix_forensic_charts.py              metabase_tools/    ACTIVO
  metabase_tools/fix_locale.py                       metabase_tools/    SIN REFERENCIA
  metabase_tools/fix_metabase_reports.py             metabase_tools/    ACTIVO
  metabase_tools/materialize_bi_views.py             metabase_tools/    SIN REFERENCIA
  metabase_tools/metabase_audit_agent.py             metabase_tools/    SIN REFERENCIA
  metabase_tools/metabase_db_manager.py              metabase_tools/    ACTIVO
  metabase_tools/metabase_ux_fix.py                  metabase_tools/    SIN REFERENCIA
  metabase_tools/reorganizar_metabase.py             metabase_tools/    SIN REFERENCIA
  metabase_tools/reparar_filtros_consolidados.py     metabase_tools/    SIN REFERENCIA
  metabase_tools/scratch_dump_237.py                 metabase_tools/    SIN REFERENCIA
  metabase_tools/scratch_inspect.py                  metabase_tools/    SIN REFERENCIA
  metabase_tools/scratch_inspect_239.py              metabase_tools/    SIN REFERENCIA
  metabase_tools/scratch_inspect_cards.py            metabase_tools/    SIN REFERENCIA
  metabase_tools/scratch_inspect_mappings.py         metabase_tools/    SIN REFERENCIA
  metabase_tools/store_360_upgrade.py                metabase_tools/    SIN REFERENCIA
  metabase_tools/upgrade_metabase_ui.py              metabase_tools/    SIN REFERENCIA
  metabase_tools/upgrade_navigation.py               metabase_tools/    SIN REFERENCIA
  db/fix_db_fechas.py                                db/                ACTIVO
  db/migrar_datos.py                                 db/                SIN REFERENCIA
  dashboard/app.py                                   dashboard/         ACTIVO
  alerts.py                                          root               SIN REFERENCIA
  audit_pipeline.py                                  root               ACTIVO
  backfill_gastos_mayo.py                            root               SIN REFERENCIA
  cargar_clasificacion_niif_excel.py                 root               SIN REFERENCIA
  clean_taxonomy.py                                  root               SIN REFERENCIA
  config.py                                          root               ACTIVO
  database.py                                        root               ACTIVO
  debug_gastos_tiendas.py                            root               SIN REFERENCIA
  smoke_test.py                                      root               ACTIVO
  test_ssh.py                                        root               SIN REFERENCIA
  validate_daily_load.py                             root               ACTIVO

  Directorio archive/ (obsoletos documentados):
    archive/cleanup_duplicates.py                           OBSOLETO
    archive/reparador.py                                    OBSOLETO
    archive/scratch/analyze_dashboards.py                   OBSOLETO
    archive/scratch/check_metabase_content.py               OBSOLETO
    archive/scratch/check_metabase_status.py                OBSOLETO
    archive/scratch/cleanup_gastos_v2.py                    OBSOLETO
    archive/scratch/compare_stores.py                       OBSOLETO
    archive/scratch/consolidar_manuales.py                  OBSOLETO
    archive/scratch/count_stores.py                         OBSOLETO
    archive/scratch/create_metabase_dashboard.py            OBSOLETO
    archive/scratch/crossfilter_test.py                     OBSOLETO
    archive/scratch/db_analyzer.py                          OBSOLETO
    archive/scratch/fix_metabase_source.py                  OBSOLETO
    archive/scratch/inspect_manual_gastos.py                OBSOLETO
    archive/scratch/metabase_fase1.py                       OBSOLETO
    archive/scratch/metabase_fase4.py                       OBSOLETO
    archive/scratch/set_theme.py                            OBSOLETO
    archive/scratch/test_gastos_ajax.py                     OBSOLETO
    archive/scratch/test_parser.py                          OBSOLETO
    archive/scratch/theme_screenshots.py                    OBSOLETO
    archive/test_postgres.py                                OBSOLETO

  Directorio scratch/ (18 scripts): temporales/experimentales

## 3. Estado de Conectividad

  ### Contenedores Docker
  [WARN]  postgres_datalive              PostgreSQL :5433          → not_found
  [WARN]  scraper_datalive               Scraper Python            → not_found
  [WARN]  metabase_datalive              Metabase :3000            → not_found

  ### PostgreSQL (via docker exec)
  [FAIL] No se pudo conectar a PostgreSQL: Cannot connect to the Docker daemon at unix:///Users/david.jok/.docker/run/docker.sock. Is the docker daemon running?

## 4. Cobertura de Datos — Últimos 30 Días

  Rango: 2026-05-04 → 2026-06-03  (26 días hábiles estimados)

  Tabla                      Días con datos   % cobertura     Última fecha
  ───────────────────────── ───────────────  ────────────  ───────────────
  ventas                                  0          0.0%  ERROR(Cannot connect to the Docker daemon at unix:///Users/david.jok/.docker/run/docker.sock. Is the docker daemon running?) ← WARNING
  gastos                                  0          0.0%  ERROR(Cannot connect to the Docker daemon at unix:///Users/david.jok/.docker/run/docker.sock. Is the docker daemon running?) ← WARNING
  ventas_producto                         0          0.0%  ERROR(Cannot connect to the Docker daemon at unix:///Users/david.jok/.docker/run/docker.sock. Is the docker daemon running?) ← WARNING

  Tiendas en master: ERROR(Cannot connect to the Docker daemon at unix:///Users/david.jok/.docker/run/docker.sock. Is the docker daemon running?)   Sucursales con ventas (30d): ERROR(Cannot connect to the Docker daemon at unix:///Users/david.jok/.docker/run/docker.sock. Is the docker daemon running?)

## 5. Análisis de Doble Escritura (database.py)

  Funciones de dual-write detectadas: 3
    - ejecutar_lote_pg()
    - ejecutar_doble_escritura_lote()
    - ejecutar_doble_escritura()

  Comportamiento PostgreSQL:
    [OK]   PostgreSQL es NO-BLOQUEANTE — fallo en PG no interrumpe el pipeline
           SQLite se escribe primero y es la fuente de verdad local

  Puntos de escritura dual identificados:

  Configuración de conexión:
    Nota: credenciales NO en .env — valores hardcoded en database.py como defaults

## 6. Estado de Logs (últimas 24h)

  ### scraper.log
    Tamaño: 1486.2 KB   Última modificación: 2026-05-30 00:43:47
    Niveles (últimas 200 líneas): CRITICAL=0, ERROR=1, WARNING=32, INFO=74
    Últimos errores:
      → 2026-05-30 00:43:47,236 - PedidosFabricaSidebarMain - ERROR - Error crítico en ejecución de pedidos_fabrica_si
    Últimos warnings (3 de 32):
      → 2026-05-30 00:30:39,179 - PedidosFabricaSidebar - WARNING - Mensaje en tabla: Seleccione una fecha!
      → 2026-05-30 00:30:49,204 - PedidosFabricaSidebar - WARNING - No hay datos disponibles para exportar (se detectó
      → 2026-05-30 00:31:27,954 - AuthAgent - WARNING -    Modal no apareció o ya estaba cerrado: Page.wait_for_select

  ### scheduler.log
    Tamaño: 3.2 KB   Última modificación: 2026-05-25 08:47:44
    Niveles (últimas 200 líneas): CRITICAL=0, ERROR=4, WARNING=0, INFO=23
    Runs de scraper detectados: 14   Exitosos: 4
    Últimos errores:
      → 2026-05-11 14:47:45,572 - ERROR - Error output: Traceback (most recent call last):
      → 2026-05-25 08:47:44,139 - ERROR - ❌ Scraper failed with return code 1
      → 2026-05-25 08:47:44,141 - ERROR - Error output: /app/agents/anti_fraude_agent.py:734: SyntaxWarning: invalid e
    [RISK] ModuleNotFoundError detectado: 'pandas' — verificar requirements.txt en Docker

## 7. Resumen de Riesgos Activos

  [MEDIUM] ventas_producto: solo 0 filas (esperado: miles)
  [INFO]   decomisos.fecha y ingresos_mercaderia.fecha siguen en TEXT DDMMYYYY (no migradas)
  [INFO]   Metabase Card 86: usa sintaxis SQLite date('now') — retorna 0 filas en PostgreSQL
  [INFO]   Metabase Card 96: ingresos_mercaderia tiene 0 rows — unidades_ingresadas = 0

──────────────────────────────────────────────────────────────────────
Auditoría completada: 2026-06-03 08:13:56