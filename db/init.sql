-- Estructura de base de datos PostgreSQL para Datalive
-- Convertido desde SQLite

-- 1. Tablas Maestras
CREATE TABLE tiendas (
    id_tienda       TEXT PRIMARY KEY,
    nombre          TEXT,
    nombre_datalive TEXT,
    banner          TEXT,
    modelo          TEXT,
    estado          TEXT,
    supervisor      TEXT,
    telefono        TEXT,
    direccion       TEXT,
    barrio          TEXT,
    provincia       TEXT,
    pais            TEXT,
    horario_apertura TEXT,
    horario_cierre  TEXT,
    tiene_pedidosya TEXT,
    tiene_rappi     TEXT,
    mail_pedidosya  TEXT,
    mail_rappi      TEXT,
    fecha_apertura  TEXT,
    observaciones   TEXT
);

-- 2. Reportes Diarios
CREATE TABLE ventas (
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
    fecha_carga     TEXT,
    UNIQUE(fecha, sucursal, cod_caja)
);

CREATE TABLE comandas (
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

CREATE TABLE gastos (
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

-- 3. Control de Auditoría
CREATE TABLE archivos_procesados (
    archivo         TEXT PRIMARY KEY,
    fecha_proceso   TEXT
);

CREATE TABLE decomisos (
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

CREATE TABLE ingresos_mercaderia (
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

CREATE TABLE productos_beta (
    id              SERIAL PRIMARY KEY,
    fecha           TEXT,
    sucursal        TEXT,
    id_tab          TEXT,
    descripcion     TEXT,
    color           TEXT,
    archivo_origen  TEXT,
    fecha_carga     TEXT
);

CREATE TABLE ventas_producto (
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

CREATE TABLE comprobantes_iva (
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

CREATE TABLE reglas_clasificacion (
    id              SERIAL PRIMARY KEY,
    keyword         TEXT NOT NULL,
    categoria       TEXT NOT NULL,
    prioridad       INTEGER DEFAULT 10,
    activa          INTEGER DEFAULT 1,
    notas           TEXT,
    creada          TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE reglas_productos (
    id              SERIAL PRIMARY KEY,
    keyword         TEXT NOT NULL UNIQUE,
    categoria       TEXT NOT NULL,
    sub_categoria   TEXT,
    prioridad       INTEGER DEFAULT 10
);

CREATE TABLE dim_fechas (
    fecha_ddmmyyyy TEXT PRIMARY KEY,
    fecha_iso      TEXT NOT NULL,
    anio           INTEGER NOT NULL,
    mes            INTEGER NOT NULL,
    dia            INTEGER NOT NULL,
    semana         INTEGER NOT NULL,
    trimestre      INTEGER NOT NULL,
    nombre_mes     TEXT NOT NULL,
    dia_semana     TEXT NOT NULL,
    es_fin_semana  INTEGER NOT NULL
);

-- 4. Funciones de Utilidad
CREATE OR REPLACE FUNCTION normalize_store_name(t TEXT) RETURNS TEXT AS $$
DECLARE
    result TEXT;
BEGIN
    IF t IS NULL THEN RETURN NULL; END IF;
    result := LOWER(TRIM(t));
    -- Fix encoding issues
    result := REPLACE(result, 'ã©', 'é');
    result := REPLACE(result, 'ã¡', 'á');
    result := REPLACE(result, 'ã­', 'í');
    result := REPLACE(result, 'ã³', 'ó');
    result := REPLACE(result, 'ãº', 'ú');
    result := REPLACE(result, 'ã±', 'ñ');
    -- Standardize accents to base letters (manual unaccent)
    result := REPLACE(result, 'á', 'a');
    result := REPLACE(result, 'é', 'e');
    result := REPLACE(result, 'í', 'i');
    result := REPLACE(result, 'ó', 'o');
    result := REPLACE(result, 'ú', 'u');
    result := REPLACE(result, 'ñ', 'n');
    -- Remove common separators
    result := REPLACE(result, '_', '');
    result := REPLACE(result, ' ', '');
    result := REPLACE(result, '.', '');
    result := REPLACE(result, '-', '');
    RETURN result;
END;
$$ LANGUAGE plpgsql IMMUTABLE;

-- 5. Vistas de Negocio (Adaptadas a Postgres)
CREATE VIEW v_ventas_tiendas AS
WITH detailed_gastos AS (
    SELECT fecha, sucursal, SUM(monto) as total_detailed
    FROM gastos
    GROUP BY fecha, sucursal
)
SELECT 
    v.fecha,
    v.sucursal,
    t.id_tienda,
    t.modelo,
    t.supervisor,
    t.barrio,
    t.provincia,
    t.tiene_pedidosya,
    t.tiene_rappi,
    v.tot_comandas,
    v.total_vtas,
    v.vtas_efectivo,
    v.vtas_online,
    (COALESCE(v.total_gastos, 0) + COALESCE(g.total_detailed, 0)) as total_gastos,
    (v.total_vtas - (COALESCE(v.total_gastos, 0) + COALESCE(g.total_detailed, 0))) as neto_dia
FROM ventas v
LEFT JOIN detailed_gastos g ON v.fecha = g.fecha AND normalize_store_name(v.sucursal) = normalize_store_name(g.sucursal)
LEFT JOIN tiendas t ON normalize_store_name(v.sucursal) = normalize_store_name(t.nombre_datalive);

CREATE VIEW v_metabase_rentabilidad AS
SELECT 
    fecha,
    sucursal,
    supervisor,
    modelo,
    total_vtas,
    total_gastos,
    neto_dia,
    ROUND(((neto_dia / NULLIF(total_vtas, 0)) * 100)::numeric, 2) as margen_operativo_porc
FROM v_ventas_tiendas
WHERE total_vtas > 0;

CREATE VIEW v_metabase_mermas AS
SELECT 
    d.fecha,
    d.sucursal,
    t.supervisor,
    SUM(d.decomiso_total) as valor_merma,
    v.total_vtas,
    ROUND(((SUM(d.decomiso_total) / NULLIF(v.total_vtas, 0)) * 100)::numeric, 2) as merma_sobre_vtas_porc
FROM decomisos d
LEFT JOIN ventas v ON d.fecha = v.fecha AND normalize_store_name(d.sucursal) = normalize_store_name(v.sucursal)
LEFT JOIN tiendas t ON normalize_store_name(d.sucursal) = normalize_store_name(t.nombre_datalive)
GROUP BY d.fecha, d.sucursal, t.supervisor, v.total_vtas;

CREATE VIEW v_alertas_auditoria AS
SELECT 
    v.fecha,
    v.sucursal,
    'ALTA MERMA'::text as tipo_alerta,
    'Merma superior al 5% (' || ROUND(((m.valor_merma / NULLIF(v.total_vtas, 0)) * 100)::numeric, 1) || '%)' as detalle,
    'CRÍTICO'::text as severidad
FROM ventas v
JOIN v_metabase_mermas m ON v.fecha = m.fecha AND v.sucursal = m.sucursal
WHERE (m.valor_merma / NULLIF(v.total_vtas, 0)) > 0.05

UNION ALL

SELECT 
    fecha,
    sucursal,
    'VENTA BAJA EXTREMA',
    'Venta total por debajo de 50,000',
    'ADVERTENCIA'
FROM ventas
WHERE total_vtas > 0 AND total_vtas < 50000

UNION ALL

SELECT 
    fecha,
    sucursal,
    'GASTO ELEVADO',
    'Gastos superan el 30% de la venta',
    'CRÍTICO'
FROM v_ventas_tiendas
WHERE (total_gastos / NULLIF(total_vtas, 0)) > 0.30;
