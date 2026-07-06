# METABASE_GUIDELINES.md — Guía Operativa de Metabase

> Convenciones, gotchas y procedimientos para mantener Metabase en AuditFlow.

---

## 1. Conexión y Acceso

- URL: `http://localhost:3000`
- DB conectada: id=2 "Datalive" (PostgreSQL en Docker, puerto 5433)
- Usuario admin: ver `.env` (`METABASE_USER` / `METABASE_PASS`)
- Script de mantenimiento: `python3 metabase_tools/fix_metabase_reports.py`

**IMPORTANTE:** Usar `urllib.request` (stdlib), no `requests`. La TCC de macOS bloquea extensiones C de red.

---

## 2. Estructura de Colecciones (estado actual — 2026-05-12)

```
Our analytics / Nuestros análisis
└── Datalive BI  (id=6)
    ├── Ejecutivo  (id=7)            ← KPIs ejecutivos, ranking, evolución red
    ├── Gestion Gastos  (id=8)       ← Análisis por categoría, sin clasificar
    ├── Disciplina Operativa  (id=9) ← Anti-fraude, ratios de riesgo, semáforo
    ├── Datasets Curados  (id=10)    ← Questions base filtrable (KPIs, Gastos, Ventas)
    └── Archivo  (id=11)             ← Cards obsoletas o en desarrollo
```

**Cards creadas (estado al 2026-05-12):**

| Card ID | Nombre | Colección | Visualización |
|---------|--------|-----------|---------------|
| 114 | Datasets — KPIs Diarios por Sucursal | Datasets Curados | table |
| 115 | Datasets — Gastos Clasificados | Datasets Curados | table |
| 116 | Datasets — Ventas Enriquecidas | Datasets Curados | table |
| 117 | Ejecutivo — Resumen Red Ultimos 30 dias | Ejecutivo | table |
| 118 | KPI — Ventas Red Ayer | Ejecutivo | scalar |
| 119 | Ejecutivo — Evolucion Diaria Red (30 dias) | Ejecutivo | line |
| 120 | Ejecutivo — Ranking Sucursales (semana) | Ejecutivo | table |
| 121 | Gastos — Por Categoria Ultimos 30 dias | Gestion Gastos | bar |
| 122 | Gastos — Detalle con Filtros | Gestion Gastos | table |
| 123 | Gastos — Sin Clasificar (30 dias) | Gestion Gastos | table |
| 124 | Gastos — Ratio Mensual Gastos vs Ventas | Gestion Gastos | combo |
| 125 | Fraude — Sucursales con Ratio Gasto > 35pct | Disciplina Operativa | table |
| 126 | Fraude — Gastos de Riesgo por Sucursal | Disciplina Operativa | bar |
| 127 | Fraude — Top Categorias de Riesgo | Disciplina Operativa | pie |
| 128 | Fraude — Semaforo Red (semana) | Disciplina Operativa | bar |
| 129 | Revenue — Período Seleccionado | Ejecutivo | scalar |
| 130 | Expense Ratio — Control de Eficiencia | Ejecutivo | scalar |
| 131 | Critical Stores — Radar de Riesgo | Ejecutivo | table |
| 132 | Gross Margin — Estimación Operativa | Ejecutivo | scalar |
| 133 | Revenue Trend — Evolución Diaria | Ejecutivo | line |
| 134 | Store Ranking — Performance Comparada | Ejecutivo | row |
| 135 | Active Alerts — Anomalías Detectadas | Ejecutivo | table |
| 136 | Store Health — Semáforo Ejecutivo | Ejecutivo | bar |
| 137 | [EXEC] Top Deterioro 7 Dias | Ejecutivo | row |
| 138 | [EXEC] Top Mejora 7 Dias | Ejecutivo | row |
| 139 | [EXEC] Indice de Salud de Sucursal | Ejecutivo | table |
| 140 | [EXEC] Benchmark Franquicia vs Propia | Ejecutivo | line |
| 141 | [OPS] Radar Supervisor | Disciplina Operativa | table |
| 142 | [OPS] Costo Estructural vs Variable | Gestion Gastos | bar |
| 143 | [OPS] Heatmap Gastos-Ventas por Semana | Disciplina Operativa | table |
| 144 | [OPS] Deteccion Temprana Desvios | Disciplina Operativa | table |
| 145 | [EXEC] Mapa Operacional Red | Ejecutivo | table |
| 146 | [EXEC] Ticket Promedio Tendencia por Modelo | Ejecutivo | line |
| 152 | FICHA Header — KPIs vs Benchmark | Ejecutivo | table |
| 153 | FICHA Ventas — Evolucion 12 Semanas | Ejecutivo | line |
| 154 | FICHA Gastos — Por Categoria | Ejecutivo | row |
| 155 | FICHA Alertas — Anomalias Detectadas | Ejecutivo | table |
| 156 | FICHA Ranking — Posicion en la Cadena | Ejecutivo | line |

**Dashboards activos:**

| Dashboard ID | Nombre | Cards | Filtros |
|-------------|--------|-------|---------|
| 3 | Anti-Fraude — Centro de Control (legacy) | 45–52 | sucursal, fecha_desde/hasta, excluir_categoria/descripcion |
| 4 | Detalle por Sucursal (legacy) | 54–56, 82–86 | same |
| 36 | Ventas por Producto — Control de Stock (legacy) | 91–98 | sucursal, producto, fecha |
| 37 | Datalive - Ventas y Gastos (legacy/debug) | 99–100 | fecha, sucursal |
| 68 | Executive Control Center — Retail | 129-136, 137,138,140,145,146 | fecha, sucursal, supervisor, modelo, provincia |
| 71 | Ficha de Sucursal | 152-156 | sucursal |
| 72 | Gestion de Gastos v2 | 121-127, 141-144 | fecha_desde/hasta, sucursal, modelo, supervisor |

---

## 3. Naming de Cards

**Formato:** `[Ámbito] — Descripción concisa`

| ✅ Correcto | ❌ Incorrecto |
|-----------|-------------|
| `Gastos — Ratio por Sucursal (semana)` | `Card 47` |
| `Ventas — Evolución Mensual Red` | `ventas mensuales` |
| `Fraude — Gastos de Alto Riesgo` | `Gastos varios` |

**Prefijos estándar:**
- `Ventas —` para métricas de ventas
- `Gastos —` para análisis de gastos
- `Fraude —` para detección de anomalías
- `Stock —` para inventario y decomisos
- `KPI —` para indicadores ejecutivos consolidados
- `Debug —` para cards técnicas (colección Debug)

---

## 4. Template-Tags — Reglas Críticas

```sql
-- CORRECTO: tipo "date" para fechas
-- {{fecha_desde}} con type: "date" en el tag definition

-- CORRECTO: uso en WHERE
WHERE g.fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}}
[[AND g.sucursal = {{sucursal}}]]
[[AND COALESCE(g.tipo_gasto_auto, g.tipo_gasto, 'SIN CLASIFICAR') != {{excluir_categoria}}]]
```

| Tag | Tipo requerido | Error común |
|-----|---------------|-------------|
| `fecha_desde` / `fecha_hasta` | `"date"` | Si es `"text"`, el filtro no filtra |
| `sucursal` | `"text"` | OK |
| `excluir_categoria` | `"text"` | OK |
| `excluir_descripcion` | `"text"` | OK |

**Bloque opcional `[[AND ...]]`:**
- Solo funciona en el WHERE principal
- En UNION ALL, agregar en cada rama por separado
- Usar `{{tag}}` (doble llave), nunca `{tag}`

---

## 5. Sintaxis SQL para PostgreSQL en Metabase

```sql
-- ✅ PostgreSQL
CURRENT_DATE - INTERVAL '7 days'
DATE_TRUNC('month', fecha)
EXTRACT(dow FROM fecha)

-- ❌ SQLite (no usar)
date('now', '-7 days')
strftime('%m', fecha)
```

---

## 6. Gotchas Conocidos

### CTEs con template-tags
```sql
-- ❌ No funciona en Metabase v0.60
WITH base AS (
    SELECT * FROM gastos WHERE sucursal = {{sucursal}}
)
SELECT * FROM base

-- ✅ Reescribir como subquery o JOIN
SELECT * FROM (
    SELECT * FROM gastos WHERE sucursal = {{sucursal}}
) base
```

### Click behavior (drill-through)
```
# INCORRECTO: PUT /api/card/:id
# CORRECTO: el click behavior va en el dashcard dentro de:
PUT /api/dashboard/:id
body: { dashcards: [{ id: X, visualization_settings: { click_behavior: {...} } }] }
```

### Exclusión de categorías
```sql
-- Para excluir (NOT equal), usar != en SQL aunque el tag sea type: string/=
COALESCE(NULLIF(TRIM(g.tipo_gasto), ''), 'SIN TIPO') != {{excluir_categoria}}
-- El tag en el dashboard tiene type: "string/=" — es correcto, el SQL maneja la negación
```

---

## 7. Dashboard Standards

### Máximos por dashboard
- Cards: máximo 12 por dashboard (más → dividir en tabs)
- Filtros globales: máximo 4 (fecha_desde, fecha_hasta, sucursal, excluir_categoria)
- Anchura recomendada: 6-12 columnas por card según importancia

### Layout estándar
```
┌─────────────────────────────────────────────────────┐
│  KPI Big Number  │  KPI Big Number  │  KPI Big Number│  ← fila 1: resumen
├─────────────────────────────────────────────────────┤
│         Line chart (tendencia temporal)             │  ← fila 2: evolución
├──────────────────────────┬──────────────────────────┤
│  Bar chart (ranking)     │  Table (detalle)         │  ← fila 3: desglose
└──────────────────────────┴──────────────────────────┘
```

---

## 8. Procedimiento de Modificación de Cards

```bash
# 1. Leer card actual
GET /api/card/:id

# 2. Modificar en fix_metabase_reports.py (no editar en UI para cards críticas)
# 3. Aplicar
python3 metabase_tools/fix_metabase_reports.py

# 4. Verificar en UI
# 5. Documentar cambio en este archivo si cambia estructura
```

---

## 9. Cards con Bugs Conocidos

| Card | Bug | Estado |
|------|-----|--------|
| 86 | Usaba `date('now', '-7 days')` (SQLite) | **CORREGIDO 2026-05-12** — `CURRENT_DATE - INTERVAL '7 days'` |
| 96 | `ingresos_mercaderia` tiene 0 filas | Pendiente datos; query OK |

### Gotcha: ROUND con double precision
En PostgreSQL, `ROUND(double_precision, n)` no existe. Siempre castear:
```sql
-- ❌ Falla silenciosamente (HTTP 400 en Metabase)
ROUND(SUM(monto), 2)
-- ✅ Correcto
ROUND(SUM(monto)::numeric, 2)
```

### Gotcha: Window functions en Metabase v0.60
`SUM(SUM(x)) OVER ()` funciona en PostgreSQL pero Metabase lanza 400 si el cast es incorrecto:
```sql
-- ✅ Correcto con cast
ROUND((100.0 * SUM(monto) / NULLIF(SUM(SUM(monto)) OVER (), 0))::numeric, 1) AS pct_total
```

### Gotcha: MBQL v2 stages format
Al hacer `PUT /api/card/:id` para modificar SQL, el path correcto es:
```python
dq = card['dataset_query']  # tipo: {"lib/type": ..., "database": ..., "stages": [...]}
dq['stages'][0]['native'] = nuevo_sql  # NO dq['native']['query']
api('PUT', f'/api/card/{card_id}', {"dataset_query": dq})
```

---

## 10. API Reference Rápida

```python
# Autenticación
POST /api/session  body: {"username": "...", "password": "..."}
# Retorna: {"id": "SESSION_TOKEN"}

# Cards
GET  /api/card/:id
PUT  /api/card/:id
POST /api/card         # crear nueva card
POST /api/card/:id/query  # ejecutar query

# Dashboards
GET  /api/dashboard/:id
PUT  /api/dashboard/:id   # modificar layout, filtros, click behavior, dashcards

# Headers requeridos
{"Content-Type": "application/json", "X-Metabase-Session": "TOKEN"}
```

### Agregar cards a un dashboard (Metabase v0.60)

`POST /api/dashboard/:id/cards` NO existe en v0.60. Usar `PUT /api/dashboard/:id` con la lista completa de dashcards:

```python
# Nuevas dashcards: id debe ser negativo y único (e.g., -1, -2, -3...)
# Dashcards existentes: conservar su id positivo real
body = {
    "dashcards": [
        # Existente (preservar):
        {"id": 120, "card_id": 134, "col": 0, "row": 0, "size_x": 24, "size_y": 5,
         "visualization_settings": {}, "parameter_mappings": [], "series": []},
        # Nueva:
        {"id": -1, "card_id": 137, "col": 0, "row": 5, "size_x": 12, "size_y": 5,
         "visualization_settings": {}, "parameter_mappings": [], "series": []},
        # Otra nueva:
        {"id": -2, "card_id": 138, "col": 12, "row": 5, "size_x": 12, "size_y": 5,
         "visualization_settings": {}, "parameter_mappings": [], "series": []},
    ]
}
# id=0 causa error "unique IDs required"; None causa error "must be int"
# Negativo único es el formato correcto verificado en v0.60.4.4
```

---

## 11. Executive Control Center — Guía Técnica

### Script de creación
```bash
python3 metabase_tools/create_executive_dashboard.py
```
Crea 8 cards + 1 dashboard + 5 filtros globales. No tiene guard anti-duplicados: si se re-ejecuta, crea un dashboard adicional.

### Vistas usadas
Todas las cards del Executive Dashboard usan `v_kpis_diarios`. No consultan tablas raw.

| Vista | Columnas clave usadas |
|-------|-----------------------|
| `v_kpis_diarios` | fecha, sucursal, supervisor, modelo, ventas_brutas, gastos_total, ratio_gasto_venta, neto_estimado, semaforo_gasto, gastos_sin_clasificar |

### Template-tags en el Executive Dashboard
| Tag | Tipo | Cards que lo usan |
|-----|------|-------------------|
| `fecha_desde` | `date` | todas (1-8) |
| `fecha_hasta` | `date` | todas (1-8) |
| `sucursal` | `text` | 1-7 (no card 8) |
| `supervisor` | `text` | todas (1-8) |
| `modelo` | `text` | todas (1-8) |

### Notas de visualización
- Card 5 (line) tiene dos ejes Y: ventas en el izquierdo, ratio en el derecho.
- Card 8 (bar) ordena los estados ROJO → AMARILLO → VERDE para que el riesgo aparezca primero.
- Cards 3 y 7 usan `table.pivot: false` para mostrar filas planas sin agrupamiento automático de Metabase.
- El default de Card 5 es los últimos 30 días; si se pasa `fecha_desde`, el `[[AND]]` lo sobreescribe.
