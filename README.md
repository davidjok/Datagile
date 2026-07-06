# AuditFlow — Plataforma de Control Operativo Multi-Sucursal

> Sistema de scraping, auditoría y BI para cadenas retail.
> 48 sucursales | PostgreSQL + Metabase | Docker | Python + Playwright

---

## ¿Qué hace este sistema?

1. **Extrae** datos diariamente del portal web Datalive (sin API oficial) usando Playwright
2. **Transforma** y carga en PostgreSQL con deduplicación y clasificación automática de gastos
3. **Analiza** anomalías, fraude operativo y performance de sucursales
4. **Presenta** en dashboards ejecutivos de Metabase accesibles al equipo

---

## Inicio Rápido

```bash
# Setup (primera vez)
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
playwright install chromium

# Levantar stack Docker
docker-compose up -d

# Ejecutar pipeline completo
python src/main.py

# Dashboard local
streamlit run dashboard/app.py
```

---

## Comandos Principales

```bash
# Pipeline de scraping
python src/main.py                  # todos los reportes
python src/main.py reportes         # ventas, comandas, ajustes
python src/main.py comprobantes     # comprobantes por sucursal
python src/main.py antifraud        # 6 reportes anti-fraude
python src/main.py retry            # reintentar fallos

# ETL y mantenimiento
python src/consolidador.py          # consolidar archivos -> DB
python src/auditor.py               # detectar anomalias
python src/clasificador.py --stats  # cobertura de clasificacion
python src/clasificador.py --todos  # clasificar gastos nuevos

# Backfill historico
python src/descarga_historica.py    # ultimos 90 dias (todos los reportes)

# Metabase API
python3 metabase_tools/fix_metabase_reports.py  # reparar cards/dashboards

# PostgreSQL directo
docker exec -i postgres_datalive psql -U postgres -d datalive
```

---

## Arquitectura (resumen)

```
Portal Datalive (web scraping con Playwright)
        |
./descargas/*.xlsx  +  ./descargas/anti_fraude/*.xls
        |
consolidador.py -> database.py (dual-write)
        |
SQLite datalive.db        PostgreSQL datalive (Docker:5433)
(backup/legacy)           (produccion / fuente de verdad)
                                    |
                          Capa semantica (vistas SQL)
                                    |
                    Metabase :3000      Streamlit dashboard
```

Ver [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) para el diagrama completo por capas.

---

## Estructura del Proyecto

```
scraper_datalive/
├── src/                    Pipeline ETL y scraping
│   ├── main.py             Orchestrador diario
│   ├── consolidador.py     Ingesta Excel -> DB
│   ├── auditor.py          Deteccion de anomalias
│   ├── clasificador.py     Clasificacion de gastos
│   └── scheduler.py        Scheduler Docker (06:00 Madrid)
├── agents/                 Agentes de scraping especializados
│   ├── auth_agent.py       Login Playwright
│   ├── report_agent.py     Ventas/Comandas (AJAX + fallback)
│   ├── anti_fraude_agent.py  6 reportes anti-fraude
│   ├── comprobantes_agent.py Por sucursal
│   └── retry_agent.py      Cola de reintentos
├── core/                   Nucleo: browser, logger, exceptions
├── db/                     Schema SQL y migraciones
│   ├── init.sql            DDL de referencia
│   └── fix_db_fechas.py    Regenerar dim_fechas
├── sql/                    SQL curado
│   ├── views/              Vistas semanticas (CAPA 1 y 2)
│   ├── indexes/            Indices de performance
│   └── migrations/         Migraciones atomicas
├── metabase_tools/         Mantenimiento de Metabase via API
├── dashboard/              Streamlit (app.py)
├── docs/                   Documentacion tecnica
├── architecture/           Diagramas y planes de evolucion
├── .claude/                Subagentes y skills de Claude Code
│   ├── agents/             6 subagentes especializados
│   └── skills/             Skills reutilizables
├── config.py               Configuracion central
├── database.py             Abstraccion dual-write
├── CLAUDE.md               Instrucciones para Claude Code
└── .env                    Credenciales (no commitear)
```

---

## Documentacion

### Referencia Tecnica
| Doc | Contenido |
|-----|-----------|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Arquitectura por capas, componentes |
| [docs/DATA_MODEL.md](docs/DATA_MODEL.md) | Schema completo de PostgreSQL |
| [docs/DATASET_CATALOG.md](docs/DATASET_CATALOG.md) | Que datos existen y como usarlos |
| [docs/BUSINESS_RULES.md](docs/BUSINESS_RULES.md) | Reglas de negocio (no romper) |

### Guias de Desarrollo
| Doc | Contenido |
|-----|-----------|
| [docs/BI_STRATEGY.md](docs/BI_STRATEGY.md) | KPIs, datasets curados, visualizaciones |
| [docs/METABASE_GUIDELINES.md](docs/METABASE_GUIDELINES.md) | API, gotchas, naming |
| [docs/PERFORMANCE_GUIDE.md](docs/PERFORMANCE_GUIDE.md) | Indices, EXPLAIN, materializacion |
| [docs/NAMING_CONVENTIONS.md](docs/NAMING_CONVENTIONS.md) | Estandares de codigo |
| [docs/AI_WORKFLOW.md](docs/AI_WORKFLOW.md) | Protocolo Claude Code |

### Operaciones
| Doc | Contenido |
|-----|-----------|
| [docs/OPERATIONS_PLAYBOOK.md](docs/OPERATIONS_PLAYBOOK.md) | Playbooks paso a paso |
| [docs/DEBUGGING_GUIDE.md](docs/DEBUGGING_GUIDE.md) | Diagnostico y solucion de problemas |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Plan de evolucion |

### Arquitectura Futura
| Doc | Contenido |
|-----|-----------|
| [architecture/DATA_FLOW.md](architecture/DATA_FLOW.md) | Flujo de datos end-to-end |
| [architecture/SAAS_EVOLUTION.md](architecture/SAAS_EVOLUTION.md) | Plan multi-tenant |

---

## Subagentes Claude Code (.claude/agents/)

| Agente | Usar para |
|--------|-----------|
| `agente_sql_architect` | Vistas, migraciones, indices PostgreSQL |
| `agente_metabase_designer` | Cards, dashboards, filtros |
| `agente_data_quality` | Auditoria de cobertura y anomalias |
| `agente_performance` | EXPLAIN ANALYZE, tuning |
| `agente_documentation` | Mantener docs sincronizados |
| `agente_saas_strategy` | Arquitectura multi-tenant |

---

## Metabase

- URL: `http://localhost:3000`
- Dashboards: Anti-Fraude (id:3), Por Sucursal (id:4), Stock (id:36), Debug (id:37)
- Credenciales: ver `.env`

---

## Variables de Entorno

```bash
# .env (completar antes de ejecutar)
DATALIVE_URL=
DATALIVE_USER=
DATALIVE_PASS=
METABASE_URL=http://localhost:3000
METABASE_USER=
METABASE_PASS=
```

PostgreSQL: host=localhost, port=5433, db=datalive, user=postgres (defaults en database.py, sin .env)
