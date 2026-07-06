-- ============================================================
-- Vista: v_kpis_diarios
-- Capa 2 — KPIs consolidados por (fecha, sucursal)
-- ============================================================
-- PREREQUISITO: v_ventas_enriquecidas y v_gastos_clasificados
--               deben estar creadas primero.
--
-- NOTA SOBRE cod_caja:
--   ventas.cod_caja es NULL en todos los registros porque el scraper
--   descarga totales diarios por sucursal, no desglose por caja.
--   "cajas_activas" fue eliminado — siempre daría 0 (COUNT DISTINCT NULL).
--   Se usa "registros_ventas" en su lugar (siempre = 1 por sucursal/día).
--
-- NOTA SOBRE tipo_gasto_auto:
--   Si tipo_gasto_auto es NULL (clasificador.py no ejecutado),
--   es_riesgo se calcula con COALESCE sobre tipo_gasto (campo original).
--   Correr: python src/clasificador.py --todos
-- ============================================================

DROP VIEW IF EXISTS v_kpis_diarios CASCADE;
CREATE OR REPLACE VIEW v_kpis_diarios AS
WITH sales_agg AS (
    SELECT
        fecha::date AS fecha,
        sucursal,
        modelo,
        supervisor,
        provincia,
        anio,
        mes,
        trimestre,
        semana,
        dia_semana,
        es_fin_semana,
        SUM(total_vtas) AS ventas_brutas,
        SUM(vtas_efectivo) AS vtas_efectivo,
        SUM(vtas_online) AS vtas_online,
        SUM(gap_conciliacion) AS gap_conciliacion,
        SUM(tot_comandas) AS comandas,
        COUNT(DISTINCT id) AS registros_ventas
    FROM v_ventas_enriquecidas
    GROUP BY
        fecha::date, sucursal, modelo, supervisor, provincia,
        anio, mes, trimestre, semana, dia_semana, es_fin_semana
),
gastos_agg AS (
    SELECT
        fecha::date AS fecha,
        sucursal,
        COALESCE(SUM(monto), 0) AS gastos_total,
        COALESCE(SUM(monto) FILTER (WHERE es_riesgo), 0) AS gastos_riesgo,
        COALESCE(SUM(monto) FILTER (WHERE NOT es_riesgo), 0) AS gastos_fijos,
        COUNT(id) AS cant_gastos,
        COUNT(id) FILTER (WHERE tipo_gasto_auto IS NULL) AS gastos_sin_clasificar
    FROM v_gastos_clasificados
    GROUP BY fecha::date, sucursal
)
SELECT
    v.fecha,
    v.sucursal,
    v.modelo,
    v.supervisor,
    v.provincia,
    v.anio,
    v.mes,
    v.trimestre,
    v.semana,
    v.dia_semana,
    v.es_fin_semana,

    -- ── Ventas ──────────────────────────────────────────────
    v.ventas_brutas,
    v.vtas_efectivo,
    v.vtas_online,
    v.comandas,
    -- Alias explícito para BI (cantidad de transacciones/tickets del día)
    v.comandas                                                                        AS cantidad_tickets,
    ROUND(
        (v.ventas_brutas / NULLIF(v.comandas, 0))::numeric, 2
    )                                                                             AS ticket_promedio,
    ROUND(
        (v.vtas_efectivo / NULLIF(v.ventas_brutas, 0) * 100)::numeric, 1
    )                                                                             AS pct_efectivo,
    ROUND(
        (v.vtas_online / NULLIF(v.ventas_brutas, 0) * 100)::numeric, 1
    )                                                                             AS pct_online,
    v.gap_conciliacion,
    v.registros_ventas,

    -- ── Gastos ──────────────────────────────────────────────
    COALESCE(g.gastos_total, 0)                                                   AS gastos_total,
    COALESCE(g.gastos_riesgo, 0)                                                  AS gastos_riesgo,
    COALESCE(g.gastos_fijos, 0)                                                   AS gastos_fijos,
    COALESCE(g.cant_gastos, 0)                                                    AS cant_gastos,
    COALESCE(g.gastos_sin_clasificar, 0)                                          AS gastos_sin_clasificar,

    -- ── Ratios ───────────────────────────────────────────────
    ROUND(
        (COALESCE(g.gastos_total, 0) / NULLIF(v.ventas_brutas, 0) * 100)::numeric, 1
    )                                                                             AS ratio_gasto_venta,
    ROUND(
        (COALESCE(g.gastos_riesgo, 0) / NULLIF(v.ventas_brutas, 0) * 100)::numeric, 1
    )                                                                             AS ratio_gasto_riesgo,

    -- ── Neto estimado ────────────────────────────────────────
    v.ventas_brutas - COALESCE(g.gastos_total, 0)                                 AS neto_estimado,

    -- ── Clasificación: % sin categorizar ────────────────────
    ROUND(
        COALESCE(g.gastos_sin_clasificar, 0) * 100.0 / NULLIF(COALESCE(g.cant_gastos, 0), 0)::numeric, 1
    )                                                                             AS gastos_sin_clasificar_pct,

    -- ── Semáforo de ratio ───────────────────────────────────
    CASE
        WHEN v.ventas_brutas = 0 OR v.ventas_brutas IS NULL THEN 'SIN_DATOS'
        WHEN COALESCE(g.gastos_total, 0) / v.ventas_brutas < 0.25 THEN 'VERDE'
        WHEN COALESCE(g.gastos_total, 0) / v.ventas_brutas < 0.35 THEN 'AMARILLO'
        ELSE 'ROJO'
    END                                                                           AS semaforo_gasto
FROM sales_agg v
LEFT JOIN gastos_agg g ON g.fecha = v.fecha AND normalize_store_name(g.sucursal) = normalize_store_name(v.sucursal);

COMMENT ON VIEW v_kpis_diarios IS
'CAPA 2 — Un registro por (fecha, sucursal) con todos los KPIs: '
'ventas, gastos totales/riesgo/fijos, ratios, ticket promedio, semáforo. '
'cantidad_tickets: alias de comandas — número de transacciones del día. '
'ticket_promedio: ventas_brutas / NULLIF(comandas, 0). '
'Prerequisito: v_ventas_enriquecidas + v_gastos_clasificados. '
'registros_ventas reemplaza cajas_activas (cod_caja no disponible del scraper). '
'semaforo_gasto en UPPERCASE (VERDE/AMARILLO/ROJO/SIN_DATOS) para conditional formatting en Metabase. '
'gastos_sin_clasificar_pct: % de gastos sin tipo_gasto_auto (contexto del número absoluto). '
'Fuente recomendada para cards ejecutivos en Metabase.';

