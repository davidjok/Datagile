-- ============================================================
-- Vista: v_store_scoring
-- Capa Semántica — Scoring de Riesgo Operativo (0-100)
-- 100 = Excelente | < 40 = Crítico
-- ============================================================
-- Refactors aplicados (2026-05-13):
--   [BUG-5] 3 correlated subqueries para tiendas → 1 LEFT JOIN
--   [BUG-6] campo "status" usaba fórmula incompleta (solo avg_ratio)
--           mientras health_score incluía anomaly_risk + cash_penalty
--           → status ahora se deriva del health_score real para evitar
--           que un store con muchas anomalías figure como 'SALUDABLE'
-- ============================================================

DROP VIEW IF EXISTS v_store_scoring CASCADE;
CREATE OR REPLACE VIEW v_store_scoring AS
WITH risk_events AS (
    -- Promedio de score de riesgo de las anomalías de los últimos 7 días
    SELECT
        sucursal,
        COALESCE(AVG(score_riesgo), 0) AS avg_anomaly_risk
    FROM v_anomalias_operativas
    WHERE fecha >= CURRENT_DATE - INTERVAL '7 days'
    GROUP BY sucursal
),
performance_base AS (
    -- Métricas de los últimos 7 días
    SELECT
        sucursal,
        AVG(ratio_gasto_venta) AS avg_ratio,
        AVG(pct_efectivo)      AS avg_cash_pct
    FROM v_kpis_diarios
    WHERE fecha >= CURRENT_DATE - INTERVAL '7 days'
    GROUP BY sucursal
),
scores AS (
    -- Calcular health_score una sola vez para reutilizar en status
    SELECT
        p.sucursal,
        p.avg_ratio,
        COALESCE(r.avg_anomaly_risk, 0) AS avg_anomaly_risk,
        p.avg_cash_pct,
        GREATEST(0, 100 - (
            (p.avg_ratio * 1.5) +
            (COALESCE(r.avg_anomaly_risk, 0) * 0.4) +
            (CASE WHEN p.avg_cash_pct > 70 THEN 10 ELSE 0 END)
        )) AS raw_score
    FROM performance_base p
    LEFT JOIN risk_events r ON r.sucursal = p.sucursal
)
-- [BUG-5] 1 LEFT JOIN reemplaza 3 correlated subqueries
-- [BUG-6] status derivado de raw_score (mismo cálculo que health_score)
SELECT
    s.sucursal,
    CURRENT_DATE                        AS fecha,
    t.supervisor,
    t.modelo,
    t.provincia,
    ROUND(s.raw_score::numeric, 0)      AS health_score,
    s.avg_ratio                         AS ratio_7d,
    s.avg_anomaly_risk                  AS risk_index_7d,
    CASE
        WHEN s.raw_score >= 80 THEN 'SALUDABLE'
        WHEN s.raw_score >= 50 THEN 'ATENCIÓN'
        ELSE 'CRÍTICO'
    END                                 AS status
FROM scores s
LEFT JOIN (
    SELECT DISTINCT ON (normalize_store_name(nombre_datalive))
        modelo, supervisor, provincia, nombre_datalive
    FROM tiendas
    ORDER BY normalize_store_name(nombre_datalive),
             CASE WHEN id_tienda LIKE 'AUTO-%' THEN 1 ELSE 0 END ASC, id_tienda DESC
) t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(s.sucursal);

COMMENT ON VIEW v_store_scoring IS
'CAPA SEMÁNTICA — Score consolidado de Salud Operativa (0-100). '
'Calculado sobre ratio de gasto (×1.5), anomalías recientes (×0.4) y mix de efectivo '
'de los últimos 7 días. status derivado del mismo health_score para coherencia. '
'SALUDABLE ≥80 | ATENCIÓN ≥50 | CRÍTICO <50.';
