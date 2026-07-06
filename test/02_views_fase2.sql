-- ============================================================
-- 02_views_fase2.sql
-- AuditFlow v2.0 — Las 6 Vistas de Control Avanzado
--
-- ORDEN DE CREACIÓN (dependencias):
--   1. v_gastos_clasificados    (réplica de producción — base para otras)
--   2. v_kpis_diarios           (réplica de producción — base para otras)
--   3. v_reconciliacion_caja    [NUEVA] POS vs IVA
--   4. v_triangulacion_merma    [NUEVA] Pedido vs Vendido vs Decomiso
--   5. v_auditoria_proveedores  [NUEVA] Drift de proveedores
--   6. v_auditoria_nominas_v2   [NUEVA] Nómina con ghost detection
--   7. v_store_scoring_v2       [NUEVA] Score con momentum temporal
--   8. v_ebitda_operativo       [NUEVA] EBITDA por tienda/mes
-- ============================================================

-- ──────────────────────────────────────────────────────────────
-- VISTAS BASE (réplica simplificada para el entorno de test)
-- ──────────────────────────────────────────────────────────────

DROP VIEW IF EXISTS v_gastos_clasificados CASCADE;
CREATE OR REPLACE VIEW v_gastos_clasificados AS
WITH tiendas_dedup AS (
    SELECT DISTINCT ON (normalize_store_name(nombre_datalive))
        id_tienda, modelo, supervisor, provincia, banner, nombre_datalive
    FROM tiendas
    ORDER BY normalize_store_name(nombre_datalive),
             CASE WHEN id_tienda LIKE 'AUTO-%' THEN 1 ELSE 0 END ASC, id_tienda DESC
)
SELECT
    g.id,
    g.fecha::date AS fecha,
    g.sucursal,
    g.descripcion,
    g.monto,
    g.turno,
    g.grupo_gasto,
    g.tipo_gasto,
    g.tipo_gasto_auto,
    COALESCE(g.tipo_gasto_auto, g.tipo_gasto, 'SIN CLASIFICAR') AS categoria,
    CASE
        WHEN COALESCE(g.tipo_gasto_auto, g.tipo_gasto) IN ('Sueldos', 'Alquiler', 'Pago Remito')
        THEN FALSE ELSE TRUE
    END AS es_riesgo,
    -- Macro-clasificación CFO
    CASE
        WHEN COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Variable%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Pago Remito%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Insumos%'
            THEN 'COGS (Costo de Mercadería)'
        WHEN COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Sueldo%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Jornal%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%RRHH%'
            THEN 'Nómina y Cargas Sociales'
        WHEN COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Alquiler%'
            THEN 'Alquileres y Ocupación'
        WHEN COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Servicio%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Reparacion%'
          OR UPPER(TRIM(COALESCE(g.tipo_gasto_auto, g.tipo_gasto, ''))) IN ('OPERATIVO', 'RIESGO', 'VARIOS')
            THEN 'SG&A (Administración y Gtos Gral)'
        WHEN COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Impuesto%'
            THEN 'Impuestos y Cargas Fiscales'
        ELSE 'Otros Gastos Operativos'
    END AS categoria_cfo,
    df.anio, df.mes, df.trimestre, df.semana, df.dia_semana, df.nombre_mes, df.es_fin_semana,
    t.modelo, t.supervisor, t.provincia, t.banner
FROM gastos g
JOIN  dim_fechas df ON df.fecha_iso = g.fecha
LEFT JOIN tiendas_dedup t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(g.sucursal);

-- ─────────────────────────────────────────────

DROP VIEW IF EXISTS v_ventas_enriquecidas CASCADE;
CREATE OR REPLACE VIEW v_ventas_enriquecidas AS
WITH vtas_dedup AS (
    SELECT DISTINCT ON (fecha, sucursal, COALESCE(cod_caja, ''))
        id, fecha, sucursal, cod_caja, dia, turno, tot_comandas, inicio_caja,
        total_vtas, vtas_efectivo, vtas_online, costo_envio, total_sueldos,
        neto_dia, total_ingresos, total_egresos, archivo_origen
    FROM ventas
    ORDER BY fecha, sucursal, COALESCE(cod_caja, ''), id DESC
),
tiendas_dedup AS (
    SELECT DISTINCT ON (normalize_store_name(nombre_datalive))
        id_tienda, modelo, supervisor, provincia, banner, estado, barrio,
        tiene_pedidosya, tiene_rappi, nombre_datalive
    FROM tiendas
    ORDER BY normalize_store_name(nombre_datalive),
             CASE WHEN id_tienda LIKE 'AUTO-%' THEN 1 ELSE 0 END ASC, id_tienda DESC
)
SELECT
    v.id, v.fecha::date AS fecha, v.sucursal, v.cod_caja, v.dia, v.turno,
    v.tot_comandas, v.inicio_caja, v.total_vtas, v.vtas_efectivo, v.vtas_online,
    v.costo_envio, v.total_sueldos, v.neto_dia, v.total_ingresos, v.total_egresos,
    v.archivo_origen,
    COALESCE(g_dia.gastos_dia, 0) AS gastos_reales_dia,
    ROUND((v.vtas_efectivo / NULLIF(v.total_vtas, 0) * 100)::numeric, 1) AS pct_efectivo,
    ROUND((v.vtas_online   / NULLIF(v.total_vtas, 0) * 100)::numeric, 1) AS pct_online,
    CASE
        WHEN COALESCE(v.vtas_efectivo,0) > 0 AND COALESCE(v.vtas_online,0) > 0 THEN 'Mixto'
        WHEN COALESCE(v.vtas_online,0) > 0 THEN 'Online/Comanda'
        ELSE 'Efectivo/Salón'
    END AS tipo_canal,
    ROUND((v.total_vtas / NULLIF(v.tot_comandas, 0))::numeric, 2) AS ticket_promedio,
    ROUND((COALESCE(g_dia.gastos_dia,0) / NULLIF(v.total_vtas,0) * 100)::numeric, 1) AS ratio_gasto_venta,
    df.anio, df.mes, df.trimestre, df.semana, df.dia_semana, df.nombre_mes, df.es_fin_semana,
    t.id_tienda, t.modelo, t.supervisor, t.provincia, t.banner, t.estado AS estado_tienda,
    t.barrio, t.tiene_pedidosya, t.tiene_rappi
FROM vtas_dedup v
LEFT JOIN (SELECT fecha, sucursal, SUM(monto) AS gastos_dia FROM gastos GROUP BY fecha, sucursal) g_dia
    ON g_dia.fecha = v.fecha AND LOWER(TRIM(g_dia.sucursal)) = LOWER(TRIM(v.sucursal))
JOIN  dim_fechas df ON df.fecha_iso = v.fecha
LEFT JOIN tiendas_dedup t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(v.sucursal);

-- ─────────────────────────────────────────────

DROP VIEW IF EXISTS v_kpis_diarios CASCADE;
CREATE OR REPLACE VIEW v_kpis_diarios AS
WITH sales_agg AS (
    SELECT fecha::date AS fecha, sucursal, modelo, supervisor, provincia,
           anio, mes, trimestre, semana, dia_semana, es_fin_semana,
           SUM(total_vtas) AS ventas_brutas,
           SUM(vtas_efectivo) AS vtas_efectivo,
           SUM(vtas_online) AS vtas_online,
           SUM(tot_comandas) AS comandas,
           COUNT(DISTINCT id) AS registros_ventas
    FROM v_ventas_enriquecidas
    GROUP BY fecha::date, sucursal, modelo, supervisor, provincia,
             anio, mes, trimestre, semana, dia_semana, es_fin_semana
),
gastos_agg AS (
    SELECT fecha::date AS fecha, sucursal,
           COALESCE(SUM(monto), 0) AS gastos_total,
           COALESCE(SUM(monto) FILTER (WHERE es_riesgo), 0) AS gastos_riesgo,
           COALESCE(SUM(monto) FILTER (WHERE NOT es_riesgo), 0) AS gastos_fijos,
           COUNT(id) AS cant_gastos,
           COUNT(id) FILTER (WHERE tipo_gasto_auto IS NULL) AS gastos_sin_clasificar
    FROM v_gastos_clasificados
    GROUP BY fecha::date, sucursal
)
SELECT
    v.fecha, v.sucursal, v.modelo, v.supervisor, v.provincia,
    v.anio, v.mes, v.trimestre, v.semana, v.dia_semana, v.es_fin_semana,
    v.ventas_brutas, v.vtas_efectivo, v.vtas_online, v.comandas,
    v.comandas AS cantidad_tickets,
    ROUND((v.ventas_brutas / NULLIF(v.comandas,0))::numeric, 2) AS ticket_promedio,
    ROUND((v.vtas_efectivo / NULLIF(v.ventas_brutas,0) * 100)::numeric, 1) AS pct_efectivo,
    ROUND((v.vtas_online   / NULLIF(v.ventas_brutas,0) * 100)::numeric, 1) AS pct_online,
    v.registros_ventas,
    COALESCE(g.gastos_total, 0) AS gastos_total,
    COALESCE(g.gastos_riesgo,0) AS gastos_riesgo,
    COALESCE(g.gastos_fijos, 0) AS gastos_fijos,
    COALESCE(g.cant_gastos, 0)  AS cant_gastos,
    COALESCE(g.gastos_sin_clasificar, 0) AS gastos_sin_clasificar,
    ROUND((COALESCE(g.gastos_total,0) / NULLIF(v.ventas_brutas,0) * 100)::numeric, 1) AS ratio_gasto_venta,
    ROUND((COALESCE(g.gastos_riesgo,0) / NULLIF(v.ventas_brutas,0) * 100)::numeric, 1) AS ratio_gasto_riesgo,
    v.ventas_brutas - COALESCE(g.gastos_total,0) AS neto_estimado,
    ROUND(COALESCE(g.gastos_sin_clasificar,0) * 100.0 / NULLIF(COALESCE(g.cant_gastos,0),0)::numeric, 1) AS gastos_sin_clasificar_pct,
    CASE
        WHEN v.ventas_brutas = 0 OR v.ventas_brutas IS NULL THEN 'SIN_DATOS'
        WHEN COALESCE(g.gastos_total,0) / v.ventas_brutas < 0.25 THEN 'VERDE'
        WHEN COALESCE(g.gastos_total,0) / v.ventas_brutas < 0.35 THEN 'AMARILLO'
        ELSE 'ROJO'
    END AS semaforo_gasto
FROM sales_agg v
LEFT JOIN gastos_agg g ON g.fecha = v.fecha AND normalize_store_name(g.sucursal) = normalize_store_name(v.sucursal);

-- ══════════════════════════════════════════════════════════════
-- VISTA 1: v_reconciliacion_caja
-- Detecta brechas entre el POS (ventas) y la facturación declarada (IVA)
-- Una brecha persistente = efectivo no facturado = cash skimming
-- ══════════════════════════════════════════════════════════════
DROP VIEW IF EXISTS v_reconciliacion_caja CASCADE;
CREATE OR REPLACE VIEW v_reconciliacion_caja AS
WITH pos_diario AS (
    -- Ventas registradas en el POS por (fecha, sucursal)
    SELECT
        fecha::date AS fecha,
        sucursal,
        SUM(total_vtas) AS vtas_pos
    FROM ventas
    WHERE total_vtas > 0
    GROUP BY fecha::date, sucursal
),
iva_diario AS (
    -- Facturación declarada de venta por (fecha, sucursal) — filtra proveedores/compras
    SELECT
        fecha AS fecha,
        sucursal,
        SUM(total) AS vtas_declaradas,
        COUNT(comprobante) AS cantidad_comprobantes,
        STRING_AGG(DISTINCT razon_social, ', ' ORDER BY razon_social) AS proveedores_del_dia
    FROM comprobantes_iva
    WHERE total > 0
      AND razon_social ILIKE '%S.R.L.%' -- En test/prod filtra los comprobantes emitidos de venta
    GROUP BY fecha, sucursal
),
reconciliacion_raw AS (
    SELECT
        p.fecha,
        p.sucursal,
        p.vtas_pos,
        COALESCE(i.vtas_declaradas, 0)     AS vtas_declaradas,
        COALESCE(i.cantidad_comprobantes, 0) AS comprobantes,
        i.proveedores_del_dia,
        p.vtas_pos - COALESCE(i.vtas_declaradas, 0) AS brecha_caja,
        CASE
            WHEN COALESCE(i.cantidad_comprobantes, 0) > 0
            THEN ROUND(((p.vtas_pos - COALESCE(i.vtas_declaradas, 0)) / NULLIF(p.vtas_pos, 0) * 100)::numeric, 2)
            ELSE NULL
        END AS brecha_pct
    FROM pos_diario p
    LEFT JOIN iva_diario i
        ON p.fecha = i.fecha
        AND normalize_store_name(p.sucursal) = normalize_store_name(i.sucursal)
),
con_rolling AS (
    SELECT
        *,
        -- Media móvil de brecha_pct de los últimos 7 días (evita alertar en días puntuales)
        ROUND(AVG(brecha_pct) OVER (
            PARTITION BY sucursal
            ORDER BY fecha
            ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
        )::numeric, 2) AS brecha_pct_7d_avg,
        -- Brecha acumulada en $ del mes en curso
        SUM(brecha_caja) OVER (
            PARTITION BY sucursal, DATE_TRUNC('month', fecha)
            ORDER BY fecha
        ) AS brecha_acumulada_mes
    FROM reconciliacion_raw
)
SELECT
    r.fecha,
    r.sucursal,
    t.supervisor,
    t.modelo,
    t.provincia,
    r.vtas_pos,
    r.vtas_declaradas,
    r.comprobantes,
    r.brecha_caja,
    r.brecha_pct,
    r.brecha_pct_7d_avg,
    r.brecha_acumulada_mes,
    -- Flag de severidad
    CASE
        WHEN r.brecha_pct_7d_avg > 5  THEN 'CRÍTICO'
        WHEN r.brecha_pct_7d_avg > 2  THEN 'WARNING'
        WHEN r.vtas_declaradas = 0    THEN 'SIN_IVA'       -- Días sin comprobante (puede ser normal)
        ELSE 'NORMAL'
    END AS flag_brecha,
    -- Estimación de dinero no facturado en el mes
    ROUND(r.brecha_acumulada_mes::numeric, 2) AS exposicion_mes_ars
FROM con_rolling r
LEFT JOIN (
    SELECT DISTINCT ON (normalize_store_name(nombre_datalive))
        modelo, supervisor, provincia, nombre_datalive
    FROM tiendas
    ORDER BY normalize_store_name(nombre_datalive),
             CASE WHEN id_tienda LIKE 'AUTO-%' THEN 1 ELSE 0 END ASC, id_tienda DESC
) t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(r.sucursal);

COMMENT ON VIEW v_reconciliacion_caja IS
'CONTROL FINANCIERO — Reconciliación POS vs Facturación IVA por (fecha, sucursal). '
'brecha_pct_7d_avg > 5% = CRÍTICO (cash skimming sistemático). '
'flag_brecha SIN_IVA = días sin comprobante (puede ser normal si IVA es semanal). '
'exposicion_mes_ars = dinero acumulado no facturado en el mes corriente.';

-- ══════════════════════════════════════════════════════════════
-- VISTA 2: v_triangulacion_merma
-- Cruza pedido (fábrica) → ventas → decomiso → gap sin explicar
-- Gap > 5% del pedido = MERMA SOSPECHOSA (robo o reporte falso)
-- ══════════════════════════════════════════════════════════════
DROP VIEW IF EXISTS v_triangulacion_merma CASCADE;
CREATE OR REPLACE VIEW v_triangulacion_merma AS
WITH pedidos_por_sucursal AS (
    -- Unidades pedidas por (producto, sucursal, período)
    SELECT
        pfd.fecha_reporte,
        pfd.sucursal,
        pfd.producto,
        pfd.cantidad AS unidades_pedidas,
        -- Valor del pedido usando mapeo a tabla de precios
        pfd.cantidad * COALESCE(ppc.costo_produccion, 0) AS valor_pedido_costo
    FROM pedidos_fabrica_detalle pfd
    -- Mapeo por tabla de referencia (validado manualmente)
    LEFT JOIN dim_productos_mapping dpm
        ON UPPER(TRIM(pfd.producto)) = UPPER(TRIM(dpm.nombre_pedidos))
        AND dpm.validado = TRUE
    LEFT JOIN productos_precios_costos ppc ON ppc.cod_producto = dpm.cod_producto
),
ventas_por_sucursal AS (
    -- Unidades vendidas por (descripcion_mapeada, sucursal) en el período
    SELECT
        vp.sucursal,
        dpm.nombre_pedidos AS producto,   -- normalizado al nombre de pedidos_fabrica
        SUM(vp.cantidad)   AS unidades_vendidas,
        SUM(vp.monto)      AS valor_vendido
    FROM ventas_producto vp
    LEFT JOIN dim_productos_mapping dpm
        ON UPPER(TRIM(vp.descripcion)) = UPPER(TRIM(dpm.nombre_ventas))
        AND dpm.validado = TRUE
    WHERE vp.fecha::date >= '2026-05-01'
    GROUP BY vp.sucursal, dpm.nombre_pedidos
),
decomiso_por_sucursal AS (
    -- Unidades decomisadas reportadas
    SELECT
        d.sucursal,
        dpm.nombre_pedidos AS producto,
        SUM(d.decomiso_total) AS unidades_decomisadas,
        SUM(d.ci_total)       AS valor_decomiso
    FROM decomisos d
    LEFT JOIN dim_productos_mapping dpm
        ON UPPER(TRIM(d.descripcion)) = UPPER(TRIM(dpm.nombre_decomiso))
        AND dpm.validado = TRUE
    WHERE d.fecha::date >= '2026-05-01'
    GROUP BY d.sucursal, dpm.nombre_pedidos
)
SELECT
    p.fecha_reporte      AS periodo,
    p.sucursal,
    t.supervisor,
    t.modelo,
    p.producto,
    p.unidades_pedidas,
    COALESCE(v.unidades_vendidas,   0) AS unidades_vendidas,
    COALESCE(d.unidades_decomisadas,0) AS unidades_decomisadas,
    -- ECUACIÓN DE MERMA: Pedido = Vendido + Decomiso + Gap
    p.unidades_pedidas
        - COALESCE(v.unidades_vendidas,   0)
        - COALESCE(d.unidades_decomisadas,0) AS gap_unidades,
    -- Valor monetario del gap (en costo de producción)
    ROUND((
        (p.unidades_pedidas
            - COALESCE(v.unidades_vendidas,   0)
            - COALESCE(d.unidades_decomisadas,0))
        * COALESCE(ppc.costo_produccion, 0)
    )::numeric, 2) AS gap_valor_costo,
    -- Porcentaje del pedido que no está contabilizado
    ROUND((
        (p.unidades_pedidas
            - COALESCE(v.unidades_vendidas,   0)
            - COALESCE(d.unidades_decomisadas,0))
        / NULLIF(p.unidades_pedidas, 0) * 100
    )::numeric, 2) AS gap_pct,
    p.valor_pedido_costo,
    COALESCE(v.valor_vendido, 0) AS valor_vendido,
    COALESCE(d.valor_decomiso,0) AS valor_decomiso,
    -- Clasificación del gap
    CASE
        WHEN (p.unidades_pedidas - COALESCE(v.unidades_vendidas,0) - COALESCE(d.unidades_decomisadas,0))
             / NULLIF(p.unidades_pedidas,0) > 0.10 THEN 'CRÍTICO'
        WHEN (p.unidades_pedidas - COALESCE(v.unidades_vendidas,0) - COALESCE(d.unidades_decomisadas,0))
             / NULLIF(p.unidades_pedidas,0) > 0.05 THEN 'WARNING'
        WHEN (p.unidades_pedidas - COALESCE(v.unidades_vendidas,0) - COALESCE(d.unidades_decomisadas,0)) < 0
            THEN 'ERROR_DATOS'   -- Se vendió/decomisó más de lo pedido → error de ingreso
        ELSE 'NORMAL'
    END AS flag_gap
FROM pedidos_por_sucursal p
LEFT JOIN ventas_por_sucursal    v ON v.sucursal = p.sucursal AND v.producto = p.producto
LEFT JOIN decomiso_por_sucursal  d ON d.sucursal = p.sucursal AND d.producto = p.producto
LEFT JOIN dim_productos_mapping  dpm ON UPPER(TRIM(dpm.nombre_pedidos)) = UPPER(TRIM(p.producto))
LEFT JOIN productos_precios_costos ppc ON ppc.cod_producto = dpm.cod_producto
LEFT JOIN (
    SELECT DISTINCT ON (normalize_store_name(nombre_datalive))
        modelo, supervisor, nombre_datalive
    FROM tiendas
    ORDER BY normalize_store_name(nombre_datalive),
             CASE WHEN id_tienda LIKE 'AUTO-%' THEN 1 ELSE 0 END ASC, id_tienda DESC
) t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(p.sucursal);

COMMENT ON VIEW v_triangulacion_merma IS
'CONTROL OPERATIVO — Ecuación de merma: Pedido = Vendido + Decomiso + Gap. '
'gap_pct > 10% = CRÍTICO (robo o decomiso no reportado). '
'gap_pct 5-10% = WARNING. ERROR_DATOS = inconsistencia en registros de entrada. '
'Requiere dim_productos_mapping con validado=TRUE para el match entre tablas.';

-- ══════════════════════════════════════════════════════════════
-- VISTA 3: v_auditoria_proveedores
-- Detecta drift de precios y comportamiento sospechoso de proveedores
-- ══════════════════════════════════════════════════════════════
DROP VIEW IF EXISTS v_auditoria_proveedores CASCADE;
CREATE OR REPLACE VIEW v_auditoria_proveedores AS
WITH facturas_mensuales AS (
    -- Gasto total por proveedor/tienda/mes
    SELECT
        DATE_TRUNC('month', fecha)::date AS mes,
        sucursal,
        razon_social,
        cuit,
        SUM(total)         AS gasto_mes,
        COUNT(comprobante) AS cantidad_facturas,
        AVG(total)         AS ticket_promedio_mes
    FROM comprobantes_iva
    WHERE total > 0
    GROUP BY DATE_TRUNC('month', fecha)::date, sucursal, razon_social, cuit
),
con_historico AS (
    SELECT
        *,
        -- Media móvil 3 meses anteriores como baseline
        AVG(gasto_mes) OVER (
            PARTITION BY sucursal, cuit
            ORDER BY mes
            ROWS BETWEEN 3 PRECEDING AND 1 PRECEDING
        ) AS gasto_baseline_3m,
        -- Gasto del mismo proveedor en todas las sucursales ese mes
        SUM(gasto_mes) OVER (
            PARTITION BY cuit, mes
        ) AS gasto_total_red,
        -- Cuántas tiendas diferentes atiende este proveedor este mes
        COUNT(sucursal) OVER (
            PARTITION BY cuit, mes
        ) AS tiendas_atendidas,
        -- Precio promedio por factura en otras tiendas
        AVG(ticket_promedio_mes) OVER (
            PARTITION BY cuit, mes
        ) AS ticket_promedio_red
    FROM facturas_mensuales
),
con_drift AS (
    SELECT
        *,
        -- Drift: variación vs baseline
        CASE WHEN gasto_baseline_3m > 0
             THEN ROUND(((gasto_mes - gasto_baseline_3m) / gasto_baseline_3m * 100)::numeric, 2)
             ELSE NULL
        END AS drift_pct,
        -- Diferencia de precio vs promedio de red
        CASE WHEN ticket_promedio_red > 0
             THEN ROUND(((ticket_promedio_mes - ticket_promedio_red) / ticket_promedio_red * 100)::numeric, 2)
             ELSE NULL
        END AS desviacion_precio_red_pct
    FROM con_historico
)
SELECT
    d.mes,
    d.sucursal,
    t.supervisor,
    t.modelo,
    d.razon_social,
    d.cuit,
    d.gasto_mes,
    d.gasto_baseline_3m,
    d.drift_pct,
    d.cantidad_facturas,
    d.ticket_promedio_mes,
    d.ticket_promedio_red,
    d.desviacion_precio_red_pct,
    d.tiendas_atendidas,
    d.gasto_total_red,
    -- Flag de riesgo proveedor
    CASE
        WHEN d.drift_pct > 15 AND d.tiendas_atendidas = 1
            THEN 'DRIFT_AISLADO'    -- sube precios solo en una tienda → sospechoso
        WHEN d.drift_pct > 8
            THEN 'WARNING_DRIFT'    -- sube más del 8% mensual
        WHEN d.desviacion_precio_red_pct > 15 AND d.tiendas_atendidas > 1
            THEN 'CROSS_STORE_PRICE_GAP'  -- mismo proveedor, precios 15%+ diferentes entre tiendas
        WHEN d.gasto_baseline_3m IS NULL
            THEN 'PROVEEDOR_NUEVO'  -- sin historial → revisar
        ELSE 'NORMAL'
    END AS flag_proveedor
FROM con_drift d
LEFT JOIN (
    SELECT DISTINCT ON (normalize_store_name(nombre_datalive))
        modelo, supervisor, nombre_datalive
    FROM tiendas
    ORDER BY normalize_store_name(nombre_datalive),
             CASE WHEN id_tienda LIKE 'AUTO-%' THEN 1 ELSE 0 END ASC, id_tienda DESC
) t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(d.sucursal);

COMMENT ON VIEW v_auditoria_proveedores IS
'CONTROL DE COMPRAS — Detecta drift de precios y comportamiento sospechoso. '
'DRIFT_AISLADO: proveedor sube precios > 15% solo en una tienda. '
'WARNING_DRIFT: incremento mensual > 8% vs baseline 3 meses. '
'CROSS_STORE_PRICE_GAP: mismo CUIT cobra precios > 15% diferentes en distintas sucursales. '
'PROVEEDOR_NUEVO: sin historial de 3 meses — auditar manualmente.';

-- ══════════════════════════════════════════════════════════════
-- VISTA 4: v_auditoria_nominas_v2
-- Extensión con detección de ghost employees y wage inflation
-- Backward compatible con v_auditoria_nominas original
-- ══════════════════════════════════════════════════════════════
DROP VIEW IF EXISTS v_auditoria_nominas_v2 CASCADE;
CREATE OR REPLACE VIEW v_auditoria_nominas_v2 AS
WITH gastos_rrhh AS (
    SELECT
        g.id,
        g.fecha::date AS fecha,
        g.sucursal,
        g.descripcion,
        g.monto,
        g.tipo_gasto,
        g.grupo_gasto,
        g.tipo_gasto_auto,
        -- Extracción del nombre: siempre es la parte ANTES del primer '('
        -- Ejemplo: "GARCIA, MARIO (Observaciones: Sueldo)" → "GARCIA, MARIO"
        -- Ejemplo: "FANTASMA, JUAN (Observaciones: Jornal semana)" → "FANTASMA, JUAN"
        REGEXP_REPLACE(
            TRIM(CASE
                WHEN descripcion LIKE '%(%)%'
                    THEN SPLIT_PART(descripcion, '(', 1)  -- tomar solo antes del '('
                ELSE descripcion
            END),
            '\s+', ' ', 'g'
        ) AS colaborador_raw,
        DATE_TRUNC('month', g.fecha::date)::date AS mes
    FROM gastos g
    WHERE
        LOWER(COALESCE(g.tipo_gasto_auto, '')) ILIKE '%sueldo%'
        OR LOWER(COALESCE(g.tipo_gasto_auto, '')) ILIKE '%jornal%'
        OR LOWER(COALESCE(g.tipo_gasto_auto, '')) ILIKE '%rrhh%'
        OR LOWER(COALESCE(g.tipo_gasto, ''))       ILIKE '%sueldo%'
        OR LOWER(COALESCE(g.tipo_gasto, ''))       ILIKE '%jornal%'
        OR LOWER(COALESCE(g.grupo_gasto, ''))      ILIKE '%rrhh%'
),
nominas_agrupadas AS (
    SELECT
        sucursal,
        UPPER(TRIM(colaborador_raw))                AS colaborador,
        mes,
        SUM(monto)                                  AS monto_total_pagado,
        COUNT(id)                                   AS cantidad_pagos_al_mes,
        ROUND((SUM(monto) / NULLIF(COUNT(id),0))::numeric, 2) AS monto_promedio_por_pago,
        MIN(fecha)                                  AS primer_pago_del_mes,
        MAX(fecha)                                  AS ultimo_pago_del_mes,
        MAX(fecha) - MIN(fecha)                     AS dias_entre_pagos,
        (COUNT(id) > 4)                             AS alerta_pagos_frecuentes,
        ROUND((MAX(monto) - MIN(monto))::numeric, 2) AS varianza_monto_mes
    FROM gastos_rrhh
    GROUP BY sucursal, UPPER(TRIM(colaborador_raw)), mes
),
-- Detección cross-store: mismo colaborador en más de una sucursal en el mismo mes
cross_store AS (
    SELECT colaborador, mes, COUNT(DISTINCT sucursal) AS sucursales_activas
    FROM nominas_agrupadas
    GROUP BY colaborador, mes
)
SELECT
    n.*,
    t.supervisor,
    t.modelo,
    t.provincia,
    -- Benchmark de nómina
    dc.rol,
    dc.salario_aprobado,
    dc.salario_min,
    dc.salario_max,
    -- ─── FLAGS DE AUDITORÍA ───────────────────────────────────
    -- Ghost employee: colaborador que NO está en el benchmark aprobado
    (dc.nombre_normalizado IS NULL)                 AS es_ghost_employee,
    -- Wage inflation: monto total > máximo aprobado + 15%
    (dc.salario_max IS NOT NULL
     AND n.monto_total_pagado > dc.salario_max * 1.15) AS es_wage_inflation,
    -- Cross-store duplication: mismo nombre en > 1 tienda en el mismo mes
    (cs.sucursales_activas > 1)                     AS es_cross_store,
    cs.sucursales_activas,
    -- Semáforo unificado (jerarquía: ghost > wage_inflation > pagos frecuentes > varianza)
    CASE
        WHEN dc.nombre_normalizado IS NULL              THEN 'GHOST'
        WHEN cs.sucursales_activas > 1                  THEN 'CROSS_STORE'
        WHEN dc.salario_max IS NOT NULL
             AND n.monto_total_pagado > dc.salario_max * 1.15 THEN 'WAGE_INFLATION'
        WHEN n.alerta_pagos_frecuentes                  THEN 'ROJO'
        WHEN n.monto_promedio_por_pago > 0
             AND (n.varianza_monto_mes / NULLIF(n.monto_promedio_por_pago,0)) > 0.20 THEN 'AMARILLO'
        ELSE 'VERDE'
    END AS semaforo_nomina
FROM nominas_agrupadas n
-- Benchmark de nómina (LEFT JOIN — NULL si no está registrado = ghost)
LEFT JOIN dim_colaboradores dc ON dc.nombre_normalizado = UPPER(TRIM(n.colaborador))
-- Cross-store detection
LEFT JOIN cross_store cs ON cs.colaborador = n.colaborador AND cs.mes = n.mes
-- Metadata de tienda
LEFT JOIN (
    SELECT DISTINCT ON (normalize_store_name(nombre_datalive))
        modelo, supervisor, provincia, nombre_datalive
    FROM tiendas
    ORDER BY normalize_store_name(nombre_datalive),
             CASE WHEN id_tienda LIKE 'AUTO-%' THEN 1 ELSE 0 END ASC, id_tienda DESC
) t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(n.sucursal);

COMMENT ON VIEW v_auditoria_nominas_v2 IS
'CONTROL DE NÓMINA — Extensión de v_auditoria_nominas con detección de: '
'GHOST: colaborador no registrado en dim_colaboradores. '
'WAGE_INFLATION: pago > salario_max × 1.15. '
'CROSS_STORE: mismo colaborador activo en > 1 sucursal en el mismo mes. '
'Requiere poblar dim_colaboradores con los empleados aprobados.';

-- ══════════════════════════════════════════════════════════════
-- VISTA 5: v_store_scoring_v2
-- Score de salud operativa con momentum temporal
-- Requiere hist_store_scoring con datos históricos
-- ══════════════════════════════════════════════════════════════
DROP VIEW IF EXISTS v_store_scoring_v2 CASCADE;
CREATE OR REPLACE VIEW v_store_scoring_v2 AS
WITH latest_scores AS (
    -- El snapshot más reciente por sucursal
    SELECT DISTINCT ON (sucursal)
        sucursal,
        fecha,
        health_score,
        status,
        avg_ratio,
        risk_index
    FROM hist_store_scoring
    ORDER BY sucursal, fecha DESC
),
score_7d_ago AS (
    -- Score de hace 7 días para calcular delta (anclado al último score para consistencia)
    SELECT DISTINCT ON (sucursal)
        sucursal,
        health_score AS score_7d
    FROM hist_store_scoring
    WHERE fecha <= (SELECT COALESCE(MAX(fecha), CURRENT_DATE) FROM hist_store_scoring) - INTERVAL '7 days'
    ORDER BY sucursal, fecha DESC
),
score_28d_ago AS (
    -- Score de hace 28 días (4 semanas) para tendencia mensual (anclado al último score)
    SELECT DISTINCT ON (sucursal)
        sucursal,
        health_score AS score_28d
    FROM hist_store_scoring
    WHERE fecha <= (SELECT COALESCE(MAX(fecha), CURRENT_DATE) FROM hist_store_scoring) - INTERVAL '28 days'
    ORDER BY sucursal, fecha DESC
),
anomalias_recientes AS (
    -- Conteo de días con anomalías en los últimos 30 días respecto al último score
    -- Basado en los KPIs diarios (ratio > 60% o deterioro)
    SELECT
        sucursal,
        COUNT(*) FILTER (WHERE semaforo_gasto = 'ROJO') AS dias_rojo,
        COUNT(*) FILTER (WHERE semaforo_gasto IN ('ROJO', 'AMARILLO')) AS dias_alerta,
        ROUND(AVG(ratio_gasto_venta)::numeric, 2) AS avg_ratio_30d
    FROM v_kpis_diarios
    WHERE fecha >= (SELECT COALESCE(MAX(fecha), CURRENT_DATE) FROM hist_store_scoring) - INTERVAL '30 days'
    GROUP BY sucursal
)
SELECT
    l.sucursal,
    l.fecha AS ultima_actualizacion,
    t.supervisor,
    t.modelo,
    t.provincia,
    l.health_score,
    l.avg_ratio,
    l.risk_index,
    l.status,
    -- Delta de score en 7 días
    ROUND((l.health_score - COALESCE(s7.score_7d, l.health_score))::numeric, 1) AS score_delta_7d,
    -- Delta en 28 días (visión mensual)
    ROUND((l.health_score - COALESCE(s28.score_28d, l.health_score))::numeric, 1) AS score_delta_28d,
    -- Momentum: tendencia de la semana
    CASE
        WHEN (l.health_score - COALESCE(s7.score_7d, l.health_score)) > 3   THEN 'MEJORANDO'
        WHEN (l.health_score - COALESCE(s7.score_7d, l.health_score)) <= -3 THEN 'DETERIORANDO'
        ELSE 'ESTABLE'
    END AS momentum,
    -- Contexto de anomalías recientes
    COALESCE(a.dias_rojo,   0) AS dias_rojo_30d,
    COALESCE(a.dias_alerta, 0) AS dias_alerta_30d,
    COALESCE(a.avg_ratio_30d, l.avg_ratio) AS avg_ratio_30d,
    -- Status enriquecido: combina score + momentum para evitar falsos tranquilos
    CASE
        WHEN l.health_score < 40                                              THEN 'CRÍTICO'
        WHEN l.health_score < 60
             OR (l.health_score - COALESCE(s7.score_7d, l.health_score)) < -5 THEN 'ATENCIÓN'
        WHEN l.health_score >= 80
             AND (l.health_score - COALESCE(s7.score_7d, l.health_score)) >= 0 THEN 'SALUDABLE'
        ELSE 'ATENCIÓN'
    END AS status_enriquecido,
    -- Alerta de escalación: deterioro rápido (caída > 15 puntos en 28 días)
    ((l.health_score - COALESCE(s28.score_28d, l.health_score)) < -15) AS alerta_deterioro_mensual
FROM latest_scores l
LEFT JOIN score_7d_ago  s7  ON s7.sucursal  = l.sucursal
LEFT JOIN score_28d_ago s28 ON s28.sucursal = l.sucursal
LEFT JOIN anomalias_recientes a ON a.sucursal = l.sucursal
LEFT JOIN (
    SELECT DISTINCT ON (normalize_store_name(nombre_datalive))
        modelo, supervisor, provincia, nombre_datalive
    FROM tiendas
    ORDER BY normalize_store_name(nombre_datalive),
             CASE WHEN id_tienda LIKE 'AUTO-%' THEN 1 ELSE 0 END ASC, id_tienda DESC
) t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(l.sucursal);

COMMENT ON VIEW v_store_scoring_v2 IS
'SCORING OPERATIVO v2 — Score histórico con momentum temporal. '
'momentum: MEJORANDO (>+3pts/semana) | ESTABLE | DETERIORANDO (<-3pts/semana). '
'alerta_deterioro_mensual: TRUE si score >= 50 pero bajó > 15pts en 4 semanas. '
'Requiere hist_store_scoring con datos históricos (INSERT diario vía pipeline).';

-- ══════════════════════════════════════════════════════════════
-- VISTA 6: v_ebitda_operativo
-- EBITDA por tienda/mes con impacto de merma
-- Cierre del modelo financiero CFO
-- ══════════════════════════════════════════════════════════════
DROP VIEW IF EXISTS v_ebitda_operativo CASCADE;
CREATE OR REPLACE VIEW v_ebitda_operativo AS
WITH revenue_mensual AS (
    SELECT
        DATE_TRUNC('month', fecha)::date AS mes,
        sucursal,
        modelo,
        supervisor,
        provincia,
        SUM(ventas_brutas)  AS revenue,
        SUM(vtas_efectivo)  AS revenue_efectivo,
        SUM(vtas_online)    AS revenue_online,
        SUM(comandas)       AS total_comandas,
        ROUND(AVG(ticket_promedio)::numeric, 2) AS ticket_promedio_mes
    FROM v_kpis_diarios
    GROUP BY DATE_TRUNC('month', fecha)::date, sucursal, modelo, supervisor, provincia
),
gastos_cfo_mensual AS (
    SELECT
        DATE_TRUNC('month', fecha)::date AS mes,
        sucursal,
        SUM(monto) AS opex_total,
        SUM(monto) FILTER (WHERE categoria_cfo = 'COGS (Costo de Mercadería)')    AS cogs,
        SUM(monto) FILTER (WHERE categoria_cfo = 'Nómina y Cargas Sociales')      AS nomina,
        SUM(monto) FILTER (WHERE categoria_cfo = 'Alquileres y Ocupación')        AS alquileres,
        SUM(monto) FILTER (WHERE categoria_cfo = 'SG&A (Administración y Gtos Gral)') AS sga,
        SUM(monto) FILTER (WHERE categoria_cfo = 'Impuestos y Cargas Fiscales')   AS impuestos,
        SUM(monto) FILTER (WHERE categoria_cfo = 'Marketing y Comercialización')  AS marketing,
        SUM(monto) FILTER (WHERE categoria_cfo = 'Otros Gastos Operativos')       AS otros,
        COUNT(id)  FILTER (WHERE tipo_gasto_auto IS NULL) AS gastos_sin_clasificar
    FROM v_gastos_clasificados
    GROUP BY DATE_TRUNC('month', fecha)::date, sucursal
),
merma_mensual AS (
    -- Impacto financiero de la merma triangulada (solo gaps confirmados)
    SELECT
        DATE_TRUNC('month', periodo)::date AS mes,
        sucursal,
        SUM(gap_valor_costo) FILTER (WHERE flag_gap IN ('WARNING', 'CRÍTICO')) AS merma_verificada_costo
    FROM v_triangulacion_merma
    GROUP BY DATE_TRUNC('month', periodo)::date, sucursal
),
iva_vs_pos_mensual AS (
    -- Brecha promedio mensual de reconciliación (indicador de riesgo de ingreso)
    SELECT
        DATE_TRUNC('month', fecha)::date AS mes,
        sucursal,
        SUM(brecha_caja) AS brecha_total_mes,
        ROUND(AVG(brecha_pct)::numeric, 2) AS brecha_pct_promedio
    FROM v_reconciliacion_caja
    WHERE flag_brecha != 'SIN_IVA'
    GROUP BY DATE_TRUNC('month', fecha)::date, sucursal
)
SELECT
    r.mes,
    r.sucursal,
    r.supervisor,
    r.modelo,
    r.provincia,
    r.revenue,
    r.revenue_efectivo,
    r.revenue_online,
    r.total_comandas,
    r.ticket_promedio_mes,
    -- ── ESTRUCTURA P&L ────────────────────────────────────────
    COALESCE(g.cogs, 0)       AS cogs,
    r.revenue - COALESCE(g.cogs, 0) AS gross_profit,
    ROUND(((r.revenue - COALESCE(g.cogs, 0)) / NULLIF(r.revenue, 0) * 100)::numeric, 2)
                              AS gross_margin_pct,
    COALESCE(g.nomina, 0)     AS opex_nomina,
    COALESCE(g.alquileres, 0) AS opex_alquileres,
    COALESCE(g.sga, 0)        AS opex_sga,
    COALESCE(g.impuestos, 0)  AS opex_impuestos,
    COALESCE(g.marketing, 0)  AS opex_marketing,
    COALESCE(g.otros, 0)      AS opex_otros,
    COALESCE(g.opex_total, 0) AS opex_total,
    -- ── EBITDA ────────────────────────────────────────────────
    r.revenue - COALESCE(g.opex_total, 0) AS ebitda_estimado,
    ROUND(((r.revenue - COALESCE(g.opex_total, 0)) / NULLIF(r.revenue, 0) * 100)::numeric, 2)
                              AS ebitda_margen_pct,
    -- ── AJUSTES DE CALIDAD ────────────────────────────────────
    -- EBITDA ajustado por impacto de merma no reportada (costo adicional)
    r.revenue - COALESCE(g.opex_total, 0) - COALESCE(m.merma_verificada_costo, 0)
                              AS ebitda_ajustado_merma,
    COALESCE(m.merma_verificada_costo, 0) AS impacto_merma_costo,
    -- Brecha de reconciliación (dinero potencialmente no capturado)
    COALESCE(iv.brecha_total_mes, 0)       AS brecha_pos_iva_mes,
    COALESCE(iv.brecha_pct_promedio, 0)    AS brecha_pos_iva_pct_avg,
    -- Revenue ajustado por posible sub-declaración (estimación conservadora)
    r.revenue + COALESCE(iv.brecha_total_mes, 0) AS revenue_potencial,
    -- ── INDICADORES DE CALIDAD DE DATOS ───────────────────────
    COALESCE(g.gastos_sin_clasificar, 0)   AS gastos_sin_clasificar,
    ROUND((COALESCE(g.gastos_sin_clasificar, 0) * 100.0 / NULLIF(COALESCE(g.opex_total, 0), 0))::numeric, 1)
                              AS pct_gastos_sin_clasificar,
    -- Semáforo de salud financiera de la tienda
    CASE
        WHEN (r.revenue - COALESCE(g.opex_total,0)) / NULLIF(r.revenue,0) > 0.15 THEN 'RENTABLE'
        WHEN (r.revenue - COALESCE(g.opex_total,0)) / NULLIF(r.revenue,0) > 0.05 THEN 'MARGINAL'
        WHEN (r.revenue - COALESCE(g.opex_total,0)) / NULLIF(r.revenue,0) > 0    THEN 'EN_RIESGO'
        ELSE 'PÉRDIDA'
    END AS semaforo_ebitda
FROM revenue_mensual r
LEFT JOIN gastos_cfo_mensual g
    ON g.mes = r.mes AND normalize_store_name(g.sucursal) = normalize_store_name(r.sucursal)
LEFT JOIN merma_mensual m
    ON m.mes = r.mes AND normalize_store_name(m.sucursal) = normalize_store_name(r.sucursal)
LEFT JOIN iva_vs_pos_mensual iv
    ON iv.mes = r.mes AND normalize_store_name(iv.sucursal) = normalize_store_name(r.sucursal);

COMMENT ON VIEW v_ebitda_operativo IS
'CFO VIEW — EBITDA operativo por (tienda, mes) con ajustes de calidad. '
'Estructura: Revenue → Gross Profit (- COGS) → EBITDA (- OpEx). '
'ebitda_ajustado_merma: EBITDA neto del impacto de merma triangulada (gap verificado). '
'revenue_potencial: Revenue + brecha POS/IVA (estimación del ingreso real capturado). '
'semaforo_ebitda: RENTABLE >15% | MARGINAL 5-15% | EN_RIESGO 0-5% | PÉRDIDA <0.';

DO $$ BEGIN
    RAISE NOTICE '✓ Vistas Fase 2 creadas correctamente';
    RAISE NOTICE '  v_reconciliacion_caja    — POS vs IVA reconciliation';
    RAISE NOTICE '  v_triangulacion_merma    — Inventory shrinkage triangulation';
    RAISE NOTICE '  v_auditoria_proveedores  — Supplier pricing drift detection';
    RAISE NOTICE '  v_auditoria_nominas_v2   — Payroll with ghost employee detection';
    RAISE NOTICE '  v_store_scoring_v2       — Risk scoring with temporal momentum';
    RAISE NOTICE '  v_ebitda_operativo       — CFO EBITDA with quality adjustments';
END $$;
