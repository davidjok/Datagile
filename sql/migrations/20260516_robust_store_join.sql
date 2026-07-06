
-- Robust join logic for all views
-- Normalize sucursal and nombre_datalive by removing spaces, underscores and converting to lowercase

CREATE OR REPLACE FUNCTION normalize_store_name(t TEXT) RETURNS TEXT AS $$
BEGIN
    RETURN LOWER(REPLACE(REPLACE(TRIM(t), '_', ''), ' ', ''));
END;
$$ LANGUAGE plpgsql IMMUTABLE;

-- Update v_ventas_tiendas
CREATE OR REPLACE VIEW v_ventas_tiendas AS
WITH detailed_gastos AS (
    SELECT fecha, sucursal, SUM(monto) as total_detailed
    FROM gastos
    GROUP BY fecha, sucursal
)
SELECT 
    v.fecha,
    v.sucursal,
    t.id_tienda,
    t.modelo,
    t.supervisor,
    t.barrio,
    t.provincia,
    t.tiene_pedidosya,
    t.tiene_rappi,
    v.tot_comandas,
    v.total_vtas,
    v.vtas_efectivo,
    v.vtas_online,
    (COALESCE(v.total_gastos, 0) + COALESCE(g.total_detailed, 0)) as total_gastos,
    (v.total_vtas - (COALESCE(v.total_gastos, 0) + COALESCE(g.total_detailed, 0))) as neto_dia
FROM ventas v
LEFT JOIN detailed_gastos g ON v.fecha = g.fecha AND normalize_store_name(v.sucursal) = normalize_store_name(g.sucursal)
LEFT JOIN tiendas t ON normalize_store_name(v.sucursal) = normalize_store_name(t.nombre_datalive);

-- Update v_gastos_niif (if it exists)
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_views WHERE viewname = 'v_gastos_niif') THEN
        EXECUTE 'CREATE OR REPLACE VIEW v_gastos_niif AS
        SELECT
            g.id,
            g.fecha::date                                           AS fecha,
            g.sucursal,
            t.id_tienda,
            t.modelo,
            t.supervisor,
            t.barrio,
            t.provincia,
            g.descripcion,
            g.monto,
            g.turno,
            g.tipo_gasto                                            AS tipo_gasto_original,
            g.tipo_gasto_auto                                       AS tipo_gasto_automatico,
            COALESCE(g.categoria_niif_1, 
                CASE
                    WHEN g.tipo_gasto_auto IS NOT NULL THEN g.tipo_gasto_auto
                    WHEN g.tipo_gasto ILIKE ''ESTRUCTURAL'' THEN ''Gastos de Personal''
                    WHEN g.tipo_gasto ILIKE ''VARIABLE'' THEN ''Costo de Ventas''
                    WHEN g.tipo_gasto ILIKE ''OPERATIVO'' THEN ''Otros Gastos Operativos''
                    ELSE ''Sin Clasificar''
                END
            ) AS categoria_niif_1,
            COALESCE(g.categoria_niif_2, ''Revisar Manualmente'') AS categoria_niif_2,
            CASE
                WHEN g.categoria_niif_1 IS NOT NULL AND g.categoria_niif_1 != ''Sin Clasificar'' THEN ''Clasificado (NIIF)''
                WHEN g.tipo_gasto_auto IS NOT NULL THEN ''Clasificado (Auto)''
                WHEN g.tipo_gasto IS NOT NULL AND g.tipo_gasto NOT IN (''Varios'','''') THEN ''Clasificado (Original)''
                ELSE ''Sin Clasificar''
            END AS estado_clasificacion,
            g.archivo_origen,
            g.fecha_carga
        FROM gastos g
        LEFT JOIN tiendas t ON normalize_store_name(g.sucursal) = normalize_store_name(t.nombre_datalive)';
    END IF;
END $$;
