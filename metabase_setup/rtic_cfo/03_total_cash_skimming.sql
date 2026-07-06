-- ============================================================
-- CARD 3: Total Cash Skimming (Number)
-- Fuente: v_reconciliacion_caja
-- Propósito: Calcular el total de efectivo no facturado (brecha caja).
-- ============================================================

SELECT
    ROUND(SUM(brecha_caja)::numeric, 2) AS "Total Cash Skimming ($)"
FROM v_reconciliacion_caja
WHERE 1=1
  [[AND fecha >= {{fecha_inicio}}::date]]
  [[AND fecha <= {{fecha_fin}}::date]]
  [[AND normalize_store_name(sucursal) = normalize_store_name({{sucursal}})]]
  [[AND modelo = {{modelo}}]]
;
