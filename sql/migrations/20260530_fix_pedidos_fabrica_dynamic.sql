-- Configurar search path para esquema de tenant tde
SET search_path TO cliente_tde, public;

-- DDL para el detalle de pedidos a fábrica por sucursal
CREATE TABLE IF NOT EXISTS pedidos_fabrica_detalle (
    id SERIAL PRIMARY KEY,
    fecha_reporte DATE NOT NULL,
    producto TEXT NOT NULL,
    sucursal TEXT NOT NULL,
    cantidad DOUBLE PRECISION DEFAULT 0,
    archivo_origen TEXT,
    fecha_carga TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(fecha_reporte, producto, sucursal)
);

CREATE INDEX IF NOT EXISTS idx_pedidos_fabrica_detalle_fecha ON pedidos_fabrica_detalle(fecha_reporte);
CREATE INDEX IF NOT EXISTS idx_pedidos_fabrica_detalle_producto ON pedidos_fabrica_detalle(producto);
CREATE INDEX IF NOT EXISTS idx_pedidos_fabrica_detalle_sucursal ON pedidos_fabrica_detalle(sucursal);

-- Limpiar datos antiguos corruptos para permitir el re-procesamiento limpio
TRUNCATE TABLE pedidos_fabrica CASCADE;
TRUNCATE TABLE pedidos_fabrica_detalle CASCADE;

-- Eliminar de archivos_procesados los archivos de pedidos a fábrica para obligar al consolidador a volver a procesarlos
DELETE FROM archivos_procesados 
WHERE archivo ILIKE '%pedidos_fabrica%' 
   OR archivo ILIKE 'planilla_%';
