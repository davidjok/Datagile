# DATASET_CATALOG.md — Catálogo de Datasets

> Inventario de todas las fuentes de datos disponibles. Fuente de verdad para qué datos existen y cómo usarlos en Metabase.

---

## 1. Tablas Base (CAPA 0)

### `ventas`
- **Qué contiene:** Resumen diario de caja por sucursal (una fila por caja por día)
- **Volumen:** ~35,000 filas/año
- **Fecha:** `fecha DATE` — filtrar con `BETWEEN '2026-01-01' AND '2026-05-11'`
- **Join tiendas:** `tiendas.nombre_datalive = ventas.sucursal`
- **Join calendario:** `dim_fechas.fecha_iso = ventas.fecha`
- **Columnas clave:** `total_vtas`, `vtas_efectivo`, `vtas_online`, `tot_comandas`, `neto_dia`
- **Usar para:** Análisis de ventas, tickets, mix de canales

### `gastos`
- **Qué contiene:** Gastos individuales por sucursal y día
- **Volumen:** ~88,000 filas/año
- **Fecha:** `fecha DATE`
- **Clasificación:** `COALESCE(tipo_gasto_auto, tipo_gasto, 'SIN CLASIFICAR')`
- **IMPORTANTE:** `tipo_gasto` es read-only. Solo modificar `tipo_gasto_auto`
- **Usar para:** Análisis de gastos, detección de fraude, auditoría

### `comandas`
- **Qué contiene:** Órdenes individuales de venta
- **Volumen:** ~876,000 filas/año
- **Usar para:** Análisis granular de tickets, breakdown por tipo de orden

### `decomisos`
- **Qué contiene:** Mermas y productos decomisados por sucursal
- **Fecha:** `fecha TEXT DDMMYYYY` — JOIN con `dim_fechas.fecha_ddmmyyyy`
- **Usar para:** Control de mermas, análisis de decomisos vs ventas
- **Estado:** Fecha NO migrada a DATE aún

### `ingresos_mercaderia`
- **Qué contiene:** Recepciones de mercadería (actualmente 0 filas)
- **Fecha:** `fecha TEXT DDMMYYYY`
- **Estado:** Sin datos. Tabla lista para cuando el portal lo exponga

### `ventas_producto`
- **Qué contiene:** Ventas por producto, caja y día
- **Volumen:** ~525,000 filas/año
- **Usar para:** Control de stock, análisis de producto más vendido

---

## 2. Tablas de Soporte

### `tiendas`
- **Qué contiene:** Maestro de sucursales con metadata (modelo, supervisor, provincia)
- **Volumen:** ~48-60 filas
- **Join:** `nombre_datalive` ↔ `ventas.sucursal` / `gastos.sucursal`
- **Columnas útiles:** `modelo`, `supervisor`, `provincia`, `banner`, `estado`

### `dim_fechas`
- **Qué contiene:** Calendario 2025-2027 con dimensiones de tiempo
- **Volumen:** 1,095 filas
- **Join con DATE:** `fecha_iso = ventas.fecha`
- **Join con DDMMYYYY:** `fecha_ddmmyyyy = decomisos.fecha`
- **Columnas útiles:** `anio`, `mes`, `semana`, `nombre_dia`, `nombre_mes`, `es_fin_semana`

### `reglas_clasificacion`
- **Qué contiene:** Reglas keyword → categoría para `clasificador.py`
- **Volumen:** 280 reglas activas (2026-05-12)
- **Campos:** `keyword` (substring match, case-insensitive), `categoria`, `prioridad` (menor = ejecuta primero), `activa`
- **Categorías válidas de tipo_gasto_auto:** `ESTRUCTURAL`, `VARIABLE`, `OPERATIVO`, `IMPUESTOS`, `LOGISTICA`, `RIESGO`
- **Orden de matching:** `ORDER BY prioridad ASC, LENGTH(keyword) DESC` — prioridad más baja y keyword más larga gana
- **Modificar:** Solo INSERT/UPDATE en esta tabla, luego `python src/clasificador.py --reset`
- **Sincronización:** Cambios en SQLite deben replicarse a PostgreSQL manualmente (ver PB-06 en OPERATIONS_PLAYBOOK.md)

#### tipo_gasto_auto — valores posibles

| Valor | Descripción | Prioridad típica |
|-------|-------------|-----------------|
| `ESTRUCTURAL` | Costos fijos: sueldos, alquiler, expensas, seguros | 2–4 |
| `VARIABLE` | Insumos operativos: bebidas, cocina, proveedores directos | 5–10 |
| `OPERATIVO` | Servicios y mantenimiento: internet, luz, fumigación, reparaciones | 4–9 |
| `IMPUESTOS` | Cargas fiscales: AFIP, ARBA, AGIP, IIBB, ABL | 2–4 |
| `LOGISTICA` | Motos, traslados, fletes | 3–8 |
| `RIESGO` | Ambiguo, catch-all, alto riesgo | 9–10 |
| `NULL` | Sin regla que matchee — requiere revisión | — |

---

## 3. Vistas Existentes (CAPA 1 y 2)

### `v_ventas_tiendas` (existente)
- **Qué contiene:** JOIN ventas + tiendas + gastos agregados
- **Usar en:** Cards de Metabase que necesitan metadata de tienda
- **ADVERTENCIA:** v_metabase_rentabilidad depende de ella

### `v_metabase_rentabilidad` (existente)
- **Qué contiene:** KPIs de rentabilidad por sucursal
- **Depende de:** `v_ventas_tiendas`

### `v_gastos_clasificados` (activa)
- **Qué contiene:** Gastos + categoría resuelta (`COALESCE(tipo_gasto_auto, tipo_gasto, 'SIN CLASIFICAR')`) + flag `es_riesgo` + metadata de tienda y calendario
- **Script:** `sql/views/v_gastos_clasificados.sql`
- **Campo es_riesgo:** FALSE solo para `Sueldos`, `Alquiler`, `Pago Remito` (bajo riesgo operativo). Actualizar si la taxonomía cambia.
- **Usar en:** Cualquier card de Metabase que filtre o agrupe gastos por categoría

### `v_ventas_enriquecidas` (activa)
- **Qué contiene:** Ventas + KPIs derivados + metadata tienda + calendario
- **Script:** `sql/views/v_ventas_enriquecidas.sql`

### `v_kpis_diarios` (activa)
- **Qué contiene:** Un registro por (fecha, sucursal) con todos los KPIs consolidados
- **Script:** `sql/views/v_kpis_diarios.sql`
- **Columnas clave:** `ventas_brutas`, `gastos_total`, `gastos_riesgo`, `gastos_fijos`, `ratio_gasto_venta`, `semaforo_gasto`
- **Beneficio:** Cards ejecutivos sin lógica de cálculo en Metabase
- **Prerequisito:** `v_ventas_enriquecidas` + `v_gastos_clasificados` deben existir

---

## 4. ¿Qué Dataset Usar Para Cada Análisis?

| Análisis | Dataset Recomendado |
|----------|-------------------|
| Ventas del día/semana/mes | `v_ventas_enriquecidas` (futuro) / `ventas` + `tiendas` |
| Gastos de riesgo | `v_gastos_clasificados` (futuro) / `gastos` con COALESCE |
| KPIs ejecutivos consolidados | `v_kpis_diarios` (futuro) |
| Detalle de comandas | `comandas` directamente |
| Decomisos vs ventas | `decomisos` + `ventas` (JOIN por fecha/sucursal) |
| Ventas por producto | `ventas_producto` + `tiendas` |
| Tiendas activas/inactivas | `tiendas` directamente |
| Análisis temporal (semana/mes) | Cualquier tabla + `dim_fechas` |

---

## 5. Restricciones de Uso en Metabase

| Dataset | ¿Se puede usar en Metabase? | Notas |
|---------|----------------------------|-------|
| `ventas` | ✅ | Filtrar siempre por fecha |
| `gastos` | ✅ | Usar COALESCE para tipo_gasto |
| `comandas` | ✅ | Poner LIMIT — es la tabla más grande |
| `decomisos` | ✅ | JOIN con `dim_fechas.fecha_ddmmyyyy` |
| `ventas_producto` | ✅ con cuidado | LIMIT obligatorio en queries sin GROUP BY |
| `tiendas` | ✅ | Sin restricciones |
| `dim_fechas` | ✅ | Sin restricciones |
| `archivos_procesados` | ❌ | Solo técnico / debugging |
| `reglas_clasificacion` | ❌ | Solo técnico |
