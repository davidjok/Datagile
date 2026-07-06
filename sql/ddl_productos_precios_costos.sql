-- =============================================================================
-- DDL: public.productos_precios_costos
-- Tabla maestra de precios de venta y costos de producción.
-- Base del modelo financiero CFO (EBITDA, Margen, Riesgo Liquidez).
-- =============================================================================

CREATE TABLE IF NOT EXISTS public.productos_precios_costos (
    -- Identificación del producto
    cod_producto      VARCHAR(50)     PRIMARY KEY,
    descripcion       VARCHAR(255)    NOT NULL,

    -- Financieros
    precio_venta      NUMERIC(12, 2)  NOT NULL CHECK (precio_venta >= 0),
    costo_produccion  NUMERIC(12, 2)  NOT NULL CHECK (costo_produccion >= 0),

    -- Columnas calculadas (STORED: se persisten en disco, consultables directamente)
    margen_bruto      NUMERIC(12, 2)  GENERATED ALWAYS AS (precio_venta - costo_produccion) STORED,
    margen_pct        NUMERIC(6, 2)   GENERATED ALWAYS AS (
                          CASE WHEN precio_venta > 0
                               THEN ROUND(((precio_venta - costo_produccion) / precio_venta) * 100, 2)
                               ELSE 0
                          END
                      ) STORED,

    -- Control
    fecha_vigencia    DATE            NOT NULL DEFAULT CURRENT_DATE,
    activo            BOOLEAN         NOT NULL DEFAULT TRUE,
    updated_at        TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);

-- Índices de rendimiento
CREATE INDEX IF NOT EXISTS idx_prod_precios_costos_cod
    ON public.productos_precios_costos(cod_producto);

CREATE INDEX IF NOT EXISTS idx_prod_precios_costos_desc
    ON public.productos_precios_costos(LOWER(TRIM(descripcion)));

CREATE INDEX IF NOT EXISTS idx_prod_precios_activos
    ON public.productos_precios_costos(activo) WHERE activo = TRUE;

-- Documentación
COMMENT ON TABLE public.productos_precios_costos IS
    'Tabla maestra de precios de venta y costos de producción por producto. '
    'Base del modelo financiero CFO: EBITDA Leakage, Waste Cost Impact, Cash Risk.';

COMMENT ON COLUMN public.productos_precios_costos.margen_bruto IS
    'Margen bruto absoluto = precio_venta - costo_produccion (columna generada STORED)';

COMMENT ON COLUMN public.productos_precios_costos.margen_pct IS
    'Margen bruto porcentual = (precio_venta - costo) / precio_venta × 100 (columna generada STORED)';

-- =============================================================================
-- Verificación post-creación
-- =============================================================================
SELECT
    c.column_name,
    c.data_type,
    c.is_nullable,
    c.column_default
FROM information_schema.columns c
WHERE c.table_schema = 'public'
  AND c.table_name   = 'productos_precios_costos'
ORDER BY c.ordinal_position;
