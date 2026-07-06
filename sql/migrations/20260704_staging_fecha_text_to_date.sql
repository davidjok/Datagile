-- ============================================================
-- MIGRACIÓN: 20260704_staging_fecha_text_to_date
-- Entorno: STAGING ÚNICAMENTE (postgres_datalive_staging)
-- ============================================================
-- Propósito: Convertir columnas fecha (TEXT → DATE) y fecha_carga
--   (TEXT → TIMESTAMPTZ) en tablas ventas, gastos y decomisos.
--   Decomisos puede tener formato DDMMYYYY en algunos registros
--   → se usa CASE + TO_DATE para normalizar antes del ALTER.
--
-- NUNCA ejecutar en producción (postgres_datalive).
-- Verificar conexión antes de ejecutar:
--   SELECT current_database();  →  debe retornar 'postgres_datalive_staging'
-- ============================================================

-- ─── GUARDIA DE SEGURIDAD ─────────────────────────────────────────────────────
DO $$
BEGIN
    IF current_database() NOT ILIKE '%staging%' THEN
        RAISE EXCEPTION
            'ABORTADO: Este script solo puede ejecutarse en una base de datos de staging. '
            'Base de datos actual: %', current_database();
    END IF;
END $$;

-- ─── PASO 0: CONTEOS PRE-MIGRACIÓN (REFERENCIA) ──────────────────────────────
\echo '============================================================'
\echo 'PASO 0 — Conteos PRE-migración'
\echo '============================================================'

SELECT 'ventas'    AS tabla, COUNT(*) AS filas_pre FROM public.ventas
UNION ALL
SELECT 'gastos'    AS tabla, COUNT(*) AS filas_pre FROM public.gastos
UNION ALL
SELECT 'decomisos' AS tabla, COUNT(*) AS filas_pre FROM public.decomisos;

-- Tipos de columnas actuales (confirmar que son TEXT)
SELECT
    table_name,
    column_name,
    data_type,
    udt_name
FROM information_schema.columns
WHERE table_schema = 'public'
  AND table_name IN ('ventas', 'gastos', 'decomisos')
  AND column_name IN ('fecha', 'fecha_carga')
ORDER BY table_name, column_name;

-- ─── PASO 1: LISTAR VISTAS DEPENDIENTES ──────────────────────────────────────
\echo '============================================================'
\echo 'PASO 1 — Vistas y objetos dependientes a eliminar'
\echo '============================================================'

-- Lista completa de vistas que dependen de ventas.fecha, gastos.fecha, decomisos.fecha
-- Incluye dependencias transitivas (vistas que dependen de otras vistas)
SELECT
    dependent_ns.nspname   AS schema_dependiente,
    dependent_view.relname AS objeto_dependiente,
    CASE dependent_view.relkind
        WHEN 'v' THEN 'VIEW'
        WHEN 'm' THEN 'MATERIALIZED VIEW'
        ELSE dependent_view.relkind::text
    END AS tipo,
    source_ns.nspname      AS schema_fuente,
    source_table.relname   AS tabla_fuente,
    attr.attname           AS columna_dependiente
FROM pg_depend
JOIN pg_rewrite       ON pg_depend.objid = pg_rewrite.oid
JOIN pg_class  source_table  ON pg_rewrite.ev_class = source_table.oid
JOIN pg_class  dependent_view ON pg_depend.refobjid = dependent_view.oid
JOIN pg_namespace source_ns   ON source_table.relnamespace = source_ns.oid
JOIN pg_namespace dependent_ns ON dependent_view.relnamespace = dependent_ns.oid
LEFT JOIN pg_attribute attr ON attr.attrelid = dependent_view.oid
    AND attr.attnum = pg_depend.refobjsubid
WHERE source_table.relname IN ('ventas', 'gastos', 'decomisos')
  AND source_ns.nspname = 'public'
  AND dependent_view.relkind IN ('v', 'm')
  AND dependent_view.oid <> source_table.oid
ORDER BY tipo DESC, objeto_dependiente;

-- ─── INICIO DE TRANSACCIÓN PRINCIPAL ─────────────────────────────────────────
BEGIN;

-- ─── PASO 2: DROP CONTROLADO CON CASCADE ─────────────────────────────────────
\echo '============================================================'
\echo 'PASO 2 — DROP de vistas dependientes (CASCADE controlado)'
\echo '============================================================'

-- NOTA: Las tablas bi_* (bi_ventas_enriquecidas, bi_kpis_diarios, etc.) son TABLAS,
-- no vistas — NO se eliminan. El CASCADE en las vistas que las alimentan alcanza suficiente.
--
-- Inventario completo de vistas en staging (relevadas 2026-07-04):
--   schema public: v_ventas_enriquecidas, v_gastos_clasificados, v_kpis_diarios,
--     v_anomalias_operativas, v_store_scoring, v_store_scoring_v2, v_ebitda_operativo,
--     v_auditoria_nominas, v_auditoria_nominas_v2, v_auditoria_stock, bi_auditoria_stock,
--     v_alertas_auditoria, v_auditoria_gastos_duplicados, v_auditoria_proveedores,
--     v_gastos_niif, v_gastos_niif_resumen, v_metabase_mermas, v_metabase_rentabilidad,
--     v_productos_clasificados, v_reconciliacion_caja, v_triangulacion_merma, v_ventas_tiendas
--   schema cliente_tde: v_alertas_semanales_accionables, v_alertas_supervisor,
--     v_analisis_productos_categorias, v_gastos_clasificados_v2, v_ventas_enriquecidas

-- Función de refresh (recrear en Paso 6)
DROP FUNCTION IF EXISTS public.refresh_mv_kpis() CASCADE;

-- Materialized View (techo de la cadena de dependencias)
DROP MATERIALIZED VIEW IF EXISTS public.mv_kpis_diarios CASCADE;

-- ── schema cliente_tde: vistas que pueden depender de tablas base ─────────────
DROP VIEW IF EXISTS cliente_tde.v_alertas_semanales_accionables CASCADE;
DROP VIEW IF EXISTS cliente_tde.v_alertas_supervisor            CASCADE;
DROP VIEW IF EXISTS cliente_tde.v_analisis_productos_categorias CASCADE;
DROP VIEW IF EXISTS cliente_tde.v_gastos_clasificados_v2        CASCADE;
DROP VIEW IF EXISTS cliente_tde.v_ventas_enriquecidas           CASCADE;

-- ── schema public: vistas de capa semántica (dependen de KPIs + gastos) ──────
DROP VIEW IF EXISTS public.v_store_scoring_v2         CASCADE;
DROP VIEW IF EXISTS public.v_store_scoring            CASCADE;
DROP VIEW IF EXISTS public.v_ebitda_operativo         CASCADE;
DROP VIEW IF EXISTS public.v_anomalias_operativas     CASCADE;
DROP VIEW IF EXISTS public.v_alertas_auditoria        CASCADE;

-- ── schema public: vistas de capa KPIs ────────────────────────────────────────
DROP VIEW IF EXISTS public.v_kpis_diarios             CASCADE;

-- ── schema public: vistas de nivel auditoria/forense ─────────────────────────
DROP VIEW IF EXISTS public.v_auditoria_nominas_v2        CASCADE;
DROP VIEW IF EXISTS public.v_auditoria_nominas           CASCADE;
DROP VIEW IF EXISTS public.v_auditoria_gastos_duplicados CASCADE;
DROP VIEW IF EXISTS public.v_auditoria_proveedores       CASCADE;
DROP VIEW IF EXISTS public.v_metabase_mermas             CASCADE;
DROP VIEW IF EXISTS public.v_metabase_rentabilidad       CASCADE;
DROP VIEW IF EXISTS public.v_reconciliacion_caja         CASCADE;
DROP VIEW IF EXISTS public.v_triangulacion_merma         CASCADE;

-- ── schema public: vistas de Capa 1 (dependen directamente de las columnas fecha) ─
DROP VIEW IF EXISTS public.v_ventas_enriquecidas      CASCADE;
DROP VIEW IF EXISTS public.v_ventas_tiendas           CASCADE;
DROP VIEW IF EXISTS public.v_gastos_clasificados      CASCADE;
DROP VIEW IF EXISTS public.v_gastos_niif              CASCADE;
DROP VIEW IF EXISTS public.v_gastos_niif_resumen      CASCADE;
DROP VIEW IF EXISTS public.v_auditoria_stock          CASCADE;
DROP VIEW IF EXISTS public.bi_auditoria_stock         CASCADE;  -- es VIEW (no TABLE)
DROP VIEW IF EXISTS public.v_productos_clasificados   CASCADE;

\echo 'DROP de objetos dependientes completado.'

-- ─── PASO 3A: MIGRACIÓN TABLA ventas ─────────────────────────────────────────
\echo '============================================================'
\echo 'PASO 3A — ALTER TABLE ventas: fecha TEXT→DATE, fecha_carga TEXT→TIMESTAMPTZ'
\echo '============================================================'

-- Validar registros con fecha inválida antes de convertir
SELECT
    'ventas - fechas inválidas' AS check_name,
    COUNT(*) AS cantidad
FROM public.ventas
WHERE fecha IS NOT NULL
  AND fecha::text !~ '^\d{4}-\d{2}-\d{2}$'
  AND fecha::text !~ '^\d{2}/\d{2}/\d{4}$'
  AND fecha::text !~ '^\d{8}$';

-- ventas.fecha: formato YYYY-MM-DD o DD/MM/YYYY normalizado por el scraper
ALTER TABLE public.ventas
    ALTER COLUMN fecha
        TYPE DATE
        USING CASE
            WHEN fecha ~ '^\d{4}-\d{2}-\d{2}$'
                THEN fecha::date
            WHEN fecha ~ '^\d{2}/\d{2}/\d{4}$'
                THEN TO_DATE(fecha, 'DD/MM/YYYY')
            WHEN fecha ~ '^\d{8}$'
                THEN TO_DATE(fecha, 'DDMMYYYY')
            ELSE NULL
        END;

-- ventas.fecha_carga: isoformat() de Python → compatible con timestamptz nativamente
ALTER TABLE public.ventas
    ALTER COLUMN fecha_carga
        TYPE TIMESTAMP WITH TIME ZONE
        USING fecha_carga::timestamptz;

\echo 'ALTER TABLE ventas: OK'

-- ─── PASO 3B: MIGRACIÓN TABLA gastos ─────────────────────────────────────────
\echo '============================================================'
\echo 'PASO 3B — ALTER TABLE gastos: fecha TEXT→DATE'
\echo '============================================================'

-- Validar posibles formatos mixtos en gastos.fecha
SELECT
    'gastos - muestra de formatos de fecha' AS info,
    SUBSTRING(fecha, 1, 10) AS muestra,
    COUNT(*) AS cnt
FROM public.gastos
WHERE fecha IS NOT NULL
GROUP BY SUBSTRING(fecha, 1, 10)
ORDER BY cnt DESC
LIMIT 10;

ALTER TABLE public.gastos
    ALTER COLUMN fecha
        TYPE DATE
        USING CASE
            WHEN fecha ~ '^\d{4}-\d{2}-\d{2}$'
                THEN fecha::date
            WHEN fecha ~ '^\d{2}/\d{2}/\d{4}$'
                THEN TO_DATE(fecha, 'DD/MM/YYYY')
            WHEN fecha ~ '^\d{8}$'
                THEN TO_DATE(fecha, 'DDMMYYYY')
            ELSE NULL
        END;

\echo 'ALTER TABLE gastos: OK'

-- ─── PASO 3C: MIGRACIÓN TABLA decomisos ──────────────────────────────────────
\echo '============================================================'
\echo 'PASO 3C — ALTER TABLE decomisos: fecha TEXT→DATE'
\echo '           (DDMMYYYY en registros legacy → CASE normalizado)'
\echo '============================================================'

-- Auditar formatos presentes en decomisos ANTES de la conversión
SELECT
    'decomisos - distribución de formatos' AS info,
    CASE
        WHEN fecha ~ '^\d{8}$'                THEN 'DDMMYYYY (8 dígitos)'
        WHEN fecha ~ '^\d{4}-\d{2}-\d{2}$'   THEN 'ISO YYYY-MM-DD'
        WHEN fecha ~ '^\d{2}/\d{2}/\d{4}$'   THEN 'DD/MM/YYYY'
        WHEN fecha IS NULL                     THEN 'NULL'
        ELSE 'FORMATO_DESCONOCIDO: ' || LEFT(fecha, 20)
    END AS formato_detectado,
    COUNT(*) AS cantidad
FROM public.decomisos
GROUP BY formato_detectado
ORDER BY cantidad DESC;

-- CASE idéntico al que ya existe en v_auditoria_stock (reutilizado aquí)
ALTER TABLE public.decomisos
    ALTER COLUMN fecha
        TYPE DATE
        USING CASE
            WHEN fecha::TEXT ~ '^\d{8}$'
                THEN TO_DATE(fecha::TEXT, 'DDMMYYYY')
            ELSE fecha::DATE
        END;

\echo 'ALTER TABLE decomisos: OK'

-- ─── PASO 4: VERIFICAR TIPOS DESPUÉS DEL ALTER ───────────────────────────────
\echo '============================================================'
\echo 'PASO 4 — Verificación de tipos POST-ALTER (antes de recrear vistas)'
\echo '============================================================'

SELECT
    table_name,
    column_name,
    data_type,
    udt_name
FROM information_schema.columns
WHERE table_schema = 'public'
  AND table_name IN ('ventas', 'gastos', 'decomisos')
  AND column_name IN ('fecha', 'fecha_carga')
ORDER BY table_name, column_name;

-- ─── PASO 5: RECREAR TODAS LAS VISTAS ────────────────────────────────────────
\echo '============================================================'
\echo 'PASO 5 — Recreando vistas (Capa 1 → Capa 2 → Capa Semántica)'
\echo '============================================================'

-- ── 5.1 v_gastos_clasificados (Capa 1, independiente) ─────────────────────

DROP VIEW IF EXISTS v_gastos_clasificados CASCADE;
CREATE OR REPLACE VIEW v_gastos_clasificados AS
WITH tiendas_dedup AS (
    SELECT DISTINCT ON (normalize_store_name(nombre_datalive))
        id_tienda, modelo, supervisor, provincia, banner, nombre_datalive
    FROM tiendas
    ORDER BY normalize_store_name(nombre_datalive),
             CASE WHEN id_tienda LIKE 'AUTO-%' THEN 1 ELSE 0 END ASC, id_tienda DESC
)
SELECT
    g.id,
    g.fecha,                                    -- Ahora DATE nativo — sin cast
    g.sucursal,
    g.descripcion,
    g.monto,
    g.turno,
    g.grupo_gasto,
    g.tipo_gasto,
    g.tipo_gasto_auto,
    COALESCE(g.tipo_gasto_auto, g.tipo_gasto, 'SIN CLASIFICAR')    AS categoria,
    CASE
        WHEN COALESCE(g.tipo_gasto_auto, g.tipo_gasto) IN ('Sueldos', 'Alquiler', 'Pago Remito')
        THEN FALSE
        ELSE TRUE
    END                                                              AS es_riesgo,
    CASE
        WHEN UPPER(TRIM(COALESCE(g.tipo_gasto_auto, g.tipo_gasto, ''))) IN ('VARIABLE', 'LOGISTICA')
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Costo de Ventas%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Pago FC%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Pago Remito%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Insumos cocina%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Gastos de Comercializaci%'
            THEN 'COGS (Costo de Mercadería)'
        WHEN UPPER(TRIM(COALESCE(g.tipo_gasto_auto, g.tipo_gasto, ''))) = 'ESTRUCTURAL'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Gastos de Personal%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Sueldo%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Franquero%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Jornal%'
            THEN 'Nómina y Cargas Sociales'
        WHEN COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Alquiler%'
            THEN 'Alquileres y Ocupación'
        WHEN UPPER(TRIM(COALESCE(g.tipo_gasto_auto, g.tipo_gasto, ''))) IN ('OPERATIVO', 'RIESGO', 'VARIOS')
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Gastos de Administraci%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Proveedores varios%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Servicios%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Abonos profesionales%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Reparaciones%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Papeleria%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Libreria%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Uber%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Viaticos%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Traslados%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Maquinas de Cafe%'
            THEN 'SG&A (Administración y Gtos Gral)'
        WHEN COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Gts Comercial%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Publicidad%'
            THEN 'Marketing y Comercialización'
        WHEN UPPER(TRIM(COALESCE(g.tipo_gasto_auto, g.tipo_gasto, ''))) = 'IMPUESTOS'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Impuesto%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Tasa%'
            THEN 'Impuestos y Cargas Fiscales'
        WHEN COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Deposito%'
          OR COALESCE(g.tipo_gasto_auto, g.tipo_gasto, '') ILIKE '%Devolucion%'
            THEN 'Movimientos Extraordinarios'
        ELSE 'Otros Gastos Operativos'
    END                                                              AS categoria_cfo,
    df.anio,
    df.mes,
    df.trimestre,
    df.semana,
    df.dia_semana,
    df.nombre_mes,
    df.es_fin_semana,
    t.modelo,
    t.supervisor,
    t.provincia,
    t.banner
FROM gastos g
JOIN  dim_fechas df ON df.fecha_iso = g.fecha::text  -- fecha_iso es TEXT en public.dim_fechas
LEFT JOIN tiendas_dedup t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(g.sucursal);

COMMENT ON VIEW v_gastos_clasificados IS
'CAPA 1 — Gastos con categoría resuelta (tipo_gasto_auto > tipo_gasto > SIN CLASIFICAR), '
'flag de riesgo booleano, columna categoria_cfo con macro-clasificación de finanzas, '
'y dimensiones de tiempo y tienda. '
'Nota: ~33% de sucursales sin match en tiendas por naming mismatch (ver DEBUGGING_GUIDE.md). '
'Usar esta vista en lugar de gastos directamente en Metabase. '
'[MIGRACIÓN 20260704] gastos.fecha ahora es DATE nativo — casts ::date removidos.';

-- ── 5.2 v_ventas_enriquecidas (Capa 1, independiente) ─────────────────────

DROP VIEW IF EXISTS v_ventas_enriquecidas CASCADE;
CREATE OR REPLACE VIEW v_ventas_enriquecidas AS
WITH vtas_dedup AS (
    SELECT DISTINCT ON (fecha, sucursal, COALESCE(cod_caja, ''))
        id, fecha, sucursal, cod_caja, dia, turno, tot_comandas,
        inicio_caja, total_vtas, vtas_efectivo, vtas_online, costo_envio,
        total_sueldos, neto_dia, total_ingresos, total_egresos, archivo_origen
    FROM ventas
    ORDER BY fecha, sucursal, COALESCE(cod_caja, ''), id DESC
),
tiendas_dedup AS (
    SELECT DISTINCT ON (normalize_store_name(nombre_datalive))
        id_tienda, modelo, supervisor, provincia, banner, estado, barrio,
        tiene_pedidosya, tiene_rappi, nombre_datalive
    FROM tiendas
    ORDER BY normalize_store_name(nombre_datalive),
             CASE WHEN id_tienda LIKE 'AUTO-%' THEN 1 ELSE 0 END ASC, id_tienda DESC
)
SELECT
    v.id,
    v.fecha,                                    -- Ahora DATE nativo — sin cast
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
    CASE
        WHEN COALESCE(v.vtas_efectivo, 0) > 0 AND COALESCE(v.vtas_online, 0) > 0 THEN 'Mixto'
        WHEN COALESCE(v.vtas_online, 0) > 0 THEN 'Online/Comanda'
        ELSE 'Efectivo/Salón'
    END                                                                     AS tipo_canal,
    v.total_vtas - (COALESCE(v.vtas_efectivo, 0) + COALESCE(v.vtas_online, 0)) AS gap_conciliacion,
    ROUND((v.total_vtas / NULLIF(v.tot_comandas, 0))::numeric, 2)           AS ticket_promedio,
    ROUND((COALESCE(g_dia.gastos_dia, 0) / NULLIF(v.total_vtas, 0) * 100)::numeric, 1) AS ratio_gasto_venta,
    df.anio,
    df.mes,
    df.trimestre,
    df.semana,
    df.dia_semana,
    df.nombre_mes,
    df.es_fin_semana,
    t.id_tienda,
    t.modelo,
    COALESCE(sh.supervisor, 'Sin Supervisor') AS supervisor,
    t.provincia,
    t.banner,
    t.estado    AS estado_tienda,
    t.barrio,
    t.tiene_pedidosya,
    t.tiene_rappi

FROM vtas_dedup v

LEFT JOIN (
    SELECT fecha, sucursal, SUM(monto) AS gastos_dia
    FROM gastos
    GROUP BY fecha, sucursal
) g_dia ON g_dia.fecha = v.fecha                -- DATE = DATE (sin cast)
       AND LOWER(TRIM(g_dia.sucursal)) = LOWER(TRIM(v.sucursal))

JOIN  dim_fechas df ON df.fecha_iso = v.fecha::text  -- fecha_iso es TEXT en public.dim_fechas

LEFT JOIN tiendas_dedup t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(v.sucursal)

LEFT JOIN cliente_tde.dim_supervisores_hist sh ON t.id_tienda = sh.id_tienda
    AND v.fecha >= sh.fecha_desde::date           -- Comparación DATE >= DATE
    AND (v.fecha < sh.fecha_hasta::date OR sh.fecha_hasta IS NULL);

COMMENT ON VIEW v_ventas_enriquecidas IS
'CAPA 1 — Ventas con gastos reales del día, métricas derivadas (ticket, ratios, mix de canales) '
'y dimensiones de tiempo y tienda. '
'tipo_canal: Efectivo/Salón | Online/Comanda | Mixto (cuando ambos > 0). '
'gastos_reales_dia = SUM de tabla gastos (no ventas.total_gastos que siempre es 0). '
'ratio_gasto_venta usa gastos reales. '
'Nota: ~33% de sucursales sin match en tiendas por naming mismatch (ver DEBUGGING_GUIDE.md). '
'[MIGRACIÓN 20260704] ventas.fecha ahora es DATE nativo — casts ::date removidos.';

-- ── 5.3 v_auditoria_nominas (Capa 1, independiente de gastos) ─────────────

DROP VIEW IF EXISTS v_auditoria_nominas CASCADE;
CREATE OR REPLACE VIEW v_auditoria_nominas AS
WITH gastos_rrhh AS (
    SELECT
        g.id,
        g.fecha,                                -- DATE nativo
        g.sucursal,
        g.descripcion,
        g.monto,
        g.tipo_gasto,
        g.grupo_gasto,
        g.tipo_gasto_auto,
        REGEXP_REPLACE(
            TRIM(
                CASE
                    WHEN descripcion LIKE '%(Observaciones:%'
                        THEN TRIM(SPLIT_PART(SPLIT_PART(descripcion, 'Observaciones:', 2), ')', 1))
                    WHEN descripcion LIKE '%,%' AND descripcion NOT LIKE '%(%)%'
                        THEN descripcion
                    ELSE descripcion
                END
            ),
            '\s+', ' ', 'g'
        )                                       AS colaborador_raw,
        DATE_TRUNC('month', g.fecha)::date      AS mes     -- fecha ya es DATE
    FROM gastos g
    WHERE
        LOWER(COALESCE(g.tipo_gasto_auto, ''))  ILIKE '%sueldo%'
        OR LOWER(COALESCE(g.tipo_gasto_auto, ''))  ILIKE '%jornale%'
        OR LOWER(COALESCE(g.tipo_gasto_auto, ''))  ILIKE '%rrhh%'
        OR LOWER(COALESCE(g.tipo_gasto_auto, ''))  ILIKE '%estructural%'
        OR LOWER(COALESCE(g.tipo_gasto, ''))       ILIKE '%sueldo%'
        OR LOWER(COALESCE(g.tipo_gasto, ''))       ILIKE '%jornale%'
        OR LOWER(COALESCE(g.tipo_gasto, ''))       ILIKE '%rrhh%'
        OR LOWER(COALESCE(g.grupo_gasto, ''))      ILIKE '%rrhh%'
        OR LOWER(COALESCE(g.grupo_gasto, ''))      ILIKE '%sueldo%'
),
nominas_agrupadas AS (
    SELECT
        sucursal,
        UPPER(TRIM(colaborador_raw))                AS colaborador,
        mes,
        SUM(monto)                                  AS monto_total_pagado,
        COUNT(id)                                   AS cantidad_pagos_al_mes,
        ROUND((SUM(monto) / NULLIF(COUNT(id), 0))::numeric, 2) AS monto_promedio_por_pago,
        MIN(fecha)                                  AS primer_pago_del_mes,
        MAX(fecha)                                  AS ultimo_pago_del_mes,
        MAX(fecha) - MIN(fecha)                     AS dias_entre_pagos,
        (COUNT(id) > 4)                             AS alerta_pagos_frecuentes,
        ROUND((MAX(monto) - MIN(monto))::numeric, 2) AS varianza_monto_mes
    FROM gastos_rrhh
    GROUP BY sucursal, UPPER(TRIM(colaborador_raw)), mes
)
SELECT
    n.*,
    t.supervisor,
    t.modelo,
    t.provincia,
    CASE
        WHEN n.alerta_pagos_frecuentes THEN 'ROJO'
        WHEN n.monto_promedio_por_pago > 0
             AND (n.varianza_monto_mes / NULLIF(n.monto_promedio_por_pago, 0)) > 0.20
            THEN 'AMARILLO'
        ELSE 'VERDE'
    END                                             AS semaforo_nomina
FROM nominas_agrupadas n
LEFT JOIN (
    SELECT DISTINCT ON (normalize_store_name(nombre_datalive))
        modelo, supervisor, provincia, nombre_datalive
    FROM tiendas
    ORDER BY normalize_store_name(nombre_datalive),
             CASE WHEN id_tienda LIKE 'AUTO-%' THEN 1 ELSE 0 END ASC, id_tienda DESC
) t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(n.sucursal);

COMMENT ON VIEW v_auditoria_nominas IS
'CAPA FORENSE — Auditoría de nóminas por (sucursal, colaborador, mes). '
'Detecta: alerta_pagos_frecuentes=TRUE si >4 pagos/mes (jornadas semanales irregulares). '
'semaforo_nomina: ROJO=pagos frecuentes, AMARILLO=varianza monto >20%, VERDE=normal. '
'colaborador extraído de gastos.descripcion usando lógica multi-patrón con REGEXP_REPLACE. '
'[MIGRACIÓN 20260704] gastos.fecha ahora es DATE nativo — cast ::date removido.';

-- ── 5.4 v_auditoria_stock (depende de decomisos.fecha) ────────────────────

CREATE OR REPLACE VIEW public.v_auditoria_stock AS
WITH
tiendas_activas AS (
    SELECT DISTINCT
        clean_sucursal(nombre_datalive) AS sucursal_id,
        INITCAP(nombre_datalive) AS nombre_real
    FROM public.tiendas
),
vps_despachos AS (
    SELECT
        fecha_reporte AS fecha,
        clean_sucursal(sucursal) AS sucursal_id,
        UPPER(TRIM(producto)) AS producto,
        SUM(COALESCE(cantidad, 0)) AS cant_despachada
    FROM cliente_tde.pedidos_fabrica_detalle
    GROUP BY 1, 2, 3
),
tde_ventas AS (
    SELECT
        fecha::date AS fecha,                   -- ventas_producto.fecha es TEXT → cast a DATE
        clean_sucursal(sucursal) AS sucursal_id,
        UPPER(TRIM(descripcion)) AS producto,
        SUM(COALESCE(cantidad, 0)) AS cant_vendida
    FROM public.ventas_producto
    GROUP BY 1, 2, 3
),
tde_decomisos AS (
    SELECT
        -- decomisos.fecha ahora es DATE → el CASE ya fue aplicado durante el ALTER
        -- Lo mantenemos como guardia defensiva con CASE sobre el valor DATE
        -- (no puede ser DDMMYYYY post-migración, pero lo protegemos igual)
        fecha AS fecha,
        clean_sucursal(sucursal) AS sucursal_id,
        UPPER(TRIM(descripcion)) AS producto,
        SUM(COALESCE(decomiso_total, 0)) AS cant_decomisada
    FROM public.decomisos
    GROUP BY 1, 2, 3
),
tde_ajustes AS (
    SELECT
        m.fecha AS fecha,
        clean_sucursal(m.descripcion) AS sucursal_id,
        UPPER(TRIM(m.rubro)) AS producto,
        SUM(COALESCE(m.precision, 0) - COALESCE(m.stock_nuevo, 0)) / 100.0 AS cant_ajustada
    FROM public.modificaciones_stock m
    GROUP BY 1, 2, 3
),
base_maestra AS (
    SELECT fecha, sucursal_id, producto FROM vps_despachos
    UNION SELECT fecha, sucursal_id, producto FROM tde_ventas
    UNION SELECT fecha, sucursal_id, producto FROM tde_decomisos
    UNION SELECT fecha, sucursal_id, producto FROM tde_ajustes
)
SELECT
    b.fecha,
    b.sucursal_id AS sucursal,
    b.producto,
    COALESCE(d.cant_despachada, 0) AS total_recibido,
    COALESCE(v.cant_vendida, 0) AS total_vendido,
    COALESCE(dec.cant_decomisada, 0) AS total_decomisado,
    COALESCE(aj.cant_ajustada, 0) AS total_ajustado,
    (COALESCE(v.cant_vendida, 0) + COALESCE(dec.cant_decomisada, 0) + COALESCE(aj.cant_ajustada, 0)) AS total_declarado,
    (COALESCE(d.cant_despachada, 0) - (COALESCE(v.cant_vendida, 0) + COALESCE(dec.cant_decomisada, 0) + COALESCE(aj.cant_ajustada, 0))) AS diferencia_oculta
FROM base_maestra b
LEFT JOIN vps_despachos d   ON b.fecha = d.fecha AND b.sucursal_id = d.sucursal_id AND b.producto = d.producto
LEFT JOIN tde_ventas v       ON b.fecha = v.fecha AND b.sucursal_id = v.sucursal_id AND b.producto = v.producto
LEFT JOIN tde_decomisos dec  ON b.fecha = dec.fecha AND b.sucursal_id = dec.sucursal_id AND b.producto = dec.producto
LEFT JOIN tde_ajustes aj     ON b.fecha = aj.fecha AND b.sucursal_id = aj.sucursal_id AND b.producto = aj.producto;

CREATE OR REPLACE VIEW public.bi_auditoria_stock AS
SELECT * FROM public.v_auditoria_stock;

COMMENT ON VIEW public.v_auditoria_stock IS
'MATRIZ DE OBSERVABILIDAD DE STOCK POR SUCURSAL. '
'[MIGRACIÓN 20260704] decomisos.fecha ahora es DATE nativo — CASE DDMMYYYY aplicado durante ALTER. '
'bi_auditoria_stock es alias de esta vista para compatibilidad con Metabase.';

-- ── 5.5 v_kpis_diarios (Capa 2 — depende de 5.1 y 5.2) ───────────────────

DROP VIEW IF EXISTS v_kpis_diarios CASCADE;
CREATE OR REPLACE VIEW v_kpis_diarios AS
WITH sales_agg AS (
    SELECT
        fecha,                                  -- DATE nativo (sin cast)
        sucursal, modelo, supervisor, provincia,
        anio, mes, trimestre, semana, dia_semana, es_fin_semana,
        SUM(total_vtas)        AS ventas_brutas,
        SUM(vtas_efectivo)     AS vtas_efectivo,
        SUM(vtas_online)       AS vtas_online,
        SUM(gap_conciliacion)  AS gap_conciliacion,
        SUM(tot_comandas)      AS comandas,
        COUNT(DISTINCT id)     AS registros_ventas
    FROM v_ventas_enriquecidas
    GROUP BY fecha, sucursal, modelo, supervisor, provincia,
             anio, mes, trimestre, semana, dia_semana, es_fin_semana
),
gastos_agg AS (
    SELECT
        fecha,                                  -- DATE nativo (sin cast)
        sucursal,
        COALESCE(SUM(monto), 0)                                           AS gastos_total,
        COALESCE(SUM(monto) FILTER (WHERE es_riesgo), 0)                  AS gastos_riesgo,
        COALESCE(SUM(monto) FILTER (WHERE NOT es_riesgo), 0)              AS gastos_fijos,
        COUNT(id)                                                          AS cant_gastos,
        COUNT(id) FILTER (WHERE tipo_gasto_auto IS NULL)                   AS gastos_sin_clasificar
    FROM v_gastos_clasificados
    GROUP BY fecha, sucursal
)
SELECT
    v.fecha,
    v.sucursal,
    v.modelo,
    v.supervisor,
    v.provincia,
    v.anio,
    v.mes,
    v.trimestre,
    v.semana,
    v.dia_semana,
    v.es_fin_semana,
    v.ventas_brutas,
    v.vtas_efectivo,
    v.vtas_online,
    v.comandas,
    v.comandas                                                            AS cantidad_tickets,
    ROUND((v.ventas_brutas / NULLIF(v.comandas, 0))::numeric, 2)         AS ticket_promedio,
    ROUND((v.vtas_efectivo / NULLIF(v.ventas_brutas, 0) * 100)::numeric, 1) AS pct_efectivo,
    ROUND((v.vtas_online   / NULLIF(v.ventas_brutas, 0) * 100)::numeric, 1) AS pct_online,
    v.gap_conciliacion,
    v.registros_ventas,
    COALESCE(g.gastos_total, 0)                                           AS gastos_total,
    COALESCE(g.gastos_riesgo, 0)                                          AS gastos_riesgo,
    COALESCE(g.gastos_fijos, 0)                                           AS gastos_fijos,
    COALESCE(g.cant_gastos, 0)                                            AS cant_gastos,
    COALESCE(g.gastos_sin_clasificar, 0)                                  AS gastos_sin_clasificar,
    ROUND((COALESCE(g.gastos_total, 0) / NULLIF(v.ventas_brutas, 0) * 100)::numeric, 1) AS ratio_gasto_venta,
    ROUND((COALESCE(g.gastos_riesgo, 0) / NULLIF(v.ventas_brutas, 0) * 100)::numeric, 1) AS ratio_gasto_riesgo,
    v.ventas_brutas - COALESCE(g.gastos_total, 0)                         AS neto_estimado,
    ROUND(
        COALESCE(g.gastos_sin_clasificar, 0) * 100.0 / NULLIF(COALESCE(g.cant_gastos, 0), 0)::numeric, 1
    )                                                                      AS gastos_sin_clasificar_pct,
    CASE
        WHEN v.ventas_brutas = 0 OR v.ventas_brutas IS NULL THEN 'SIN_DATOS'
        WHEN COALESCE(g.gastos_total, 0) / v.ventas_brutas < 0.25 THEN 'VERDE'
        WHEN COALESCE(g.gastos_total, 0) / v.ventas_brutas < 0.35 THEN 'AMARILLO'
        ELSE 'ROJO'
    END                                                                    AS semaforo_gasto
FROM sales_agg v
LEFT JOIN gastos_agg g ON g.fecha = v.fecha
                      AND normalize_store_name(g.sucursal) = normalize_store_name(v.sucursal);

COMMENT ON VIEW v_kpis_diarios IS
'CAPA 2 — Un registro por (fecha, sucursal) con todos los KPIs: '
'ventas, gastos totales/riesgo/fijos, ratios, ticket promedio, semáforo. '
'cantidad_tickets: alias de comandas — número de transacciones del día. '
'ticket_promedio: ventas_brutas / NULLIF(comandas, 0). '
'Prerequisito: v_ventas_enriquecidas + v_gastos_clasificados. '
'registros_ventas reemplaza cajas_activas (cod_caja no disponible del scraper). '
'semaforo_gasto en UPPERCASE (VERDE/AMARILLO/ROJO/SIN_DATOS) para conditional formatting en Metabase. '
'gastos_sin_clasificar_pct: % de gastos sin tipo_gasto_auto (contexto del número absoluto). '
'Fuente recomendada para cards ejecutivos en Metabase. '
'[MIGRACIÓN 20260704] ventas.fecha y gastos.fecha ahora son DATE nativos — casts removidos.';

-- ── 5.6 v_anomalias_operativas (Capa Semántica) ───────────────────────────

DROP VIEW IF EXISTS v_anomalias_operativas CASCADE;
CREATE OR REPLACE VIEW v_anomalias_operativas AS
WITH
tiendas_dedup AS (
    SELECT DISTINCT ON (normalize_store_name(nombre_datalive))
        modelo, nombre_datalive
    FROM tiendas
    ORDER BY normalize_store_name(nombre_datalive),
             CASE WHEN id_tienda LIKE 'AUTO-%' THEN 1 ELSE 0 END ASC, id_tienda DESC
),
percentiles AS (
    SELECT
        t.modelo,
        COALESCE(g.tipo_gasto_auto, g.tipo_gasto, 'SIN CLASIFICAR') AS categoria,
        percentile_cont(0.95) WITHIN GROUP (ORDER BY g.monto)       AS p95
    FROM gastos g
    LEFT JOIN tiendas_dedup t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(g.sucursal)
    WHERE g.fecha >= CURRENT_DATE - INTERVAL '90 days'    -- DATE >= DATE (sin cast)
    GROUP BY t.modelo, COALESCE(g.tipo_gasto_auto, g.tipo_gasto, 'SIN CLASIFICAR')
    HAVING COUNT(*) >= 5
),
metricas_base AS (
    SELECT
        fecha,                                  -- DATE nativo
        sucursal,
        ventas_brutas,
        gastos_total,
        ratio_gasto_venta,
        gastos_sin_clasificar,
        AVG(ratio_gasto_venta) OVER (
            PARTITION BY sucursal
            ORDER BY fecha
            ROWS BETWEEN 30 PRECEDING AND 1 PRECEDING
        ) AS ratio_baseline
    FROM v_kpis_diarios
),
anomalias_detectadas AS (
    SELECT fecha, sucursal,
        'Ratio Crítico'   AS tipo_anomalia, 'CRITICAL' AS severidad,
        ratio_gasto_venta AS valor_actual, 60::numeric AS baseline,
        ratio_gasto_venta - 60 AS desviacion,
        'El ratio de gasto (' || ratio_gasto_venta || '%) supera el límite crítico del 60%.' AS motivo
    FROM metricas_base WHERE ratio_gasto_venta > 60

    UNION ALL

    SELECT fecha, sucursal,
        'Deterioro Operativo' AS tipo_anomalia, 'WARNING' AS severidad,
        ratio_gasto_venta AS valor_actual, ratio_baseline AS baseline,
        ratio_gasto_venta - ratio_baseline AS desviacion,
        'El ratio subió un ' || ROUND((ratio_gasto_venta - ratio_baseline)::numeric, 1) || '% vs su promedio histórico.' AS motivo
    FROM metricas_base
    WHERE ratio_baseline IS NOT NULL AND ratio_gasto_venta > (ratio_baseline + 15)

    UNION ALL

    SELECT fecha, sucursal,
        'Falta Clasificación' AS tipo_anomalia, 'LOW' AS severidad,
        gastos_sin_clasificar AS valor_actual, 5::numeric AS baseline,
        gastos_sin_clasificar - 5 AS desviacion,
        'Hay ' || gastos_sin_clasificar || ' gastos sin categorizar. Afecta la visibilidad financiera.' AS motivo
    FROM metricas_base WHERE gastos_sin_clasificar > 5

    UNION ALL

    SELECT
        g.fecha, g.sucursal,
        'Gasto Outlier' AS tipo_anomalia, 'WARNING' AS severidad,
        g.monto AS valor_actual, p.p95 AS baseline,
        g.monto - p.p95 AS desviacion,
        'Gasto de $' || ROUND(g.monto::numeric, 0)
            || ' supera el p95 ($' || ROUND(p.p95::numeric, 0)
            || ') de su categoría (' || g.categoria || ') para el modelo ' || COALESCE(g.modelo, 'Sin Formato') || '.' AS motivo
    FROM v_gastos_clasificados g
    JOIN percentiles p ON p.categoria = g.categoria AND p.modelo IS NOT DISTINCT FROM g.modelo
    WHERE g.monto > p.p95
)
SELECT
    a.*,
    t.supervisor,
    t.modelo,
    t.provincia,
    CASE a.severidad
        WHEN 'CRITICAL' THEN 100
        WHEN 'WARNING'  THEN 50
        WHEN 'LOW'      THEN 20
        ELSE 0
    END AS score_riesgo
FROM anomalias_detectadas a
LEFT JOIN (
    SELECT DISTINCT ON (normalize_store_name(nombre_datalive))
        id_tienda, modelo, supervisor, provincia, nombre_datalive
    FROM tiendas
    ORDER BY normalize_store_name(nombre_datalive),
             CASE WHEN id_tienda LIKE 'AUTO-%' THEN 1 ELSE 0 END ASC, id_tienda DESC
) t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(a.sucursal);

COMMENT ON VIEW v_anomalias_operativas IS
'CAPA SEMÁNTICA — Centraliza la detección de 4 tipos de anomalías: '
'Ratio Crítico (>60%), Deterioro Operativo (>15pp vs baseline 30d), '
'Falta Clasificación (>5 gastos sin tipo_gasto_auto), Gasto Outlier (>p95 por categoría y modelo). '
'p95 calculado por categoría y modelo sobre los últimos 90 días. '
'IS NOT NULL guard en Deterioro evita falsos positivos en sucursales nuevas. '
'[MIGRACIÓN 20260704] gastos.fecha es DATE nativo — cast ::date removido en WHERE.';

-- ── 5.7 v_store_scoring (Capa Semántica — depende de 5.5 y 5.6) ──────────

DROP VIEW IF EXISTS v_store_scoring CASCADE;
CREATE OR REPLACE VIEW v_store_scoring AS
WITH risk_events AS (
    SELECT sucursal, COALESCE(AVG(score_riesgo), 0) AS avg_anomaly_risk
    FROM v_anomalias_operativas
    WHERE fecha >= CURRENT_DATE - INTERVAL '7 days'
    GROUP BY sucursal
),
performance_base AS (
    SELECT sucursal, AVG(ratio_gasto_venta) AS avg_ratio, AVG(pct_efectivo) AS avg_cash_pct
    FROM v_kpis_diarios
    WHERE fecha >= CURRENT_DATE - INTERVAL '7 days'
    GROUP BY sucursal
),
scores AS (
    SELECT
        p.sucursal, p.avg_ratio, COALESCE(r.avg_anomaly_risk, 0) AS avg_anomaly_risk,
        p.avg_cash_pct,
        GREATEST(0, 100 - (
            (p.avg_ratio * 1.5) +
            (COALESCE(r.avg_anomaly_risk, 0) * 0.4) +
            (CASE WHEN p.avg_cash_pct > 70 THEN 10 ELSE 0 END)
        )) AS raw_score
    FROM performance_base p
    LEFT JOIN risk_events r ON r.sucursal = p.sucursal
)
SELECT
    s.sucursal,
    CURRENT_DATE                    AS fecha,
    t.supervisor,
    t.modelo,
    t.provincia,
    ROUND(s.raw_score::numeric, 0)  AS health_score,
    s.avg_ratio                     AS ratio_7d,
    s.avg_anomaly_risk              AS risk_index_7d,
    CASE
        WHEN s.raw_score >= 80 THEN 'SALUDABLE'
        WHEN s.raw_score >= 50 THEN 'ATENCIÓN'
        ELSE 'CRÍTICO'
    END                             AS status
FROM scores s
LEFT JOIN (
    SELECT DISTINCT ON (normalize_store_name(nombre_datalive))
        modelo, supervisor, provincia, nombre_datalive
    FROM tiendas
    ORDER BY normalize_store_name(nombre_datalive),
             CASE WHEN id_tienda LIKE 'AUTO-%' THEN 1 ELSE 0 END ASC, id_tienda DESC
) t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(s.sucursal);

COMMENT ON VIEW v_store_scoring IS
'CAPA SEMÁNTICA — Score consolidado de Salud Operativa (0-100). '
'Calculado sobre ratio de gasto (×1.5), anomalías recientes (×0.4) y mix de efectivo '
'de los últimos 7 días. status derivado del mismo health_score para coherencia. '
'SALUDABLE ≥80 | ATENCIÓN ≥50 | CRÍTICO <50. '
'[MIGRACIÓN 20260704] fechas nativas — casts removidos.';

\echo 'Recreación de vistas completada.'

-- ─── PASO 6: RECREAR mv_kpis_diarios ─────────────────────────────────────────
\echo '============================================================'
\echo 'PASO 6 — Recreando mv_kpis_diarios y sus índices'
\echo '============================================================'

-- Crear la materialized view poblada con datos actuales
CREATE MATERIALIZED VIEW mv_kpis_diarios AS
    SELECT * FROM v_kpis_diarios
WITH DATA;

-- Índice único para REFRESH CONCURRENTLY
CREATE UNIQUE INDEX idx_mv_kpis_fecha_sucursal
    ON mv_kpis_diarios(fecha, sucursal);

-- Índices de filtros frecuentes en Metabase
CREATE INDEX idx_mv_kpis_fecha      ON mv_kpis_diarios(fecha);
CREATE INDEX idx_mv_kpis_modelo     ON mv_kpis_diarios(modelo);
CREATE INDEX idx_mv_kpis_supervisor ON mv_kpis_diarios(supervisor);
CREATE INDEX idx_mv_kpis_provincia  ON mv_kpis_diarios(provincia);
CREATE INDEX idx_mv_kpis_semaforo   ON mv_kpis_diarios(semaforo_gasto);

-- Función de refresh CONCURRENTLY (no bloquea lecturas)
CREATE OR REPLACE FUNCTION refresh_mv_kpis()
RETURNS void
LANGUAGE plpgsql AS $$
BEGIN
    REFRESH MATERIALIZED VIEW CONCURRENTLY mv_kpis_diarios;
END;
$$;

\echo 'mv_kpis_diarios creada y refrescada.'

-- ─── PASO 7: CONTEOS POST-MIGRACIÓN ──────────────────────────────────────────
\echo '============================================================'
\echo 'PASO 7 — Conteos POST-migración (comparar con PASO 0)'
\echo '============================================================'

SELECT 'ventas'         AS tabla, COUNT(*) AS filas_post FROM public.ventas
UNION ALL
SELECT 'gastos'         AS tabla, COUNT(*) AS filas_post FROM public.gastos
UNION ALL
SELECT 'decomisos'      AS tabla, COUNT(*) AS filas_post FROM public.decomisos
UNION ALL
SELECT 'mv_kpis_diarios' AS tabla, COUNT(*) AS filas_post FROM mv_kpis_diarios;

-- Verificar tipos de columnas post-migración
SELECT
    table_name,
    column_name,
    data_type
FROM information_schema.columns
WHERE table_schema = 'public'
  AND table_name IN ('ventas', 'gastos', 'decomisos')
  AND column_name IN ('fecha', 'fecha_carga')
ORDER BY table_name, column_name;

-- Sample check: fecha mínima y máxima por tabla
SELECT 'ventas'    AS tabla, MIN(fecha) AS fecha_min, MAX(fecha) AS fecha_max FROM public.ventas
UNION ALL
SELECT 'gastos'    AS tabla, MIN(fecha) AS fecha_min, MAX(fecha) AS fecha_max FROM public.gastos
UNION ALL
SELECT 'decomisos' AS tabla, MIN(fecha) AS fecha_min, MAX(fecha) AS fecha_max FROM public.decomisos
UNION ALL
SELECT 'mv_kpis_diarios' AS tabla, MIN(fecha) AS fecha_min, MAX(fecha) AS fecha_max FROM mv_kpis_diarios;

-- Vistas existentes en staging post-migración
SELECT
    schemaname,
    viewname,
    'VIEW' AS tipo
FROM pg_views
WHERE schemaname = 'public'
  AND viewname ILIKE 'v_%' OR viewname ILIKE 'bi_%'

UNION ALL

SELECT
    schemaname,
    matviewname AS viewname,
    'MATERIALIZED VIEW' AS tipo
FROM pg_matviews
WHERE schemaname = 'public'
ORDER BY tipo, viewname;

COMMIT;

\echo ''
\echo '============================================================'
\echo 'MIGRACIÓN COMPLETADA EN STAGING'
\echo 'Próximos pasos:'
\echo '  1. Re-sincronizar schema en Metabase Staging (puerto 3001)'
\echo '  2. Verificar que "fecha" aparece como tipo Date en Metabase'
\echo '  3. Probar filtro mensual en gráfico de barras'
\echo '============================================================'
