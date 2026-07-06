-- Migration: Create comprobantes_iva table
-- Date: 2026-05-23
-- Description: Creates the missing comprobantes_iva table in PostgreSQL to enable storing sales receipt metadata.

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

CREATE INDEX IF NOT EXISTS idx_comprobantes_iva_fecha_sucursal 
    ON comprobantes_iva(fecha, sucursal);
