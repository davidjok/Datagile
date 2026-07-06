-- ============================================================
-- Vista: v_anomalias_operativas
-- Capa Semántica — Detección centralizada de desviaciones
-- ============================================================
-- Refactors aplicados (2026-05-13):
--   [BUG-1] 3 correlated subqueries para tiendas → 1 LEFT JOIN al final
--   [BUG-2] CROSS JOIN percentile_cont sobre toda la tabla → CTE calculado
--           una sola vez al inicio; p95 por categoría, no global
--   [BUG-3] ratio_baseline NULL en primera fecha de sucursal silenciaba
--           anomalías en sucursales nuevas → añadido guard IS NOT NULL
--   [BUG-4] p95 global estadísticamente incorrecto (una cadena grande tiene
--           gastos normalmente más altos) → p95 por categoría
--   [REFACTOR 2026-06-01] Calcular p95 particionado por t.modelo para evitar falsos positivos por escala.
-- ============================================================

DROP VIEW IF EXISTS v_anomalias_operativas CASCADE;
CREATE OR REPLACE VIEW v_anomalias_operativas AS
WITH
tiendas_dedup AS (
    SELECT DISTINCT ON (normalize_store_name(nombre_datalive))
        modelo,
        nombre_datalive
    FROM tiendas
    ORDER BY normalize_store_name(nombre_datalive),
             CASE WHEN id_tienda LIKE 'AUTO-%' THEN 1 ELSE 0 END ASC,
             id_tienda DESC
),
percentiles AS (
    SELECT
        t.modelo,
        COALESCE(g.tipo_gasto_auto, g.tipo_gasto, 'SIN CLASIFICAR') AS categoria,
        percentile_cont(0.95) WITHIN GROUP (ORDER BY g.monto)     AS p95
    FROM gastos g
    LEFT JOIN tiendas_dedup t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(g.sucursal)
    WHERE g.fecha::date >= CURRENT_DATE - INTERVAL '90 days'
    GROUP BY t.modelo, COALESCE(g.tipo_gasto_auto, g.tipo_gasto, 'SIN CLASIFICAR')
    HAVING COUNT(*) >= 5
),
metricas_base AS (
    SELECT
        fecha::date AS fecha,
        sucursal,
        ventas_brutas,
        gastos_total,
        ratio_gasto_venta,
        gastos_sin_clasificar,
        -- [BUG-3] NULL para primera fecha de cada sucursal (sin filas previas)
        -- El guard IS NOT NULL en la query de Deterioro evita falsos positivos
        AVG(ratio_gasto_venta) OVER (
            PARTITION BY sucursal
            ORDER BY fecha::date
            ROWS BETWEEN 30 PRECEDING AND 1 PRECEDING
        ) AS ratio_baseline
    FROM v_kpis_diarios
),
anomalias_detectadas AS (
    -- 1. Ratio Crítico: supera el 60% — riesgo de insolvencia operativa
    SELECT
        fecha::date, sucursal,
        'Ratio Crítico'   AS tipo_anomalia,
        'CRITICAL'        AS severidad,
        ratio_gasto_venta AS valor_actual,
        60::numeric       AS baseline,
        ratio_gasto_venta - 60 AS desviacion,
        'El ratio de gasto (' || ratio_gasto_venta || '%) supera el límite crítico del 60%.' AS motivo
    FROM metricas_base
    WHERE ratio_gasto_venta > 60

    UNION ALL

    -- 2. Deterioro Operativo: ratio sube >15pp vs media histórica de 30 días
    -- [BUG-3] IS NOT NULL evita falsos positivos en sucursales sin historial
    SELECT
        fecha::date, sucursal,
        'Deterioro Operativo' AS tipo_anomalia,
        'WARNING'             AS severidad,
        ratio_gasto_venta     AS valor_actual,
        ratio_baseline        AS baseline,
        ratio_gasto_venta - ratio_baseline AS desviacion,
        'El ratio subió un ' || ROUND((ratio_gasto_venta - ratio_baseline)::numeric, 1) || '% vs su promedio histórico.' AS motivo
    FROM metricas_base
    WHERE ratio_baseline IS NOT NULL
      AND ratio_gasto_venta > (ratio_baseline + 15)

    UNION ALL

    -- 3. Negligencia Administrativa: gastos sin categorizar
    SELECT
        fecha::date, sucursal,
        'Falta Clasificación' AS tipo_anomalia,
        'LOW'                 AS severidad,
        gastos_sin_clasificar AS valor_actual,
        5::numeric            AS baseline,
        gastos_sin_clasificar - 5 AS desviacion,
        'Hay ' || gastos_sin_clasificar || ' gastos sin categorizar. Afecta la visibilidad financiera.' AS motivo
    FROM metricas_base
    WHERE gastos_sin_clasificar > 5

    UNION ALL

    -- 4. Gasto Outlier: supera p95 de su propia categoría por modelo de tienda
    SELECT
        g.fecha, g.sucursal,
        'Gasto Outlier' AS tipo_anomalia,
        'WARNING'       AS severidad,
        g.monto         AS valor_actual,
        p.p95           AS baseline,
        g.monto - p.p95 AS desviacion,
        'Gasto de $' || ROUND(g.monto::numeric, 0)
            || ' supera el p95 ($' || ROUND(p.p95::numeric, 0)
            || ') de su categoría (' || g.categoria || ') para el modelo ' || COALESCE(g.modelo, 'Sin Formato') || '.' AS motivo
    FROM v_gastos_clasificados g
    JOIN percentiles p ON p.categoria = g.categoria AND p.modelo IS NOT DISTINCT FROM g.modelo
    WHERE g.monto > p.p95
)
-- [BUG-1] 1 LEFT JOIN reemplaza 3 correlated subqueries (N×3 queries → 1 join)
SELECT
    a.*,
    t.supervisor,
    t.modelo,
    t.provincia,
    CASE a.severidad
        WHEN 'CRITICAL' THEN 100
        WHEN 'WARNING'  THEN 50
        WHEN 'LOW'      THEN 20
        ELSE 0
    END AS score_riesgo
FROM anomalias_detectadas a
LEFT JOIN (
    SELECT DISTINCT ON (normalize_store_name(nombre_datalive))
        id_tienda,
        modelo,
        supervisor,
        provincia,
        nombre_datalive
    FROM tiendas
    ORDER BY normalize_store_name(nombre_datalive),
             CASE WHEN id_tienda LIKE 'AUTO-%' THEN 1 ELSE 0 END ASC,
             id_tienda DESC
) t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(a.sucursal);

COMMENT ON VIEW v_anomalias_operativas IS
'CAPA SEMÁNTICA — Centraliza la detección de 4 tipos de anomalías: '
'Ratio Crítico (>60%), Deterioro Operativo (>15pp vs baseline 30d), '
'Falta Clasificación (>5 gastos sin tipo_gasto_auto), Gasto Outlier (>p95 por categoría y modelo). '
'p95 calculado por categoría y modelo sobre los últimos 90 días. '
'IS NOT NULL guard en Deterioro evita falsos positivos en sucursales nuevas.';
