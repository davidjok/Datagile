-- DDL para pedidos a fábrica históricos
CREATE TABLE IF NOT EXISTS pedidos_fabrica (
    id SERIAL PRIMARY KEY,
    fecha_reporte DATE NOT NULL,
    producto TEXT NOT NULL,
    stock_actual DOUBLE PRECISION DEFAULT 0,
    total_pedido DOUBLE PRECISION DEFAULT 0,
    restante DOUBLE PRECISION DEFAULT 0,
    hacer DOUBLE PRECISION DEFAULT 0,
    prod_total DOUBLE PRECISION DEFAULT 0,
    archivo_origen TEXT,
    fecha_carga TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(fecha_reporte, producto)
);

CREATE INDEX IF NOT EXISTS idx_pedidos_fabrica_fecha ON pedidos_fabrica(fecha_reporte);
CREATE INDEX IF NOT EXISTS idx_pedidos_fabrica_producto ON pedidos_fabrica(producto);
