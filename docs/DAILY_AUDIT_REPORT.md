# Daily Audit Report — 2026-05-12

Fecha objetivo: 2026-05-11 (ayer)
Generado: 2026-05-12

---

## Estado por Dataset

| Dataset | Estado | Filas (PG) | Ultima Fecha (PG) | Gaps (abr-may) | Duplicados | Notas |
|---------|--------|-----------|-------------------|----------------|------------|-------|
| ventas | WARNING | 3.140 | 2026-05-11 | 0 dias | 0 | 100% cod_caja NULL; 39/57 sucursales reportaron ayer |
| gastos | CRITICO | 3.290 | 2026-05-08 | 3 dias (09-11 may) | 0 | Gap activo de 3 dias; ultimo dato es jueves 8-may |
| ventas_producto | CRITICO | 8 | 2026-05-10 | Multiples | 0 | Solo 8 filas en toda la historia; antifraud fallo |
| decomisos | CRITICO | 0 | N/A | Todos | N/A | Tabla vacia; reporte Decomisos_por_periodo fallando |
| ingresos_mercaderia | CRITICO | 0 | N/A | Todos | N/A | Tabla vacia; antifraud fallo |

---

## Gaps de Fechas

### Ventas — sin gaps detectados
Rango analizado: 2026-04-01 a 2026-05-11.
Resultado: 0 dias sin ningun registro. La tabla de ventas tiene continuidad completa.

### Gastos — 3 dias sin datos (CRITICO)
```
2026-05-09
2026-05-10
2026-05-11
```
Ultima fecha con datos: 2026-05-08 (jueves).
Los dias 09 (sabado), 10 (domingo) y 11 (lunes) no tienen ningun registro de gastos.
Nota: sabado y domingo pueden ser esperados si las sucursales no cargan gastos en fin de semana,
pero el lunes 11 deberia tener datos. Confirmar si el scraper de gastos fallo el lunes.

---

## Sucursales sin Reportar Ayer (2026-05-11)

De 43 sucursales activas en ventas, reportaron 39. Las 4 sin datos ayer:

| Sucursal | Cobertura 14 dias | Observacion |
|----------|------------------|-------------|
| (ninguna ausente con nombre exacto) | — | Ver nota abajo |

Nota importante: La query contra `tiendas` retorno 18 sucursales "faltantes" pero esto es un
falso positivo causado por un mismatch de formato en `tiendas.nombre_datalive`. El maestro usa
guion bajo (ej. `B_Mitre`, `Bahia_Blanca`, `Neuquen_Centro`) mientras que `ventas.sucursal`
usa espacios y caracteres reales (`B. Mitre`, `Bahia Blanca`, `Neuquen Centro`).
Las mismas 18 sucursales SI tienen datos en ventas con su nombre correcto.

Sucursales reales que estan en `tiendas` pero NO tienen ningun match historico en `ventas`
(probablemente sin abrir o inactivas): Abasto, Carros_Fabrica_TDE, LP19, Tienda_Empanadas_CENTRAL,
Wilde — estas tienen id_tienda en el maestro pero cero registros en ventas.

Cobertura de ventas 2026-04-28 a 2026-05-11 (14 dias):

| Sucursal | Dias con datos | Cobertura % |
|----------|---------------|-------------|
| Avellaneda | 3/14 | 21.4% — CRITICO |
| Viamonte 2 | 8/14 | 57.1% — WARNING |
| Moreno | 9/14 | 64.3% — WARNING |
| Añelo | 9/14 | 64.3% — WARNING |
| B. Mitre | 10/14 | 71.4% — WARNING |
| Burzaco | 10/14 | 71.4% — WARNING |
| Calasanz | 10/14 | 71.4% — WARNING |
| Ayacucho | 10/14 | 71.4% — WARNING |
| Urquiza | 10/14 | 71.4% — WARNING |
| Triunvirato | 10/14 | 71.4% — WARNING |
| Curapaligue | 10/14 | 71.4% — WARNING |
| San Martin | 10/14 | 71.4% — WARNING |
| Solano | 10/14 | 71.4% — WARNING |
| Plottier | 10/14 | 71.4% — WARNING |
| Neuquén Centenario | 10/14 | 71.4% — WARNING |
| Neuquen Centro | 10/14 | 71.4% — WARNING |
| (otras 25 sucursales) | 11-13/14 | 78.6-92.9% — OK |

Avellaneda con 21.4% es la mas critica: solo 3 dias en 2 semanas.

---

## Consistencia SQLite vs PostgreSQL

| Metrica | SQLite | PostgreSQL | Delta | Estado |
|---------|--------|-----------|-------|--------|
| ventas — total filas | 6.279 | 3.140 | -3.139 | DISCREPANCIA |
| gastos — total filas | 3.291 | 3.290 | -1 | OK (marginal) |
| ventas — max fecha | 31032026 (31-mar-2026) | 2026-05-11 | +41 dias en PG | DESINCRONIZADOS |
| gastos — max fecha | 31012026 (31-ene-2026) | 2026-05-08 | +97 dias en PG | DESINCRONIZADOS |

SQLite esta muy desactualizado:
- ventas: SQLite tiene el doble de filas que PostgreSQL pero la fecha maxima es 31-mar-2026 vs
  11-may-2026 en PostgreSQL. Esto indica que SQLite tiene datos historicos de periodos anteriores
  que PostgreSQL no tiene, y que PostgreSQL tiene datos mas recientes que SQLite no recibio.
  El dual-write esta roto o fue interrumpido en algun momento.
- gastos: Pracricamente alineados en filas (diferencia de 1) pero SQLite tiene el ultimo dato en
  enero 2026 mientras PostgreSQL llega hasta mayo. Dual-write de gastos tampoco esta sincronizado.

El cod_caja es NULL en el 100% de los registros en ambas bases (SQLite: 6279/6279, PostgreSQL: 3140/3140).
Esto es estructural: el reporte consolidado de ventas por periodo no desagrega por caja individual.
La constraint UNIQUE en PostgreSQL es (fecha, sucursal, cod_caja) con cod_caja=NULL, lo que en
PostgreSQL permite multiples NULLs por lo que no genera duplicados — este diseno funciona pero
cod_caja no aporta informacion util actualmente.

---

## Estado de Vistas Productivas

| Vista | Estado | Test (mayo 2026) |
|-------|--------|-----------------|
| v_gastos_clasificados | OK | 252 filas desde 2026-05-01 |
| v_ventas_enriquecidas | OK | 321 filas desde 2026-05-01 |
| v_kpis_diarios | OK | Retorna datos (10 filas 2026-05-08+) |
| v_ventas_tiendas | OK | — |
| v_metabase_rentabilidad | OK | — |

Todas las vistas responden correctamente.

Observacion en v_kpis_diarios: los campos `vtas_efectivo`, `vtas_online` y columnas de gastos
muestran 0 para los registros de 2026-05-11. Esto es consistente con el gap de gastos (no hay
gastos cargados para esa fecha) y con que la columna `vtas_efectivo` en la tabla base es 0 para
muchas sucursales ese dia. Los KPIs de rentabilidad estaran subestimados hasta que se carguen
los gastos del 09-11 de mayo.

---

## Clasificacion de Gastos

| Categoria | Registros | Monto Total | % Registros |
|-----------|-----------|-------------|-------------|
| VARIABLE | 1.177 | $156.932.401 | 35.8% |
| ESTRUCTURAL | 930 | $216.628.313 | 28.3% |
| OPERATIVO | 722 | $38.843.123 | 21.9% |
| SIN CLASIFICAR | 277 | $42.305.803 | 8.4% |
| LOGISTICA | 98 | $2.640.634 | 3.0% |
| IMPUESTOS | 72 | $2.766.043 | 2.2% |
| RIESGO | 14 | $1.526.213 | 0.4% |

Cobertura de clasificacion automatica: 91.6%
SIN CLASIFICAR: 277 registros (8.4%) — ADVERTENCIA (umbral: >5% advertencia, >10% critico)

---

## Metricas de Calidad

| KPI | Valor | Umbral Adv. | Umbral Crit. | Estado |
|-----|-------|-------------|--------------|--------|
| Cobertura sucursales ayer | 39/43 = 90.7% | <45 suc | <40 suc | OK |
| Gastos sin clasificar | 8.4% registros | >5% | >10% | ADVERTENCIA |
| Ratio gasto/venta | N/A (sin gastos 11-may) | >30% | >35% | NO EVALUABLE |
| Sucursales sin match tiendas | 0 (reales) | >0 | >3 | OK* |
| Duplicados ventas | 0 | >0 | >10 | OK |
| Duplicados gastos | 0 | >0 | >10 | OK |
| Gap gastos activo | 3 dias | >1 dia | >2 dias | CRITICO |
| ventas_producto filas | 8 totales | — | — | CRITICO |

*El mismatch de formato entre tiendas.nombre_datalive y ventas.sucursal genera 18 falsos positivos
en queries de cobertura. Ver seccion de Recomendaciones.

- Registros con NULL criticos: cod_caja NULL en 3.140/3.140 filas de ventas (100%) — estructural,
  no es un error de datos sino una limitacion del reporte fuente.
- Duplicados detectados: 0 en ventas, 0 en gastos.

---

## Recomendaciones Inmediatas

1. **GAP GASTOS CRITICO**: Verificar por que el scraper no cargo gastos para los dias 09, 10 y
   11 de mayo. Revisar `scraper.log` para errores del orchestrator en esas fechas. Si fue un fallo
   del scraper, ejecutar `python src/main.py` con `DIAS_ATRAS=4` para recuperar los datos faltantes.
   Sin estos datos, `v_kpis_diarios` y `v_metabase_rentabilidad` muestran neto incorrecto para
   esta semana.

2. **ventas_producto VACIO**: Solo 8 filas totales indica que el antifraud de Productos_Beta fallo
   de forma sostenida. Los 6 reportes antifraud mostraron "Sin datos" hoy. Verificar si el endpoint
   antifraud cambio o si hay un problema de autenticacion. Revisar `debug_screenshots/` para el
   error especifico. Ver OPERATIONS_PLAYBOOK.md seccion antifraud.

3. **AVELLANEDA 21.4% cobertura**: Solo 3 dias de datos en las ultimas 2 semanas. Verificar si
   la sucursal tuvo cierre temporal o si hay un problema de scraping especifico para esa sucursal.

4. **MISMATCH tiendas/ventas**: Normalizar `tiendas.nombre_datalive` para que coincida con los
   nombres reales en `ventas.sucursal` (espacios en lugar de guiones bajos, acentos, etc.), o
   crear una columna `nombre_display` en tiendas. El mismatch hace inutilizables los JOINs con
   tiendas para 16+ sucursales, afectando los KPIs de modelo/supervisor/provincia en Metabase.

5. **SIN CLASIFICAR 8.4%**: Ejecutar `python src/clasificador.py --stats` para identificar que
   descripciones de gastos no tienen regla de clasificacion. Agregar reglas en `reglas_clasificacion`
   para las descripciones mas frecuentes y luego `python src/clasificador.py --todos`.

---

## Recomendaciones de Largo Plazo

1. **Resincronizar SQLite y PostgreSQL**: El dual-write esta desincronizado. SQLite tiene datos
   historicos pre-febrero 2026 que PostgreSQL no tiene (ventas SQLite: 6.279 vs PG: 3.140).
   Evaluar si SQLite sigue siendo necesario como respaldo o si puede descontinuarse a favor de
   solo PostgreSQL. Si se mantiene, reparar el dual-write en `database.py` y hacer un backfill.

2. **Migrar decomisos e ingresos_mercaderia**: Ambas tablas tienen 0 filas en PostgreSQL. Si el
   scraper las descarga, el problema es en el consolidador. Si el scraper tampoco las obtiene,
   verificar los endpoints antifraud correspondientes.

3. **Poblar ventas_producto**: La tabla tiene constraint UNIQUE por (fecha, sucursal, cod_caja,
   cod_producto) pero cod_caja es siempre NULL en las otras tablas. Verificar si este reporte
   requiere un modo de scraping diferente (por sucursal individual, no consolidado).

4. **Agregar NOT NULL a cod_caja si no se usa**: Si cod_caja nunca se pobla desde el reporte
   actual, considerar remover la column o marcarla con un valor placeholder para evitar confusion
   en analisis futuros.

5. **Alertas automaticas de gaps**: Configurar un check diario que alerte si gastos no se
   actualiza en mas de 1 dia. El gap actual de 3 dias no fue detectado hasta esta auditoria manual.
