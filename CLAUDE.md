# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
# Setup (first time)
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
playwright install chromium

# Run the full pipeline (scrape + consolidate to PostgreSQL)
python src/main.py                  # todos los módulos (incluye pedidos_fabrica via agent)
python src/main.py reportes         # solo ventas/decomisos/ajustes
python src/main.py comprobantes     # solo comprobantes por sucursal
python src/main.py antifraud        # 6 reportes anti-fraude
python src/main.py pedidos          # solo pedidos a fábrica (via PedidosFabricaAgent)
python src/main.py retry            # reintentar scratch/retry_queue.json (via RetryAgent)
python scripts/pedidos_fabrica_sidebar.py   # descarga independiente via navegación sidebar

# Full daily pipeline (wrapper: scrape → clasificar → validar → pedidos_fabrica)
./run_daily_pipeline.sh                          # fecha = ayer
FECHA_OBJETIVO=2026-05-10 ./run_daily_pipeline.sh  # fecha manual
# Exit codes: 0=OK, 1=WARNING, 2=FAILED

# Pedidos a Fábrica standalone pipeline (via sidebar script)
./run_pedidos_fabrica.sh                          # fecha = ayer
FECHA_DESDE=01/03/2026 ./run_pedidos_fabrica.sh   # fecha manual (DD/MM/YYYY)

# Historical backfill (N days, scrape + DB in one run)
python src/descarga_historica.py            # default 90 días — all report types
python src/descargar_gastos_historicos.py   # only the anti-fraud gastos report

# Consolidate existing Excel files into DB without scraping
python src/consolidador.py

# Validate daily load integrity (PostgreSQL consistency check)
python validate_daily_load.py                      # fecha = ayer
python validate_daily_load.py --fecha 2026-05-10   # fecha manual

# Audit full pipeline health (read-only — outputs to docs/PIPELINE_AUDIT_LATEST.md)
python audit_pipeline.py
python audit_pipeline.py --no-md   # stdout only

# Audit missing days and log errors
python src/auditor.py

# Gastos endpoint diagnostics
python scripts/test_gastos_endpoint.py           # 3-strategy endpoint test (local)
python scripts/limpiar_gastos_procesados.py      # dry-run: cleanup archivos_procesados for empty AF gastos

# Clasificador automático de gastos
python src/clasificador.py --preview   # muestra cobertura sin modificar nada
python src/clasificador.py --todos     # clasifica filas nuevas (tipo_gasto_auto IS NULL)
python src/clasificador.py --reset     # borra tipo_gasto_auto y reclasifica todo desde cero
python src/clasificador.py --stats     # resumen de distribución actual

# Run the Streamlit dashboard locally
streamlit run dashboard/app.py

# Docker stack (PostgreSQL + Metabase + scraper)
docker-compose up -d                              # local dev
docker compose -f docker-compose.staging.yml up -d  # VPS production (Hostinger)
docker exec -i postgres_datalive psql -U postgres -d datalive   # direct DB access (local)
docker exec -i postgres_cluster psql -U auditflow_admin -d postgres_datalive  # direct DB (VPS)

# Metabase API maintenance (uses stdlib urllib — no requests needed)
python metabase_tools/fix_metabase_reports.py       # repair all cards + dashboards (canonical)
python metabase_tools/clean_data_model.py           # hide system/raw tables, rename Bi_ views
python metabase_tools/archive_all.py                # archive ALL dashboards + cards (nuclear reset)
python metabase_tools/build_forensic_dashboard.py   # build dashboard 77 "Centro de Auditoría"
python db/fix_db_fechas.py                          # populate dim_fechas 2025-2027 (psycopg2)

# Apply curated views to PostgreSQL (order matters — run in this sequence)
docker exec -i postgres_datalive psql -U postgres -d datalive < sql/views/v_ventas_enriquecidas.sql
docker exec -i postgres_datalive psql -U postgres -d datalive < sql/views/v_gastos_clasificados.sql
docker exec -i postgres_datalive psql -U postgres -d datalive < sql/views/v_kpis_diarios.sql
docker exec -i postgres_datalive psql -U postgres -d datalive < sql/views/v_anomalias_operativas.sql
docker exec -i postgres_datalive psql -U postgres -d datalive < sql/views/v_store_scoring.sql

# Refresh materialized view mv_kpis_diarios (run after daily pipeline, not before)
docker exec postgres_datalive psql -U postgres -d datalive -c "SELECT refresh_mv_kpis();"

# Export DB tables to CSV for Looker Studio (writes to ./looker_studio/)
python src/exporter_looker.py
```

## Architecture

The system is a **two-phase pipeline** with **single-write to PostgreSQL**:

Pipeline stage order in `run_daily_pipeline.sh`:
1. **Scraping** (via `src/main.py todos`): Sales/Expenses, Receipts, Anti-Fraud, Pedidos a Fábrica
2. **Retry** (via `RetryAgent`): replay failed scrapes
3. **Pedidos a Fábrica** (via `scripts/pedidos_fabrica_sidebar.py`): factory dispatch via sidebar navigation
4. **Clasificación** (via `src/clasificador.py`): auto-classify `gastos.tipo_gasto_auto`
5. **Validación** (via `validate_daily_load.py`): integrity checks
6. **Smoke Test** (via `smoke_test.py`): end-to-end data verification

```
run_daily_pipeline.sh  →  src/main.py  →  Orchestrator
                                              ├── AuthAgent              Playwright login + modal dismissal
                                              ├── ReportAgent            Consolidated reports (all sucursales in one AJAX call)
                                              ├── ComprobantesAgent      Per-sucursal sales receipts
                                              ├── AntiFraudeAgent        Stock/decomiso/ingreso fraud-detection reports
                                              └── PedidosFabricaAgent    Reporte Histórico Pedidos a Fábrica
                                                      ↓
                                              ./descargas/*.xlsx  (raw output)
                                                      ↓
                                              scripts/pedidos_fabrica_sidebar.py  (Stage 4: factory dispatch via sidebar)
                                                      ↓
                                               src/consolidador.py → database.py
                                                       └── PostgreSQL (Docker port 5433 → 5432)
                                                              ↓
                                               src/clasificador.py    (tipo_gasto_auto classification)
                                                              ↓
                                               validate_daily_load.py (integrity check)
                                                              ↓
                                     ┌─── Curated Views (3-layer) ──────────────────────────────┐
                                     │  sql/views/v_ventas_enriquecidas.sql  (Layer 1 — sales)   │
                                     │  sql/views/v_gastos_clasificados.sql  (Layer 1 — expenses)│
                                     │  sql/views/v_kpis_diarios.sql         (Layer 2 — KPIs)    │
                                     └──────────────────────────────────────────────────────────-┘
                                                              ↓
                                               Metabase (localhost:3000) → dashboard 77
                                               Streamlit dashboard/app.py
```

**ReportAgent has two strategies**, tried in order:
1. **AJAX direct** (`requests` + Playwright session cookies) — fast, all sucursales in one POST to `RP/*_datos.php`
2. **Browser fallback** (Playwright page interaction + network interception) — used when AJAX fails or endpoint is unconfirmed

**`database.py` — persistence layer**: Every insert from `consolidador.py` goes to PostgreSQL. Connection defaults: host=localhost, port=5433, db=datalive, user=postgres. The `.env` file does not define `DB_*` vars — the defaults in `database.py` are authoritative.

**`consolidador.py`** is idempotent: tracks processed files in `archivos_procesados` and skips re-imports. It writes directly to PostgreSQL using native `DATE` types (except for `decomisos` and `ingresos_mercaderia` which are still `TEXT`).

After consolidation, `auto_registrar_tiendas()` runs automatically to sync `ventas.sucursal` strings against `tiendas.nombre_datalive`. New stores get auto-inserted with `id_tienda = "AUTO-XXXX"`.

**File format split**: files in `./descargas/` root are real `.xlsx` (read via `openpyxl`). Files from the `anti_fraude/` subfolder are `.xls` that are actually HTML tables — read via `pd.read_html(..., flavor="lxml")` in `leer_html_xls()`.

**`core/` module:**
- `core/browser.py` — `BrowserSession`: thin Playwright wrapper; `start()` returns a `page`, `close()` tears down. Configured by `MODO_VISIBLE` and `TIMEOUT_MS`.
- `core/exceptions.py` — `ScraperError` → `AuthError`, `ReportError`. Catch `ScraperError` to handle both.
- `core/logger.py` — `get_logger(name)` returns a named `logging.Logger` writing to both `scraper.log` and stdout.

**`RetryAgent`** (`agents/retry_agent.py`): persists failed scrapes to `scratch/retry_queue.json`. `run_pending(orchestrator)` replays with exponential backoff (max 3 attempts, base 1s). Auth errors trigger re-login before retry. Called via `src/main.py retry`.

**`src/scheduler.py`** runs inside the `scraper_datalive` Docker container, calling `python src/main.py todos` every day at 06:00 (Madrid TZ set on server). Logs to `/app/logs/scheduler.log`.

## Directory Structure

```
sql/
  views/          # Source SQL for all curated PostgreSQL views (apply in order: v_ventas_enriquecidas → v_gastos_clasificados → v_kpis_diarios)
  migrations/     # Dated migration files (YYYYMMDD_ prefix) — apply once, never re-run
  indexes/        # Performance indexes (01_indices_criticos.sql)
  datasets/       # Dataset definitions for Metabase

db/
  init.sql        # Full PostgreSQL schema (authoritative — use this to recreate from scratch)
  fix_db_fechas.py # Populate dim_fechas 2025-2027

metabase_tools/   # Metabase API scripts (all use urllib.request — never requests)
  fix_metabase_reports.py       # CANONICAL: bulk repair all cards + dashboards
  clean_data_model.py           # Hide system/raw tables; rename Bi_ views to friendly names
  archive_all.py                # Archive all dashboards + cards (nuclear reset, nothing deleted)
  build_forensic_dashboard.py   # Build dashboard 77 "Centro de Auditoría" from scratch
  fix_forensic_charts.py        # Fix SQL casts, date defaults, and chart types on dashboard 77
  metabase_db_manager.py        # Low-level Metabase DB operations

docs/             # Auto-generated and maintained documentation (15+ files)
  PIPELINE_AUDIT_LATEST.md   # Updated by audit_pipeline.py

archive/          # Dead code — old scratch scripts moved here. Do not import or run.

deploy_patch.exp  # Deploy script: rsync → rebuild → restart scraper on VPS
                  # Contains password — do not commit to git

architecture/     # High-level design docs (DATA_FLOW.md, SAAS_EVOLUTION.md)
```

## Database: PostgreSQL (Docker `postgres_datalive`, port 5433)
Schema defined in `db/init.sql`. The following state exists:

| Table | `fecha` type | Format after migration |
|---|---|---|
| `ventas` | **DATE** | Native DATE |
| `gastos` | **DATE** | Native DATE |
| `ventas_producto` | **DATE** | Native DATE |
| `dim_fechas.fecha_iso` | **DATE** | Native DATE |
| `dim_fechas.fecha_ddmmyyyy` | TEXT (PK) | DDMMYYYY (still text) |
| `decomisos` | TEXT | DDMMYYYY — **not migrated yet** |
| `ingresos_mercaderia` | TEXT | DDMMYYYY — **not migrated yet** |

**`dim_fechas`** is a calendar dimension table populated for 2025–2027 (1,095 rows). All Metabase card JOINs use `JOIN dim_fechas df ON df.fecha_iso = g.fecha` (DATE = DATE). Repopulate with `db/fix_db_fechas.py`.

**`v_ventas_tiendas`** is a PostgreSQL VIEW (not materialized) joining `ventas` + `tiendas` + `gastos`. `v_metabase_rentabilidad` depends on it — if either is dropped, both must be recreated together from `db/init.sql`.

**Curated view layer** (defined in `sql/views/`, must be applied in dependency order):
- `v_ventas_enriquecidas` — Layer 1: enriched sales with store metadata and date dims. Note: `ventas.total_gastos` is always NULL (scraper doesn't populate it) — real expenses come from joining `gastos`.
- `v_gastos_clasificados` — Layer 1: expenses with classification, store metadata, date dims.
- `v_kpis_diarios` — Layer 2: consolidated KPIs per (fecha, sucursal). Requires both Layer 1 views. Note: `cajas_activas` was removed — `ventas.cod_caja` is always NULL.
- `v_anomalias_operativas` — Layer 2: anomaly detection per sucursal.
- `v_store_scoring` — Layer 2: health score + risk index per sucursal (7-day rolling).

**`mv_kpis_diarios`** is a **materialized view** (migration `20260513_fase2_materialized_kpis.sql`) that pre-computes `v_kpis_diarios`. Refresh with `SELECT refresh_mv_kpis()` after the daily pipeline. New Metabase cards should query `mv_kpis_diarios` instead of `v_kpis_diarios` for sub-second response.

**`Bi_*` tables** are materialized snapshots exposed to Metabase as the only visible "gold" layer. Metabase Data Model is configured so only these 5 are visible to end users:

| Bi_ table | Metabase display name | Source view |
|---|---|---|
| `bi_kpis_diarios` | KPIs Diarios por Sucursal | `mv_kpis_diarios` |
| `bi_ventas_enriquecidas` | Ventas con Detalle Completo | `v_ventas_enriquecidas` |
| `bi_gastos_clasificados` | Gastos por Categoría | `v_gastos_clasificados` |
| `bi_anomalias_operativas` | Alertas de Anomalías Operativas | `v_anomalias_operativas` |
| `bi_store_scoring` | Ranking de Sucursales | `v_store_scoring` |

All other tables (173 total) are hidden in Metabase Data Model via `clean_data_model.py`.

**DB tables** (full schema in `db/init.sql`):

| Table | Unique constraint | Notes |
|---|---|---|
| `pedidos_fabrica` | `(fecha_reporte, producto)` | Daily orders-to-factory summary report. Columns: fecha_reporte, producto, stock_actual, total_pedido, restante, hacer, prod_total |
| `pedidos_fabrica_detalle` | `(fecha_reporte, producto, sucursal)` | Store-specific detailed dispatches/orders to factory. Columns: id, fecha_reporte, producto, sucursal, cantidad, archivo_origen, fecha_carga |
| `modificaciones_stock` | `(fecha, sucursal, producto, tipo_ajuste, hora)` | Inventory adjustment/stock modification details. |
| `ventas` | `(fecha, sucursal, cod_caja)` | Main daily sales per cash register |
| `comandas` | `(fecha, sucursal, cod_comanda)` | Individual order lines |
| `gastos` | `(fecha, sucursal, descripcion, monto)` | Expenses. `tipo_gasto` = original from scraper (read-only). `tipo_gasto_auto` = auto-classified by `clasificador.py`. Use `COALESCE(tipo_gasto_auto, tipo_gasto, 'SIN CLASIFICAR')` in queries. |
| `ventas_producto` | `(fecha, sucursal, cod_caja, cod_producto)` | Daily sales by product/caja |
| `ingresos_mercaderia` | — | Inventory receive lines — currently 0 rows |
| `decomisos` | — | Waste/decomiso lines |
| `dim_fechas` | `fecha_ddmmyyyy` (PK) | Calendar dimension, populated 2025–2027 |
| `reglas_clasificacion` | `id` | Keyword→category rules for `clasificador.py`. Fields: keyword, categoria, prioridad (lower=first), activa |
| `tiendas` | `id_tienda` | Store master; auto-populated by `auto_registrar_tiendas()`. Models: FRANQUICIA, PROPIA, COFO, WAREHOUSE |
| `archivos_procesados` | `archivo` (PK) | Anti-duplicate tracker for consolidador |

## Key config knobs (`config.py`)

| Variable | Purpose |
|---|---|
| `MODO_VISIBLE` | `True` = headed browser, `False` = headless |
| `DIAS_ATRAS` | Days back to fetch (1 = yesterday) |
| `REPORTES_ACTIVOS_IDS` | Which report IDs to run (`"ventas"`, `"decomisos"`, `"ajustes"`) |
| `AF_REPORTES_ACTIVOS` | `None` = all 6 antifraud reports, or list of IDs |
| `COMPROBANTES_DIAS_ATRAS` | Receipt download window |
| `AF_DIAS_ATRAS` | Anti-fraud report lookback window |
| `ID_EMPRESA` | Fixed company ID sent to all PHP endpoints (`"189"`) |

## Environment variables (`.env`)

```
DATALIVE_URL=   # login page URL
DATALIVE_USER=
DATALIVE_PASS=
METABASE_URL=http://localhost:3000
METABASE_USER=
METABASE_PASS=
```

PostgreSQL credentials are **not** in `.env` — they live as defaults in `database.py`: host=localhost, port=5433, db=datalive, user=postgres.

## Metabase (localhost:3000, DB id=2 "Datalive")

**Active dashboards (primary):**

| Dashboard | id | Cards | Filters |
|---|---|---|---|
| Centro de Auditoría — AuditFlow | **77** | 190–197 | fecha_desde, fecha_hasta, provincia, modelo, sucursal |

Dashboard 77 has a 3-level forensic funnel: Modelo breakdown → Sucursal ranking → Ticket-level evidence. Click on a "Modelo" row sets the `modelo` filter; click on a "Sucursal" row sets the `sucursal` filter (crossfilter click behavior configured in dashcard `visualization_settings`).

**All previous dashboards (68, 71, 72, 3, 4, 36, 37) are archived** — recoverable via Metabase → `...` menu → Archivados. Nothing was deleted.

**Card naming conventions:** `[N1] Name` for Nivel 1 (executive KPIs), `[N2] Name` for Nivel 2 (ranking), `[N3] Name` for Nivel 3 (forensic evidence).

All cards use **MBQL v2 `stages` format** — read/write SQL via `dataset_query.stages[0].native` and template-tags via `dataset_query.stages[0].template-tags`.

**`metabase_tools/fix_metabase_reports.py`** is the canonical maintenance script for bulk card/dashboard repairs. It uses only stdlib (`urllib.request`) — do **not** rewrite it with `requests`, as `import requests` hangs on macOS in this environment due to TCC restrictions on network C-extensions. Run it directly with `python3 metabase_tools/fix_metabase_reports.py`.

**Template-tag rules:**
- `fecha_desde` / `fecha_hasta` must be `type: "date"` (not `"text"`) or date filters silently do nothing
- `sucursal` / `modelo` / `supervisor` / `provincia` are `type: "text"`
- Always use `[[AND fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}}]]` (optional block) instead of a bare `WHERE` — this allows cards to load with all data when no date is selected
- `ROUND(double_precision_expr, N)` fails in PostgreSQL — always cast first: `ROUND(expr::numeric, N)`
- Pass URL filters as: `?sucursal=Burzaco&fecha_desde=2026-04-01&modelo=FRANQUICIA`

**Metabase API gotchas:**
- Click behavior is in `dashcards[].visualization_settings` inside `PUT /api/dashboard/:id` — **not** in the card itself
- CTEs with template-tags don't work in Metabase v0.60 — rewrite as JOIN or correlated subquery
- When testing `POST /api/card/:id/query` directly, exclusion params use `type: "string/="` (not `"string/!="` — that causes 500); the SQL `!=` handles the exclusion
- `[[AND ...]]` optional blocks only work in the top-level WHERE; add them in each SELECT branch of a UNION ALL separately
- Use `{{tag}}` (double brace) not `{tag}` (single brace)
- **Dashboard parameter `id` fields must be real UUIDs** (`str(uuid.uuid4())`) — descriptive strings like `"p-fecha-desde"` cause the filter widget to not render in v0.60
- Cards created via API are normalized to `stages` format by v0.60 — read/write SQL and template-tags via `dataset_query.stages[0].native` and `dataset_query.stages[0].template-tags`
- When creating native SQL cards via `POST /api/card`, pass `"type": "native"` + `"native": {...}` in the body — Metabase normalizes to `stages` internally but creation still requires the legacy format

**Known data limitations (no son bugs de query):**
- `ventas.vtas_efectivo` y `ventas.vtas_online` son siempre 0 — el scraper descarga totales diarios, no el desglose por medio de pago. No construir gráficos de "Efectivo vs Digital" con estos campos.
- `bi_store_scoring` solo tiene datos del día más reciente (40 filas). JOINs con rangos históricos devuelven NULL en `health_score` y `status`. Usar `semaforo_gasto` de `bi_kpis_diarios` como alternativa.
- `ingresos_mercaderia` tiene 0 filas — cualquier card que la consulte mostrará vacío.

**Gastos "sin riesgo"** (excluir habitualmente del análisis anti-fraude):
- Sueldos (27.3%), Alquiler (15.4%), Pago Remito (10.3%), Motos (0.1%)
- Excluir esos tres → limpia el ~53% del gasto, el ratio refleja solo operativos variables

**Categorías de alto riesgo** (siempre retener): Varios (25%), Proveedores varios (15%), SIN TIPO (1.2%), Reparaciones y Mantenimiento (1.2%), Abonos profesionales (0.8%)

## File naming convention (`consolidador.py` regex matching)

- Root `./descargas/`: `DDMMYYYY_Ventas_por_periodo.xlsx`, `DDMMYYYY_Reporte_de_comandas.xlsx`, `DDMMYYYY_Gastos_por_periodo.xlsx`
- `anti_fraude/` subfolder: `DDMMYYYY_Reporte_decomisos_SUCURSAL.xlsx`, `DDMMYYYY_Gastos_por_periodo_SUCURSAL.xlsx`, `DDMMYYYY_Ingresos_de_mercaderia_SUCURSAL.xlsx`, `DDMMYYYY_Productos_Beta_SUCURSAL.xlsx`
- `comprobantes/` subfolder: `DDMMYYYY_SUCURSAL.xlsx`
- `stock_fabrica/` subfolder: `DDMMYYYY_pedidos_fabrica.xlsx` — export from "Reporte de Pedidos a Fábrica Histórico"

## Debugging

- Screenshots on error: `./debug_screenshots/`
- All agents log to `./scraper.log` via `core/logger.py`
- Pipeline health report: `python audit_pipeline.py` → writes `docs/PIPELINE_AUDIT_LATEST.md`
- Daily load validation: `python validate_daily_load.py` (exit 2 = critical failure)
- If an AJAX endpoint is "inferido" (⚠️ in config.py), the browser fallback logs the real intercepted URL — copy it back to `config.py`
- `networkidle` is intentionally avoided in `AuthAgent.login()` — the Datalive dashboard has continuous polling that prevents it from settling
- For PostgreSQL queries run `docker exec -i postgres_datalive psql -U postgres -d datalive` — direct `python3 -c "import psycopg2..."` may hang on macOS (TCC network restriction on C-extensions)

## ⚠️ Reglas para Claude Code — NO hacer

### Base de datos — PostgreSQL
- NO modificar el schema sin una migración explícita en una transacción atómica con guard de NULLs
- NO dropear `v_ventas_tiendas` o `v_metabase_rentabilidad` sin recrearlas en el mismo bloque — son dependientes
- NO asumir que `decomisos.fecha` o `ingresos_mercaderia.fecha` son DATE — siguen siendo TEXT DDMMYYYY en PostgreSQL
- NO usar `INSERT` directo en `ventas` — siempre pasar por `consolidador.py` (que llama a `database.py`)
- NO borrar `archivos_procesados` de la DB — es el mecanismo anti-duplicados del consolidador
- NO aplicar migrations de `sql/migrations/` más de una vez — tienen prefijo de fecha para indicar que son one-shot
- NO modificar `tipo_gasto` (campo original del scraper) — es read-only. La clasificación va en `tipo_gasto_auto`
- Para añadir o corregir reglas: INSERT/UPDATE en `reglas_clasificacion`, luego `python src/clasificador.py --reset`

### Vistas curadas y Bi_ tables
- NO referenciar `v_kpis_diarios` antes de que existan `v_ventas_enriquecidas` y `v_gastos_clasificados` (dependencia de layer)
- NO usar `ventas.total_gastos` — siempre es NULL. Los gastos reales viven en la tabla `gastos`
- NO usar `cajas_activas` en `v_kpis_diarios` — fue eliminada (cod_caja siempre NULL en producción)
- NO modificar visibilidad de tablas en Metabase manualmente — re-correr `clean_data_model.py` para sincronizar
- NO usar `vtas_efectivo` / `vtas_online` de `bi_kpis_diarios` para gráficos — siempre son 0
- NO hacer JOIN `bi_store_scoring` con rangos de fecha históricos — solo tiene datos del día actual

### Agentes y scraping
- NO hardcodear selectores CSS en los agentes — van en `config.py`
- NO quitar el fallback AJAX→Playwright de `report_agent.py` — es intencional
- NO usar `networkidle` en Playwright — el sitio tiene polling continuo
- NO cambiar nombres de sucursales en `config.py` sin actualizar `tiendas.nombre_datalive`

### Archivos descargados
- Los `.xls` de `anti_fraude/` son HTML disfrazados — NO leerlos con openpyxl
- La carpeta `./descargas/` es efímera — NO guardar nada permanente ahí
- Los scripts en `archive/` son código muerto — NO importar ni ejecutar

### Metabase API
- NO hacer PUT a `/api/card/:id` para cambiar click behavior — va en el dashcard dentro de `PUT /api/dashboard/:id`
- NO crear queries con CTEs en cards que tienen template-tags — Metabase v0.60 no filtra CTEs
- NO usar `date('now', ...)` en SQL de cards — es sintaxis SQLite. Usar `CURRENT_DATE - INTERVAL 'N days'`
- NO reescribir `metabase_tools/fix_metabase_reports.py` con `import requests` — usa `urllib.request` deliberadamente
- NO usar IDs descriptivos en dashboard `parameters[].id` — deben ser UUIDs válidos o los filtros no se renderizan
- NO referenciar `mv_kpis_diarios` sin haberla creado antes con la migración `20260513_fase2_materialized_kpis.sql`

## 📋 Deploy log
See `docs/DEPLOY_LOG.md` for deployment history.

### Deployment procedure
```bash
# Full deploy to VPS (rsync + rebuild + restart)
expect deploy_patch.exp

# Manual deploy steps:
# 1. rsync code to VPS
# 2. docker compose -f docker-compose.staging.yml build scraper
# 3. docker compose -f docker-compose.staging.yml up -d scraper
# 4. Verify: docker logs scraper_datalive --tail 20
```

### PostgreSQL — JOINs con dim_fechas
- Todos los JOINs de `ventas`/`gastos`/`ventas_producto` con `dim_fechas` usan `df.fecha_iso = tabla.fecha` (DATE = DATE)
- `decomisos` y `ingresos_mercaderia` siguen usando el join por `df.fecha_ddmmyyyy = tabla.fecha` (TEXT = TEXT) hasta que se migren

## 🔄 Protocolo antes de editar cualquier agente
1. Leer `config.py` completo para entender el contexto de sucursales y endpoints
2. Correr `python src/auditor.py` y guardar el output como baseline
3. Hacer el cambio
4. Correr `python src/main.py reportes` con `DIAS_ATRAS=1` para validar
5. Comparar output del auditor antes/después

## Reglas de manejo de secretos

- **Nunca escribir una password como argumento de comando, literal SQL ni `-e` de Docker.**
  Los argumentos de procesos son visibles en `ps`, logs de shell y transcripciones de sesión.

- **Generar secretos con `secrets.token_urlsafe()` dentro de un proceso Python; aplicarlos
  por query parametrizada (`%s` en psycopg2) o por stdin — nunca por interpolación de strings.**

  ```python
  # ✅ correcto
  new_pass = secrets.token_urlsafe(32)
  cur.execute("ALTER USER app_user WITH PASSWORD %s", (new_pass,))

  # ❌ nunca
  cur.execute(f"ALTER USER app_user WITH PASSWORD '{new_pass}'")
  ```

- **Verificar conectividad leyendo la credencial del `.env`, nunca escribiéndola en el
  comando.** El script lee `DB_PASS` del archivo; solo reporta "OK" o el tipo de error.

- **Guardar credenciales nuevas en un archivo temporal local que el humano mueve al gestor
  y borra. Nunca imprimir el valor en el chat ni en stderr.**
  El script emite `KEY=<valor>` a stdout; el invocador redirige con `>` a un archivo.
  Una vez guardada en el gestor: `rm -f <archivo>`.
