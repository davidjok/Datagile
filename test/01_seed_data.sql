-- ============================================================
-- 01_seed_data.sql
-- Datos sintéticos realistas con 5 PATRONES DE FRAUDE EMBEBIDOS
-- 3 tiendas · 60 días (2 meses completos)
--
-- PATRONES EMBEBIDOS (deben ser detectados por las vistas Fase 2):
--   [F1] TIENDA_NORTE  — Brecha POS vs IVA de 8–10% (cash skimming)
--   [F2] TIENDA_NORTE  — Ghost employee "FANTASMA, JUAN"
--   [F3] TIENDA_SUR    — Proveedor "DISTRIBUIDORA OMEGA" con +14% drift mensual
--   [F4] TIENDA_CENTRO — Stock gap: pedido 1000u, vendido 850, decomiso 50 → 100 sin explicar
--   [F5] TIENDA_SUR    — Score en deterioro: ratio sube de 22% a 58% en 4 semanas
-- ============================================================

-- ──────────────────────────────────────────────────────────────
-- LIMPIEZA DE TABLAS (Evita duplicación en ejecuciones sucesivas)
-- ──────────────────────────────────────────────────────────────
TRUNCATE TABLE
    tiendas,
    dim_fechas,
    productos_precios_costos,
    dim_colaboradores,
    ventas,
    gastos,
    comprobantes_iva,
    pedidos_fabrica,
    pedidos_fabrica_detalle,
    dim_productos_mapping,
    ventas_producto,
    decomisos,
    hist_store_scoring,
    comandas,
    ingresos_mercaderia,
    modificaciones_stock,
    reglas_clasificacion
    CASCADE;

-- ──────────────────────────────────────────────────────────────
-- DIMENSIONES
-- ──────────────────────────────────────────────────────────────
INSERT INTO tiendas (id_tienda, nombre_datalive, nombre, banner, modelo, estado, supervisor, provincia)
VALUES
    ('T001', 'TIENDA NORTE',  'Tienda Norte',  'TDE', 'FRANQUICIADO',  'activo', 'GARCIA, ROBERTO',  'Buenos Aires'),
    ('T002', 'TIENDA SUR',    'Tienda Sur',    'TDE', 'FRANQUICIADO',  'activo', 'MARTINEZ, PABLO',  'Buenos Aires'),
    ('T003', 'TIENDA CENTRO', 'Tienda Centro', 'TDE', 'PROPIO',        'activo', 'LOPEZ, CAROLINA',  'Buenos Aires');

-- Dim_fechas: 60 días desde 2026-04-01 al 2026-05-30
INSERT INTO dim_fechas (fecha_ddmmyyyy, fecha_iso, anio, mes, dia, semana, trimestre, nombre_mes, dia_semana, es_fin_semana)
SELECT
    TO_CHAR(d, 'DDMMYYYY'),
    TO_CHAR(d, 'YYYY-MM-DD'),
    EXTRACT(YEAR FROM d)::INTEGER,
    EXTRACT(MONTH FROM d)::INTEGER,
    EXTRACT(DAY FROM d)::INTEGER,
    EXTRACT(WEEK FROM d)::INTEGER,
    EXTRACT(QUARTER FROM d)::INTEGER,
    CASE EXTRACT(MONTH FROM d)::INTEGER
        WHEN 1 THEN 'Enero' WHEN 2 THEN 'Febrero' WHEN 3 THEN 'Marzo'
        WHEN 4 THEN 'Abril' WHEN 5 THEN 'Mayo'    WHEN 6 THEN 'Junio'
        ELSE 'N/A'
    END,
    CASE EXTRACT(DOW FROM d)::INTEGER
        WHEN 0 THEN 'Domingo'  WHEN 1 THEN 'Lunes'   WHEN 2 THEN 'Martes'
        WHEN 3 THEN 'Miércoles' WHEN 4 THEN 'Jueves' WHEN 5 THEN 'Viernes'
        WHEN 6 THEN 'Sábado'
    END,
    CASE WHEN EXTRACT(DOW FROM d) IN (0, 6) THEN 1 ELSE 0 END
FROM generate_series('2026-04-01'::date, '2026-05-30'::date, '1 day'::interval) AS d;

-- Productos maestros
INSERT INTO productos_precios_costos (cod_producto, descripcion, precio_venta, costo_produccion)
VALUES
    ('P001', 'EMPANADA DE CARNE',     450.00, 180.00),
    ('P002', 'EMPANADA DE POLLO',     420.00, 165.00),
    ('P003', 'EMPANADA DE JAMON QSO', 400.00, 160.00),
    ('P004', 'TARTA DE VERDURA',      380.00, 145.00),
    ('P005', 'PIZZA MUZZARELLA',      900.00, 320.00);

-- Benchmark de colaboradores
INSERT INTO dim_colaboradores (nombre_normalizado, sucursal_principal, rol, salario_aprobado, salario_min, salario_max)
VALUES
    ('GARCIA, MARIO',    'TIENDA NORTE',  'ENCARGADO',   150000, 130000, 170000),
    ('PEREZ, ANA',       'TIENDA NORTE',  'CAJERA',       90000,  80000, 100000),
    ('RODRIGUEZ, PEDRO', 'TIENDA SUR',    'ENCARGADO',   145000, 130000, 160000),
    ('SILVA, LAURA',     'TIENDA SUR',    'CAJERA',       88000,  80000, 100000),
    ('LOPEZ, DIEGO',     'TIENDA CENTRO', 'ENCARGADO',   155000, 130000, 175000),
    ('FERNANDEZ, MARTA', 'TIENDA CENTRO', 'LIMPIEZA',     55000,  45000,  65000);
-- NOTA: "FANTASMA, JUAN" NO está en dim_colaboradores → será detectado como ghost [F2]

-- ──────────────────────────────────────────────────────────────
-- VENTAS — 60 días × 3 tiendas
-- Patrón normal: 250k-400k/día con variación semanal
-- TIENDA_SUR [F5]: ratio gasto sube de 22% a 58% en semana 3-4 de mayo
-- ──────────────────────────────────────────────────────────────
INSERT INTO ventas (fecha, sucursal, tot_comandas, total_vtas, vtas_efectivo, vtas_online, total_gastos, neto_dia)
SELECT
    fecha_iso,
    suc,
    -- Comandas: 60-120/día, más los fines de semana
    (70 + RANDOM() * 50 + CASE WHEN es_fin_semana = 1 THEN 25 ELSE 0 END)::integer,
    -- Ventas brutas: base diferente por tienda + ruido
    ROUND((base_vtas + RANDOM() * 50000 + CASE WHEN es_fin_semana = 1 THEN 30000 ELSE 0 END)::numeric, 2),
    -- Efectivo: 65-75% de las ventas (TIENDA_NORTE tiene más efectivo → riesgo)
    ROUND(((base_vtas + RANDOM() * 50000) * efectivo_pct)::numeric, 2),
    -- Online: resto
    ROUND(((base_vtas + RANDOM() * 50000) * (1 - efectivo_pct))::numeric, 2),
    0, -- total_gastos siempre 0 (como en producción)
    0
FROM dim_fechas,
(VALUES
    ('TIENDA NORTE',  280000, 0.72),  -- más efectivo que el promedio → riesgo
    ('TIENDA SUR',    260000, 0.58),
    ('TIENDA CENTRO', 320000, 0.55)
) AS t(suc, base_vtas, efectivo_pct)
WHERE fecha_iso BETWEEN '2026-04-01' AND '2026-05-30'
ON CONFLICT DO NOTHING;

-- ──────────────────────────────────────────────────────────────
-- GASTOS — Normal + [F5] TIENDA_SUR deterioro
-- ──────────────────────────────────────────────────────────────

-- Gastos normales: sueldos, alquiler, insumos
INSERT INTO gastos (fecha, sucursal, descripcion, monto, grupo_gasto, tipo_gasto, tipo_gasto_auto)
SELECT
    fecha_iso,
    suc,
    concepto,
    monto_base + ROUND((RANDOM() * varianza)::numeric, 2),
    grupo,
    tipo,
    tipo_auto
FROM dim_fechas,
(VALUES
    -- TIENDA NORTE
    ('TIENDA NORTE', 'Alquiler local Norte',          45000, 0,     'Fijo',      'Alquiler',      'Alquiler'),
    ('TIENDA NORTE', 'GARCIA, MARIO (Observaciones: Sueldo encargado)', 25000, 2000, 'RRHH', 'Sueldos', 'Sueldos'),
    ('TIENDA NORTE', 'PEREZ, ANA (Observaciones: Sueldo cajera)',       15000, 1000, 'RRHH', 'Sueldos', 'Sueldos'),
    ('TIENDA NORTE', 'Insumos cocina',                  8000, 3000,  'Variable',  'Variable',      'Variable'),
    ('TIENDA NORTE', 'Servicios (luz/gas)',              4500, 500,   'Servicios', 'Servicios',     'Servicios'),
    -- TIENDA SUR (normal en abril)
    ('TIENDA SUR',   'Alquiler local Sur',             42000, 0,     'Fijo',      'Alquiler',      'Alquiler'),
    ('TIENDA SUR',   'RODRIGUEZ, PEDRO (Observaciones: Sueldo enc.)',   24000, 1500, 'RRHH', 'Sueldos', 'Sueldos'),
    ('TIENDA SUR',   'SILVA, LAURA (Observaciones: Sueldo cajera)',     14000, 800,  'RRHH', 'Sueldos', 'Sueldos'),
    ('TIENDA SUR',   'Insumos cocina',                  7500, 2500,  'Variable',  'Variable',      'Variable'),
    -- TIENDA CENTRO
    ('TIENDA CENTRO','Alquiler local Centro',           50000, 0,    'Fijo',      'Alquiler',      'Alquiler'),
    ('TIENDA CENTRO','LOPEZ, DIEGO (Observaciones: Sueldo enc.)',       26000, 2000, 'RRHH', 'Sueldos', 'Sueldos'),
    ('TIENDA CENTRO','FERNANDEZ, MARTA (Observaciones: Limpieza)',       9000, 500,  'RRHH', 'Sueldos', 'Sueldos'),
    ('TIENDA CENTRO','Insumos cocina',                  9000, 3500,  'Variable',  'Variable',      'Variable'),
    ('TIENDA CENTRO','Servicios (luz/gas)',              5000, 600,   'Servicios', 'Servicios',     'Servicios')
) AS t(suc, concepto, monto_base, varianza, grupo, tipo, tipo_auto)
WHERE fecha_iso BETWEEN '2026-04-01' AND '2026-05-30'
  AND (dia_semana = 'Lunes' OR monto_base = 45000 OR monto_base = 42000 OR monto_base = 50000)
  -- Sueldos semanales los lunes, alquileres el día 1 de cada mes
ON CONFLICT DO NOTHING;

-- Alquileres solo el día 1 de cada mes
INSERT INTO gastos (fecha, sucursal, descripcion, monto, grupo_gasto, tipo_gasto, tipo_gasto_auto)
VALUES
    ('2026-04-01', 'TIENDA NORTE',  'Alquiler local Norte',  45000, 'Fijo', 'Alquiler', 'Alquiler'),
    ('2026-05-01', 'TIENDA NORTE',  'Alquiler local Norte',  45000, 'Fijo', 'Alquiler', 'Alquiler'),
    ('2026-04-01', 'TIENDA SUR',    'Alquiler local Sur',    42000, 'Fijo', 'Alquiler', 'Alquiler'),
    ('2026-05-01', 'TIENDA SUR',    'Alquiler local Sur',    42000, 'Fijo', 'Alquiler', 'Alquiler'),
    ('2026-04-01', 'TIENDA CENTRO', 'Alquiler local Centro', 50000, 'Fijo', 'Alquiler', 'Alquiler'),
    ('2026-05-01', 'TIENDA CENTRO', 'Alquiler local Centro', 50000, 'Fijo', 'Alquiler', 'Alquiler')
ON CONFLICT DO NOTHING;

-- [F5] TIENDA_SUR: gastos extra en mayo que disparan el ratio al 55-60%
-- Simula deterioro operativo: contrataciones irregulares, gastos sin clasificar
INSERT INTO gastos (fecha, sucursal, descripcion, monto, grupo_gasto, tipo_gasto, tipo_gasto_auto)
VALUES
    ('2026-05-05', 'TIENDA SUR', 'Reparaciones urgentes equipo', 45000, 'Varios', 'Reparaciones', 'Reparaciones'),
    ('2026-05-07', 'TIENDA SUR', 'Compra mercadería extra',       38000, 'Variable', 'Variable', 'Variable'),
    ('2026-05-12', 'TIENDA SUR', 'Servicio tercerizado',          52000, 'Varios', NULL, NULL),
    ('2026-05-14', 'TIENDA SUR', 'Gastos varios sin clasificar',  29000, 'Varios', NULL, NULL),
    ('2026-05-19', 'TIENDA SUR', 'Pago proveedor extra',          61000, 'Variable', 'Variable', 'Variable'),
    ('2026-05-21', 'TIENDA SUR', 'Compra insumos emergencia',     43000, 'Variable', 'Variable', 'Variable'),
    ('2026-05-26', 'TIENDA SUR', 'Contratación servicio event.',  55000, 'Varios', NULL, NULL),
    ('2026-05-28', 'TIENDA SUR', 'Gastos operativos extra',       48000, 'Varios', NULL, NULL)
ON CONFLICT DO NOTHING;

-- [F2] GHOST EMPLOYEE: FANTASMA, JUAN — cobros en TIENDA_NORTE sin estar en dim_colaboradores
INSERT INTO gastos (fecha, sucursal, descripcion, monto, grupo_gasto, tipo_gasto, tipo_gasto_auto)
VALUES
    ('2026-04-07',  'TIENDA NORTE', 'FANTASMA, JUAN (Observaciones: Jornal semana)', 18500, 'RRHH', 'Jornales', 'Jornales'),
    ('2026-04-14',  'TIENDA NORTE', 'FANTASMA, JUAN (Observaciones: Jornal semana)', 18500, 'RRHH', 'Jornales', 'Jornales'),
    ('2026-04-21',  'TIENDA NORTE', 'FANTASMA, JUAN (Observaciones: Jornal semana)', 18500, 'RRHH', 'Jornales', 'Jornales'),
    ('2026-04-28',  'TIENDA NORTE', 'FANTASMA, JUAN (Observaciones: Jornal semana)', 18500, 'RRHH', 'Jornales', 'Jornales'),
    ('2026-05-05',  'TIENDA NORTE', 'FANTASMA, JUAN (Observaciones: Jornal semana)', 19000, 'RRHH', 'Jornales', 'Jornales'),
    ('2026-05-12',  'TIENDA NORTE', 'FANTASMA, JUAN (Observaciones: Jornal semana)', 19000, 'RRHH', 'Jornales', 'Jornales'),
    ('2026-05-19',  'TIENDA NORTE', 'FANTASMA, JUAN (Observaciones: Jornal semana)', 19000, 'RRHH', 'Jornales', 'Jornales'),
    ('2026-05-26',  'TIENDA NORTE', 'FANTASMA, JUAN (Observaciones: Jornal semana)', 19000, 'RRHH', 'Jornales', 'Jornales')
ON CONFLICT DO NOTHING;

-- ──────────────────────────────────────────────────────────────
-- COMPROBANTES IVA — [F1] TIENDA_NORTE con brecha ~9%
-- Las otras tiendas tienen brechas normales (<2%)
-- ──────────────────────────────────────────────────────────────
-- IVA normal (TIENDA_SUR y TIENDA_CENTRO): total ≈ ventas (99.5% de ventas POS)
INSERT INTO comprobantes_iva (fecha, sucursal, comprobante, razon_social, cuit, neto_21, neto_105, iva_21, iva_105, total)
SELECT
    v.fecha::date,
    v.sucursal,
    'FC-' || v.sucursal || '-' || ROW_NUMBER() OVER (PARTITION BY v.sucursal ORDER BY v.fecha),
    t.razon,
    t.cuit_val,
    ROUND((v.total_vtas * 0.995 * 0.826)::numeric, 2),
    0,
    ROUND((v.total_vtas * 0.995 * 0.826 * 0.21)::numeric, 2),
    0,
    ROUND((v.total_vtas * 0.995)::numeric, 2)
FROM ventas v
JOIN (VALUES
    ('TIENDA SUR',    'TIENDA SUR S.R.L.',    '30-71234567-8'),
    ('TIENDA CENTRO', 'TIENDA CENTRO S.R.L.', '30-89012345-6')
) AS t(suc, razon, cuit_val) ON v.sucursal = t.suc
JOIN dim_fechas df ON df.fecha_iso = v.fecha
WHERE df.es_fin_semana = 0
ON CONFLICT DO NOTHING;

-- [F1] TIENDA_NORTE: IVA declarado ~9% menos que lo que muestran las ventas del POS
INSERT INTO comprobantes_iva (fecha, sucursal, comprobante, razon_social, cuit, neto_21, neto_105, iva_21, iva_105, total)
SELECT
    v.fecha::date,
    v.sucursal,
    'FC-NORTE-' || ROW_NUMBER() OVER (ORDER BY v.fecha),
    'TIENDA NORTE S.R.L.',
    '30-12345678-9',
    ROUND((v.total_vtas * 0.91 * 0.826)::numeric, 2),
    0,
    ROUND((v.total_vtas * 0.91 * 0.826 * 0.21)::numeric, 2),
    0,
    ROUND((v.total_vtas * 0.91)::numeric, 2)
FROM ventas v
JOIN dim_fechas df ON df.fecha_iso = v.fecha
WHERE v.sucursal = 'TIENDA NORTE'
  AND df.es_fin_semana = 0
ON CONFLICT DO NOTHING;

-- [F3] DISTRIBUIDORA OMEGA: proveedor de TIENDA_SUR con drift de +14% mensual
-- Abril: $35k/semana → Mayo: $40k/semana → Flag de drift
INSERT INTO comprobantes_iva (fecha, sucursal, comprobante, razon_social, cuit, neto_21, neto_105, iva_21, iva_105, total)
VALUES
    -- Abril (semanas)
    ('2026-04-04', 'TIENDA SUR', 'OMEGA-ABR-01', 'DISTRIBUIDORA OMEGA S.A.', '30-55555555-5', 28926, 0, 6074, 0, 35000),
    ('2026-04-11', 'TIENDA SUR', 'OMEGA-ABR-02', 'DISTRIBUIDORA OMEGA S.A.', '30-55555555-5', 28926, 0, 6074, 0, 35000),
    ('2026-04-18', 'TIENDA SUR', 'OMEGA-ABR-03', 'DISTRIBUIDORA OMEGA S.A.', '30-55555555-5', 28926, 0, 6074, 0, 35000),
    ('2026-04-25', 'TIENDA SUR', 'OMEGA-ABR-04', 'DISTRIBUIDORA OMEGA S.A.', '30-55555555-5', 28926, 0, 6074, 0, 35000),
    -- Mayo: +14% sobre abril
    ('2026-05-02', 'TIENDA SUR', 'OMEGA-MAY-01', 'DISTRIBUIDORA OMEGA S.A.', '30-55555555-5', 32974, 0, 6926, 0, 39900),
    ('2026-05-09', 'TIENDA SUR', 'OMEGA-MAY-02', 'DISTRIBUIDORA OMEGA S.A.', '30-55555555-5', 32974, 0, 6926, 0, 39900),
    ('2026-05-16', 'TIENDA SUR', 'OMEGA-MAY-03', 'DISTRIBUIDORA OMEGA S.A.', '30-55555555-5', 32974, 0, 6926, 0, 39900),
    ('2026-05-23', 'TIENDA SUR', 'OMEGA-MAY-04', 'DISTRIBUIDORA OMEGA S.A.', '30-55555555-5', 32974, 0, 6926, 0, 39900)
ON CONFLICT DO NOTHING;

-- ──────────────────────────────────────────────────────────────
-- PEDIDOS FÁBRICA + VENTAS PRODUCTO + DECOMISOS — [F4] GAP STOCK
-- TIENDA_CENTRO: pedido 1000u empanadas → vendidas 850 → decomiso 50 → gap 100
-- ──────────────────────────────────────────────────────────────
-- Pedidos de fábrica (nivel global por producto)
INSERT INTO pedidos_fabrica (fecha_reporte, producto, stock_actual, total_pedido, restante, hacer, prod_total)
VALUES
    ('2026-05-01', 'EMPANADA DE CARNE',     50,  1200, 200, 1000, 1200),
    ('2026-05-01', 'EMPANADA DE POLLO',     30,   800, 100,  700,  800),
    ('2026-05-01', 'EMPANADA DE JAMON QSO', 20,   600,  80,  520,  600),
    ('2026-05-01', 'PIZZA MUZZARELLA',      15,   300,  30,  270,  300)
ON CONFLICT DO NOTHING;

-- Pedidos por sucursal (detalle)
INSERT INTO pedidos_fabrica_detalle (fecha_reporte, producto, sucursal, cantidad)
VALUES
    -- Empanada de Carne: TIENDA_CENTRO recibe 1000u
    ('2026-05-01', 'EMPANADA DE CARNE', 'TIENDA NORTE',  100),
    ('2026-05-01', 'EMPANADA DE CARNE', 'TIENDA SUR',     100),
    ('2026-05-01', 'EMPANADA DE CARNE', 'TIENDA CENTRO', 1000),  -- [F4] recibe 1000
    -- Empanada de Pollo
    ('2026-05-01', 'EMPANADA DE POLLO', 'TIENDA NORTE',   80),
    ('2026-05-01', 'EMPANADA DE POLLO', 'TIENDA SUR',     80),
    ('2026-05-01', 'EMPANADA DE POLLO', 'TIENDA CENTRO', 540),
    -- Empanada de Jamón y Queso
    ('2026-05-01', 'EMPANADA DE JAMON QSO', 'TIENDA NORTE',  60),
    ('2026-05-01', 'EMPANADA DE JAMON QSO', 'TIENDA SUR',    60),
    ('2026-05-01', 'EMPANADA DE JAMON QSO', 'TIENDA CENTRO', 400)
ON CONFLICT DO NOTHING;

-- Mapeo fuzzy inicial (sugerido por similarity)
INSERT INTO dim_productos_mapping (nombre_pedidos, nombre_ventas, nombre_decomiso, cod_producto, similarity_score, validado)
VALUES
    ('EMPANADA DE CARNE',     'Empanada Carne',       'EMPANADA CARNE',      'P001', 0.82, TRUE),
    ('EMPANADA DE POLLO',     'Empanada Pollo',       'EMPANADA POLLO',      'P002', 0.85, TRUE),
    ('EMPANADA DE JAMON QSO', 'Empanada Jamon Queso', 'EMPANADA JAM Y QUES', 'P003', 0.71, TRUE),
    ('PIZZA MUZZARELLA',      'Pizza Muzza',          'PIZZA MUZZARELLA',    'P005', 0.76, TRUE)
ON CONFLICT DO NOTHING;

-- Ventas de producto en TIENDA_CENTRO durante mayo: 850u de empanada de carne
INSERT INTO ventas_producto (fecha, sucursal, cod_caja, cod_producto, descripcion, cantidad, monto)
SELECT
    fecha_iso,
    'TIENDA CENTRO',
    'CAJA_01',
    'P001',
    'Empanada Carne',
    ROUND((25 + RANDOM() * 15)::numeric, 0)::integer,  -- 25-40 por día
    ROUND(((25 + RANDOM() * 15) * 450)::numeric, 2)
FROM dim_fechas
WHERE fecha_iso BETWEEN '2026-05-02' AND '2026-05-30'
  AND es_fin_semana = 0
ON CONFLICT DO NOTHING;
-- Total ≈ 850u en ~22 días laborables × 38.6 avg

-- Decomisos en TIENDA_CENTRO: solo 50u reportadas → [F4] gap real es 100u
INSERT INTO decomisos (fecha, sucursal, cod_producto, descripcion, rubro, ci_total, decomiso_total)
VALUES
    ('2026-05-15', 'TIENDA CENTRO', 'P001', 'EMPANADA CARNE', 'Cocina', 50, 22500),  -- solo 50u reportadas
    ('2026-05-20', 'TIENDA SUR',    'P002', 'EMPANADA POLLO', 'Cocina', 15,  6225),
    ('2026-05-22', 'TIENDA NORTE',  'P003', 'EMPANADA JAM Y QUES', 'Cocina', 8, 3200)
ON CONFLICT DO NOTHING;

-- ──────────────────────────────────────────────────────────────
-- HISTORIAL DE SCORES (para momentum temporal)
-- TIENDA_SUR: deterioro progresivo visible
-- ──────────────────────────────────────────────────────────────
INSERT INTO hist_store_scoring (fecha, sucursal, health_score, status, avg_ratio, risk_index)
VALUES
    -- Semana 0 (abril)
    ('2026-04-27', 'TIENDA NORTE',  73, 'ATENCIÓN',  27.5, 14.0),
    ('2026-04-27', 'TIENDA SUR',    82, 'SALUDABLE', 21.3,  4.0),
    ('2026-04-27', 'TIENDA CENTRO', 89, 'SALUDABLE', 18.1,  2.0),
    -- Semana 1 (mayo)
    ('2026-05-04', 'TIENDA NORTE',  72, 'ATENCIÓN',  28.5, 15.0),
    ('2026-05-04', 'TIENDA SUR',    81, 'SALUDABLE', 22.3,  5.0),
    ('2026-05-04', 'TIENDA CENTRO', 88, 'SALUDABLE', 19.1,  3.0),
    -- Semana 2
    ('2026-05-11', 'TIENDA NORTE',  70, 'ATENCIÓN',  29.8, 18.0),
    ('2026-05-11', 'TIENDA SUR',    73, 'ATENCIÓN',  31.5, 22.0),  -- empieza a caer
    ('2026-05-11', 'TIENDA CENTRO', 87, 'SALUDABLE', 19.4,  3.5),
    -- Semana 3
    ('2026-05-18', 'TIENDA NORTE',  68, 'ATENCIÓN',  30.2, 20.0),
    ('2026-05-18', 'TIENDA SUR',    59, 'ATENCIÓN',  42.8, 35.0),  -- caída fuerte
    ('2026-05-18', 'TIENDA CENTRO', 86, 'SALUDABLE', 20.1,  4.0),
    -- Semana 4
    ('2026-05-25', 'TIENDA NORTE',  67, 'ATENCIÓN',  31.0, 22.0),
    ('2026-05-25', 'TIENDA SUR',    41, 'CRÍTICO',   56.3, 65.0),  -- CRÍTICO [F5]
    ('2026-05-25', 'TIENDA CENTRO', 85, 'SALUDABLE', 20.8,  4.5),
    -- Hoy
    ('2026-05-30', 'TIENDA NORTE',  66, 'ATENCIÓN',  31.5, 23.0),
    ('2026-05-30', 'TIENDA SUR',    38, 'CRÍTICO',   58.1, 72.0),  -- delta -43pts en 4 sem [F5]
    ('2026-05-30', 'TIENDA CENTRO', 84, 'SALUDABLE', 21.2,  5.0);

DO $$ BEGIN
    RAISE NOTICE '✓ Datos sintéticos cargados correctamente';
    RAISE NOTICE '  Patrones de fraude embebidos: 5';
    RAISE NOTICE '  [F1] TIENDA_NORTE — Brecha POS vs IVA ~9%%';
    RAISE NOTICE '  [F2] TIENDA_NORTE — Ghost employee FANTASMA JUAN';
    RAISE NOTICE '  [F3] TIENDA_SUR   — Proveedor OMEGA con drift +14%%';
    RAISE NOTICE '  [F4] TIENDA_CENTRO — Gap stock 100u sin explicar';
    RAISE NOTICE '  [F5] TIENDA_SUR   — Score deterioro: 81 → 38 en 4 semanas';
END $$;
