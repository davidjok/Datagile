-- ============================================================
-- Vista: v_gastos_clasificados
-- Capa 1 — Dataset curado de gastos
-- ============================================================
-- Bugs corregidos vs versión anterior:
--   - df.nombre_dia no existe → mapeado a df.dia_semana con alias nombre_dia
--   - JOIN con tiendas usa LOWER(TRIM) para alinearse con naming de la DB
--   - es_fin_semana expuesto como INTEGER (0/1) — nativo de dim_fechas
--   - [BUG-9] columna dia_semana duplicada con dos aliases — eliminado nombre_dia
-- ============================================================

DROP VIEW IF EXISTS v_gastos_clasificados CASCADE;
CREATE OR REPLACE VIEW v_gastos_clasificados AS
WITH tiendas_dedup AS (
    -- Deduplicate stores, preferring real configurations over auto-generated fallbacks
    SELECT DISTINCT ON (normalize_store_name(nombre_datalive))
        id_tienda,
        modelo,
        supervisor,
        provincia,
        banner,
        nombre_datalive
    FROM tiendas
    ORDER BY normalize_store_name(nombre_datalive),
             CASE WHEN id_tienda LIKE 'AUTO-%' THEN 1 ELSE 0 END ASC,
             id_tienda DESC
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

    -- Categoría resuelta: auto → original → fallback
    COALESCE(g.tipo_gasto_auto, g.tipo_gasto, 'SIN CLASIFICAR')    AS categoria,

    -- Flag de riesgo: FALSE solo para gastos fijos/estructurales
    -- Sueldos + Alquiler + Pago Remito = ~53% del total, bajo riesgo
    CASE
        WHEN COALESCE(g.tipo_gasto_auto, g.tipo_gasto) IN ('Sueldos', 'Alquiler', 'Pago Remito')
        THEN FALSE
        ELSE TRUE
    END                                                              AS es_riesgo,

    -- Macro-clasificación CFO (para reportes ejecutivos de finanzas)
    CASE
        -- COGS
        WHEN UPPER(TRIM(COALESCE(g.tipo_gasto_auto, g.tipo_gasto, ''))) IN ('VARIABLE', 'LOGISTICA')
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Costo de Ventas%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Pago FC%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Pago Remito%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Insumos cocina%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Gastos de Comercializaci%'
            THEN 'COGS (Costo de Mercadería)'
        -- Nomina
        WHEN UPPER(TRIM(COALESCE(g.tipo_gasto_auto, g.tipo_gasto, ''))) = 'ESTRUCTURAL'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Gastos de Personal%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Sueldo%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Franquero%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Jornal%'
            THEN 'Nómina y Cargas Sociales'
        -- Alquiler
        WHEN COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Alquiler%'
            THEN 'Alquileres y Ocupación'
        -- SGA
        WHEN UPPER(TRIM(COALESCE(g.tipo_gasto_auto, g.tipo_gasto, ''))) IN ('OPERATIVO', 'RIESGO', 'VARIOS')
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Gastos de Administraci%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Proveedores varios%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Servicios%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Abonos profesionales%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Reparaciones%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Papeleria%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Libreria%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Uber%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Viaticos%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Traslados%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Maquinas de Cafe%'
            THEN 'SG&A (Administración y Gtos Gral)'
        -- Marketing
        WHEN COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Gts Comercial%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Publicidad%'
            THEN 'Marketing y Comercialización'
        -- Impuestos
        WHEN UPPER(TRIM(COALESCE(g.tipo_gasto_auto, g.tipo_gasto, ''))) = 'IMPUESTOS'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Impuesto%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Tasa%'
            THEN 'Impuestos y Cargas Fiscales'
        -- Extraordinarios
        WHEN COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Deposito%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Devolucion%'
            THEN 'Movimientos Extraordinarios'
        ELSE 'Otros Gastos Operativos'
    END                                                              AS categoria_cfo,

    -- Dimensiones de tiempo (via dim_fechas, JOIN por DATE)
    df.anio,
    df.mes,
    df.trimestre,
    df.semana,
    df.dia_semana,
    df.nombre_mes,
    df.es_fin_semana,                 -- INTEGER: 1 = fin de semana, 0 = hábil

    -- Dimensiones de tienda
    -- LOWER/TRIM por naming mismatch: ventas usa espacios, tiendas usa _
    t.modelo,
    t.supervisor,
    t.provincia,
    t.banner

FROM gastos g
JOIN  dim_fechas df ON df.fecha_iso = g.fecha
LEFT JOIN tiendas_dedup t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(g.sucursal);

COMMENT ON VIEW v_gastos_clasificados IS
'CAPA 1 — Gastos con categoría resuelta (tipo_gasto_auto > tipo_gasto > SIN CLASIFICAR), '
'flag de riesgo booleano, columna categoria_cfo con macro-clasificación de finanzas, '
'y dimensiones de tiempo y tienda. '
'Nota: ~33% de sucursales sin match en tiendas por naming mismatch (ver DEBUGGING_GUIDE.md). '
'Usar esta vista en lugar de gastos directamente en Metabase.';
