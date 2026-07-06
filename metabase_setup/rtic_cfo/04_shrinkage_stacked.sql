-- ============================================================
-- CARD 4: Shrinkage Stacked (Bar Chart)
-- Fuente: v_triangulacion_merma
-- Propósito: Descomponer el pedido en Vendido, Decomisado y Gap sin explicar.
-- ============================================================

SELECT
    sucursal || ' / ' || producto AS "Sucursal / Producto",
    SUM(unidades_vendidas) AS "Unidades Vendidas",
    SUM(unidades_decomisadas) AS "Unidades Decomisadas",
    SUM(gap_unidades) AS "Gap Sin Explicar",
    SUM(unidades_pedidas) AS "Total Pedidas"
FROM v_triangulacion_merma
WHERE 1=1
  [[AND periodo >= {{fecha_inicio}}::date]]
  [[AND periodo <= {{fecha_fin}}::date]]
  [[AND normalize_store_name(sucursal) = normalize_store_name({{sucursal}})]]
  [[AND modelo = {{modelo}}]]
GROUP BY sucursal, producto, gap_valor_costo
HAVING SUM(gap_unidades) > 0 OR SUM(unidades_decomisadas) > 0
ORDER BY SUM(gap_valor_costo) DESC NULLS LAST
LIMIT 50
;
