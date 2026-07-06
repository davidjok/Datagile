# BI_STRATEGY.md — Estrategia de Business Intelligence

> Define los datasets curados, KPIs críticos y la capa semántica de AuditFlow.

---

## 1. Principios

1. **Una sola fuente de verdad por KPI** — definida en SQL, no en Metabase
2. **Datasets curados antes que queries ad-hoc** — las vistas son el contrato
3. **Semántica explícita** — nombres de vistas y columnas expresan el negocio
4. **Reproducibilidad** — el mismo query produce el mismo resultado siempre
5. **Separación de capas** — PostgreSQL define la lógica; Metabase solo visualiza

---

## 2. Capas Semánticas

```
CAPA 0 — Tablas raw          ventas, gastos, comandas, decomisos
CAPA 1 — Datasets curados    v_gastos_clasificados, v_ventas_enriquecidas
CAPA 2 — KPIs calculados     v_kpis_diarios, v_kpis_sucursal
CAPA 3 — Presentación        Metabase cards / Streamlit
```

**Regla:** Metabase nunca consulta CAPA 0 directamente. Siempre usa CAPA 1 o superior.

---

## 3. Datasets Curados (objetivo)

### Dataset: `v_gastos_clasificados`
```sql
-- Gasto con categoría resuelta y flag de riesgo
SELECT
    g.id, g.fecha, g.sucursal, g.descripcion, g.monto,
    COALESCE(g.tipo_gasto_auto, g.tipo_gasto, 'SIN CLASIFICAR') AS categoria,
    CASE
        WHEN COALESCE(g.tipo_gasto_auto, g.tipo_gasto) IN ('Sueldos', 'Alquiler', 'Pago Remito')
        THEN FALSE ELSE TRUE
    END AS es_riesgo,
    df.anio, df.mes, df.semana, df.nombre_dia,
    t.modelo, t.supervisor, t.provincia
FROM gastos g
JOIN dim_fechas df ON df.fecha_iso = g.fecha
LEFT JOIN tiendas t ON t.nombre_datalive = g.sucursal
```

### Dataset: `v_ventas_enriquecidas`
```sql
-- Ventas con metadata de tienda y calendario
SELECT
    v.*,
    df.anio, df.mes, df.semana, df.nombre_dia, df.es_fin_semana,
    t.modelo, t.supervisor, t.provincia, t.banner
FROM ventas v
JOIN dim_fechas df ON df.fecha_iso = v.fecha
LEFT JOIN tiendas t ON t.nombre_datalive = v.sucursal
```

### Dataset: `v_kpis_diarios`
```sql
-- Un registro por (fecha, sucursal) con todos los KPIs del día
SELECT
    v.fecha, v.sucursal,
    SUM(v.total_vtas) AS ventas_brutas,
    SUM(v.vtas_efectivo) AS ventas_efectivo,
    SUM(v.vtas_online) AS ventas_online,
    SUM(g.monto) FILTER (WHERE g.es_riesgo) AS gastos_riesgo,
    SUM(g.monto) AS gastos_total,
    ROUND(SUM(g.monto) / NULLIF(SUM(v.total_vtas), 0) * 100, 2) AS ratio_gasto_venta,
    SUM(v.neto_dia) AS neto_dia,
    COUNT(DISTINCT v.cod_caja) AS cajas_activas
FROM v_ventas_enriquecidas v
LEFT JOIN v_gastos_clasificados g ON g.fecha = v.fecha AND g.sucursal = v.sucursal
GROUP BY v.fecha, v.sucursal
```

---

## 4. KPIs Críticos del Negocio

### Ventas
| KPI | Definición SQL | Alerta |
|-----|---------------|--------|
| Ventas brutas | `SUM(total_vtas)` | < umbral histórico -20% |
| Ticket promedio | `SUM(total_vtas) / SUM(tot_comandas)` | < $X |
| Mix efectivo | `vtas_efectivo / total_vtas * 100` | > 80% (riesgo) |
| Cajas sin movimiento | `cajas_activas < expected_cajas` | Alerta inmediata |

### Gastos
| KPI | Definición SQL | Alerta |
|-----|---------------|--------|
| Ratio gasto/venta | `gastos_total / ventas_brutas * 100` | > 35% |
| Ratio operativo | `gastos_riesgo / ventas_brutas * 100` | > 15% |
| Gastos sin categoría | `COUNT WHERE tipo_gasto_auto IS NULL` | > 5% del total |
| Pico de gastos | Monto individual > percentil 95 | Alerta |

### Auditoría / Fraude
| KPI | Definición | Alerta |
|-----|-----------|--------|
| Faltante de caja | `vtas_efectivo - (gastos_efectivo + arqueo)` | != 0 |
| Gastos duplicados | Mismo (fecha, sucursal, monto) en <24h | Siempre alerta |
| Decomisos vs ventas | `decomiso_total / ci_total * 100` | > umbral por sucursal |
| Días sin reporte | `fechas sin ventas` en ventana activa | Alerta inmediata |

---

## 5. Dimensiones de Análisis

| Dimensión | Valores posibles | Tabla fuente |
|-----------|-----------------|--------------|
| Tiempo | día, semana, mes, año | dim_fechas |
| Geografía | provincia, ciudad | tiendas |
| Canal | propio, franquicia, CD | tiendas.modelo |
| Supervisión | por supervisor | tiendas.supervisor |
| Categoría gasto | Sueldos, Alquiler, Varios... | reglas_clasificacion |
| Riesgo | Alto / Bajo (flag binario) | v_gastos_clasificados |

---

## 6. Jerarquía de Dashboards — Estado Actual

```
NIVEL 1 — EJECUTIVO (CEO/CFO) — 10 segundos de lectura
  └── Dashboard 68: Executive Control Center — Retail  [ACTIVO]
      KPIs: ventas red, ratio, margen, ranking, semáforo, alertas
      + Cards nuevas (2026-05-12): top deterioro/mejora, mapa operacional,
        ticket tendencia por modelo, benchmark franquicia vs propia
      Filtros: fecha_desde, fecha_hasta, sucursal, supervisor, modelo, provincia

NIVEL 2 — FICHA DE SUCURSAL (Drill-down) — [NUEVO 2026-05-12]
  └── Dashboard 71: Ficha de Sucursal  [ACTIVO]
      KPIs vs benchmark: ventas, ticket, ratio gasto
      Evolución 12 semanas, gastos por categoría, alertas 2σ, ranking histórico
      Filtro: sucursal (requerido)

NIVEL 3 — GESTIÓN DE GASTOS (Finanzas/Operaciones)
  └── Dashboard 72: Gestion de Gastos v2  [NUEVO 2026-05-12]
      Ratio mensual, estructural vs variable, radar supervisor, heatmap semana×sucursal,
      detección desvíos estadísticos (>2σ), detalle filtrable
      Filtros: fecha_desde, fecha_hasta, sucursal, modelo, supervisor

NIVEL 3 — AUDITORÍA / ANTI-FRAUDE (legacy — mantener compatibilidad)
  └── Dashboard 3: Anti-Fraude — Centro de Control  [LEGACY]
      KPIs: gastos de riesgo, duplicados, faltantes, ratios
  └── Dashboard 4: Detalle por Sucursal  [LEGACY]

NIVEL 4 — INVENTARIO/STOCK (Operaciones)
  └── Dashboard 36: Control de Stock  [LEGACY]
      KPIs: decomisos, ingresos, ventas por producto

NIVEL DEBUG (Técnico)
  └── Dashboard: Raw Data (ID 37)
      Tablas brutas, sin filtros
```

---

## 9. Executive Control Center — Decisiones de Diseño

### Arquitectura del dashboard ejecutivo
8 cards organizadas en 4 filas:
- **Fila 1 (h=3):** 3 Big Numbers — Revenue, Expense Ratio, Gross Margin
- **Fila 2 (h=5):** Line chart full-width — evolución diaria 30 días
- **Fila 3 (h=6):** Bar horizontal ranking (2/3) + Table críticas (1/3)
- **Fila 4 (h=5):** Table alertas (2/3) + Bar semáforo (1/3)

### Reglas de semáforo (campo `semaforo_gasto` en v_kpis_diarios)
| Ratio gasto/venta | Color | Acción recomendada |
|-------------------|-------|-------------------|
| < 40% | VERDE | Sin acción |
| 40% – 60% | AMARILLO | Revisar con supervisor |
| > 60% | ROJO | Intervención inmediata |

### Categorías de gasto: riesgo vs no-riesgo
| Categoría | Es riesgo | Peso aprox. | Razonamiento |
|-----------|-----------|-------------|--------------|
| Sueldos | NO | 27.3% | Gasto fijo predecible |
| Alquiler | NO | 15.4% | Gasto fijo predecible |
| Pago Remito | NO | 10.3% | Reposición de mercadería |
| Varios | SI | 25% | Alta variabilidad, riesgo |
| Proveedores varios | SI | 15% | Sin trazabilidad |
| SIN CLASIFICAR | SI | variable | Requiere revisión |
| Reparaciones y Mant. | SI | 1.2% | Potencial inflación |
| Abonos profesionales | SI | 0.8% | Requiere factura |

Excluir Sueldos + Alquiler + Pago Remito limpia ~53% del gasto; el ratio restante refleja solo operativos variables.

### Filtros globales del Executive Dashboard
| Filtro | Template-tag | Tipo | Uso |
|--------|-------------|------|-----|
| Fecha desde | `fecha_desde` | `date` | Inicio del período |
| Fecha hasta | `fecha_hasta` | `date` | Fin del período |
| Sucursal | `sucursal` | `text` | Filtrar una sucursal |
| Supervisor | `supervisor` | `text` | Vista por supervisor |
| Modelo | `modelo` | `text` | PROPIA / FRANQUICIA / COFO |

---

## 7. Reglas de Visualización

| Dato | Tipo de viz recomendado |
|------|------------------------|
| KPI único del día | Número grande (Big Number) |
| Evolución temporal | Line chart |
| Comparación sucursales | Bar chart horizontal |
| Distribución | Pie / Donut (máx 6 categorías) |
| Tabla con alertas | Table con color condicional |
| Mapa de calor semanal | Pivot / Heatmap |
| Ranking | Bar chart ordenado desc |

---

## 8. Reglas Anti-Pattern

- NO usar `SELECT *` en cards de Metabase — columnas explícitas siempre
- NO calcular KPIs en Metabase — hacerlo en la vista SQL
- NO mezclar lógica de presentación con lógica de negocio en el mismo card
- NO tener el mismo KPI en dos cards con definiciones distintas
- NO usar filtros opcionales `[[AND ...]]` fuera del WHERE principal
