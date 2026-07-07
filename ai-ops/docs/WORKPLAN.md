# 📅 WORKPLAN — Plan Operativo por Días

> **Actualizado:** 2026-07-07 · **Fuente:** backlog de `FORENSIC_AUDIT.md` (Fase 7) + hallazgos LOG-001/LOG-002
> **Regla de asignación (Engineering OS):** Gemini = diseño, ADRs, SQL complejo, review · Claude Code = terminal, git, refactors, testing, scripts · Humano = decisiones de negocio, credenciales, deploys a producción

## ✅ Completado (no re-trabajar)

| Fecha | Ítem | Commit |
|---|---|---|
| 07-jul | SEC-001 parcial: archivos con credenciales eliminados + redacción en informe | `182cc67` |
| 07-jul | GOV-001: git init + remoto oficial github.com/davidjok/Datagile | `182cc67` |
| 07-jul | QA-001 parcial: 57 tests de parsers puros (`test_consolidador.py`) | `bd78138` |
| 07-jul | Engineering OS: ai-ops/, ruff, CHANGELOG, ADR-001, VALIDATION.md | `1d7b87c` |
| 07-jul | LOG-001 (139 NameError en logging) + LOG-002 (pérdida datos AF) | `fe70b4f` |

---

## Día 1 — Cierre del P0 residual (seguridad) 🔴

*El riesgo #1 sigue vivo: la clave filtrada aún es válida.*

| # | Tarea | Quién | Detalle |
|---|---|---|---|
| 1.1 | Rotar credencial `app_user` en VPS | **Humano** (asiste Claude Code) | `python3 scripts/rotate_db_pass.py > /tmp/rotacion.sql` → ALTER USER en psql → actualizar `.env`, `.env.staging`, env del contenedor, datasource Metabase → verificar consumidores → `rm /tmp/rotacion.sql` |
| 1.2 | Purgar papelera + historial de versiones de OneDrive (archivos scratch borrados) | **Humano** | onedrive.live.com → Papelera + versiones |
| 1.3 | `chmod 600 .env .env.staging .env.test` | **Claude Code** | 1 min (SEC-004) |
| 1.4 | Deploy del fix LOG-001/002 a staging → validar → VPS | **Claude Code** + humano | Protocolo: baseline `auditor.py` → `DIAS_ATRAS=1 main.py reportes` → comparar → deploy |
| 1.5 | Vigilar primer run nocturno post-fix | **Humano** | Esperado: MÁS archivos AF que antes (LOG-002 tragaba guardados) |

## Día 2 — Quick wins (deuda barata, riesgo casi nulo) 🟡

| # | Tarea | Quién | Detalle |
|---|---|---|---|
| 2.1 | DEP-001: completar `requirements.txt` (streamlit, plotly, sqlalchemy; evaluar quitar pydantic) | **Claude Code** | + prueba en venv limpio |
| 2.2 | DEAD-001/002: crear `archive/`, mover ~22 scripts one-off de raíz + limpiar `scratch/` | **Claude Code** | grep de referencias antes de mover cada uno |
| 2.3 | ETL-004: reemplazar los 5 `except:` desnudos de `consolidador.py` por excepciones tipadas | **Claude Code** | Protegido por los 57 tests |
| 2.4 | Ruff: aplicar los ~150 fixes automáticos seguros (imports sin uso, f-strings vacíos) | **Claude Code** | `ruff check --fix` + pytest + gate F821=0 |
| 2.5 | DOC-001: sincronizar CLAUDE.md con la realidad (6 drifts verificados) | **Claude Code** | deploy scripts, hora scheduler, multi-tenant, descargas/{tenant}, dashboard 78, archive/ |
| 2.6 | CFG-001: ¿decomisos/ajustes apagados a propósito? (`REPORTES_ACTIVOS_IDS=["ventas"]`) | **Humano decide**, Claude verifica datos | Si es accidental, hay series sin cargar desde entonces |

## Día 3 — Red de seguridad completa (QA-001 resto) 🟡

| # | Tarea | Quién | Detalle |
|---|---|---|---|
| 3.1 | Corpus de fixtures: 1-2 archivos reales por cada uno de los 15 parsers → `test/fixtures/` | **Claude Code** | Anonimizar si hace falta; conservar formato exacto (.xls = HTML) |
| 3.2 | Tests de caracterización por parser (conteo filas + suma montos) | **Claude Code** | Sin DB: parsers arman `datos` antes de `ejecutar_lote_pg` |
| 3.3 | Review de casos borde del corpus | **Gemini** | ¿Qué formatos rotos históricos faltan en el corpus? |

*Gate del día: `pytest test/` verde sin Docker levantado.*

## Día 4 — Diseño de integridad de datos (DB-001 + DB-002) 🔴

*Todo diseño, cero ejecución — el pipeline manda.*

| # | Tarea | Quién | Detalle |
|---|---|---|---|
| 4.1 | Queries de diagnóstico read-only: duplicados en `ventas`/`ventas_producto` con `cod_caja` NULL | **Claude Code** | Cuantificar impacto en `total_vtas` por mes |
| 4.2 | ADR-002: estrategia constraint `ventas` (PG15 `NULLS NOT DISTINCT` vs índice único parcial) | **Gemini** | Incluir compatibilidad con `ON CONFLICT` de `consolidador.py:312` |
| 4.3 | Cuantificar subregistro de gastos (Excel fuente vs filas DB, 1 mes muestral) | **Claude Code** | Mide el impacto real de DB-002 |
| 4.4 | ADR-003: clave natural de `gastos` (añadir `turno` vs contador de ocurrencia) | **Gemini** | Debe seguir bloqueando re-scrapes de la ventana AF de 7 días |
| 4.5 | Aprobación de ambos ADRs | **Humano** | Decisión de negocio: ¿qué se hace con duplicados históricos? |

## Día 5 — Ejecución de migraciones (DB-001 + DB-002) 🔴

| # | Tarea | Quién | Detalle |
|---|---|---|---|
| 5.1 | Migraciones datadas en `sql/migrations/` con sección de rollback + backup `pg_dump -t ventas -t gastos` | **Claude Code** | Según ADRs aprobados |
| 5.2 | Aplicar en local → staging → VPS (ventana fuera del scheduler 08:00) | **Claude Code** + humano | Dedupe ANTES del ALTER, en transacción con conteos de control |
| 5.3 | Validar cadena completa: `validate_daily_load.py` + baseline `SUM()` mensual + `refresh_mv_kpis()` + dashboards | **Claude Code** | Checklist VALIDATION.md completo |

## Día 6 — ETL-001: fin de los fallos silenciosos 🟠

| # | Tarea | Quién | Detalle |
|---|---|---|---|
| 6.1 | Diseño del contrato de observabilidad: contadores por archivo (leídas/insertadas/defaults), umbral de WARNING, propagación a exit code | **Gemini** | El pipeline shell ya tiene semántica 0/1/2 |
| 6.2 | Implementación + ETL-002 (`parse_date_to_iso` → None en vez de string crudo) | **Claude Code** | Actualizar los tests de caracterización marcados ⚠️ en el MISMO commit |
| 6.3 | Dry-run contra el histórico completo de `descargas/` | **Claude Code** | Mismos conteos de inserción que antes = no regresión |

## Día 7 — Endurecimiento + cierre de sprint 🟠

| # | Tarea | Quién | Detalle |
|---|---|---|---|
| 7.1 | SEC-002: `psycopg2.sql.Identifier` + allowlist de schema + sacar `CREATE SCHEMA` del camino de lectura | **Claude Code** (review **Gemini**) | Base del multi-tenant SaaS |
| 7.2 | SCR-003: `timeout=` en `subprocess.run` del scheduler (medir p99 en logs primero) | **Claude Code** | Un cuelgue = 1 noche, no una semana |
| 7.3 | Cuantificar pérdida histórica por LOG-002 (archivos AF "vacíos" vs post-fix) | **Claude Code** (subagente `agente_data_quality`) | Conecta con ETL-003; informa si hace falta backfill |
| 7.4 | Retro de sprint + actualizar este WORKPLAN y CHANGELOG | **Humano** + Claude Code | Marcar completados, replanificar semana 2 |

---

## Semana 2 — Backlog priorizado (planificar en la retro del Día 7)

| Prioridad | Ítem | Diseño | Ejecución |
|---|---|---|---|
| P3 | SCR-001/002: centralizar ~30 selectores CSS + 6 endpoints AF en `config.py` | Gemini | Claude Code (protocolo de agentes CLAUDE.md) |
| P3 | ETL-003: archivos vacíos re-parseados eternamente (decisión de diseño) | Gemini | Claude Code |
| P3 | Migrar `decomisos.fecha` / `ingresos_mercaderia.fecha` a DATE (ROADMAP 2.1 pendiente) | Gemini | Claude Code |
| P4 | DEP-002: actualizar `requests` 2.31→2.32.x con regresión de agentes | — | Claude Code |
| P4 | Monitoreo de "shape" de descargas (conteo columnas/filas esperado por reporte) | Gemini | Claude Code |
| P4 | Export/versionado de definiciones de cards Metabase | Gemini | Claude Code (`agente_metabase_designer`) |

## Guía de modelos (ampliada)

- **Gemini** → ADRs, diseño de schema/constraints, SQL complejo, review de planes y de corpus de tests. *Nunca ejecuta.*
- **Claude Code** → todo lo que toca disco, terminal, git, tests y refactors. Trabaja SIEMPRE contra `origin` y valida con `ai-ops/checklists/VALIDATION.md`.
- **Subagentes Claude disponibles en este repo** (`.claude/agents/`): `agente_sql_architect` (migraciones/vistas — días 4-5), `agente_data_quality` (cuantificaciones — días 4 y 7), `agente_performance` (post-migración si algo se degrada), `agente_metabase_designer` (semana 2), `agente_documentation` (mantener docs/ tras cada cambio).
- **Humano** → rotación de credenciales, aprobación de ADRs, deploys a producción, decisión CFG-001, retro.

**Regla de secuencia inquebrantable:** Día 3 (tests) ANTES que Días 5-6 (cambios de datos/ETL). Si un día se cae, los siguientes se corren — el orden no se altera.
