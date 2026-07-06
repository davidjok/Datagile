-- ============================================================
-- 00_schema_test.sql
-- Schema completo para el entorno de test de AuditFlow v2.0
-- Incluye: DDL de producción + nuevas tablas de Fase 2
-- Ejecutar: psql -h localhost -p 5435 -U test_user -d datalive_test -f test/00_schema_test.sql
-- ============================================================

-- ──────────────────────────────────────────────────────────────
-- EXTENSIONES REQUERIDAS
-- ──────────────────────────────────────────────────────────────
CREATE EXTENSION IF NOT EXISTS pg_trgm;   -- Fuzzy matching para triangulación de merma
CREATE EXTENSION IF NOT EXISTS unaccent;  -- Normalización de acentos

-- ──────────────────────────────────────────────────────────────
-- FUNCIÓN DE NORMALIZACIÓN (réplica de producción)
-- ──────────────────────────────────────────────────────────────
CREATE OR REPLACE FUNCTION normalize_store_name(t TEXT) RETURNS TEXT AS $$
DECLARE result TEXT;
BEGIN
    IF t IS NULL THEN RETURN NULL; END IF;
    result := LOWER(TRIM(t));
    result := REPLACE(result, 'ã©', 'é'); result := REPLACE(result, 'ã¡', 'á');
    result := REPLACE(result, 'ã­', 'í'); result := REPLACE(result, 'ã³', 'ó');
    result := REPLACE(result, 'ãº', 'ú'); result := REPLACE(result, 'ã±', 'ñ');
    result := REPLACE(result, 'á', 'a');  result := REPLACE(result, 'é', 'e');
    result := REPLACE(result, 'í', 'i');  result := REPLACE(result, 'ó', 'o');
    result := REPLACE(result, 'ú', 'u');  result := REPLACE(result, 'ñ', 'n');
    result := REPLACE(result, '_', '');   result := REPLACE(result, ' ', '');
    result := REPLACE(result, '.', '');   result := REPLACE(result, '-', '');
    RETURN result;
END;
$$ LANGUAGE plpgsql IMMUTABLE;

-- ──────────────────────────────────────────────────────────────
-- TABLAS MAESTRAS (réplica de producción)
-- ──────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS tiendas (
    id_tienda        TEXT PRIMARY KEY,
    nombre           TEXT,
    nombre_datalive  TEXT,
    banner           TEXT,
    modelo           TEXT,
    estado           TEXT,
    supervisor       TEXT,
    telefono         TEXT,
    direccion        TEXT,
    barrio           TEXT,
    provincia        TEXT,
    pais             TEXT,
    horario_apertura TEXT,
    horario_cierre   TEXT,
    tiene_pedidosya  TEXT,
    tiene_rappi      TEXT,
    mail_pedidosya   TEXT,
    mail_rappi       TEXT,
    fecha_apertura   TEXT,
    observaciones    TEXT
);

CREATE TABLE IF NOT EXISTS dim_fechas (
    fecha_ddmmyyyy  TEXT PRIMARY KEY,
    fecha_iso       TEXT NOT NULL,
    anio            INTEGER NOT NULL,
    mes             INTEGER NOT NULL,
    dia             INTEGER NOT NULL,
    semana          INTEGER NOT NULL,
    trimestre       INTEGER NOT NULL,
    nombre_mes      TEXT NOT NULL,
    dia_semana      TEXT NOT NULL,
    es_fin_semana   INTEGER NOT NULL
);

-- ──────────────────────────────────────────────────────────────
-- TABLAS TRANSACCIONALES (réplica de producción)
-- ──────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS ventas (
    id              SERIAL PRIMARY KEY,
    fecha           TEXT,
    sucursal        TEXT,
    cod_caja        TEXT,
    dia             TEXT,
    turno           TEXT,
    tot_comandas    DOUBLE PRECISION,
    inicio_caja     DOUBLE PRECISION,
    total_vtas      DOUBLE PRECISION,
    vtas_efectivo   DOUBLE PRECISION,
    vtas_online     DOUBLE PRECISION,
    costo_envio     DOUBLE PRECISION,
    total_gastos    DOUBLE PRECISION,
    total_sueldos   DOUBLE PRECISION,
    neto_dia        DOUBLE PRECISION,
    total_ingresos  DOUBLE PRECISION,
    total_egresos   DOUBLE PRECISION,
    archivo_origen  TEXT,
    fecha_carga     TEXT
);

CREATE TABLE IF NOT EXISTS gastos (
    id              SERIAL PRIMARY KEY,
    fecha           TEXT,
    sucursal        TEXT,
    descripcion     TEXT,
    monto           DOUBLE PRECISION,
    turno           TEXT,
    grupo_gasto     TEXT,
    tipo_gasto      TEXT,
    archivo_origen  TEXT,
    fecha_carga     TEXT,
    tipo_gasto_auto TEXT,
    UNIQUE(fecha, sucursal, descripcion, monto)
);

CREATE TABLE IF NOT EXISTS comandas (
    id              SERIAL PRIMARY KEY,
    fecha           TEXT,
    sucursal        TEXT,
    cod_comanda     TEXT,
    estado          TEXT,
    tipo            TEXT,
    total           DOUBLE PRECISION,
    origen          TEXT,
    archivo_origen  TEXT,
    fecha_carga     TEXT,
    UNIQUE(fecha, sucursal, cod_comanda)
);

CREATE TABLE IF NOT EXISTS ventas_producto (
    id              SERIAL PRIMARY KEY,
    fecha           TEXT,
    sucursal        TEXT,
    cod_caja        TEXT,
    cod_producto    TEXT,
    descripcion     TEXT,
    cantidad        DOUBLE PRECISION,
    monto           DOUBLE PRECISION,
    archivo_origen  TEXT,
    fecha_carga     TEXT,
    UNIQUE(fecha, sucursal, cod_caja, cod_producto)
);

CREATE TABLE IF NOT EXISTS decomisos (
    id              SERIAL PRIMARY KEY,
    fecha           TEXT,
    sucursal        TEXT,
    cod_producto    TEXT,
    descripcion     TEXT,
    rubro           TEXT,
    ci_total        DOUBLE PRECISION,
    decomiso_total  DOUBLE PRECISION,
    archivo_origen  TEXT,
    fecha_carga     TEXT,
    UNIQUE(fecha, sucursal, cod_producto)
);

CREATE TABLE IF NOT EXISTS ingresos_mercaderia (
    id              SERIAL PRIMARY KEY,
    fecha           TEXT,
    cod_producto    TEXT,
    descripcion     TEXT,
    rubro           TEXT,
    ingreso_total   DOUBLE PRECISION,
    archivo_origen  TEXT,
    fecha_carga     TEXT,
    UNIQUE(fecha, cod_producto)
);

CREATE TABLE IF NOT EXISTS pedidos_fabrica (
    id              SERIAL PRIMARY KEY,
    fecha_reporte   DATE NOT NULL,
    producto        TEXT NOT NULL,
    stock_actual    DOUBLE PRECISION DEFAULT 0,
    total_pedido    DOUBLE PRECISION DEFAULT 0,
    restante        DOUBLE PRECISION DEFAULT 0,
    hacer           DOUBLE PRECISION DEFAULT 0,
    prod_total      DOUBLE PRECISION DEFAULT 0,
    archivo_origen  TEXT,
    fecha_carga     TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(fecha_reporte, producto)
);

CREATE TABLE IF NOT EXISTS pedidos_fabrica_detalle (
    id              SERIAL PRIMARY KEY,
    fecha_reporte   DATE NOT NULL,
    producto        TEXT NOT NULL,
    sucursal        TEXT NOT NULL,
    cantidad        DOUBLE PRECISION DEFAULT 0,
    archivo_origen  TEXT,
    fecha_carga     TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(fecha_reporte, producto, sucursal)
);

CREATE TABLE IF NOT EXISTS modificaciones_stock (
    id                  SERIAL PRIMARY KEY,
    fecha               DATE NOT NULL,
    sucursal            TEXT NOT NULL,
    cod_producto        TEXT NOT NULL,
    descripcion         TEXT,
    rubro               TEXT,
    utilizacion_mp      DOUBLE PRECISION,
    stock_anterior      DOUBLE PRECISION,
    stock_nuevo         DOUBLE PRECISION,
    precision           DOUBLE PRECISION,
    precision_stock_mp  DOUBLE PRECISION,
    archivo_origen      TEXT,
    fecha_carga         TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(fecha, sucursal, cod_producto)
);

CREATE TABLE IF NOT EXISTS comprobantes_iva (
    id              SERIAL PRIMARY KEY,
    fecha           DATE,
    sucursal        TEXT,
    comprobante     TEXT,
    fecha_comp      TEXT,
    razon_social    TEXT,
    cuit            TEXT,
    neto_21         DOUBLE PRECISION,
    neto_105        DOUBLE PRECISION,
    no_gravado      DOUBLE PRECISION,
    iva_21          DOUBLE PRECISION,
    iva_105         DOUBLE PRECISION,
    total           DOUBLE PRECISION,
    archivo_origen  TEXT,
    fecha_carga     TEXT,
    UNIQUE(fecha, sucursal, comprobante)
);

CREATE TABLE IF NOT EXISTS productos_precios_costos (
    cod_producto      VARCHAR(50)    PRIMARY KEY,
    descripcion       VARCHAR(255)   NOT NULL,
    precio_venta      NUMERIC(12,2)  NOT NULL CHECK (precio_venta >= 0),
    costo_produccion  NUMERIC(12,2)  NOT NULL CHECK (costo_produccion >= 0),
    margen_bruto      NUMERIC(12,2)  GENERATED ALWAYS AS (precio_venta - costo_produccion) STORED,
    margen_pct        NUMERIC(6,2)   GENERATED ALWAYS AS (
                          CASE WHEN precio_venta > 0
                               THEN ROUND(((precio_venta - costo_produccion) / precio_venta) * 100, 2)
                               ELSE 0 END
                      ) STORED,
    fecha_vigencia    DATE           NOT NULL DEFAULT CURRENT_DATE,
    activo            BOOLEAN        NOT NULL DEFAULT TRUE,
    updated_at        TIMESTAMPTZ    NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS reglas_clasificacion (
    id          SERIAL PRIMARY KEY,
    keyword     TEXT NOT NULL,
    categoria   TEXT NOT NULL,
    prioridad   INTEGER DEFAULT 10,
    activa      INTEGER DEFAULT 1,
    notas       TEXT,
    creada      TEXT DEFAULT CURRENT_TIMESTAMP
);

-- ──────────────────────────────────────────────────────────────
-- NUEVAS TABLAS MAESTRAS — FASE 2
-- ──────────────────────────────────────────────────────────────

-- Benchmark de nómina: permite detectar ghost employees y wage inflation
CREATE TABLE IF NOT EXISTS dim_colaboradores (
    nombre_normalizado  TEXT PRIMARY KEY,  -- UPPER(TRIM()) como aparece en gastos.descripcion
    sucursal_principal  TEXT,
    rol                 TEXT,              -- FRANQUERO | ENCARGADO | JORNAL | ADMINISTRATIVO | LIMPIEZA
    salario_aprobado    NUMERIC(12,2),     -- Monto mensual aprobado (NULL = sin benchmark)
    salario_min         NUMERIC(12,2),     -- Rango mínimo aceptable
    salario_max         NUMERIC(12,2),     -- Rango máximo aceptable
    activo              BOOLEAN DEFAULT TRUE,
    fecha_alta          DATE DEFAULT CURRENT_DATE,
    updated_at          TIMESTAMPTZ DEFAULT NOW()
);

COMMENT ON TABLE dim_colaboradores IS
'Tabla maestra de colaboradores con benchmark salarial aprobado. '
'Fuente: RRHH manual. Poblar con nombres UPPER(TRIM()) tal como aparecen en gastos.descripcion. '
'Si salario_aprobado IS NULL → auditoría estadística únicamente (no ghost detection).';

-- Mapeo de nombres de productos entre tablas
-- Resuelve la falta de cod_producto compartido entre pedidos_fabrica y ventas_producto
CREATE TABLE IF NOT EXISTS dim_productos_mapping (
    nombre_pedidos   TEXT PRIMARY KEY,    -- como aparece en pedidos_fabrica.producto
    nombre_ventas    TEXT,               -- como aparece en ventas_producto.descripcion
    nombre_decomiso  TEXT,               -- como aparece en decomisos.descripcion
    cod_producto     TEXT REFERENCES productos_precios_costos(cod_producto),
    similarity_score NUMERIC(4,3),       -- score de similitud cuando fue creado por fuzzy match
    validado         BOOLEAN DEFAULT FALSE, -- TRUE = revisado manualmente
    notas            TEXT,
    created_at       TIMESTAMPTZ DEFAULT NOW()
);

COMMENT ON TABLE dim_productos_mapping IS
'Tabla de mapeo entre nombres de productos en distintas tablas. '
'Poblar automáticamente con pg_trgm (similarity > 0.6) y validar manualmente. '
'Usar validado=TRUE para producción. validado=FALSE = fuzzy sugerido, pendiente revisión.';

-- Historial diario de scores para calcular momentum temporal
CREATE TABLE IF NOT EXISTS hist_store_scoring (
    fecha         DATE    NOT NULL,
    sucursal      TEXT    NOT NULL,
    health_score  NUMERIC(5,2),
    status        TEXT,
    avg_ratio     NUMERIC(5,2),
    risk_index    NUMERIC(5,2),
    PRIMARY KEY (fecha, sucursal)
);

COMMENT ON TABLE hist_store_scoring IS
'Snapshot diario del v_store_scoring para cálculo de momentum temporal. '
'Se llena via INSERT diario en run_daily_pipeline.sh. '
'Sin historial aquí, v_store_scoring_v2 no puede calcular score_delta_7d.';

-- ──────────────────────────────────────────────────────────────
-- ÍNDICES DE RENDIMIENTO
-- ──────────────────────────────────────────────────────────────
CREATE INDEX IF NOT EXISTS idx_ventas_fecha        ON ventas(fecha);
CREATE INDEX IF NOT EXISTS idx_ventas_sucursal     ON ventas(sucursal);
CREATE INDEX IF NOT EXISTS idx_gastos_fecha        ON gastos(fecha);
CREATE INDEX IF NOT EXISTS idx_gastos_sucursal     ON gastos(sucursal);
CREATE INDEX IF NOT EXISTS idx_gastos_tipo_auto    ON gastos(tipo_gasto_auto);
CREATE INDEX IF NOT EXISTS idx_comprobantes_fecha  ON comprobantes_iva(fecha);
CREATE INDEX IF NOT EXISTS idx_comprobantes_suc    ON comprobantes_iva(sucursal);
CREATE INDEX IF NOT EXISTS idx_comprobantes_cuit   ON comprobantes_iva(cuit);
CREATE INDEX IF NOT EXISTS idx_decomisos_fecha     ON decomisos(fecha);
CREATE INDEX IF NOT EXISTS idx_pedidos_producto    ON pedidos_fabrica(producto);
CREATE INDEX IF NOT EXISTS idx_pedidos_det_suc     ON pedidos_fabrica_detalle(sucursal);
CREATE INDEX IF NOT EXISTS idx_hist_score_suc      ON hist_store_scoring(sucursal, fecha DESC);

-- Índice GIN para fuzzy matching de productos (pg_trgm)
CREATE INDEX IF NOT EXISTS idx_trgm_pedidos_producto
    ON pedidos_fabrica USING GIN (producto gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_trgm_vp_descripcion
    ON ventas_producto USING GIN (descripcion gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_trgm_decomisos_descripcion
    ON decomisos USING GIN (descripcion gin_trgm_ops);

DO $$ BEGIN
    RAISE NOTICE '✓ Schema AuditFlow v2.0 (test) creado correctamente';
    RAISE NOTICE '  - Tablas de producción replicadas: 14';
    RAISE NOTICE '  - Nuevas tablas Fase 2: 3 (dim_colaboradores, dim_productos_mapping, hist_store_scoring)';
    RAISE NOTICE '  - Extensiones: pg_trgm, unaccent';
END $$;
