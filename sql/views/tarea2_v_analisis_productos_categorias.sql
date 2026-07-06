-- ============================================================
-- TAREA 2: Cruce Ventas vs Gastos por Categoría de Producto
-- Archivo:  tarea2_v_analisis_productos_categorias.sql
-- Target:   PostgreSQL 15 VPS + Metabase (Gráfico de Barras Agrupadas)
-- Regla:    Sin DROP/DELETE/TRUNCATE. Solo CREATE OR REPLACE VIEW.
-- ============================================================
-- PREREQUISITOS DE DATOS:
--   - ventas_producto: tabla con columnas (fecha TEXT, sucursal TEXT,
--     descripcion TEXT, cantidad FLOAT, monto FLOAT)
--   - gastos: tabla con columnas (fecha TEXT, sucursal TEXT,
--     descripcion TEXT, monto FLOAT)
--   - v_ventas_enriquecidas y v_gastos_clasificados deben existir.
-- ============================================================


-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
-- PARTE A — VISTA: v_analisis_productos_categorias
-- Cruce ventas vs gastos por categoría de producto y mes.
-- Usar CREATE OR REPLACE (no destructivo).
-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
CREATE OR REPLACE VIEW v_analisis_productos_categorias AS
WITH

-- ──────────────────────────────────────────────────────────
-- CTE 1: Clasificar VENTAS por categoría de producto
-- Fuente: ventas_producto (línea a línea por ítem vendido)
-- Lógica: CASE con ILIKE sobre descripcion (insensitive al case y acentos)
-- ──────────────────────────────────────────────────────────
ventas_cat AS (
    SELECT
        DATE_TRUNC('month', fecha::date)::date   AS periodo,

        -- ▼ LÓGICA DE CATEGORIZACIÓN — Ajusta los patrones a tu nomenclatura real ▼
        CASE
            -- EMPANADAS: cualquier mención de empanada o su abreviatura
            WHEN descripcion ILIKE '%empanada%'
              OR descripcion ILIKE '%emp.%'
              OR descripcion ILIKE '%empa %'
                THEN 'Empanadas'

            -- TEQUEÑOS: tequeño y variantes
            WHEN descripcion ILIKE '%tequeño%'
              OR descripcion ILIKE '%tequeno%'
              OR descripcion ILIKE '%tequen%'
                THEN 'Tequeños'

            -- BEBIDAS: gaseosas, aguas, jugos, cafés
            WHEN descripcion ILIKE '%coca%'
              OR descripcion ILIKE '%sprite%'
              OR descripcion ILIKE '%fanta%'
              OR descripcion ILIKE '%agua%'
              OR descripcion ILIKE '%jugo%'
              OR descripcion ILIKE '%te %'
              OR descripcion ILIKE '%cafe%'
              OR descripcion ILIKE '%café%'
              OR descripcion ILIKE '%bebida%'
              OR descripcion ILIKE '%gaseosa%'
              OR descripcion ILIKE '%cerveza%'
              OR descripcion ILIKE '%vino%'
              OR descripcion ILIKE '%limon%'
                THEN 'Bebidas'

            -- POSTRES: alfajores, pasteles, churros, etc.
            WHEN descripcion ILIKE '%postre%'
              OR descripcion ILIKE '%alfajor%'
              OR descripcion ILIKE '%churro%'
              OR descripcion ILIKE '%medialunas%'
              OR descripcion ILIKE '%torta%'
              OR descripcion ILIKE '%brownie%'
                THEN 'Postres'

            -- OTROS: lo que no encaja en ninguna categoría
            ELSE 'Otros'
        END                                      AS categoria_producto,

        -- Acumulados por línea de venta
        SUM(monto)                               AS total_ventas_raw,
        SUM(cantidad)                            AS unidades_vendidas

    FROM ventas_producto
    -- Excluir registros nulos o inválidos
    WHERE monto > 0
      AND descripcion IS NOT NULL

    GROUP BY
        DATE_TRUNC('month', fecha::date),
        CASE
            WHEN descripcion ILIKE '%empanada%'
              OR descripcion ILIKE '%emp.%'
              OR descripcion ILIKE '%empa %'
                THEN 'Empanadas'
            WHEN descripcion ILIKE '%tequeño%'
              OR descripcion ILIKE '%tequeno%'
              OR descripcion ILIKE '%tequen%'
                THEN 'Tequeños'
            WHEN descripcion ILIKE '%coca%'
              OR descripcion ILIKE '%sprite%'
              OR descripcion ILIKE '%fanta%'
              OR descripcion ILIKE '%agua%'
              OR descripcion ILIKE '%jugo%'
              OR descripcion ILIKE '%te %'
              OR descripcion ILIKE '%cafe%'
              OR descripcion ILIKE '%café%'
              OR descripcion ILIKE '%bebida%'
              OR descripcion ILIKE '%gaseosa%'
              OR descripcion ILIKE '%cerveza%'
              OR descripcion ILIKE '%vino%'
              OR descripcion ILIKE '%limon%'
                THEN 'Bebidas'
            WHEN descripcion ILIKE '%postre%'
              OR descripcion ILIKE '%alfajor%'
              OR descripcion ILIKE '%churro%'
              OR descripcion ILIKE '%medialunas%'
              OR descripcion ILIKE '%torta%'
              OR descripcion ILIKE '%brownie%'
                THEN 'Postres'
            ELSE 'Otros'
        END
),

-- ──────────────────────────────────────────────────────────
-- CTE 2: Clasificar GASTOS de compra por categoría de producto
-- Fuente: tabla gastos (usando descripcion del gasto)
-- Solo se capturan gastos que claramente son compras de esos productos.
-- ──────────────────────────────────────────────────────────
gastos_cat AS (
    SELECT
        DATE_TRUNC('month', fecha::date)::date   AS periodo,

        -- ▼ Misma lógica de categorización pero sobre gastos de compra ▼
        CASE
            WHEN descripcion ILIKE '%empanada%'
              OR descripcion ILIKE '%masa%'       -- compra de masa para empanadas
              OR descripcion ILIKE '%carne picada%'
              OR descripcion ILIKE '%relleno%'
                THEN 'Empanadas'

            WHEN descripcion ILIKE '%tequeño%'
              OR descripcion ILIKE '%tequeno%'
              OR descripcion ILIKE '%queso mozzarella%'  -- insumo directo
                THEN 'Tequeños'

            WHEN descripcion ILIKE '%coca%'
              OR descripcion ILIKE '%sprite%'
              OR descripcion ILIKE '%fanta%'
              OR descripcion ILIKE '%agua mineral%'
              OR descripcion ILIKE '%gaseosa%'
              OR descripcion ILIKE '%bebida%'
              OR descripcion ILIKE '%cerveza%'
              OR descripcion ILIKE '%vino%'
                THEN 'Bebidas'

            WHEN descripcion ILIKE '%postre%'
              OR descripcion ILIKE '%alfajor%'
              OR descripcion ILIKE '%churro%'
              OR descripcion ILIKE '%harina%'    -- insumo pastelería
                THEN 'Postres'

            -- Para gastos de compra de alimentos sin categoría exacta
            WHEN descripcion ILIKE '%insumo%'
              OR descripcion ILIKE '%materia prima%'
              OR descripcion ILIKE '%mercadería%'
              OR descripcion ILIKE '%mercaderia%'
              OR descripcion ILIKE '%pago remito%'
              OR descripcion ILIKE '%pago fc%'
                THEN 'Otros'

            -- Excluir gastos que NO son compras de producto
            -- (sueldos, alquileres, etc. no deben cruzarse con ventas de producto)
            ELSE NULL
        END                                      AS categoria_producto,

        SUM(monto)                               AS gasto_raw

    FROM gastos
    WHERE monto > 0
      AND descripcion IS NOT NULL

    GROUP BY
        DATE_TRUNC('month', fecha::date),
        CASE
            WHEN descripcion ILIKE '%empanada%'
              OR descripcion ILIKE '%masa%'
              OR descripcion ILIKE '%carne picada%'
              OR descripcion ILIKE '%relleno%'
                THEN 'Empanadas'
            WHEN descripcion ILIKE '%tequeño%'
              OR descripcion ILIKE '%tequeno%'
              OR descripcion ILIKE '%queso mozzarella%'
                THEN 'Tequeños'
            WHEN descripcion ILIKE '%coca%'
              OR descripcion ILIKE '%sprite%'
              OR descripcion ILIKE '%fanta%'
              OR descripcion ILIKE '%agua mineral%'
              OR descripcion ILIKE '%gaseosa%'
              OR descripcion ILIKE '%bebida%'
              OR descripcion ILIKE '%cerveza%'
              OR descripcion ILIKE '%vino%'
                THEN 'Bebidas'
            WHEN descripcion ILIKE '%postre%'
              OR descripcion ILIKE '%alfajor%'
              OR descripcion ILIKE '%churro%'
              OR descripcion ILIKE '%harina%'
                THEN 'Postres'
            WHEN descripcion ILIKE '%insumo%'
              OR descripcion ILIKE '%materia prima%'
              OR descripcion ILIKE '%mercadería%'
              OR descripcion ILIKE '%mercaderia%'
              OR descripcion ILIKE '%pago remito%'
              OR descripcion ILIKE '%pago fc%'
                THEN 'Otros'
            ELSE NULL
        END
),

-- ──────────────────────────────────────────────────────────
-- CTE 3: Consolidar ventas por periodo + categoría
-- ──────────────────────────────────────────────────────────
ventas_agg AS (
    SELECT
        periodo,
        categoria_producto,
        SUM(total_ventas_raw)   AS total_ventas,
        SUM(unidades_vendidas)  AS total_unidades
    FROM ventas_cat
    GROUP BY periodo, categoria_producto
),

-- ──────────────────────────────────────────────────────────
-- CTE 4: Consolidar gastos por periodo + categoría
-- Se excluyen los NULL (gastos que no son compras de producto)
-- ──────────────────────────────────────────────────────────
gastos_agg AS (
    SELECT
        periodo,
        categoria_producto,
        SUM(gasto_raw)          AS total_gastos
    FROM gastos_cat
    WHERE categoria_producto IS NOT NULL   -- Excluir gastos no relacionados a productos
    GROUP BY periodo, categoria_producto
),

-- ──────────────────────────────────────────────────────────
-- CTE 5: Universo completo de (periodo × categoria)
-- FULL OUTER JOIN garantiza que si hay ventas sin gastos
-- o gastos sin ventas, la fila igualmente aparece.
-- ──────────────────────────────────────────────────────────
universo AS (
    SELECT
        COALESCE(v.periodo,           g.periodo)           AS periodo,
        COALESCE(v.categoria_producto, g.categoria_producto) AS categoria_producto,
        COALESCE(v.total_ventas, 0)                        AS total_ventas,
        COALESCE(v.total_unidades, 0)                      AS total_unidades,
        COALESCE(g.total_gastos, 0)                        AS total_gastos
    FROM ventas_agg v
    FULL OUTER JOIN gastos_agg g
        ON v.periodo            = g.periodo
       AND v.categoria_producto = g.categoria_producto
)

-- ──────────────────────────────────────────────────────────
-- RESULTADO FINAL: Columnas para el gráfico Metabase
-- Orden: categoria primero (Eje X), luego métricas (Eje Y)
-- ──────────────────────────────────────────────────────────
SELECT
    periodo,                             -- Para filtro de mes en Metabase
    TO_CHAR(periodo, 'Mon YYYY')         AS mes_label,           -- Etiqueta legible
    categoria_producto,                  -- Eje X del gráfico

    -- Métricas principales (Eje Y — dos barras agrupadas)
    total_ventas,                        -- Barra VERDE en Metabase
    total_gastos,                        -- Barra ROJO/NARANJA en Metabase
    total_unidades,                      -- Opcional: tooltip en hover

    -- Margen bruto de producto (sin COGS de nómina/alquiler)
    total_ventas - total_gastos          AS margen_bruto,

    -- % de ganancia sobre ventas (protegido contra división por cero)
    ROUND(
        (total_ventas - total_gastos) / NULLIF(total_ventas, 0) * 100
    , 1)                                 AS margen_pct,

    -- Ratio de cobertura (cuánto del costo se recupera con ventas)
    ROUND(
        total_ventas / NULLIF(total_gastos, 0)
    , 2)                                 AS ratio_cobertura,

    -- Flag de categoría con pérdida (para conditional formatting en Metabase)
    CASE WHEN total_ventas < total_gastos THEN 'PÉRDIDA' ELSE 'GANANCIA' END AS estado

FROM universo
WHERE categoria_producto IS NOT NULL
ORDER BY
    periodo DESC,
    total_ventas DESC;

COMMENT ON VIEW v_analisis_productos_categorias IS
'CAPA ANALÍTICA — Cruce mensual de ventas vs gastos por categoría de producto. '
'Categorías: Empanadas | Tequeños | Bebidas | Postres | Otros. '
'FULL OUTER JOIN garantiza visibilidad aunque solo haya ventas o solo gastos en una categoría. '
'COALESCE(x, 0) evita nulos en las métricas. '
'Usar en Metabase: Eje X = categoria_producto, Eje Y = total_ventas + total_gastos (barras agrupadas).';


-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
-- PARTE B — QUERY para tarjeta Metabase (Gráfico Agrupado)
-- Pegar en una tarjeta de tipo "Native Query"
-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
-- Esta query usa la vista ya creada y añade el filtro mensual opcional.
-- INSTRUCCIONES DE CONFIGURACIÓN DEL GRÁFICO:
--
--   1. Crea la tarjeta > Native Query > pega esta SQL.
--   2. En la barra lateral de variables, configura:
--      - Variable "mes" → Tipo: Text → Opcional: SÍ
--   3. Haz clic en "Visualizar".
--   4. En Visualization > elige "Bar chart".
--   5. En Data:
--      - X-axis: categoria_producto
--      - Series 1: total_ventas → Color: #28A745 (verde)
--      - Series 2: total_gastos → Color: #DC3545 (rojo)
--   6. Activa "Stacked" = OFF (para barras AGRUPADAS side-by-side).
--   7. En Axes > Y-axis label: "Monto ($)".
--   8. En Display > activa "Show values on data points" = ON.
--   9. Guarda la tarjeta y arrástrala al dashboard.
--
-- CONFIGURACIÓN DE COLORES EN METABASE:
--   Metabase usa hex codes. Los colores recomendados son:
--   Verde ventas:  #2DA44E  (GitHub Green — alto contraste)
--   Rojo gastos:   #CF222E  (GitHub Red — alerta inmediata)
--   Alternativa naranja gastos: #E36209 (para daltonismo)
-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

SELECT
    categoria_producto,           -- Eje X (barras lado a lado por categoría)
    mes_label,                    -- Para el título o grupo si usas gráfico combinado
    total_ventas,                 -- Serie 1 — Verde
    total_gastos,                 -- Serie 2 — Rojo
    margen_bruto,                 -- Serie 3 opcional — línea superpuesta
    margen_pct,                   -- Tooltip informativo
    estado                        -- Para conditional formatting (PÉRDIDA = rojo)

FROM v_analisis_productos_categorias

WHERE 1=1
  -- ▼▼▼ Filtro mensual opcional — variable Metabase ▼▼▼
  [[AND periodo = DATE_TRUNC('month', {{mes}}::date)::date]]
  -- Si no hay variable, trae el ÚLTIMO mes disponible:
  AND (
      {{mes}} IS NOT NULL
      OR periodo = (SELECT MAX(periodo) FROM v_analisis_productos_categorias)
  )

ORDER BY
    -- Ordenar por volumen de ventas (las categorías más importantes primero en el gráfico)
    total_ventas DESC;


-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
-- VARIANTE: Serie temporal (línea de tendencia por categoría)
-- Usar si el usuario quiere ver la evolución mes a mes de cada producto.
-- Tipo de gráfico Metabase: "Line chart" con breakout por categoria_producto
-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
SELECT
    periodo,                      -- Eje X = Tiempo
    mes_label,
    categoria_producto,           -- Breakout (una línea por categoría)
    total_ventas,
    total_gastos,
    margen_pct

FROM v_analisis_productos_categorias

WHERE periodo >= DATE_TRUNC('month', CURRENT_DATE - INTERVAL '5 months')

ORDER BY periodo ASC, categoria_producto;
