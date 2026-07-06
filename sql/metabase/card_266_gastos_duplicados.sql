-- ============================================================
-- CARD: #266 — Registro de Gastos Duplicados
-- Fuente: public.v_auditoria_gastos_duplicados
-- Mapeo de Filtros: Field Filters (dimensions) mapeados a public.bi_gastos_clasificados
--   - fecha_filtro -> bi_gastos_clasificados.fecha (ID: 2054, widget: date/month-year)
--   - sucursal_filtro -> bi_gastos_clasificados.sucursal (ID: 2055, widget: category)
-- Creado/Actualizado: 2026-06-06
-- ============================================================
-- PREREQUISITOS:
--   1. La vista public.v_auditoria_gastos_duplicados debe existir en Postgres.
--   2. La tabla base public.bi_gastos_clasificados debe estar sincronizada en Metabase.
-- ============================================================

SELECT 
    avg.sucursal               AS "Sucursal",
    avg.tipo_alerta            AS "Nivel de Alerta",
    avg.fecha_duplicado        AS "Fecha Duplicado",
    avg.concepto_duplicado     AS "Concepto (Duplicado)",
    avg.fecha_original         AS "Fecha Previa",
    avg.concepto_original      AS "Concepto (Original)",
    avg.monto                  AS "Monto (ARS)",
    avg.dias_diferencia        AS "Días de Brecha",
    avg.id_gasto_original      AS "id_gasto_original",
    avg.id_gasto_duplicado     AS "id_gasto_duplicado"
FROM public.v_auditoria_gastos_duplicados avg
-- Unimos con la tabla base sincronizada para permitir el mapeo de Field Filters en Metabase
INNER JOIN public.bi_gastos_clasificados ON avg.id_gasto_duplicado = public.bi_gastos_clasificados.id
WHERE 1=1
  [[ AND {{fecha_filtro}} ]]
  [[ AND {{sucursal_filtro}} ]]
ORDER BY avg.fecha_duplicado DESC, avg.monto DESC;
