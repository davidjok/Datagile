-- ============================================================
-- CARD 1: EBITDA Margin (Gauge)
-- Fuente: v_ebitda_operativo
-- Propósito: Monitorear el Margen EBITDA promedio del período.
-- ============================================================

SELECT
    ROUND(AVG(ebitda_margen_pct)::numeric, 2) AS "EBITDA Margin (%)"
FROM v_ebitda_operativo
WHERE 1=1
  [[AND mes >= {{fecha_inicio}}::date]]
  [[AND mes <= {{fecha_fin}}::date]]
  [[AND normalize_store_name(sucursal) = normalize_store_name({{sucursal}})]]
  [[AND modelo = {{modelo}}]]
;
