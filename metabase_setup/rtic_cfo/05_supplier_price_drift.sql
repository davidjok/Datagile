-- ============================================================
-- CARD 5: Supplier Price Drift (Row Chart)
-- Fuente: v_auditoria_proveedores
-- Propósito: Monitorear el incremento de precios vs baseline.
-- ============================================================

SELECT
    razon_social AS "Proveedor",
    ROUND(AVG(drift_pct)::numeric, 1) AS "Drift Promedio (%)",
    ROUND(SUM(gasto_mes)::numeric, 2) AS "Gasto Mensual ($)"
FROM v_auditoria_proveedores
WHERE 1=1
  [[AND mes >= {{fecha_inicio}}::date]]
  [[AND mes <= {{fecha_fin}}::date]]
  [[AND normalize_store_name(sucursal) = normalize_store_name({{sucursal}})]]
  [[AND modelo = {{modelo}}]]
GROUP BY razon_social
ORDER BY "Drift Promedio (%)" DESC
LIMIT 30
;
