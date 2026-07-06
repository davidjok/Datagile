# SAAS_EVOLUTION.md — Plan de Evolución SaaS Multi-tenant

> Diseño de la evolución de AuditFlow desde single-tenant hasta plataforma SaaS enterprise.

---

## Estado Actual (Single-tenant)

```
Un cliente: cadena de 48 sucursales
PostgreSQL: un schema (public)
Metabase: instancia única, dashboards compartidos
Autenticación: acceso directo a Metabase
Config: config.py hardcodeado por cliente
```

---

## FASE 1 — Fundación Sólida (actual → 3 meses)

**Objetivo:** Sistema single-tenant completamente documentado, mantenible y con datasets curados.

### Entregables
- Vistas semánticas: `v_gastos_clasificados`, `v_ventas_enriquecidas`, `v_kpis_diarios`
- Índices de performance en todas las tablas críticas
- Dashboards ejecutivos funcionales con KPIs validados
- Tests de cobertura automáticos
- Alertas básicas por email

### No hacer todavía
- Multi-tenancy (demasiado temprano, añade complejidad sin valor)
- APIs públicas
- ML/forecasting

---

## FASE 2 — Automatización y Calidad (3-6 meses)

**Objetivo:** El sistema corre solo con mínima intervención humana.

### Entregables
- Materialized views con refresh automático
- Pipeline de data quality con métricas diarias
- Alertas: Telegram / email por umbral y gap de datos
- Health check endpoint del scraper
- CI con GitHub Actions (SQL lint, Python tests)
- Backup automático PostgreSQL

### Arquitectura de alertas
```
scheduler.py (diario)
    ├── scraping pipeline
    ├── data quality check → if KPI fuera de rango → send alert
    └── refresh materialized views
```

---

## FASE 3 — Multi-tenant (6-12 meses)

**Objetivo:** Onboardear segundo cliente sin modificar el sistema.

### Estrategia: Schema por cliente

```sql
-- Schema público = shared (tipos, config)
-- Schema por cliente = datos aislados
CREATE SCHEMA cliente_tde;   -- primer cliente (actual)
CREATE SCHEMA cliente_xyz;   -- segundo cliente

-- Tablas por schema
CREATE TABLE cliente_tde.ventas (...);
CREATE TABLE cliente_xyz.ventas (...);
```

**Por qué schema por cliente (no row-level):**
- Aislamiento completo de datos sin RLS complejo
- Backup por cliente independiente
- Rollback por cliente independiente
- Performance: sin overhead de filtro de tenant en cada query

### Row-Level Security (alternativa para tablas compartidas)
```sql
-- Para tablas de configuración shared con datos de cliente
ALTER TABLE reglas_clasificacion ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON reglas_clasificacion
    USING (tenant_id = current_setting('app.tenant_id'));
```

### Configuración por cliente
```python
# config por cliente en DB o archivo YAML
{
  "cliente_id": "tde",
  "datalive_url": "...",
  "sucursales": [...],
  "umbrales": {"ratio_gasto_venta_max": 35},
  "alertas": {"email": "...", "telegram_chat": "..."}
}
```

### Metabase multi-tenant
**Opción A:** Un Metabase, múltiples grupos/permissions (más simple, menos aislado)
**Opción B:** Una instancia Metabase por cliente (máximo aislamiento, más costoso)
**Recomendación:** Opción A hasta 5 clientes, luego evaluar Opción B

```
Metabase Groups:
├── Admin (nosotros)      → acceso a todo
├── Cliente TDE           → solo colección TDE
└── Cliente XYZ           → solo colección XYZ
```

---

## FASE 4 — APIs y Autenticación (12-18 meses)

**Objetivo:** Exponer datos via API REST para integraciones externas.

### Stack API
```
FastAPI
├── /api/auth              JWT authentication
├── /api/ventas            GET ventas con filtros
├── /api/gastos            GET gastos clasificados
├── /api/kpis              GET KPIs calculados
├── /api/alertas           GET/POST umbrales y alertas
└── /api/admin             Gestión de tenants (admin only)
```

### Autenticación
```python
# JWT con tenant en el payload
{
  "sub": "user@cliente.com",
  "tenant_id": "tde",
  "roles": ["admin", "viewer"],
  "exp": 1234567890
}
```

### Webhooks
```
POST /webhooks/alerta      # Cliente recibe alertas en su sistema
```

---

## FASE 5 — BI Predictivo (18+ meses)

### Forecasting de ventas
```python
# Por sucursal, usando Prophet
# Input: serie histórica de 90+ días
# Output: predicción 30 días con banda de confianza
# Alert: si el día actual < predicción - 2σ
```

### Scoring de riesgo
```sql
-- Score por sucursal (0-100, mayor = más riesgo)
SELECT sucursal,
    -- Factores: ratio gastos, faltantes de caja, frecuencia anomalías
    ROUND(
        (ratio_gasto_venta * 0.4) +
        (faltantes_mes * 0.4) +
        (gastos_sin_categoria * 0.2)
    , 0) AS score_riesgo
FROM v_kpis_sucursal_mensual
ORDER BY score_riesgo DESC;
```

### Benchmark entre clientes (multi-tenant)
```sql
-- Percentil de una sucursal vs todas las sucursales de la red
SELECT
    sucursal,
    ratio_gasto_venta,
    PERCENT_RANK() OVER (ORDER BY ratio_gasto_venta) AS percentil_red
FROM v_kpis_diarios
WHERE fecha = CURRENT_DATE - 1;
```

---

## Infraestructura Cloud (Fases 3-5)

```
Opción A: Railway / Render (simple, managed)
├── PostgreSQL managed
├── Metabase en container
└── FastAPI en container

Opción B: AWS (enterprise)
├── RDS PostgreSQL (Multi-AZ)
├── ECS para scraper + API
├── ALB + WAF
├── CloudWatch logging
└── S3 para backups
```

**Recomendación:** Empezar con Opción A. Migrar a Opción B con 3+ clientes.

---

## Pricing Model (SaaS)

| Tier | Sucursales | Precio/mes | Features |
|------|-----------|-----------|---------|
| Starter | 1-10 | $300 | Dashboards básicos, scraping diario |
| Growth | 11-30 | $600 | + Alertas, data quality, clasificador |
| Enterprise | 31+ | $1,200+ | + ML, API, SLA, soporte dedicado |

---

## Decisiones Arquitectónicas para Multi-tenant

1. **Schema por cliente** (no table-per-tenant ni row-level por default)
2. **Config en DB** (no hardcodear por cliente en código)
3. **Metabase grupos** (no instancias separadas hasta 5+ clientes)
4. **JWT** con tenant_id embebido (no session server-side)
5. **Backup por schema** (aislamiento y recovery granular)
