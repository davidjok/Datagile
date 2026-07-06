-- DDL para registrar modificaciones de stock
CREATE TABLE IF NOT EXISTS modificaciones_stock (
    id SERIAL PRIMARY KEY,
    fecha DATE NOT NULL,
    sucursal TEXT NOT NULL,
    cod_producto TEXT NOT NULL,
    descripcion TEXT,
    rubro TEXT,
    utilizacion_mp DOUBLE PRECISION,
    stock_anterior DOUBLE PRECISION,
    stock_nuevo DOUBLE PRECISION,
    precision DOUBLE PRECISION,
    precision_stock_mp DOUBLE PRECISION,
    archivo_origen TEXT,
    fecha_carga TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(fecha, sucursal, cod_producto)
);
