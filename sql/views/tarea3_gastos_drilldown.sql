-- ============================================================
-- TAREA 3: Optimización de Gastos "Sin Clasificar" + Drill-Down
-- Archivo:  tarea3_gastos_sin_clasificar_drilldown.sql
-- Target:   PostgreSQL 15 VPS + Metabase (Click Behavior → Drill-Down)
-- Regla:    Sin DROP/DELETE/TRUNCATE. Solo CREATE OR REPLACE VIEW + SELECT.
-- ============================================================
-- ARQUITECTURA DE ESTA TAREA:
--   PARTE A — Vista mejorada: v_gastos_clasificados_v2
--             Extiende la lógica de categorización con +30 keywords nuevas
--             para reducir el "agujero negro" de SIN CLASIFICAR.
--   PARTE B — Card resumen: Query para la tarjeta madre del dashboard
--             con columnas listas para Click Behavior en Metabase.
--   PARTE C — Card detalle forense: Query de la vista de drill-down
--             que recibe los parámetros de categoría y sucursal del clic.
-- ============================================================


-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
-- PARTE A — CATEGORIZACIÓN AMPLIADA
-- Reemplaza el bloque CASE WHEN de categoría dentro de v_gastos_clasificados.
-- NOTA: No modificamos v_gastos_clasificados directamente (regla de ORO).
-- En su lugar, creamos v_gastos_clasificados_v2 que hereda y amplía.
-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
CREATE OR REPLACE VIEW v_gastos_clasificados_v2 AS
SELECT
    -- Heredamos TODAS las columnas de la vista base
    id,
    fecha,
    sucursal,
    descripcion,
    monto,
    turno,
    grupo_gasto,
    tipo_gasto,
    tipo_gasto_auto,
    es_riesgo,
    categoria_cfo,
    anio,
    mes,
    trimestre,
    semana,
    dia_semana,
    nombre_mes,
    es_fin_semana,
    modelo,
    supervisor,
    provincia,
    banner,

    -- ── CATEGORÍA MEJORADA ────────────────────────────────────
    -- Prioridad: tipo_gasto_auto (clasificador.py) > tipo_gasto (manual) > CASE WHEN extendido > SIN CLASIFICAR
    -- El nuevo CASE WHEN actúa como tercer nivel cuando los dos primeros son NULL.
    COALESCE(
        tipo_gasto_auto,
        tipo_gasto,

        -- ▼▼▼ BLOQUE DE CLASIFICACIÓN EXTENDIDO — Nuevas Keywords ▼▼▼
        CASE
            -- ── PERSONAL Y NÓMINA ──────────────────────────────────
            WHEN LOWER(descripcion) LIKE '%sueldo%'         THEN 'Sueldos'
            WHEN LOWER(descripcion) LIKE '%salario%'        THEN 'Sueldos'
            WHEN LOWER(descripcion) LIKE '%jornal%'         THEN 'Sueldos'
            WHEN LOWER(descripcion) LIKE '%franquero%'      THEN 'Sueldos'
            WHEN LOWER(descripcion) LIKE '%personal%'       THEN 'Sueldos'
            WHEN LOWER(descripcion) LIKE '%empleado%'       THEN 'Sueldos'
            WHEN LOWER(descripcion) LIKE '%carga social%'   THEN 'Sueldos'
            WHEN LOWER(descripcion) LIKE '%cargas sociales%' THEN 'Sueldos'
            WHEN LOWER(descripcion) LIKE '%aguinaldo%'      THEN 'Sueldos'
            WHEN LOWER(descripcion) LIKE '%vacacion%'       THEN 'Sueldos'
            WHEN LOWER(descripcion) LIKE '%presentismo%'    THEN 'Sueldos'

            -- ── LIMPIEZA E HIGIENE ─────────────────────────────────
            -- (Categoría nueva — antes caía en SIN CLASIFICAR)
            WHEN LOWER(descripcion) LIKE '%limpieza%'       THEN 'Artículos de Limpieza'
            WHEN LOWER(descripcion) LIKE '%detergente%'     THEN 'Artículos de Limpieza'
            WHEN LOWER(descripcion) LIKE '%desinfect%'      THEN 'Artículos de Limpieza'
            WHEN LOWER(descripcion) LIKE '%lavandina%'      THEN 'Artículos de Limpieza'
            WHEN LOWER(descripcion) LIKE '%escoba%'         THEN 'Artículos de Limpieza'
            WHEN LOWER(descripcion) LIKE '%trapo%'          THEN 'Artículos de Limpieza'
            WHEN LOWER(descripcion) LIKE '%papel higien%'   THEN 'Artículos de Limpieza'
            WHEN LOWER(descripcion) LIKE '%bolsa de basura%' THEN 'Artículos de Limpieza'
            WHEN LOWER(descripcion) LIKE '%higiene%'        THEN 'Artículos de Limpieza'
            WHEN LOWER(descripcion) LIKE '%alcohol en gel%' THEN 'Artículos de Limpieza'
            WHEN LOWER(descripcion) LIKE '%jabón%'          THEN 'Artículos de Limpieza'
            WHEN LOWER(descripcion) LIKE '%jabon%'          THEN 'Artículos de Limpieza'
            WHEN LOWER(descripcion) LIKE '%toallas%'        THEN 'Artículos de Limpieza'

            -- ── PAPELERÍA Y LIBRERÍA ───────────────────────────────
            -- (Categoría nueva — antes caía en SIN CLASIFICAR)
            WHEN LOWER(descripcion) LIKE '%libreria%'       THEN 'Papelería y Librería'
            WHEN LOWER(descripcion) LIKE '%librería%'       THEN 'Papelería y Librería'
            WHEN LOWER(descripcion) LIKE '%papeleria%'      THEN 'Papelería y Librería'
            WHEN LOWER(descripcion) LIKE '%papelería%'      THEN 'Papelería y Librería'
            WHEN LOWER(descripcion) LIKE '%lapicera%'       THEN 'Papelería y Librería'
            WHEN LOWER(descripcion) LIKE '%boligrafo%'      THEN 'Papelería y Librería'
            WHEN LOWER(descripcion) LIKE '%bolígrafo%'      THEN 'Papelería y Librería'
            WHEN LOWER(descripcion) LIKE '%cuaderno%'       THEN 'Papelería y Librería'
            WHEN LOWER(descripcion) LIKE '%resma%'          THEN 'Papelería y Librería'
            WHEN LOWER(descripcion) LIKE '%folio%'          THEN 'Papelería y Librería'
            WHEN LOWER(descripcion) LIKE '%impresion%'      THEN 'Papelería y Librería'
            WHEN LOWER(descripcion) LIKE '%impresión%'      THEN 'Papelería y Librería'
            WHEN LOWER(descripcion) LIKE '%tinta%'          THEN 'Papelería y Librería'
            WHEN LOWER(descripcion) LIKE '%cartucho%'       THEN 'Papelería y Librería'

            -- ── SERVICIOS PÚBLICOS ─────────────────────────────────
            WHEN LOWER(descripcion) LIKE '%luz%'            THEN 'Servicios'
            WHEN LOWER(descripcion) LIKE '%electricidad%'   THEN 'Servicios'
            WHEN LOWER(descripcion) LIKE '%gas%'            THEN 'Servicios'
            WHEN LOWER(descripcion) LIKE '%agua corriente%' THEN 'Servicios'
            WHEN LOWER(descripcion) LIKE '%internet%'       THEN 'Servicios'
            WHEN LOWER(descripcion) LIKE '%wifi%'           THEN 'Servicios'
            WHEN LOWER(descripcion) LIKE '%telefono%'       THEN 'Servicios'
            WHEN LOWER(descripcion) LIKE '%teléfono%'       THEN 'Servicios'
            WHEN LOWER(descripcion) LIKE '%celular%'        THEN 'Servicios'

            -- ── ALQUILERES ─────────────────────────────────────────
            WHEN LOWER(descripcion) LIKE '%alquiler%'       THEN 'Alquiler'
            WHEN LOWER(descripcion) LIKE '%arrendamiento%'  THEN 'Alquiler'
            WHEN LOWER(descripcion) LIKE '%canon%'          THEN 'Alquiler'

            -- ── MANTENIMIENTO Y REPARACIONES ───────────────────────
            WHEN LOWER(descripcion) LIKE '%reparacion%'     THEN 'Mantenimiento'
            WHEN LOWER(descripcion) LIKE '%reparación%'     THEN 'Mantenimiento'
            WHEN LOWER(descripcion) LIKE '%mantenimient%'   THEN 'Mantenimiento'
            WHEN LOWER(descripcion) LIKE '%plomero%'        THEN 'Mantenimiento'
            WHEN LOWER(descripcion) LIKE '%electricista%'   THEN 'Mantenimiento'
            WHEN LOWER(descripcion) LIKE '%pintura%'        THEN 'Mantenimiento'
            WHEN LOWER(descripcion) LIKE '%mueble%'         THEN 'Mantenimiento'

            -- ── TRANSPORTE Y LOGÍSTICA ─────────────────────────────
            WHEN LOWER(descripcion) LIKE '%flete%'          THEN 'Logística'
            WHEN LOWER(descripcion) LIKE '%transporte%'     THEN 'Logística'
            WHEN LOWER(descripcion) LIKE '%traslado%'       THEN 'Logística'
            WHEN LOWER(descripcion) LIKE '%uber%'           THEN 'Logística'
            WHEN LOWER(descripcion) LIKE '%viatico%'        THEN 'Logística'
            WHEN LOWER(descripcion) LIKE '%viático%'        THEN 'Logística'
            WHEN LOWER(descripcion) LIKE '%combustible%'    THEN 'Logística'
            WHEN LOWER(descripcion) LIKE '%nafta%'          THEN 'Logística'
            WHEN LOWER(descripcion) LIKE '%gasoil%'         THEN 'Logística'

            -- ── COMPRAS / MERCADERÍA ───────────────────────────────
            WHEN LOWER(descripcion) LIKE '%pago remito%'    THEN 'Pago Remito'
            WHEN LOWER(descripcion) LIKE '%pago fc%'        THEN 'Pago Remito'
            WHEN LOWER(descripcion) LIKE '%factura%'        THEN 'Pago Remito'
            WHEN LOWER(descripcion) LIKE '%mercaderia%'     THEN 'Pago Remito'
            WHEN LOWER(descripcion) LIKE '%mercadería%'     THEN 'Pago Remito'
            WHEN LOWER(descripcion) LIKE '%insumo%'         THEN 'Insumos Cocina'
            WHEN LOWER(descripcion) LIKE '%materia prima%'  THEN 'Insumos Cocina'
            WHEN LOWER(descripcion) LIKE '%packaging%'      THEN 'Insumos Cocina'
            WHEN LOWER(descripcion) LIKE '%envase%'         THEN 'Insumos Cocina'
            WHEN LOWER(descripcion) LIKE '%descartable%'    THEN 'Insumos Cocina'

            -- ── IMPUESTOS ──────────────────────────────────────────
            WHEN LOWER(descripcion) LIKE '%impuesto%'       THEN 'Impuestos'
            WHEN LOWER(descripcion) LIKE '%iva%'            THEN 'Impuestos'
            WHEN LOWER(descripcion) LIKE '%iibb%'           THEN 'Impuestos'
            WHEN LOWER(descripcion) LIKE '%ingresos brutos%' THEN 'Impuestos'
            WHEN LOWER(descripcion) LIKE '%tasa%'           THEN 'Impuestos'
            WHEN LOWER(descripcion) LIKE '%afip%'           THEN 'Impuestos'
            WHEN LOWER(descripcion) LIKE '%arba%'           THEN 'Impuestos'
            WHEN LOWER(descripcion) LIKE '%municipal%'      THEN 'Impuestos'
            WHEN LOWER(descripcion) LIKE '%habilitacion%'   THEN 'Impuestos'

            -- ── MARKETING Y PUBLICIDAD ─────────────────────────────
            WHEN LOWER(descripcion) LIKE '%publicidad%'     THEN 'Marketing'
            WHEN LOWER(descripcion) LIKE '%marketing%'      THEN 'Marketing'
            WHEN LOWER(descripcion) LIKE '%instagram%'      THEN 'Marketing'
            WHEN LOWER(descripcion) LIKE '%facebook%'       THEN 'Marketing'
            WHEN LOWER(descripcion) LIKE '%redes social%'   THEN 'Marketing'
            WHEN LOWER(descripcion) LIKE '%folleto%'        THEN 'Marketing'
            WHEN LOWER(descripcion) LIKE '%banner%'         THEN 'Marketing'

            -- ── CAJA Y BANCOS ──────────────────────────────────────
            WHEN LOWER(descripcion) LIKE '%deposito%'       THEN 'Movimientos Caja'
            WHEN LOWER(descripcion) LIKE '%depósito%'       THEN 'Movimientos Caja'
            WHEN LOWER(descripcion) LIKE '%devolucion%'     THEN 'Movimientos Caja'
            WHEN LOWER(descripcion) LIKE '%devolución%'     THEN 'Movimientos Caja'
            WHEN LOWER(descripcion) LIKE '%cambio%'         THEN 'Movimientos Caja'
            WHEN LOWER(descripcion) LIKE '%vuelto%'         THEN 'Movimientos Caja'

            -- ── FALLBACK: SIN CLASIFICAR ───────────────────────────
            ELSE 'SIN CLASIFICAR'
        END
        -- ▲▲▲ FIN BLOQUE EXTENDIDO ▲▲▲
    )                                            AS categoria,

    -- Flag de si la nueva clasificación "rescató" el registro del agujero negro
    CASE
        WHEN tipo_gasto_auto IS NOT NULL OR tipo_gasto IS NOT NULL THEN FALSE
        ELSE TRUE
    END                                          AS clasificado_por_keyword

FROM v_gastos_clasificados;

COMMENT ON VIEW v_gastos_clasificados_v2 IS
'CAPA 1 EXTENDIDA — Hereda v_gastos_clasificados y añade +60 keywords nuevas '
'para reducir el volumen de SIN CLASIFICAR. '
'Categorías nuevas añadidas: Artículos de Limpieza, Papelería y Librería, Servicios, Logística. '
'clasificado_por_keyword=TRUE indica que fue categorizado por el CASE WHEN (no por tipo_gasto_auto). '
'Usar esta vista en lugar de v_gastos_clasificados para dashboards de categorización.';


-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
-- PARTE B — CARD RESUMEN (Tarjeta madre del dashboard)
-- Esta es la tarjeta que tendrá el Click Behavior configurado.
-- Al hacer clic en "SIN CLASIFICAR", navega al drill-down de la Parte C.
-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
-- INSTRUCCIONES DE CLICK BEHAVIOR EN METABASE:
--   1. Crea esta tarjeta como "Table" en Metabase.
--   2. Ve a: Visualization > Click Behavior.
--   3. Haz clic en la columna "categoria".
--   4. Elige "Go to a custom destination" → "Link to a Saved Question".
--   5. Selecciona la pregunta de la Parte C (Card Detalle Forense).
--   6. En "Pass values to filters", conecta:
--      - El campo "categoria" de ESTA tarjeta → al filtro "categoria" de la tarjeta destino.
--      - El campo "sucursal"  de ESTA tarjeta → al filtro "sucursal"  de la tarjeta destino.
--   7. Guarda. Ahora al hacer clic en "SIN CLASIFICAR" navega con los filtros precompletados.
-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
SELECT
    DATE_TRUNC('month', fecha::date)::date          AS periodo,
    sucursal,                                        -- Parámetro que se pasará al drill-down
    supervisor,
    modelo,
    categoria,                                       -- Parámetro que se pasará al drill-down (clic aquí)

    -- Métricas de la categoría en el mes
    SUM(monto)                                       AS gasto_total_categoria,
    COUNT(id)                                        AS cant_registros,
    AVG(monto)                                       AS monto_promedio,
    MAX(monto)                                       AS monto_maximo,
    MIN(monto)                                       AS monto_minimo,

    -- % de esta categoría sobre el total de gastos de la sucursal en el mes
    ROUND(
        SUM(monto) / NULLIF(
            SUM(SUM(monto)) OVER (
                PARTITION BY DATE_TRUNC('month', fecha::date), sucursal
            )
        , 0) * 100
    , 1)                                             AS pct_sobre_total,

    -- Semáforo de volumen relativo (para conditional formatting)
    CASE
        WHEN categoria = 'SIN CLASIFICAR' THEN 'REVISAR'
        WHEN SUM(monto) / NULLIF(
            SUM(SUM(monto)) OVER (
                PARTITION BY DATE_TRUNC('month', fecha::date), sucursal
            )
        , 0) > 0.30 THEN 'ALTO'
        ELSE 'NORMAL'
    END                                              AS alerta_categoria

FROM v_gastos_clasificados_v2

WHERE 1=1
  [[AND DATE_TRUNC('month', fecha::date) = DATE_TRUNC('month', {{mes}}::date)]]
  [[AND sucursal ILIKE '%' || {{sucursal_filtro}} || '%']]

GROUP BY
    DATE_TRUNC('month', fecha::date),
    sucursal,
    supervisor,
    modelo,
    categoria

ORDER BY
    periodo DESC,
    gasto_total_categoria DESC;


-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
-- PARTE C — CARD DETALLE FORENSE (destino del drill-down)
-- Recibe los parámetros categoria y sucursal desde el clic.
-- Muestra ticket por ticket para auditoría línea a línea.
-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
-- INSTRUCCIONES PARA CREAR ESTA TARJETA EN METABASE:
--   1. Nueva pregunta → Native Query → Pega este SQL.
--   2. En Variables:
--      - "categoria": Tipo = Text → Opcional = NO (requerido para drill-down)
--      - "sucursal":  Tipo = Text → Opcional = SÍ
--      - "mes":       Tipo = Text → Opcional = SÍ
--   3. Guarda con el nombre: "Detalle Forense de Gastos por Categoría"
--   4. Vuelve a la Parte B y conecta el Click Behavior a esta tarjeta.
-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
SELECT
    -- Identificadores para el análisis forense
    id                                               AS id_gasto,
    fecha,
    sucursal,
    supervisor,
    modelo,

    -- La descripción original (el "testimonio" del gasto)
    descripcion                                      AS descripcion_original,
    monto,
    turno,

    -- Clasificación
    categoria,                                       -- Valor recibido del drill-down
    categoria_cfo,
    tipo_gasto,
    tipo_gasto_auto,
    clasificado_por_keyword,

    -- Flag de riesgo
    es_riesgo,

    -- Contexto temporal
    nombre_mes,
    dia_semana,
    es_fin_semana,
    anio,
    mes

FROM v_gastos_clasificados_v2

WHERE
    -- ▼▼▼ FILTRO REQUERIDO — viene del clic en la tarjeta resumen ▼▼▼
    categoria = {{categoria}}   -- Parámetro pasado por Click Behavior (ej: 'SIN CLASIFICAR')

    -- Filtros opcionales adicionales
    [[AND sucursal ILIKE '%' || {{sucursal}} || '%']]
    [[AND DATE_TRUNC('month', fecha::date) = DATE_TRUNC('month', {{mes}}::date)]]

ORDER BY
    fecha DESC,
    monto DESC;
