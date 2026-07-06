-- ============================================================
-- TAREA 1 (CORREGIDA): Filtros de Fecha Mensuales — Field Filter Nativo
-- Archivo:  tarea1_filtros_mensuales.sql
-- Target:   Metabase Native Query Cards
-- Versión:  v2 — Corrección de bug: DATE_TRUNC manual → Field Filter nativo
-- ============================================================
-- DIAGNÓSTICO DEL BUG ANTERIOR:
--   El enfoque [[AND DATE_TRUNC('month', fecha::date) = DATE_TRUNC('month', {{mes}}::date)]]
--   con variable de tipo "Text" o "Date" hacía que Metabase inyectara un valor
--   puntual (ej: '2026-06-01'), no un rango. El resultado era que el WHERE
--   comparaba DATE_TRUNC(fecha) = '2026-06-01' y solo matcheaba el día 1 del mes.
--
-- SOLUCIÓN — Field Filter Nativo de Metabase:
--   Con la sintaxis [[AND {{fecha_filtro}}]], Metabase toma el control total:
--   cuando el usuario elige "Junio 2026" en el widget "Month and Year",
--   Metabase inyecta automáticamente el rango completo:
--       fecha >= '2026-06-01' AND fecha < '2026-07-01'
--   Esto es correcto, eficiente y aprovecha los índices de la columna fecha.
--
-- REGLA DE ORO: No se tocan las tablas ni vistas del VPS. Solo SQL de tarjetas.
-- ============================================================


-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
-- CARD A — Resumen mensual de VENTAS por sucursal
-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
--
-- ╔══════════════════════════════════════════════════════════╗
-- ║  CONFIGURACIÓN EN METABASE (hacer UNA VEZ por tarjeta)  ║
-- ╠══════════════════════════════════════════════════════════╣
-- ║  1. Abre la tarjeta → Editor SQL (lápiz).               ║
-- ║  2. Panel derecho → clic en la variable "fecha_filtro". ║
-- ║  3. Variable type: ►► Field Filter ◄◄ (NO "Text").      ║
-- ║  4. Field to map to:                                     ║
-- ║       Tabla: ventas  →  Columna: fecha                   ║
-- ║     (Si no aparece, escribe "fecha" en el buscador.)     ║
-- ║  5. Filter widget type: ►► Month and Year ◄◄             ║
-- ║  6. Required: NO (el filtro es opcional).                ║
-- ║  7. Guardar la tarjeta.                                  ║
-- ║  8. En el DASHBOARD → "Add a filter":                    ║
-- ║       Tipo: Time → "Month and Year"                      ║
-- ║       Conectar al campo "fecha_filtro" de esta tarjeta.  ║
-- ╚══════════════════════════════════════════════════════════╝

SELECT
    DATE_TRUNC('month', fecha::date)::date               AS periodo,
    TO_CHAR(DATE_TRUNC('month', fecha::date), 'Mon YYYY') AS mes_label,
    sucursal,
    supervisor,
    modelo,

    -- Métricas de ventas del mes completo
    SUM(total_vtas)                                      AS ventas_brutas_mes,
    SUM(vtas_efectivo)                                   AS vtas_efectivo_mes,
    SUM(vtas_online)                                     AS vtas_online_mes,
    SUM(tot_comandas)                                    AS comandas_mes,

    -- Ticket promedio mensual (protegido contra división por cero)
    ROUND(
        SUM(total_vtas) / NULLIF(SUM(tot_comandas), 0)
    , 2)                                                 AS ticket_promedio_mes,

    -- % mix de canales
    ROUND(
        SUM(vtas_efectivo) / NULLIF(SUM(total_vtas), 0) * 100
    , 1)                                                 AS pct_efectivo_mes,

    COUNT(DISTINCT fecha::date)                          AS dias_con_datos

FROM v_ventas_enriquecidas

WHERE 1=1
  -- ▼▼▼ FIELD FILTER NATIVO — Metabase inyecta el rango completo del mes ▼▼▼
  -- Cuando el usuario elige "Junio 2026", Metabase genera:
  --   fecha >= '2026-06-01' AND fecha < '2026-07-01'
  -- El [[ ]] lo hace OPCIONAL: sin selección, trae todos los meses.
  [[AND {{fecha_filtro}}]]
  -- ▲▲▲ NO escribir "fecha =" ni "DATE_TRUNC" aquí. Metabase lo hace solo. ▲▲▲

GROUP BY
    DATE_TRUNC('month', fecha::date),
    sucursal,
    supervisor,
    modelo

ORDER BY
    periodo DESC,
    ventas_brutas_mes DESC;


-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
-- CARD B — Resumen mensual de GASTOS por sucursal y categoría
-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
--
-- ╔══════════════════════════════════════════════════════════╗
-- ║  CONFIGURACIÓN EN METABASE                              ║
-- ╠══════════════════════════════════════════════════════════╣
-- ║  1. Variable "fecha_filtro" → Variable type: Field Filter║
-- ║  2. Field to map to:                                     ║
-- ║       Tabla: gastos  →  Columna: fecha                   ║
-- ║     IMPORTANTE: mapear a la tabla BASE "gastos",         ║
-- ║     no a la vista v_gastos_clasificados, porque Metabase ║
-- ║     necesita la columna física para el Field Filter.     ║
-- ║  3. Filter widget type: Month and Year                   ║
-- ║  4. Required: NO                                         ║
-- ║  5. En el DASHBOARD: conectar al mismo filtro de mes     ║
-- ║     que la Card A (un solo widget controla ambas).       ║
-- ╚══════════════════════════════════════════════════════════╝

SELECT
    DATE_TRUNC('month', fecha::date)::date               AS periodo,
    TO_CHAR(DATE_TRUNC('month', fecha::date), 'Mon YYYY') AS mes_label,
    sucursal,
    supervisor,
    modelo,
    categoria,
    categoria_cfo,

    -- Totales mensuales del gasto
    SUM(monto)                                           AS gasto_total_mes,
    COUNT(id)                                            AS cant_registros,

    -- % de la categoría sobre el total de gastos de la sucursal en el mes
    ROUND(
        SUM(monto) / NULLIF(
            SUM(SUM(monto)) OVER (
                PARTITION BY DATE_TRUNC('month', fecha::date), sucursal
            )
        , 0) * 100
    , 1)                                                 AS pct_sobre_gasto_total

FROM v_gastos_clasificados

WHERE 1=1
  -- ▼▼▼ FIELD FILTER NATIVO ▼▼▼
  [[AND {{fecha_filtro}}]]

GROUP BY
    DATE_TRUNC('month', fecha::date),
    sucursal,
    supervisor,
    modelo,
    categoria,
    categoria_cfo

ORDER BY
    periodo DESC,
    gasto_total_mes DESC;


-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
-- CARD C — KPIs mensuales consolidados (ventas + gastos + ratios)
-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
--
-- ╔══════════════════════════════════════════════════════════╗
-- ║  CONFIGURACIÓN EN METABASE                              ║
-- ╠══════════════════════════════════════════════════════════╣
-- ║  1. Variable "fecha_filtro" → Variable type: Field Filter║
-- ║  2. Field to map to:                                     ║
-- ║       Tabla: ventas  →  Columna: fecha                   ║
-- ║     (v_kpis_diarios viene de ventas como fuente raíz)    ║
-- ║  3. Filter widget type: Month and Year                   ║
-- ║  4. Required: NO                                         ║
-- ╚══════════════════════════════════════════════════════════╝

SELECT
    DATE_TRUNC('month', fecha::date)::date               AS periodo,
    TO_CHAR(DATE_TRUNC('month', fecha::date), 'Mon YYYY') AS mes_label,
    sucursal,
    supervisor,
    modelo,

    SUM(ventas_brutas)                                   AS ventas_mes,
    SUM(gastos_total)                                    AS gastos_mes,
    SUM(gastos_riesgo)                                   AS gastos_riesgo_mes,
    SUM(gastos_fijos)                                    AS gastos_fijos_mes,

    -- Neto
    SUM(ventas_brutas) - SUM(gastos_total)               AS neto_mes,

    -- Ratio mensual
    ROUND(
        SUM(gastos_total) / NULLIF(SUM(ventas_brutas), 0) * 100
    , 1)                                                 AS ratio_gasto_mes,

    -- Margen operativo %
    ROUND(
        (SUM(ventas_brutas) - SUM(gastos_total))
        / NULLIF(SUM(ventas_brutas), 0) * 100
    , 1)                                                 AS margen_mes,

    -- Semáforo mensual
    CASE
        WHEN SUM(ventas_brutas) = 0 OR SUM(ventas_brutas) IS NULL THEN 'SIN_DATOS'
        WHEN SUM(gastos_total) / NULLIF(SUM(ventas_brutas), 0) < 0.25 THEN 'VERDE'
        WHEN SUM(gastos_total) / NULLIF(SUM(ventas_brutas), 0) < 0.35 THEN 'AMARILLO'
        ELSE 'ROJO'
    END                                                  AS semaforo_mes,

    COUNT(DISTINCT fecha::date)                          AS dias_operados

FROM v_kpis_diarios

WHERE 1=1
  [[AND {{fecha_filtro}}]]

GROUP BY
    DATE_TRUNC('month', fecha::date),
    sucursal,
    supervisor,
    modelo

ORDER BY
    periodo DESC,
    ventas_mes DESC;


-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
-- CARD D — Serie de tendencia mensual (últimos 12 meses)
-- Esta card NO necesita Field Filter de mes: siempre muestra
-- el rango histórico completo. El filtro aquí es por supervisor.
-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
--
-- ╔══════════════════════════════════════════════════════════╗
-- ║  CONFIGURACIÓN EN METABASE                              ║
-- ╠══════════════════════════════════════════════════════════╣
-- ║  Variable "supervisor":                                  ║
-- ║    Variable type: Field Filter                           ║
-- ║    Field to map to: tiendas → supervisor                 ║
-- ║    Filter widget type: String → Is                       ║
-- ║    Required: NO                                          ║
-- ╚══════════════════════════════════════════════════════════╝

SELECT
    DATE_TRUNC('month', fecha::date)::date               AS periodo,
    TO_CHAR(DATE_TRUNC('month', fecha::date), 'Mon YYYY') AS mes_label,
    supervisor,

    SUM(ventas_brutas)                                   AS ventas_mes,
    SUM(gastos_total)                                    AS gastos_mes,
    ROUND(
        SUM(gastos_total) / NULLIF(SUM(ventas_brutas), 0) * 100
    , 1)                                                 AS ratio_gasto_mes

FROM v_kpis_diarios

WHERE fecha >= DATE_TRUNC('month', CURRENT_DATE - INTERVAL '11 months')
  [[AND {{supervisor}}]]

GROUP BY
    DATE_TRUNC('month', fecha::date),
    supervisor

ORDER BY periodo ASC;


-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
-- NOTA TÉCNICA: Por qué Field Filter funciona y el otro no
-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
-- Variable tipo "Text" o "Date":
--   Metabase inyecta un VALOR ESCALAR, ej: '2026-06-01'
--   Tu WHERE queda: DATE_TRUNC('month', fecha) = '2026-06-01'
--   Resultado: solo matchea el día 1 del mes. BUG.
--
-- Variable tipo "Field Filter" + "Month and Year":
--   Metabase inyecta un RANGO COMPLETO, ej:
--   fecha >= '2026-06-01' AND fecha < '2026-07-01'
--   Resultado: cubre el mes completo. CORRECTO.
--   Bonus: Metabase puede unificar este filtro en el dashboard
--   con un solo widget que controla TODAS las tarjetas
--   mapeadas a la misma columna de fecha.
--
-- Limitación a tener en cuenta:
--   El Field Filter requiere que la columna esté en una tabla
--   FÍSICA del esquema (no puede apuntar a una vista).
--   Por eso en Card B se mapea a "gastos.fecha" (tabla base),
--   aunque el SELECT venga de v_gastos_clasificados.
--   Metabase busca la columna en el catálogo de la DB para
--   construir el rango, pero el filtro se aplica correctamente
--   a la vista porque la columna "fecha" existe en ambas.
-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
