# BUSINESS_RULES.md — Reglas de Negocio

> Reglas que NO deben romperse. Encodean decisiones de negocio, no decisiones técnicas.
> Actualizar cuando el negocio cambia, no cuando cambia el código.

---

## 1. Reglas de Clasificación de Gastos

### Taxonomía Enterprise de tipo_gasto_auto (implementada 2026-05-12)

El campo `tipo_gasto_auto` usa exclusivamente estos 6 rubros enterprise:

| Rubro | Descripción | % monto aprox | Ejemplos |
|-------|-------------|---------------|----------|
| **ESTRUCTURAL** | Costos fijos que no varían con la operación | ~47% | Sueldos, alquiler, expensas, seguro |
| **VARIABLE** | Insumos, bebidas, mercadería operativa | ~34% | Bebidas, insumos cocina, proveedores directos |
| **OPERATIVO** | Servicios, mantenimiento, limpieza, abonos | ~8% | Internet, luz, fumigación, reparaciones, contador |
| **IMPUESTOS** | Cargas fiscales y tasas | ~0.6% | AFIP, ARBA, AGIP, IIBB, ABL |
| **LOGISTICA** | Motos, fletes, traslados | ~0.6% | Moto cabildo, traslados, fletes |
| **RIESGO** | Ambiguo, sin descripción, alta variabilidad | ~0.3% | "varios", "gastos varios", sin desc |

### Gastos estructurales (bajo riesgo operativo)
El rubro ESTRUCTURAL (~47% del monto total) no requiere monitoreo anti-fraude de rutina:
- Sueldos y franqueros (~28% del total)
- Alquiler y expensas (~15% del total)

Excluir ESTRUCTURAL deja el ~53% restante para análisis de riesgo real.

### Gastos de "alto riesgo" (siempre retener en análisis)
- **VARIABLE** (~34%) — incluye proveedores directos: verificar montos vs histórico
- **RIESGO** (~0.3%) — descripciones ambiguas: revisión manual obligatoria
- Gastos con `tipo_gasto_auto IS NULL` (~8%) — no cubiertos por reglas: revisar mensualmente

### Regla de clasificación en SQL
```sql
-- SIEMPRE usar esta expresión para categoría de gasto:
COALESCE(g.tipo_gasto_auto, g.tipo_gasto, 'SIN CLASIFICAR') AS categoria

-- Para análisis enterprise, usar solo tipo_gasto_auto:
COALESCE(g.tipo_gasto_auto, 'SIN CLASIFICAR') AS rubro_enterprise
```

### `tipo_gasto` es inmutable
El campo `tipo_gasto` refleja exactamente lo que el portal Datalive registra. Es la fuente de verdad del operador. **Nunca modificarlo**. La categorización automática va en `tipo_gasto_auto`.

### Cobertura de clasificación (meta)
- Meta: `tipo_gasto_auto IS NOT NULL` >= 92% de registros
- Alerta: cobertura < 90%
- Crítico: cobertura < 85%
- Reclasificar mensualmente con: `python src/clasificador.py --reset`

---

## 2. Reglas de Alertas

### Cobertura de datos
- **Alerta:** sucursal activa sin datos por 1 día hábil
- **Crítico:** sucursal activa sin datos por 2+ días hábiles consecutivos
- Los fines de semana tienen menor cobertura esperada (algunas sucursales no abren)

### Ratio gasto/venta
- **Normal:** < 30%
- **Advertencia:** 30-35%
- **Alerta:** > 35%
- **Crítico:** > 50% (posible fraude o error de datos)

### Gasto individual
- **Alerta:** gasto individual > percentil 99 histórico de esa sucursal
- **Crítico:** gasto individual > 2x el percentil 99 histórico

### Faltante de caja
- Cualquier discrepancia entre `vtas_efectivo` declarado y los arqueos es una alerta

---

## 3. Reglas de Sucursales

### Modelo de negocio
- **Propio:** sucursal operada directamente (máximo control)
- **Franquicia:** operada por franquiciado (menor control, requiere más monitoreo)
- **CD:** Centro de distribución (no genera ventas al público)

### Nombre de sucursal = contrato
El campo `nombre_datalive` en la tabla `tiendas` es el identificador de negocio de cada sucursal. Si el portal Datalive cambia el nombre de una sucursal, se debe actualizar `tiendas.nombre_datalive` Y actualizar cualquier regla que dependa del nombre.

### Sucursales inactivas
Las sucursales con `estado = 'Cerrado'` en `tiendas` no se incluyen en los checks de cobertura ni en los dashboards operativos. Sí se incluyen en análisis históricos.

---

## 4. Reglas de Datos

### Fuente primaria
PostgreSQL es la fuente de verdad. SQLite es backup/legacy y puede quedar desfasado.

### Integridad temporal
Todos los registros tienen fecha. Ningún análisis debe hacerse sin filtro de fecha para evitar performance degradada y datos históricos irrelevantes.

### Deduplicación
La deduplicación la resuelven las constraints UNIQUE de las tablas. El consolidador no inserta duplicados. Si se detectan duplicados, la causa es una modificación fuera del pipeline normal.

### Periodo mínimo de análisis
Para análisis estadísticos (percentiles, promedios históricos, benchmarks): mínimo 30 días de datos.

---

## 5. Reglas de Presentación en Metabase

### Audiencias y permisos
- **CEO/CFO:** dashboard ejecutivo, sin datos raw, KPIs agregados por semana/mes
- **Supervisores:** dashboard por sucursal, datos diarios de sus sucursales asignadas
- **Auditoría/Finanzas:** acceso completo al dashboard anti-fraude, gastos individuales
- **Operaciones:** stock y productos

### Datos sensibles
Los montos individuales de gastos son datos sensibles. No deben exponerse en dashboards públicos o de supervisores sin filtro de sucursal propia.

### Formato de valores monetarios
- Moneda: pesos argentinos (ARS)
- Formato: `$1.234.567` (separador de miles con punto, sin decimales para grandes valores)
- En las tablas de Metabase configurar como "Currency" con localización argentina

---

## 6. Reglas de Evolución del Sistema

### Nuevas sucursales
Cuando se agrega una sucursal, el auto-registro crea un registro con `id_tienda = 'AUTO-XXXX'`. Un humano debe completar los datos de metadata (modelo, supervisor, provincia) para que aparezca correctamente en los dashboards.

### Nuevas categorías de gasto
Las categorías nuevas solo se agregan vía `reglas_clasificacion`. Nunca modificar el código de `clasificador.py` para casos específicos — la DB es la fuente de reglas.

### Umbrales de alerta
Los umbrales (35%, 30%, percentil 99) son configuración de negocio. Cambiarlos requiere validación con el equipo de auditoría, no solo un commit.
