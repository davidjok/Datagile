-- =============================================================================
-- MATRIZ DE OBSERVABILIDAD DE STOCK POR SUCURSAL (Filtros Seguros v3)
-- =============================================================================

CREATE OR REPLACE VIEW public.v_auditoria_stock AS
WITH
-- ── 1. Tiendas activas ───────────────────
tiendas_activas AS (
    SELECT DISTINCT 
        clean_sucursal(nombre_datalive) AS sucursal_id, 
        INITCAP(nombre_datalive) AS nombre_real
    FROM public.tiendas
),

-- ── 2. Despachos (Agrupados por fecha y sucursal) ────────────────────────────
vps_despachos AS (
    SELECT 
        fecha_reporte AS fecha, 
        clean_sucursal(sucursal) AS sucursal_id,
        UPPER(TRIM(producto)) AS producto,
        SUM(COALESCE(cantidad, 0)) AS cant_despachada
    FROM cliente_tde.pedidos_fabrica_detalle
    GROUP BY 1, 2, 3
),

-- ── 3. Ventas (Agrupadas por fecha y sucursal) ───────────────────────────────
tde_ventas AS (
    SELECT 
        fecha::date AS fecha, 
        clean_sucursal(sucursal) AS sucursal_id,
        UPPER(TRIM(descripcion)) AS producto,
        SUM(COALESCE(cantidad, 0)) AS cant_vendida
    FROM public.ventas_producto
    GROUP BY 1, 2, 3
),

-- ── 4. Decomisos (Agrupados por fecha y sucursal) ────────────────────────────
tde_decomisos AS (
    SELECT 
        CASE 
            WHEN fecha::TEXT ~ '^\d{8}$' THEN TO_DATE(fecha::TEXT, 'DDMMYYYY') 
            ELSE fecha::DATE 
        END AS fecha, 
        clean_sucursal(sucursal) AS sucursal_id,
        UPPER(TRIM(descripcion)) AS producto,
        SUM(COALESCE(decomiso_total, 0)) AS cant_decomisada
    FROM public.decomisos
    GROUP BY 1, 2, 3
),

-- ── 5. Ajustes (Agrupados por fecha y sucursal) ──────────────────────────────
tde_ajustes AS (
    SELECT 
        m.fecha AS fecha, 
        clean_sucursal(m.descripcion) AS sucursal_id,
        UPPER(TRIM(m.rubro)) AS producto,
        SUM(COALESCE(m.precision, 0) - COALESCE(m.stock_nuevo, 0)) / 100.0 AS cant_ajustada
    FROM public.modificaciones_stock m
    GROUP BY 1, 2, 3
),

-- ── 6. Grilla Base Cartesiana ───────────────────────────────
base_maestra AS (
    SELECT fecha, sucursal_id, producto FROM vps_despachos
    UNION
    SELECT fecha, sucursal_id, producto FROM tde_ventas
    UNION
    SELECT fecha, sucursal_id, producto FROM tde_decomisos
    UNION
    SELECT fecha, sucursal_id, producto FROM tde_ajustes
)

-- ── 7. SELECT FINAL: Proyectar la grilla y pegar los datos ───────────────────
SELECT
    b.fecha,
    b.sucursal_id AS sucursal,
    b.producto,
    COALESCE(d.cant_despachada, 0) AS total_recibido,
    COALESCE(v.cant_vendida, 0) AS total_vendido,
    COALESCE(dec.cant_decomisada, 0) AS total_decomisado,
    COALESCE(aj.cant_ajustada, 0) AS total_ajustado,
    
    -- Cálculo forense
    (COALESCE(v.cant_vendida, 0) + COALESCE(dec.cant_decomisada, 0) + COALESCE(aj.cant_ajustada, 0)) AS total_declarado,
    (COALESCE(d.cant_despachada, 0) - (COALESCE(v.cant_vendida, 0) + COALESCE(dec.cant_decomisada, 0) + COALESCE(aj.cant_ajustada, 0))) AS diferencia_oculta
FROM base_maestra b
LEFT JOIN vps_despachos d ON b.fecha = d.fecha AND b.sucursal_id = d.sucursal_id AND b.producto = d.producto
LEFT JOIN tde_ventas v    ON b.fecha = v.fecha AND b.sucursal_id = v.sucursal_id AND b.producto = v.producto
LEFT JOIN tde_decomisos dec ON b.fecha = dec.fecha AND b.sucursal_id = dec.sucursal_id AND b.producto = dec.producto
LEFT JOIN tde_ajustes aj  ON b.fecha = aj.fecha AND b.sucursal_id = aj.sucursal_id AND b.producto = aj.producto;

CREATE OR REPLACE VIEW public.bi_auditoria_stock AS
SELECT * FROM public.v_auditoria_stock;
