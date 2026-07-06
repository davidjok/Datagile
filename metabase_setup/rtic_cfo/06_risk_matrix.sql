-- ============================================================
-- CARD 6: Risk Matrix (Pivot Table)
-- Fuente: v_store_scoring_v2
-- Propósito: Matriz de riesgo operativo cruzando tienda y nivel de severidad.
-- ============================================================

SELECT
    sucursal AS "Sucursal",
    supervisor AS "Supervisor",
    modelo AS "Modelo",
    status_enriquecido AS "Severidad",
    momentum AS "Momentum",
    health_score AS "Health Score",
    score_delta_28d AS "Delta 28d"
FROM v_store_scoring_v2
WHERE 1=1
  [[AND ultima_actualizacion::date >= {{fecha_inicio}}::date]]
  [[AND ultima_actualizacion::date <= {{fecha_fin}}::date]]
  [[AND normalize_store_name(sucursal) = normalize_store_name({{sucursal}})]]
  [[AND modelo = {{modelo}}]]
ORDER BY health_score ASC
;
