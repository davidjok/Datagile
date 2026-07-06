-- ====================================================================================
-- MIGRACIÓN COMPLETA: SISTEMA DE SUPERVISORES HISTÓRICOS (SCD TIPO 2)
-- Archivo: sql/migrations/20260701_migracion_supervisores_metabase.sql
-- ====================================================================================
-- Este script resuelve el problema de "seguir viendo supervisores antiguos" en Metabase.
-- 1. Crea la tabla histórica (dim_supervisores_hist)
-- 2. Puebla la tabla con la lógica de cierre/apertura
-- 3. REFACTORIZA las vistas core de Metabase para que apunten a esta nueva dimensión
--    basándose en la fecha de la transacción (viaje en el tiempo para FP&A).
-- ====================================================================================

BEGIN;

-- ------------------------------------------------------------------------------------
-- PASO 1: CREACIÓN DE LA TABLA HISTÓRICA
-- ------------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS dim_supervisores_hist (
    id_hist SERIAL PRIMARY KEY,
    id_tienda VARCHAR(50) NOT NULL,
    nombre_datalive VARCHAR(100), -- Backup del nombre para debug
    supervisor VARCHAR(100) NOT NULL,
    fecha_desde TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    fecha_hasta TIMESTAMP NULL,    -- NULL significa "Vigente Actual"
    creado_el TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_dim_sup_tienda ON dim_supervisores_hist(id_tienda);
CREATE INDEX IF NOT EXISTS idx_dim_sup_fechas ON dim_supervisores_hist(fecha_desde, fecha_hasta);

-- Si la tabla está vacía, inicializamos con los supervisores actuales de `tiendas`
-- asumiendo que empezaron '2020-01-01' para cubrir la historia pasada
INSERT INTO dim_supervisores_hist (id_tienda, nombre_datalive, supervisor, fecha_desde, fecha_hasta)
SELECT 
    id_tienda, 
    nombre_datalive, 
    COALESCE(supervisor, 'Sin Supervisor'), 
    '2020-01-01 00:00:00'::timestamp, 
    NULL
FROM tiendas
WHERE id_tienda NOT IN (SELECT DISTINCT id_tienda FROM dim_supervisores_hist)
  AND id_tienda IS NOT NULL;

-- ------------------------------------------------------------------------------------
-- PASO 2: APLICACIÓN DEL NUEVO LISTADO DE SUPERVISORES (ESTRATEGIA UPSERT/SCD2)
-- ------------------------------------------------------------------------------------
CREATE TEMP TABLE tmp_nuevas_asignaciones (
    formato VARCHAR, tienda_raw VARCHAR, supervisor_nuevo VARCHAR, tienda_homologada VARCHAR
);

INSERT INTO tmp_nuevas_asignaciones (formato, tienda_raw, supervisor_nuevo) VALUES
('Propia', 'B.Mitre', 'Bakner'), ('franquicia', 'Podesta', 'Bakner'), ('Cofo', 'Paternal', 'Bakner'),
('franquicia', 'El Dique', 'Bakner'), ('franquicia', 'Gonnet', 'Bakner'), ('franquicia', 'Ringuelet', 'Bakner'),
('franquicia', 'CityBell', 'Bakner'), ('Cofo', 'Belgrano', 'Bakner'), ('Propia', 'BolivarCABA', 'Bakner'),
('Propia', 'Ecuador', 'Bakner'), ('Franquicia', 'Hurlingham', 'Bakner'), ('Propia', 'Triunvirato', 'Bakner'),
('franquicia', 'Cañuelas', 'Bakner'), ('Cofo', 'LP2', 'Francisco'), ('franquicia', 'LP3', 'Francisco'),
('Propia', 'LP5', 'Francisco'), ('franquicia', 'LP8', 'Francisco'), ('franquicia', 'LP15 Abasto', 'Francisco'),
('franquicia', 'Berisso', 'Francisco'), ('franquicia', 'Ensenada', 'Francisco'), ('franquicia', 'Villa Elisa 1', 'Francisco'),
('franquicia', 'Villa Elisa 2', 'Francisco'), ('franquicia', 'Las Cumbres', 'Francisco'), ('franquicia', 'Los Hornos', 'Francisco'),
('franquicia', 'LP6', 'Francisco'), ('franquicia', 'LP9', 'Francisco'), ('franquicia', 'LP10', 'Francisco'),
('franquicia', 'LP11', 'Francisco'), ('franquicia', 'LP12', 'Francisco'), ('franquicia', 'LP16', 'Francisco'),
('franquicia', 'LP17', 'Francisco'), ('franquicia', 'LP18', 'Francisco'), ('franquicia', 'Bellas artes', 'Francisco'),
('franquicia', 'LP4', 'Francisco'), ('franquicia', 'LP19', 'Francisco'), ('franquicia', 'LP20', 'Francisco'),
('franquicia', 'LP21', 'Francisco'), ('franquicia', 'LP22', 'Francisco'), ('franquicia', 'FlorencioVarela', 'Francisco'),
('franquicia', 'Terminal', 'Francisco'), ('franquicia', 'Olmos', 'Francisco'), ('franquicia', 'Avellaneda', 'Bakner'),
('Cofo', 'Beiro', 'Sergio'), ('Propia', 'Bernal', 'Bakner'), ('Franquicia', 'Burzaco', 'Bakner'),
('franquicia', 'Neuquen', 'Sergio'), ('franquicia', 'NeuquenCentro', 'Sergio'), ('franquicia', 'Plottier', 'Sergio'),
('franquicia', 'Neuquén Centenario', 'Sergio'), ('franquicia', 'San Martin', 'Natalia'), ('franquicia', 'Solano', 'Bakner'),
('Propia', 'Caseros', 'Natalia'), ('franquicia', 'Quilmes 2', 'Bakner'), ('franquicia', 'Rosario 2', 'Sergio'),
('franquicia', 'Bahia Blanca', 'Sergio'), ('franquicia', 'Moreno', 'Bakner'), ('franquicia', 'Añelo', 'Sergio'),
('franquicia', 'Villa Madero', 'Natalia'), ('franquicia', 'Rosario3', 'Sergio'), ('franquicia', 'Corrientes', 'Natalia'),
('Cofo', 'Ayacucho', 'Natalia'), ('Cofo', 'Calasanz', 'Natalia'), ('Cofo', 'Curapaligue', 'Natalia'),
('Cofo', 'Munro', 'Natalia'), ('Propia', 'Scalabrini', 'Sergio'), ('Cofo', 'Urquiza', 'Natalia'),
('franquicia', 'Pirovano', 'Natalia'), ('franquicia', 'Viamonte 2', 'Natalia'), ('franquicia', 'Gascon', 'Natalia'),
('franquicia', 'Maipu', 'Natalia'), ('Terceros', 'VIAMONTE', 'Patricia'), ('Terceros', 'LAVALLE', 'Patricia'),
('Terceros', 'CONSTITUCION', 'Patricia'), ('Terceros', 'PUEYRREDON', 'Patricia'), ('Terceros', 'PRONTO', 'Patricia'),
('Terceros', 'ITALIANO', 'Patricia'), ('Terceros', 'FIGUEROA', 'Patricia'), ('Terceros', 'L.M.CAMPOS', 'Patricia'),
('Terceros', 'LAESTACION', 'Patricia'), ('Terceros', 'LINIERS', 'Patricia'), ('Terceros', 'VILLALURO', 'Patricia'),
('Terceros', 'QUILMES I', 'Patricia'), ('Terceros', 'BERAZATEGUI', 'Patricia');

UPDATE tmp_nuevas_asignaciones
SET tienda_homologada = REPLACE(TRIM(REGEXP_REPLACE(LOWER(tienda_raw), '\b(sucursal|tienda|tde)\b', '', 'g')), ' ', '');

-- Identificar qué tiendas cambian de supervisor respecto a lo actualmente VIGENTE en la dimensión histórica
CREATE TEMP TABLE tmp_cruce AS
WITH vigentes AS (
    SELECT id_tienda, supervisor as supervisor_actual FROM dim_supervisores_hist WHERE fecha_hasta IS NULL
)
SELECT 
    t.id_tienda,
    t.nombre_datalive,
    v.supervisor_actual,
    n.supervisor_nuevo
FROM tiendas t
JOIN tmp_nuevas_asignaciones n ON REPLACE(TRIM(REGEXP_REPLACE(LOWER(t.nombre_datalive), '\b(sucursal|tienda|tde)\b', '', 'g')), ' ', '') = n.tienda_homologada
JOIN vigentes v ON t.id_tienda = v.id_tienda
WHERE v.supervisor_actual <> n.supervisor_nuevo;

-- A) Cerrar registros viejos
UPDATE dim_supervisores_hist
SET fecha_hasta = CURRENT_TIMESTAMP
WHERE fecha_hasta IS NULL 
  AND id_tienda IN (SELECT id_tienda FROM tmp_cruce);

-- B) Insertar nuevos registros vigentes
INSERT INTO dim_supervisores_hist (id_tienda, nombre_datalive, supervisor, fecha_desde, fecha_hasta)
SELECT id_tienda, nombre_datalive, supervisor_nuevo, CURRENT_TIMESTAMP, NULL
FROM tmp_cruce;


-- ------------------------------------------------------------------------------------
-- PASO 3: REFACTORIZACIÓN DE VISTAS CORE
-- ------------------------------------------------------------------------------------

-- 3.1: Actualizar la vista base (v_ventas_enriquecidas)
-- El supervisor ya no sale de `tiendas`, sale de `dim_supervisores_hist` cruzando por la FECHA DE VENTA
CREATE OR REPLACE VIEW v_ventas_enriquecidas AS
WITH vtas_dedup AS (
    SELECT DISTINCT ON (fecha, sucursal, COALESCE(cod_caja, ''))
        id, fecha, sucursal, cod_caja, dia, turno, tot_comandas, inicio_caja, total_vtas,
        vtas_efectivo, vtas_online, costo_envio, total_sueldos, neto_dia, total_ingresos, total_egresos, archivo_origen
    FROM ventas ORDER BY fecha, sucursal, COALESCE(cod_caja, ''), id DESC
),
tiendas_dedup AS (
    SELECT DISTINCT ON (normalize_store_name(nombre_datalive))
        id_tienda, modelo, provincia, banner, estado, barrio, tiene_pedidosya, tiene_rappi, nombre_datalive
    FROM tiendas
    ORDER BY normalize_store_name(nombre_datalive), CASE WHEN id_tienda LIKE 'AUTO-%' THEN 1 ELSE 0 END ASC, id_tienda DESC
)
SELECT
    v.id,
    v.fecha::date AS fecha,
    v.sucursal,
    v.cod_caja,
    v.dia,
    v.turno,
    v.tot_comandas,
    v.inicio_caja,
    v.total_vtas,
    v.vtas_efectivo,
    v.vtas_online,
    v.costo_envio,
    v.total_sueldos,
    v.neto_dia,
    v.total_ingresos,
    v.total_egresos,
    v.archivo_origen,
    COALESCE(g_dia.gastos_dia, 0)   AS gastos_reales_dia,
    ROUND((v.vtas_efectivo / NULLIF(v.total_vtas, 0) * 100)::numeric, 1)   AS pct_efectivo,
    ROUND((v.vtas_online   / NULLIF(v.total_vtas, 0) * 100)::numeric, 1)   AS pct_online,
    CASE WHEN COALESCE(v.vtas_efectivo, 0) > 0 AND COALESCE(v.vtas_online, 0) > 0 THEN 'Mixto' WHEN COALESCE(v.vtas_online, 0) > 0 THEN 'Online/Comanda' ELSE 'Efectivo/Salón' END AS tipo_canal,
    v.total_vtas - (COALESCE(v.vtas_efectivo, 0) + COALESCE(v.vtas_online, 0)) AS gap_conciliacion,
    ROUND((v.total_vtas / NULLIF(v.tot_comandas, 0))::numeric, 2)           AS ticket_promedio,
    ROUND((COALESCE(g_dia.gastos_dia, 0) / NULLIF(v.total_vtas, 0) * 100)::numeric, 1) AS ratio_gasto_venta,
    df.anio, df.mes, df.trimestre, df.semana, df.dia_semana, df.nombre_mes, df.es_fin_semana,
    t.id_tienda,
    t.modelo,
    
    -- MAGIA AQUÍ: El supervisor se obtiene del histórico de acuerdo a la fecha de la venta (v.fecha)
    COALESCE(sh.supervisor, 'Sin Supervisor') AS supervisor,
    
    t.provincia, t.banner, t.estado AS estado_tienda, t.barrio, t.tiene_pedidosya, t.tiene_rappi
FROM vtas_dedup v
LEFT JOIN (
    SELECT fecha, sucursal, SUM(monto) AS gastos_dia FROM gastos GROUP BY fecha, sucursal
) g_dia ON g_dia.fecha = v.fecha AND LOWER(TRIM(g_dia.sucursal)) = LOWER(TRIM(v.sucursal))
JOIN dim_fechas df ON df.fecha_iso = v.fecha::date
LEFT JOIN tiendas_dedup t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(v.sucursal)
LEFT JOIN dim_supervisores_hist sh ON t.id_tienda = sh.id_tienda 
    AND v.fecha::timestamp >= sh.fecha_desde 
    AND (v.fecha::timestamp < sh.fecha_hasta OR sh.fecha_hasta IS NULL);


-- 3.2: Actualizar la vista de Alertas (tarea4_v_alertas_supervisor)
-- En este caso queremos las alertas del supervisor ACTUAL (el que tiene que resolver el problema HOY)
CREATE OR REPLACE VIEW v_alertas_supervisor AS
WITH tiendas_filtradas AS (
    SELECT DISTINCT ON (normalize_store_name(t.nombre_datalive))
        t.id_tienda, t.nombre_datalive, normalize_store_name(t.nombre_datalive) AS nombre_norm,
        t.modelo, t.provincia, t.banner,
        -- Obtenemos el supervisor actual VIGENTE
        sh.supervisor
    FROM tiendas t
    LEFT JOIN dim_supervisores_hist sh ON t.id_tienda = sh.id_tienda AND sh.fecha_hasta IS NULL
    WHERE UPPER(TRIM(t.modelo)) IN ('PROPIA', 'COFO')
      AND sh.supervisor IS NOT NULL AND sh.supervisor <> ''
    ORDER BY normalize_store_name(t.nombre_datalive), CASE WHEN t.id_tienda LIKE 'AUTO-%' THEN 1 ELSE 0 END ASC, t.id_tienda DESC
),
kpis_ultimo_mes AS (
    SELECT k.sucursal, DATE_TRUNC('month', k.fecha::date)::date AS periodo, SUM(k.ventas_brutas) AS ventas_mes, SUM(k.gastos_total) AS gastos_mes,
        ROUND(SUM(k.gastos_total) / NULLIF(SUM(k.ventas_brutas), 0) * 100, 1) AS ratio_gasto_mes,
        ROUND((SUM(k.ventas_brutas) - SUM(k.gastos_total)) / NULLIF(SUM(k.ventas_brutas), 0) * 100, 1) AS margen_mes,
        SUM(k.gastos_sin_clasificar) AS sin_clasificar_mes, COUNT(DISTINCT k.fecha::date) AS dias_operados,
        DATE_PART('days', DATE_TRUNC('month', MAX(k.fecha::date)) + INTERVAL '1 month' - INTERVAL '1 day')::integer AS dias_mes
    FROM v_kpis_diarios k
    WHERE DATE_TRUNC('month', k.fecha::date) = (SELECT DATE_TRUNC('month', MAX(fecha::date)) FROM v_kpis_diarios)
    GROUP BY k.sucursal, DATE_TRUNC('month', k.fecha::date)
),
anomalias_recientes AS (
    SELECT sucursal, COUNT(*) AS total_anomalias, MAX(score_riesgo) AS max_score_riesgo,
        (ARRAY_AGG(motivo ORDER BY score_riesgo DESC, fecha DESC))[1] AS motivo_principal
    FROM v_anomalias_operativas WHERE fecha >= CURRENT_DATE - INTERVAL '7 days' AND severidad IN ('CRITICAL', 'WARNING') GROUP BY sucursal
),
alertas_base AS (
    SELECT t.supervisor, k.sucursal AS tienda, t.modelo, 2 AS gravedad_orden, 'Rojo' AS gravedad, '🔴 CRÍTICO: Ratio de gasto del ' || k.ratio_gasto_mes || '% — Supera el umbral crítico del 60%.' AS descripcion_problema
    FROM kpis_ultimo_mes k JOIN tiendas_filtradas t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(k.sucursal) WHERE k.ratio_gasto_mes > 60
    UNION ALL
    SELECT t.supervisor, k.sucursal, t.modelo, 2, 'Rojo', '🔴 CRÍTICO: Margen operativo NEGATIVO del ' || k.margen_mes || '%.'
    FROM kpis_ultimo_mes k JOIN tiendas_filtradas t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(k.sucursal) WHERE k.margen_mes < 0
    UNION ALL
    SELECT t.supervisor, a.sucursal, t.modelo, 2, 'Rojo', '🔴 CRÍTICO: ' || a.total_anomalias || ' anomalía(s) en 7 días. Detalle: ' || COALESCE(a.motivo_principal, '')
    FROM anomalias_recientes a JOIN tiendas_filtradas t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(a.sucursal) WHERE a.max_score_riesgo = 100
    UNION ALL
    SELECT t.supervisor, k.sucursal, t.modelo, 1, 'Amarillo', '🟡 SENSIBLE: Ratio de gasto del ' || k.ratio_gasto_mes || '% — Zona de atención (40%–60%).'
    FROM kpis_ultimo_mes k JOIN tiendas_filtradas t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(k.sucursal) WHERE k.ratio_gasto_mes BETWEEN 40 AND 60
    UNION ALL
    SELECT t.supervisor, k.sucursal, t.modelo, 1, 'Amarillo', '🟡 SENSIBLE: ' || k.sin_clasificar_mes || ' gasto(s) SIN CLASIFICAR en el mes.'
    FROM kpis_ultimo_mes k JOIN tiendas_filtradas t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(k.sucursal) WHERE k.sin_clasificar_mes > 10
    UNION ALL
    SELECT t.supervisor, k.sucursal, t.modelo, 1, 'Amarillo', '🟡 SENSIBLE: Solo ' || k.dias_operados || ' días de datos registrados de ' || k.dias_mes || '.'
    FROM kpis_ultimo_mes k JOIN tiendas_filtradas t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(k.sucursal) WHERE (k.dias_operados::numeric / NULLIF(k.dias_mes, 0)) < 0.60
    UNION ALL
    SELECT t.supervisor, a.sucursal, t.modelo, 1, 'Amarillo', '🟡 SENSIBLE: Deterioro operativo detectado — ' || COALESCE(a.motivo_principal, '')
    FROM anomalias_recientes a JOIN tiendas_filtradas t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(a.sucursal) WHERE a.max_score_riesgo = 50
),
alertas_rankeadas AS (
    SELECT supervisor, tienda, modelo, gravedad_orden, gravedad, descripcion_problema,
        ROW_NUMBER() OVER (PARTITION BY tienda ORDER BY gravedad_orden DESC) AS nro_observacion
    FROM alertas_base
)
SELECT COALESCE(supervisor, 'SIN SUPERVISOR') AS supervisor, tienda, modelo, nro_observacion, gravedad, descripcion_problema
FROM alertas_rankeadas WHERE nro_observacion <= 3
ORDER BY supervisor ASC, tienda ASC, nro_observacion ASC;

COMMIT;
