# ROADMAP.md — Plan de Evolución AuditFlow

> Estado: 2026-05-11. Actualizar al completar cada fase.
> **Plan operativo día a día (jul-2026):** ver `ai-ops/docs/WORKPLAN.md` —
> tareas del backlog forense con asignación de modelo (Gemini/Claude/humano).

---

## Estado Actual (v1.0 — Completado)

- [x] Scraping multi-sucursal (48 sucursales)
- [x] Pipeline ETL dual-write (SQLite + PostgreSQL)
- [x] Dashboards Metabase (4 dashboards, 26+ cards)
- [x] Clasificador automático de gastos (NLP por palabras clave)
- [x] Detección básica de anomalías (auditor.py)
- [x] Docker stack (PostgreSQL + Metabase)
- [x] Scheduler diario 06:00 Madrid
- [x] RetryAgent con backoff exponencial
- [x] dim_fechas calendario 2025-2027
- [x] Export CSV para Looker Studio

---

## FASE 2 — Plataforma BI Curada (próximas 4-6 semanas)

### 2.1 Capa Semántica SQL
- [x] Crear `v_gastos_clasificados` — completado 2026-05-12 (con bug de nombre_dia corregido)
- [x] Crear `v_ventas_enriquecidas` — completado 2026-05-12 (ratio_gasto_venta usa gastos reales)
- [x] Crear `v_kpis_diarios` — completado 2026-05-12 (semáforo, cajas→registros_ventas)
- [x] Corregir bug de doble conteo en `v_ventas_tiendas` — completado 2026-05-12
- [x] Índices de performance (5 índices) — completado 2026-05-12
- [ ] Crear `v_kpis_sucursal_mensual`
- [ ] Migrar `decomisos.fecha` y `ingresos_mercaderia.fecha` a DATE
- [ ] Fix naming mismatch tiendas ← ejecutar `sql/migrations/20260512_fase1_fix_tiendas_naming.sql`
- [ ] Ejecutar `python src/clasificador.py --todos` (tipo_gasto_auto vacío)

### 2.2 Dashboards Ejecutivos
- [x] **Executive Control Center — Retail** — completado 2026-05-12
      8 cards: Revenue, Expense Ratio, Critical Stores, Gross Margin, Revenue Trend, Store Ranking, Active Alerts, Store Health
      Script: `metabase_tools/create_executive_dashboard.py`
      Filtros globales: fecha_desde, fecha_hasta, sucursal, supervisor, modelo
- [ ] Dashboard por Supervisor — vista filtrada por supervisor sin acceso cruzado
- [ ] Cards anti-fraude usando `v_gastos_clasificados` con flag `es_riesgo`
- [ ] Click behavior drill-through: Store Ranking → Detalle por Sucursal

### 2.3 Alertas Automáticas
- [ ] Sistema de alertas por umbral (email/Telegram)
- [ ] Alert: sucursal sin reporte por N días
- [ ] Alert: ratio gasto/venta > 35%
- [ ] Alert: faltante de caja detectado

### 2.4 Materialized Views
- [ ] `mv_ventas_mensual` — refresh diario
- [ ] `mv_gastos_por_categoria_mensual` — refresh diario
- [ ] Script de refresh en scheduler.py

---

## FASE 3 — Automatización y Calidad de Datos (1-2 meses)

### 3.1 Data Quality
- [ ] Tests automáticos de cobertura (% sucursales con datos hoy)
- [ ] Detección de gaps: días sin ventas por sucursal
- [ ] Reporte diario de calidad enviado por email
- [ ] Dashboard de monitoring interno

### 3.2 ML Básico
- [ ] Detección de anomalías por Z-score en gastos
- [ ] Baseline histórico por sucursal y día de semana
- [ ] Flag automático de outliers en gastos individuales

### 3.3 Operaciones
- [ ] Health check endpoint para el scraper
- [ ] Logs estructurados (JSON) para análisis
- [ ] Métricas de duración del pipeline por tipo de reporte
- [ ] GitHub Actions para CI de SQL (lint + validate)

---

## FASE 4 — Multi-tenant SaaS (3-6 meses)

### 4.1 Arquitectura Multi-tenant
- [ ] Schema por cliente (`CREATE SCHEMA cliente_001`)
- [ ] Row-Level Security (RLS) en PostgreSQL
- [ ] Tenant ID en todas las tablas
- [ ] Separación de configuración por cliente

### 4.2 APIs y Autenticación
- [ ] API REST con FastAPI o Django REST
- [ ] Autenticación JWT
- [ ] Endpoints: `/api/ventas`, `/api/gastos`, `/api/kpis`
- [ ] Webhooks para alertas

### 4.3 Onboarding de Clientes
- [ ] Playbook de onboarding (ver playbooks/)
- [ ] Configuración por cliente (sucursales, credenciales, umbrales)
- [ ] Metabase multi-instancia o grupos por cliente

### 4.4 Infraestructura Cloud
- [ ] Migrar de Docker local a cloud (Railway / Render / AWS RDS)
- [ ] GitHub Actions CI/CD completo
- [ ] Backup automático PostgreSQL
- [ ] Monitoring con Prometheus + Grafana

---

## FASE 5 — BI Predictivo (6-12 meses)

- [ ] Forecasting de ventas por sucursal (Prophet / statsmodels)
- [ ] Predicción de decomisos (ML supervisado)
- [ ] Benchmark entre clientes (multi-tenant comparativo)
- [ ] Scoring de riesgo por sucursal
- [ ] Auditoría predictiva: alertar antes de que ocurra el fraude

---

## Deuda Técnica Conocida

| Ítem | Prioridad | Esfuerzo |
|------|-----------|---------|
| Migrar decomisos/ingresos.fecha a DATE | Alta | 2h |
| Arreglar Card 86 y 96 en Metabase | Alta | 1h |
| Eliminar dual-write SQLite (cuando PostgreSQL sea estable) | Media | 4h |
| Centralizar selectores CSS en config.py (algunos hardcodeados) | Media | 3h |
| Tests de integración para consolidador.py | Alta | 8h |
| Documentar endpoints PHP de Datalive conocidos | Media | 2h |

---

## Principios de Evolución

1. **Nunca romper el pipeline principal** — los cambios de schema van en migraciones atómicas
2. **Backwards compatibility primero** — agregar columnas, nunca renombrar sin alias
3. **Documentar antes de implementar** — actualizar DATA_MODEL.md antes del DDL
4. **Métricas antes de optimizar** — EXPLAIN ANALYZE antes de crear índices
