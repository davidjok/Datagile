-- ============================================================
-- CARD 2: Sales vs COGS (Combo Chart)
-- Fuente: v_ebitda_operativo
-- Propósito: Comparar Ventas Brutas vs COGS y Margen de Costo.
-- ============================================================

SELECT
    mes AS "Mes",
    ROUND(SUM(revenue)::numeric, 2) AS "Ventas ($)",
    ROUND(SUM(cogs)::numeric, 2) AS "COGS ($)",
    ROUND((SUM(cogs) / NULLIF(SUM(revenue), 0) * 100)::numeric, 1) AS "COGS %"
FROM v_ebitda_operativo
WHERE 1=1
  [[AND mes >= {{fecha_inicio}}::date]]
  [[AND mes <= {{fecha_fin}}::date]]
  [[AND normalize_store_name(sucursal) = normalize_store_name({{sucursal}})]]
  [[AND modelo = {{modelo}}]]
GROUP BY mes
ORDER BY mes ASC
;
