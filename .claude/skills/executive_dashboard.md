---
name: executive_dashboard
description: Diseñar y construir un dashboard ejecutivo para AuditFlow en Metabase. Define los KPIs, la estructura de cards, el layout y los filtros globales siguiendo los estándares de BI_STRATEGY.md y METABASE_GUIDELINES.md.
---

# Skill: Executive Dashboard

## Objetivo
Diseñar y construir un dashboard ejecutivo completo en Metabase, desde la definición de KPIs hasta la publicación.

## Principios del Dashboard Ejecutivo

1. **Máximo 3 segundos de escaneo visual** — el CEO ve el estado de la red en un vistazo
2. **KPIs al frente** — Big Numbers en la fila superior
3. **Tendencia > snapshot** — evolución temporal más importante que el valor de hoy
4. **Semáforos automáticos** — verde/amarillo/rojo sin interpretación manual
5. **Filtros mínimos** — solo fecha y sucursal (máximo 2 filtros globales)

## Estructura Estándar

```
┌────────────────────────────────────────────────────────────┐
│ FILTROS: [Desde] [Hasta]    [Sucursal: Todas]              │
├──────────┬──────────┬──────────┬───────────────────────────┤
│ Ventas   │ Tickets  │ Ratio    │ Sucursales                │
│ Brutas   │ Promedio │ Gasto    │ Sin Datos                 │
│ KPI Big  │ KPI Big  │ Semáforo │ KPI Big                  │
├──────────┴──────────┴──────────┴───────────────────────────┤
│         Evolución Ventas + Gastos (Line Chart, 30 días)    │
├──────────────────────────┬─────────────────────────────────┤
│ Ranking Sucursales       │ Top Gastos de Riesgo            │
│ (Bar horizontal, semana) │ (Table con color)               │
└──────────────────────────┴─────────────────────────────────┘
```

## KPIs a Incluir (Mínimo Viable)

| KPI | SQL | Visualización |
|-----|-----|--------------|
| Total Ventas Red (período) | `SUM(total_vtas)` | Big Number |
| Ticket Promedio | `SUM(total_vtas)/SUM(tot_comandas)` | Big Number |
| Ratio Gasto/Venta | `SUM(gastos)/SUM(ventas)*100` | Big Number con semáforo |
| Sucursales Sin Datos Hoy | `COUNT WHERE sin datos` | Big Number (alerta si > 0) |
| Evolución Ventas | Por fecha | Line Chart |
| Ranking Sucursales | Por total_vtas semana | Bar horizontal |
| Gastos de Riesgo | Categorías de alto riesgo | Table |

## Proceso de Construcción

### 1. Definir en BI_STRATEGY.md
- Audiencia
- KPIs con definición SQL
- Tipo de visualización por KPI

### 2. Probar SQL base en PostgreSQL
```bash
docker exec -i postgres_datalive psql -U postgres -d datalive -c "QUERY TEST;"
```

### 3. Crear cards via fix_metabase_reports.py

### 4. Organizar en dashboard via API

### 5. Configurar filtros globales

### 6. Verificar con datos reales de al menos 7 días

## Checklist de Entrega

- [ ] KPIs validados con cálculo manual (el número cuadra)
- [ ] Semáforos configurados (verde/amarillo/rojo)
- [ ] Filtros de fecha con template-tags tipo "date"
- [ ] Cards nombrados siguiendo convención `[Ámbito] — Descripción`
- [ ] Máximo 12 cards en el dashboard
- [ ] Layout con KPIs en fila superior
- [ ] Performance < 3s para período por defecto (últimos 30 días)
- [ ] Documentado en METABASE_GUIDELINES.md (sección Dashboards)

## Anti-patterns Frecuentes

- ❌ Dashboard con > 15 cards (no se puede leer)
- ❌ KPIs sin contexto (número solo sin comparativa con período anterior)
- ❌ Misma métrica repetida con nombres distintos
- ❌ Pie chart con > 6 categorías
- ❌ Line chart sin límite de 12 meses (lento + ilegible)
- ❌ Tabla sin límite de filas (poner LIMIT 20 siempre)
