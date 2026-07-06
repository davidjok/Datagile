-- ============================================================
-- TAB: 8-finanzas — CFO Dashboard Queries
-- Fuente: v_gastos_clasificados (columna categoria_cfo)
-- Creado: 2026-06-04
-- ============================================================
-- PREREQUISITO: Ejecutar sql/views/v_gastos_clasificados.sql
--               para materializar la columna categoria_cfo.
-- ============================================================


-- ────────────────────────────────────────────────────────────
-- QUERY 1: P&L Expense Breakdown
-- Card name (Metabase): "P&L — Desglose de Gastos por Categoría CFO"
-- Tipo visualización recomendado: Bar chart (horizontal) + tabla resumen
-- Nota: Excluye 'Movimientos Extraordinarios' por definición CFO.
--       Incluye % del total y % acumulado para lectura tipo waterfall.
-- ────────────────────────────────────────────────────────────

WITH gastos_por_categoria AS (
    SELECT
        categoria_cfo                                                AS "Categoría CFO",
        SUM(monto)                                                   AS total_monto
    FROM v_gastos_clasificados
    WHERE 1=1
      [[ AND fecha >= {{fecha_desde}} ]]
      [[ AND fecha <= {{fecha_hasta}} ]]
      [[ AND sucursal = {{sucursal}} ]]
      -- Exclusión estructural CFO: los movimientos extraordinarios
      -- distorsionan el P&L operativo
      AND categoria_cfo <> 'Movimientos Extraordinarios'
    GROUP BY
        categoria_cfo
),
gran_total AS (
    SELECT SUM(total_monto) AS total
    FROM gastos_por_categoria
)
SELECT
    g."Categoría CFO",
    g.total_monto                                                    AS "Monto Total (ARS)",
    ROUND(
        (g.total_monto / NULLIF(gt.total, 0) * 100)::numeric, 1
    )                                                                AS "% del Total",
    ROUND(
        (
            SUM(g.total_monto) OVER (
                ORDER BY g.total_monto DESC
                ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
            ) / NULLIF(gt.total, 0) * 100
        )::numeric, 1
    )                                                                AS "% Acumulado"
FROM gastos_por_categoria g
CROSS JOIN gran_total gt
ORDER BY
    g.total_monto DESC;


-- ────────────────────────────────────────────────────────────
-- QUERY 2: SG&A Detail — Drill-down por Categoría Operativa
-- Card name (Metabase): "SG&A — Detalle por Categoría Operativa"
-- Tipo visualización recomendado: Table con color condicional en monto
-- Nota: Filtra estrictamente categoria_cfo = SG&A.
--       Muestra la categoría granular original para trazabilidad.
-- ────────────────────────────────────────────────────────────

SELECT
    categoria                                                        AS "Categoría Operativa",
    COUNT(*)                                                         AS "Cantidad de Movimientos",
    SUM(monto)                                                       AS "Monto Total (ARS)",
    ROUND(AVG(monto)::numeric, 0)                                    AS "Ticket Promedio (ARS)",
    ROUND(
        (
            SUM(monto) / NULLIF(
                SUM(SUM(monto)) OVER (), 0
            ) * 100
        )::numeric, 1
    )                                                                AS "% dentro de SG&A"
FROM v_gastos_clasificados
WHERE 1=1
  AND categoria_cfo = 'Gastos Generales y Administrativos (SG&A)'
  [[ AND fecha >= {{fecha_desde}} ]]
  [[ AND fecha <= {{fecha_hasta}} ]]
  [[ AND sucursal = {{sucursal}} ]]
GROUP BY
    categoria
ORDER BY
    SUM(monto) DESC;
