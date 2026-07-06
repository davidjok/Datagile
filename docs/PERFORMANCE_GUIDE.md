# PERFORMANCE_GUIDE.md — Guía de Performance

> PostgreSQL + Metabase en AuditFlow. Qué medir, cuándo actuar, cómo resolver.

---

## 1. Contexto de Volumen

| Tabla | Crecimiento estimado | Registros aprox. (1 año) |
|-------|---------------------|--------------------------|
| ventas | ~48 sucursales × 2 cajas × 365 días | ~35,000 |
| gastos | ~48 sucursales × ~5 gastos/día | ~88,000 |
| comandas | ~48 sucursales × ~50 comandas/día | ~876,000 |
| ventas_producto | ~48 × ~30 productos × 365 | ~525,000 |
| decomisos | ~48 × ~3/día | ~53,000 |

A este volumen, PostgreSQL no requiere particionamiento. Los índices son suficientes.

---

## 2. Índices — Cuándo y Cuáles

### Índices críticos (crear inmediatamente)

```sql
-- ventas: filtros más comunes en Metabase
CREATE INDEX IF NOT EXISTS idx_ventas_fecha
    ON ventas(fecha);
CREATE INDEX IF NOT EXISTS idx_ventas_sucursal
    ON ventas(sucursal);
CREATE INDEX IF NOT EXISTS idx_ventas_fecha_sucursal
    ON ventas(fecha, sucursal);

-- gastos: análisis anti-fraude
CREATE INDEX IF NOT EXISTS idx_gastos_fecha_sucursal
    ON gastos(fecha, sucursal);
CREATE INDEX IF NOT EXISTS idx_gastos_tipo_auto
    ON gastos(tipo_gasto_auto);
CREATE INDEX IF NOT EXISTS idx_gastos_monto
    ON gastos(monto);

-- dim_fechas: JOINs de calendario
CREATE INDEX IF NOT EXISTS idx_dim_fechas_iso
    ON dim_fechas(fecha_iso);

-- comandas: consultas por sucursal y fecha
CREATE INDEX IF NOT EXISTS idx_comandas_fecha_sucursal
    ON comandas(fecha, sucursal);
```

### Cuándo crear un índice nuevo
1. `EXPLAIN ANALYZE` muestra `Seq Scan` en tabla > 10,000 filas
2. La columna aparece en WHERE o JOIN de queries lentas
3. La selectividad estimada es < 10% (la columna filtra bien)

### Cuándo NO crear un índice
- Tablas pequeñas (< 1,000 filas) — `tiendas`, `reglas_clasificacion`
- Columnas con muy baja cardinalidad usadas solas (ej: `turno` con 2 valores)
- Índices redundantes (columna ya cubierta por índice compuesto)

---

## 3. Materialized Views — Cuándo Materializar

### Candidatas a materializar

```sql
-- mv_ventas_mensual: agregado mensual pesado
CREATE MATERIALIZED VIEW mv_ventas_mensual AS
SELECT
    DATE_TRUNC('month', fecha) AS mes,
    sucursal,
    SUM(total_vtas) AS ventas_brutas,
    SUM(vtas_efectivo) AS vtas_efectivo,
    SUM(tot_comandas) AS comandas,
    COUNT(DISTINCT cod_caja) AS cajas
FROM ventas
GROUP BY 1, 2
WITH DATA;

CREATE UNIQUE INDEX ON mv_ventas_mensual(mes, sucursal);

-- Refresh diario (agregar al scheduler)
REFRESH MATERIALIZED VIEW CONCURRENTLY mv_ventas_mensual;
```

### Regla de decisión
| Situación | Acción |
|-----------|--------|
| Query < 500ms en producción | Vista normal (VIEW) |
| Query 500ms-5s, se consulta > 10x/día | Materialized View |
| Query > 5s siempre | Revisar JOIN + índices primero |
| Datos en tiempo real requeridos | Vista normal (no materializar) |

---

## 4. EXPLAIN ANALYZE — Cómo Leer

```sql
-- Patrón de diagnóstico
EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
SELECT ...;

-- Señales de alerta
-- ❌ Seq Scan en tabla grande
-- ❌ Hash Join con rows_estimated >> rows_actual (estadísticas desactualizadas)
-- ❌ Sort + Materialize (falta índice de ordenamiento)
-- ❌ Nested Loop con tabla grande en el inner

-- ✅ Index Scan / Bitmap Index Scan
-- ✅ Rows estimated ≈ rows actual
-- ✅ Total cost < 1000 para queries de Metabase
```

### Actualizar estadísticas
```sql
-- Si rows_estimated está muy desviado
ANALYZE ventas;
ANALYZE gastos;
-- O todo:
ANALYZE;
```

---

## 5. Queries Problemáticos Conocidos

### Metabase Card 47 — Gastos por sucursal (lenta)
```sql
-- Problema: JOIN sin índice en tipo_gasto_auto
-- Fix: índice en gastos(tipo_gasto_auto) + usar v_gastos_clasificados
```

### Consultas con LIKE '%texto%'
```sql
-- ❌ Lento: no puede usar índice B-tree
WHERE descripcion LIKE '%sueldos%'

-- ✅ Mejor: índice GIN con pg_trgm
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE INDEX idx_gastos_desc_trgm ON gastos USING gin(descripcion gin_trgm_ops);
```

---

## 6. Monitoring de Performance

```bash
# Queries lentas en PostgreSQL
docker exec -i postgres_datalive psql -U postgres -d datalive -c "
SELECT query, calls, total_exec_time/calls AS avg_ms, rows
FROM pg_stat_statements
ORDER BY avg_ms DESC
LIMIT 10;"

# Tamaño de tablas e índices
docker exec -i postgres_datalive psql -U postgres -d datalive -c "
SELECT relname, pg_size_pretty(pg_total_relation_size(relid))
FROM pg_catalog.pg_statio_user_tables
ORDER BY pg_total_relation_size(relid) DESC;"

# Índices no usados (candidatos a eliminar)
docker exec -i postgres_datalive psql -U postgres -d datalive -c "
SELECT indexrelname, idx_scan
FROM pg_stat_user_indexes
WHERE idx_scan = 0 AND indexrelname NOT LIKE '%_pkey';"
```

---

## 7. Checklist de Performance Antes de Producción

- [ ] `EXPLAIN ANALYZE` en los 5 queries más frecuentes de Metabase
- [ ] Índices críticos creados (ver sección 2)
- [ ] `ANALYZE` ejecutado después de carga masiva de datos
- [ ] Sin `Seq Scan` en tablas > 10,000 filas en queries de Metabase
- [ ] Materialized views con refresh programado en scheduler.py
- [ ] `pg_stat_statements` habilitado para monitoring continuo
