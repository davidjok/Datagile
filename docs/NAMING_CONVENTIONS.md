# NAMING_CONVENTIONS.md — Convenciones de Nombres

> Reglas de naming para SQL, Python, Metabase y archivos. Sin excepciones.

---

## 1. PostgreSQL

### Tablas
- `snake_case`, singular, sustantivo: `ventas`, `gasto`, `tienda`
- Excepción aceptada: nombres históricos ya establecidos (`ventas`, `gastos`, `comandas`)

### Columnas
- `snake_case`, descriptivo: `total_vtas`, `fecha_carga`, `tipo_gasto_auto`
- Claves primarias: `id` (SERIAL) o `nombre_campo` (TEXT PK natural)
- Claves foráneas: `{tabla_referenciada}_id` o nombre semántico explícito (`sucursal` → join con `tiendas.nombre_datalive`)
- Fechas: `fecha` para la fecha del registro, `fecha_carga` para timestamp de ingesta

### Vistas
- Prefijo `v_`: `v_ventas_tiendas`, `v_gastos_clasificados`
- Prefijo `mv_`: `mv_ventas_mensual` (materialized)
- Nombre = `v_{qué}_{contexto}`: `v_kpis_diarios`, `v_ventas_enriquecidas`

### Índices
- Formato: `idx_{tabla}_{columna(s)}`: `idx_ventas_fecha`, `idx_gastos_fecha_sucursal`
- Índices únicos: `uq_{tabla}_{columna(s)}`

### Migraciones
- Archivo: `YYYYMMDD_{descripcion_snake_case}.sql`
- Ej: `20260511_agregar_columna_riesgo_gastos.sql`

---

## 2. Python

### Archivos y módulos
- `snake_case.py`: `consolidador.py`, `anti_fraude_agent.py`
- Agentes: `{nombre}_agent.py`
- Herramientas: nombre descriptivo sin sufijo especial

### Variables y funciones
- `snake_case`: `fecha_inicio`, `procesar_archivo`, `get_logger`
- Constantes: `UPPER_SNAKE_CASE`: `MODO_VISIBLE`, `DIAS_ATRAS`, `ID_EMPRESA`
- Clases: `PascalCase`: `AuthAgent`, `BrowserSession`, `ScraperError`

### Loggers
```python
logger = get_logger("nombre_modulo")
# Ej: get_logger("consolidador"), get_logger("auth_agent")
```

---

## 3. Metabase

### Cards
- Formato: `[Ámbito] — Descripción concisa`
- Ámbitos: `Ventas`, `Gastos`, `Fraude`, `Stock`, `KPI`, `Debug`
- Ej: `Ventas — Evolución Mensual Red`, `Fraude — Gastos Sin Categoría`

### Dashboards
- Nombre claro orientado a la audiencia: `Anti-Fraude — Centro de Control`
- No usar IDs técnicos en nombres de usuario

### Colecciones (objetivo)
- `Ejecutivo` — CEO/CFO
- `Operaciones` — Supervisores
- `Auditoría` — Finanzas
- `Stock` — Inventario
- `Debug` — Técnico (oculto para usuarios finales)

### Template-tags
- Siempre en inglés, snake_case: `fecha_desde`, `fecha_hasta`, `sucursal`, `excluir_categoria`
- NO usar nombres con espacios ni tildes en tags

---

## 4. Archivos de Descargas (generados por scraper)

```
# Root ./descargas/ (Excel real)
DDMMYYYY_Ventas_por_periodo.xlsx
DDMMYYYY_Reporte_de_comandas.xlsx
DDMMYYYY_Gastos_por_periodo.xlsx

# ./descargas/anti_fraude/ (HTML disfrazado de XLS)
DDMMYYYY_Reporte_decomisos_SUCURSAL.xlsx
DDMMYYYY_Gastos_por_periodo_SUCURSAL.xlsx
DDMMYYYY_Ingresos_de_mercaderia_SUCURSAL.xlsx
DDMMYYYY_Productos_Beta_SUCURSAL.xlsx

# ./descargas/comprobantes/
DDMMYYYY_SUCURSAL.xlsx
```

**DDMMYYYY** = fecha en formato 11052026 (día-mes-año sin separadores)

---

## 5. Archivos de Documentación

- `UPPERCASE.md` para docs de nivel proyecto: `ARCHITECTURE.md`, `ROADMAP.md`
- `lowercase_snake.md` para docs de referencia técnica en subdirectorios

---

## 6. SQL — Estilo de Queries

```sql
-- ✅ Keywords en MAYÚSCULAS
SELECT v.fecha, v.sucursal, SUM(v.total_vtas) AS ventas_brutas
FROM ventas v
JOIN dim_fechas df ON df.fecha_iso = v.fecha
LEFT JOIN tiendas t ON t.nombre_datalive = v.sucursal
WHERE v.fecha BETWEEN '2026-01-01' AND '2026-05-11'
  AND t.modelo = 'Propio'
GROUP BY v.fecha, v.sucursal
ORDER BY v.fecha DESC, ventas_brutas DESC;

-- ✅ Alias de tabla: 1-2 letras, inicial de la tabla
-- ventas → v, gastos → g, tiendas → t, dim_fechas → df

-- ✅ CTEs para lógica compleja (solo cuando no hay template-tags en Metabase)
WITH gastos_dia AS (
    SELECT fecha, sucursal, SUM(monto) AS total
    FROM gastos
    GROUP BY fecha, sucursal
)
SELECT v.fecha, v.sucursal, v.total_vtas, gd.total AS gastos
FROM ventas v
JOIN gastos_dia gd ON gd.fecha = v.fecha AND gd.sucursal = v.sucursal;

-- ✅ COALESCE explícito para tipo_gasto
COALESCE(g.tipo_gasto_auto, g.tipo_gasto, 'SIN CLASIFICAR') AS categoria
```

---

## 7. Git

### Commits
- Formato: `tipo: descripción concisa`
- Tipos: `feat`, `fix`, `chore`, `docs`, `sql`, `refactor`, `perf`
- Ej: `sql: agregar índices de performance en ventas y gastos`
- Ej: `feat: implementar v_kpis_diarios con ratio gasto/venta`

### Branches
- `main` — producción
- `feat/nombre-feature` — nuevas funcionalidades
- `fix/descripcion-bug` — correcciones
- `sql/nombre-migracion` — cambios de schema
