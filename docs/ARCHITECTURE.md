# ARCHITECTURE.md — AuditFlow Platform

> Referencia arquitectónica central. Mantener sincronizado con cambios reales al sistema.
> Última actualización: 2026-05-12

---

## 1. Visión General

AuditFlow es una plataforma de control operativo y auditoría continua para cadenas retail multi-sucursal. Extrae datos sin API oficial (web scraping con Playwright), los transforma, los almacena en PostgreSQL y los expone vía Metabase y Streamlit.

**Capacidades actuales:**
- 48 sucursales monitoreadas diariamente
- 6 tipos de reporte (ventas, comandas, gastos, decomisos, ingresos, productos_beta)
- Dual-write SQLite (legacy) + PostgreSQL (producción)
- Detección de anomalías y fraude operativo
- Dashboards ejecutivos en Metabase

---

## 2. Capas del Sistema

```
┌─────────────────────────────────────────────────────────────────┐
│  CAPA 5: PRESENTACIÓN                                           │
│  Metabase (localhost:3000)     Streamlit (dashboard/app.py)     │
│  4 dashboards, 26+ cards       Panel local / debug              │
└────────────────────────┬────────────────────────────────────────┘
                         │ SQL nativo
┌────────────────────────▼────────────────────────────────────────┐
│  CAPA 4: SEMÁNTICA (Vistas curadas)                             │
│  v_ventas_tiendas              v_metabase_rentabilidad          │
│  v_gastos_clasificados         v_kpis_diarios                   │
│  v_ventas_enriquecidas                                          │
└────────────────────────┬────────────────────────────────────────┘
                         │ JOIN
┌────────────────────────▼────────────────────────────────────────┐
│  CAPA 3: ALMACENAMIENTO                                         │
│  PostgreSQL (Docker, puerto 5433)    SQLite datalive.db (legacy)│
│  Tablas: ventas, gastos, comandas,   Mismo schema, fechas TEXT  │
│  decomisos, ingresos, tiendas,       DDMMYYYY                   │
│  dim_fechas, reglas_clasificacion                               │
└────────────────────────┬────────────────────────────────────────┘
                         │ dual-write
┌────────────────────────▼────────────────────────────────────────┐
│  CAPA 2: TRANSFORMACIÓN (ETL)                                   │
│  consolidador.py → database.py                                  │
│  clasificador.py (tipo_gasto_auto)                              │
│  auditor.py (anomaly detection)                                 │
│  validate_daily_load.py (validación post-carga) [en desarrollo] │
│  audit_pipeline.py (auditoría completa del pipeline) [en desa.] │
└────────────────────────┬────────────────────────────────────────┘
                         │ .xlsx / .xls
┌────────────────────────▼────────────────────────────────────────┐
│  CAPA 1: EXTRACCIÓN (Scraping)                                  │
│  main.py → Orchestrator                                         │
│  ├── AuthAgent (Playwright login)                               │
│  ├── ReportAgent (AJAX + browser fallback)                      │
│  ├── ComprobantesAgent (per-sucursal)                           │
│  └── AntiFraudeAgent (6 reportes)                              │
└─────────────────────────────────────────────────────────────────┘
```

---

## 3. Flujo de Datos Principal

```
Portal Datalive (web)
        │
        │ Playwright (headless) — agents/
        ▼
  ./descargas/*.xlsx          ./descargas/anti_fraude/*.xls (HTML)
        │
        │ run_daily_pipeline.sh  [en desarrollo]
        │ └── src/main.py  →  src/consolidador.py
        ▼
  Limpieza + deduplicación + normalización (database.py)
        │
        ├─────────────────────────────────────────┐
        ▼                                         ▼
  SQLite datalive.db                    PostgreSQL datalive
  (legacy / dev local)                  (producción)
  fechas: TEXT DDMMYYYY                 ventas/gastos/ventas_producto: DATE
                                        decomisos/ingresos_mercaderia: TEXT DDMMYYYY
                                                  │
                                   ┌──────────────┴───────────────┐
                                   ▼                              ▼
                                Vistas                        Metabase
                         v_gastos_clasificados              4 dashboards
                         v_ventas_enriquecidas              26+ cards
                         v_kpis_diarios
                         v_ventas_tiendas
                         v_metabase_rentabilidad
                                   │
                        validate_daily_load.py  [en desarrollo]
```

**Wrapper del pipeline diario** (`run_daily_pipeline.sh` — en desarrollo): ejecuta en orden:
`main.py → consolidador.py → clasificador.py --todos → validate_daily_load.py`

---

## 4. Componentes Clave

### 4.1 Agentes de Scraping (`agents/`)

| Agente | Estrategia | Output |
|--------|-----------|--------|
| `AuthAgent` | Playwright login, dismissal de modales | Sesión activa |
| `ReportAgent` | AJAX primero → browser fallback | `DDMMYYYY_Ventas_*.xlsx` |
| `ComprobantesAgent` | Navegación por sucursal | `DDMMYYYY_SUCURSAL.xlsx` |
| `AntiFraudeAgent` | Selección de filtros, descarga XLS | `anti_fraude/*.xls` |
| `RetryAgent` | Cola persistente + backoff exponencial | Reintentos automáticos |

### 4.2 Pipeline ETL (`src/`)

| Módulo | Responsabilidad |
|--------|----------------|
| `main.py` | Orquestador principal — invoca agentes y consolidador |
| `consolidador.py` | Parse Excel → dedup → dual-write (idempotente) |
| `database.py` | Abstracción dual-write SQLite + PostgreSQL |
| `clasificador.py` | Clasificación automática de gastos (`tipo_gasto_auto`) |
| `auditor.py` | Detección de anomalías y gaps de cobertura |
| `scheduler.py` | Cron interno del container Docker (06:00 Madrid) |
| `descarga_historica.py` | Backfill histórico de todos los tipos de reporte |
| `descargar_gastos_historicos.py` | Backfill solo reportes de gastos |
| `exporter_looker.py` | Export CSV para Looker Studio |
| `radiografia_gastos.py` | Análisis ad-hoc de distribución de gastos |
| `validate_daily_load.py` | Validación post-carga (en desarrollo) |
| `audit_pipeline.py` | Auditoría completa del pipeline (en desarrollo) |

**Scripts de operación** (en desarrollo, ubicación prevista en raíz del proyecto):

| Script | Descripción |
|--------|-------------|
| `run_daily_pipeline.sh` | Wrapper bash del pipeline completo diario |

### 4.3 Capa Semántica (PostgreSQL)

SQL fuente en `sql/views/`.

| Vista | Propósito | Tablas base | SQL |
|-------|-----------|-------------|-----|
| `v_ventas_tiendas` | JOIN ventas + tiendas + gastos; fuente principal para Metabase | ventas, tiendas, gastos | `init.sql` |
| `v_metabase_rentabilidad` | KPIs de rentabilidad por sucursal | v_ventas_tiendas | `init.sql` |
| `v_gastos_clasificados` | Gastos con clasificacion `tipo_gasto_auto` aplicada | gastos, reglas_clasificacion | `sql/views/v_gastos_clasificados.sql` |
| `v_ventas_enriquecidas` | Ventas con metadata de tienda y dimensiones de fecha | ventas, tiendas, dim_fechas | `sql/views/v_ventas_enriquecidas.sql` |
| `v_kpis_diarios` | KPIs agregados por día: ventas, gastos, registros | ventas, gastos, dim_fechas | `sql/views/v_kpis_diarios.sql` |

**Dependencia crítica:** `v_metabase_rentabilidad` depende de `v_ventas_tiendas`. Si alguna se borra, ambas deben recrearse juntas desde `init.sql`.

### 4.4 Metabase

| Dashboard | ID | Audiencia |
|-----------|-----|-----------|
| Anti-Fraude — Centro de Control | 3 | Auditoría / Finanzas |
| Detalle por Sucursal | 4 | Supervisores |
| Ventas por Producto — Control de Stock | 36 | Operaciones |
| Datalive - Ventas y Gastos | 37 | Debug / Raw |

---

## 5. Decisiones Arquitectónicas

### Por qué dual-write
SQLite sirve de fallback local y para desarrollo offline. PostgreSQL es el sistema de record para Metabase. La dualidad permite migrar gradualmente sin downtime.

### Por qué no usar la API oficial
Datalive no expone API pública. El scraping con Playwright es la única vía. La estrategia AJAX-first minimiza el uso del browser cuando los endpoints PHP son estables.

### Por qué `urllib` en metabase_tools
macOS tiene restricciones TCC que hacen que `requests` (C-extension) cuelgue. `urllib.request` de stdlib funciona sin restricciones. Esta restricción aplica también a `psycopg2`: **nunca llamar psycopg2 directamente en macOS**; usar siempre `docker exec -i postgres_datalive psql ...`.

### Por qué no `networkidle` en Playwright
El portal Datalive tiene polling continuo. `networkidle` nunca se dispara. Se usan selectores y timeouts explícitos.

### Estado de migración de fechas por tabla

| Tabla | DB | Tipo de `fecha` | Formato |
|-------|----|-----------------|---------|
| `ventas` | PostgreSQL | DATE | Nativo |
| `gastos` | PostgreSQL | DATE | Nativo |
| `ventas_producto` | PostgreSQL | DATE | Nativo |
| `dim_fechas.fecha_iso` | PostgreSQL | DATE | Nativo |
| `dim_fechas.fecha_ddmmyyyy` | PostgreSQL | TEXT (PK) | DDMMYYYY |
| `decomisos` | PostgreSQL | TEXT | DDMMYYYY — no migrada |
| `ingresos_mercaderia` | PostgreSQL | TEXT | DDMMYYYY — no migrada |
| Todas las tablas | SQLite | TEXT | DDMMYYYY (excepto `ventas_producto.fecha`: YYYYMMDD) |

**Regla de JOIN con `dim_fechas`:**
- Tablas migradas: `JOIN dim_fechas df ON df.fecha_iso = tabla.fecha` (DATE = DATE)
- Tablas no migradas: `JOIN dim_fechas df ON df.fecha_ddmmyyyy = tabla.fecha` (TEXT = TEXT)

---

## 6. Restricciones Conocidas

- `decomisos.fecha` y `ingresos_mercaderia.fecha` son TEXT DDMMYYYY en PostgreSQL (no migradas a DATE)
- CTEs con template-tags no funcionan en Metabase v0.60
- `requests` no puede usarse en metabase_tools en macOS (TCC); usar `urllib.request`
- `psycopg2` no puede usarse directamente en macOS (TCC); usar `docker exec -i postgres_datalive psql ...`
- Los `.xls` de `anti_fraude/` son HTML disfrazados — leer con `pd.read_html(..., flavor="lxml")`
- `ventas.cod_caja` es NULL en el 100% de los registros (el scraper descarga totales por sucursal/día, no por caja)
- `ventas.total_gastos` = 0 para todos los registros (no lo puebla el scraper); usar tabla `gastos` para ratios
- `decomisos` e `ingresos_mercaderia` tienen 0 filas en PostgreSQL a fecha 2026-05-12

---

## 7. Ver También

- [DATA_MODEL.md](DATA_MODEL.md) — schema completo de tablas
- [BI_STRATEGY.md](BI_STRATEGY.md) — estrategia de datasets y KPIs
- [ROADMAP.md](ROADMAP.md) — evolución planificada
- [../architecture/SAAS_EVOLUTION.md](../architecture/SAAS_EVOLUTION.md) — plan multi-tenant
