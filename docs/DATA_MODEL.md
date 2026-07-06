# DATA_MODEL.md — Modelo de Datos AuditFlow

> Fuente de verdad para el schema de PostgreSQL. Mantener sincronizado con `db/init.sql`.

---

## 1. Diagrama Entidad-Relación (simplificado)

```
tiendas ──────────────────────────────────────────────────┐
  id_tienda (PK)                                           │
  nombre_datalive                                          │ JOIN ventas.sucursal
  modelo, supervisor, provincia                            │
                                                           │
ventas ──────────────────────────────────────────────────►┘
  id (PK)
  fecha (DATE)          ◄─── JOIN dim_fechas.fecha_iso
  sucursal (TEXT)
  cod_caja (TEXT)
  UNIQUE(fecha, sucursal, cod_caja)

gastos ──────────────────────────────────────────────────►tiendas (via sucursal)
  id (PK)
  fecha (DATE)          ◄─── JOIN dim_fechas.fecha_iso
  sucursal (TEXT)
  descripcion, monto
  tipo_gasto (TEXT)     ← original scraper, READ-ONLY
  tipo_gasto_auto (TEXT) ← clasificador.py, editable
  UNIQUE(fecha, sucursal, descripcion, monto)

ventas_producto
  id (PK)
  fecha (DATE)          ◄─── JOIN dim_fechas.fecha_iso
  sucursal (TEXT)
  cod_caja, cod_producto
  UNIQUE(fecha, sucursal, cod_caja, cod_producto)

comandas
  id (PK)
  fecha (DATE)
  sucursal (TEXT)
  cod_comanda (TEXT)
  UNIQUE(fecha, sucursal, cod_comanda)

decomisos  [fecha = TEXT DDMMYYYY — NO migrada]
  id (PK)
  fecha (TEXT)          ◄─── JOIN dim_fechas.fecha_ddmmyyyy
  sucursal (TEXT)

ingresos_mercaderia  [fecha = TEXT DDMMYYYY — NO migrada]
  id (PK)
  fecha (TEXT)          ◄─── JOIN dim_fechas.fecha_ddmmyyyy
  cod_producto (TEXT)

dim_fechas  [tabla calendario 2025-2027]
  fecha_ddmmyyyy (PK TEXT)
  fecha_iso (DATE)
  anio(INT), mes(INT), dia(INT), trimestre(INT), semana(INT),
  dia_semana(TEXT "Lunes"...), nombre_mes(TEXT), es_fin_semana(INTEGER 0/1)
  NOTA: columna "nombre_dia" NO existe — usar dia_semana
```

---

## 2. Tablas — Definición Completa

### `tiendas`
| Columna | Tipo | Notas |
|---------|------|-------|
| id_tienda | TEXT PK | "AUTO-XXXX" si auto-registrado |
| nombre | TEXT | Nombre comercial |
| nombre_datalive | TEXT | Nombre exacto en el portal |
| banner | TEXT | Marca/franquicia |
| modelo | TEXT | Propio / Franquicia / CD |
| estado | TEXT | Activo / Cerrado |
| supervisor | TEXT | Nombre del supervisor |
| provincia | TEXT | Provincia argentina |

### `ventas`
| Columna | Tipo | Notas |
|---------|------|-------|
| id | SERIAL PK | |
| fecha | DATE | Migrada desde TEXT DDMMYYYY |
| sucursal | TEXT | Match con tiendas.nombre_datalive |
| cod_caja | TEXT | Identificador de caja |
| tot_comandas | FLOAT | Cantidad de comandas |
| total_vtas | FLOAT | Total ventas brutas |
| vtas_efectivo | FLOAT | Ventas en efectivo |
| vtas_online | FLOAT | Ventas online/delivery |
| total_gastos | FLOAT | Suma gastos del día |
| neto_dia | FLOAT | total_vtas - total_gastos |

### `gastos`
| Columna | Tipo | Notas |
|---------|------|-------|
| id | SERIAL PK | |
| fecha | DATE | Migrada |
| sucursal | TEXT | |
| descripcion | TEXT | Descripción del gasto |
| monto | FLOAT | |
| tipo_gasto | TEXT | Original del scraper — NO modificar |
| tipo_gasto_auto | TEXT | Clasificación automática (clasificador.py) |
| grupo_gasto | TEXT | Agrupación del portal |

**Regla crítica de consulta:**
```sql
COALESCE(tipo_gasto_auto, tipo_gasto, 'SIN CLASIFICAR') AS categoria
```

### `dim_fechas` (calendario)
| Columna | Tipo | Notas |
|---------|------|-------|
| fecha_ddmmyyyy | TEXT PK | Ej: "11052026" |
| fecha_iso | DATE | Ej: 2026-05-11 |
| anio | INT | |
| mes | INT | 1-12 |
| semana | INT | ISO week |
| dia_semana | INT | 1=Lunes |
| nombre_dia | TEXT | "Lunes" |
| nombre_mes | TEXT | "Mayo" |
| es_fin_semana | BOOLEAN | |

---

## 3. Vistas Semánticas

### `v_ventas_tiendas`
```sql
-- Vista principal de Metabase. JOIN ventas + tiendas + gastos agregados.
-- NO dropear sin recrear en el mismo bloque (v_metabase_rentabilidad depende de ella).
SELECT
    v.*,
    t.modelo,
    t.supervisor,
    t.provincia,
    t.banner,
    COALESCE(g.total_gastos_dia, 0) AS gastos_dia
FROM ventas v
LEFT JOIN tiendas t ON t.nombre_datalive = v.sucursal
LEFT JOIN (
    SELECT fecha, sucursal, SUM(monto) AS total_gastos_dia
    FROM gastos
    GROUP BY fecha, sucursal
) g ON g.fecha = v.fecha AND g.sucursal = v.sucursal
```

### `v_metabase_rentabilidad`
Depende de `v_ventas_tiendas`. Calcula margen neto y ratio gasto/venta por sucursal.

---

## 4. Reglas de Integridad

### Formato de fechas
| Tabla | Tipo fecha | Formato | JOIN con dim_fechas |
|-------|-----------|---------|-------------------|
| ventas | DATE | — | `df.fecha_iso = v.fecha` |
| gastos | DATE | — | `df.fecha_iso = g.fecha` |
| ventas_producto | DATE | — | `df.fecha_iso = vp.fecha` |
| decomisos | TEXT | DDMMYYYY | `df.fecha_ddmmyyyy = d.fecha` |
| ingresos_mercaderia | TEXT | DDMMYYYY | `df.fecha_ddmmyyyy = im.fecha` |

### Anti-duplicados
- `consolidador.py` trackea archivos en `archivos_procesados`. NO borrar esta tabla.
- Las constraints UNIQUE en ventas/gastos/comandas son la segunda línea de defensa.

### Clasificación de gastos
- `tipo_gasto` → campo del scraper, inmutable, fuente de verdad del portal
- `tipo_gasto_auto` → clasificador.py, modificable
- Para reclasificar: `INSERT/UPDATE reglas_clasificacion` + `python src/clasificador.py --reset`

---

## 5. Categorías de Gastos (reglas_clasificacion)

| Categoría | % del total | Riesgo |
|-----------|------------|--------|
| Sueldos | ~27% | Bajo (excluir del análisis AF) |
| Alquiler | ~15% | Bajo |
| Pago Remito | ~10% | Bajo |
| Varios | ~25% | **Alto** |
| Proveedores varios | ~15% | **Alto** |
| Reparaciones y Mantenimiento | ~1.2% | **Alto** |
| SIN TIPO | ~1.2% | **Alto** |

**Gastos "sin riesgo" a excluir del análisis anti-fraude:**
Sueldos + Alquiler + Pago Remito ≈ 53% del total

---

## 6. Índices Recomendados

```sql
-- Índices creados (2026-05-12) — ver sql/migrations/20260512_fase1_indices_performance.sql
-- idx_dim_fechas_iso        ON dim_fechas(fecha_iso)       ← crítico para JOINs de vistas
-- idx_gastos_fecha_sucursal ON gastos(fecha, sucursal)     ← crítico para v_kpis_diarios
-- idx_gastos_tipo_auto      ON gastos(tipo_gasto_auto)
-- idx_ventas_fecha          ON ventas(fecha)               ← activo en EXPLAIN ANALYZE
-- idx_ventas_fecha_sucursal ON ventas(fecha, sucursal)
```

Además existen los UNIQUE indexes de las constraints:
- `ventas_fecha_sucursal_cod_caja_key` en ventas(fecha, sucursal, cod_caja)
- `gastos_fecha_sucursal_descripcion_monto_key` en gastos(fecha, sucursal, descripcion, monto)

Ver [../sql/indexes/](../sql/indexes/) para scripts completos.

### Nota sobre ventas.cod_caja
`ventas.cod_caja` es NULL en todos los registros. El scraper descarga totales diarios por sucursal, no por caja individual. Un registro en ventas = un día de una sucursal.
