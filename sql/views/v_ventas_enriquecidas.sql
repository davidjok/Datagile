-- ============================================================
-- Vista: v_ventas_enriquecidas
-- Capa 1 — Dataset curado de ventas
-- ============================================================
-- Bugs corregidos vs versión anterior:
--   - df.nombre_dia no existe → eliminado, queda df.dia_semana
--   - ratio_gasto_venta usaba ventas.total_gastos (siempre 0) →
--     ahora usa gastos reales de la tabla gastos via subquery
--   - JOIN con tiendas usa LOWER(TRIM) para alinearse con v_ventas_tiendas
-- Nota sobre ventas.total_gastos:
--   El scraper no puebla este campo (siempre NULL/0). Los gastos reales
--   viven en la tabla gastos. El campo se mantiene en la vista por
--   backward compatibility con v_ventas_tiendas.
-- ============================================================

DROP VIEW IF EXISTS v_ventas_enriquecidas CASCADE;
CREATE OR REPLACE VIEW v_ventas_enriquecidas AS
WITH vtas_dedup AS (
    -- Keep only the latest imported record (highest ID) per unique sale register/day
    SELECT DISTINCT ON (fecha, sucursal, COALESCE(cod_caja, ''))
        id,
        fecha,
        sucursal,
        cod_caja,
        dia,
        turno,
        tot_comandas,
        inicio_caja,
        total_vtas,
        vtas_efectivo,
        vtas_online,
        costo_envio,
        total_sueldos,
        neto_dia,
        total_ingresos,
        total_egresos,
        archivo_origen
    FROM ventas
    ORDER BY fecha, sucursal, COALESCE(cod_caja, ''), id DESC
),
tiendas_dedup AS (
    -- Deduplicate stores, preferring real configurations over auto-generated fallbacks
    SELECT DISTINCT ON (normalize_store_name(nombre_datalive))
        id_tienda,
        modelo,
        supervisor,
        provincia,
        banner,
        estado,
        barrio,
        tiene_pedidosya,
        tiene_rappi,
        nombre_datalive
    FROM tiendas
    ORDER BY normalize_store_name(nombre_datalive),
             CASE WHEN id_tienda LIKE 'AUTO-%' THEN 1 ELSE 0 END ASC,
             id_tienda DESC
)
SELECT
    v.id,
    v.fecha::date AS fecha,
    v.sucursal,
    v.cod_caja,
    v.dia,
    v.turno,
    v.tot_comandas,
    v.inicio_caja,
    v.total_vtas,
    v.vtas_efectivo,
    v.vtas_online,
    v.costo_envio,
    v.total_sueldos,
    v.neto_dia,
    v.total_ingresos,
    v.total_egresos,
    v.archivo_origen,

    -- Gastos reales del día (de la tabla gastos, no de ventas.total_gastos)
    COALESCE(g_dia.gastos_dia, 0)   AS gastos_reales_dia,

    -- Mix de canales
    ROUND((v.vtas_efectivo / NULLIF(v.total_vtas, 0) * 100)::numeric, 1)   AS pct_efectivo,
    ROUND((v.vtas_online   / NULLIF(v.total_vtas, 0) * 100)::numeric, 1)   AS pct_online,

    -- Segmentación de canal de venta (Fase 2 - Analítica Forense)
    CASE
        WHEN COALESCE(v.vtas_efectivo, 0) > 0 AND COALESCE(v.vtas_online, 0) > 0
            THEN 'Mixto'
        WHEN COALESCE(v.vtas_online, 0) > 0
            THEN 'Online/Comanda'
        ELSE
            'Efectivo/Salón'
    END                                                                     AS tipo_canal,

    -- Validación de conciliación matemática
    v.total_vtas - (COALESCE(v.vtas_efectivo, 0) + COALESCE(v.vtas_online, 0)) AS gap_conciliacion,

    -- Ticket promedio del día (por caja)
    ROUND((v.total_vtas / NULLIF(v.tot_comandas, 0))::numeric, 2)           AS ticket_promedio,

    -- Ratio gasto/venta usando gastos REALES (no ventas.total_gastos)
    ROUND((COALESCE(g_dia.gastos_dia, 0) / NULLIF(v.total_vtas, 0) * 100)::numeric, 1) AS ratio_gasto_venta,

    -- Dimensiones de tiempo (via dim_fechas, JOIN por DATE)
    df.anio,
    df.mes,
    df.trimestre,
    df.semana,
    df.dia_semana,                    -- TEXT: "Lunes", "Martes", etc.
    df.nombre_mes,
    df.es_fin_semana,                 -- INTEGER: 1 = fin de semana

    -- Dimensiones de tienda
    t.id_tienda,
    t.modelo,
    
    -- El supervisor se obtiene del histórico de acuerdo a la fecha de la venta (v.fecha)
    COALESCE(sh.supervisor, 'Sin Supervisor') AS supervisor,

    t.provincia,
    t.banner,
    t.estado    AS estado_tienda,
    t.barrio,
    t.tiene_pedidosya,
    t.tiene_rappi

FROM vtas_dedup v

-- Gastos reales agregados por (fecha, sucursal) — subquery para evitar fan-out
LEFT JOIN (
    SELECT
        fecha,
        sucursal,
        SUM(monto) AS gastos_dia
    FROM gastos
    GROUP BY fecha, sucursal
) g_dia ON g_dia.fecha = v.fecha
       AND LOWER(TRIM(g_dia.sucursal)) = LOWER(TRIM(v.sucursal))

-- Calendario
JOIN  dim_fechas df ON df.fecha_iso = v.fecha

-- Metadata de tienda (LOWER/TRIM por naming mismatch conocido)
LEFT JOIN tiendas_dedup t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(v.sucursal)

-- Histórico de supervisores (SCD Tipo 2) para FP&A (Viaje en el tiempo)
LEFT JOIN dim_supervisores_hist sh ON t.id_tienda = sh.id_tienda 
    AND v.fecha::timestamp >= sh.fecha_desde 
    AND (v.fecha::timestamp < sh.fecha_hasta OR sh.fecha_hasta IS NULL);

COMMENT ON VIEW v_ventas_enriquecidas IS
'CAPA 1 — Ventas con gastos reales del día, métricas derivadas (ticket, ratios, mix de canales) '
'y dimensiones de tiempo y tienda. '
'tipo_canal: Efectivo/Salón | Online/Comanda | Mixto (cuando ambos > 0). '
'gastos_reales_dia = SUM de tabla gastos (no ventas.total_gastos que siempre es 0). '
'ratio_gasto_venta usa gastos reales. '
'Nota: ~33% de sucursales sin match en tiendas por naming mismatch (ver DEBUGGING_GUIDE.md).';

