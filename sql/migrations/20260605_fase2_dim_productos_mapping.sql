-- ============================================================
-- 20260605_fase2_dim_productos_mapping.sql
-- Tabla de mapeo entre nombres de productos en distintas tablas
-- Resuelve la falta de cod_producto compartido entre
-- pedidos_fabrica, ventas_producto y decomisos
-- ============================================================

CREATE TABLE IF NOT EXISTS dim_productos_mapping (
    nombre_pedidos   TEXT PRIMARY KEY,
    -- Como aparece en pedidos_fabrica.producto (TEXT libre)
    -- Ejemplo: 'EMPANADA DE CARNE'
    nombre_ventas    TEXT,
    -- Como aparece en ventas_producto.descripcion
    -- Ejemplo: 'Empanada Carne', 'Empanada Carne x12'
    nombre_decomiso  TEXT,
    -- Como aparece en decomisos.descripcion
    -- Ejemplo: 'EMPANADA CARNE', 'EMP. CARNE'
    cod_producto     TEXT REFERENCES productos_precios_costos(cod_producto),
    -- Link a tabla de precios/costos para valorización monetaria del gap
    similarity_score NUMERIC(4,3) DEFAULT NULL,
    -- Score de similitud pg_trgm cuando fue generado automáticamente
    -- NULL = cargado manualmente
    validado         BOOLEAN DEFAULT FALSE,
    -- FALSE = sugerido por fuzzy match (pendiente revisión)
    -- TRUE  = aprobado para uso en producción
    notas            TEXT,
    created_at       TIMESTAMPTZ DEFAULT NOW(),
    updated_at       TIMESTAMPTZ DEFAULT NOW()
);

COMMENT ON TABLE dim_productos_mapping IS
'Tabla de mapeo entre nombres de productos en pedidos_fabrica, ventas_producto y decomisos. '
'Poblar en 2 pasos: (1) Auto-sugerir con pg_trgm (ver query abajo), (2) Validar manualmente. '
'Solo registros con validado=TRUE son usados por v_triangulacion_merma. '
'Un producto sin mapeo = no aparece en la triangulación (gap silencioso).';

-- ── Índices ───────────────────────────────────────────────────
CREATE INDEX IF NOT EXISTS idx_prod_mapping_ventas
    ON dim_productos_mapping(UPPER(TRIM(nombre_ventas)));
CREATE INDEX IF NOT EXISTS idx_prod_mapping_decomiso
    ON dim_productos_mapping(UPPER(TRIM(nombre_decomiso)));
CREATE INDEX IF NOT EXISTS idx_prod_mapping_validado
    ON dim_productos_mapping(validado) WHERE validado = TRUE;
CREATE INDEX IF NOT EXISTS idx_prod_mapping_cod
    ON dim_productos_mapping(cod_producto);

-- GIN para búsqueda rápida de similitud
CREATE INDEX IF NOT EXISTS idx_trgm_mapping_pedidos
    ON dim_productos_mapping USING GIN (nombre_pedidos gin_trgm_ops);

-- ── Trigger updated_at ────────────────────────────────────────
CREATE OR REPLACE FUNCTION update_dim_productos_ts()
RETURNS TRIGGER AS $$
BEGIN NEW.updated_at = NOW(); RETURN NEW; END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_dim_productos_updated_at ON dim_productos_mapping;
CREATE TRIGGER trg_dim_productos_updated_at
    BEFORE UPDATE ON dim_productos_mapping
    FOR EACH ROW EXECUTE FUNCTION update_dim_productos_ts();

-- ══════════════════════════════════════════════════════════════
-- QUERY PARA GENERAR MAPEO FUZZY INICIAL (ejecutar manualmente)
-- Genera sugerencias de mapeo usando pg_trgm similarity
-- Revisar cada fila y ejecutar UPDATE validado=TRUE para aprobar
-- ══════════════════════════════════════════════════════════════
/*
-- Paso 1: Ver qué productos de pedidos_fabrica no tienen mapeo
SELECT DISTINCT producto
FROM pedidos_fabrica
WHERE producto NOT IN (SELECT nombre_pedidos FROM dim_productos_mapping)
ORDER BY producto;

-- Paso 2: Generar sugerencias automáticas (umbral 0.5)
-- Pegar el resultado aquí como INSERT con validado=FALSE para revisión:
SELECT
    pf.producto                             AS nombre_pedidos,
    vp.descripcion                          AS nombre_ventas_sugerido,
    similarity(pf.producto, vp.descripcion) AS similitud
FROM (SELECT DISTINCT producto FROM pedidos_fabrica) pf
CROSS JOIN (SELECT DISTINCT descripcion FROM ventas_producto) vp
WHERE similarity(pf.producto, vp.descripcion) > 0.50
ORDER BY pf.producto, similitud DESC;

-- Paso 3: Aprobar manualmente
UPDATE dim_productos_mapping
SET validado = TRUE, notas = 'Revisado y aprobado por [nombre] el [fecha]'
WHERE nombre_pedidos = 'EMPANADA DE CARNE';
*/

DO $$ BEGIN
    RAISE NOTICE '✓ Tabla dim_productos_mapping creada en producción';
    RAISE NOTICE '';
    RAISE NOTICE '  PRÓXIMO PASO: Poblar la tabla con el mapeo fuzzy inicial.';
    RAISE NOTICE '  Ver comentario en este archivo para la query de generación automática.';
    RAISE NOTICE '  Sin esta tabla poblada, v_triangulacion_merma no puede triangular.';
END $$;
