-- ============================================================
-- TAREA 4: Tabla de Alertas Automatizadas por Supervisor
-- Archivo:  tarea4_v_alertas_supervisor.sql
-- Target:   PostgreSQL 15 VPS + Metabase (exportable a Excel)
-- Regla:    Sin DROP/DELETE/TRUNCATE. Solo CREATE OR REPLACE VIEW.
-- ============================================================
-- ARQUITECTURA:
--   1. CTE "tiendas_filtradas"    → Solo PROPIA + COFO. Excluye franquicias.
--   2. CTE "alertas_base"         → Detecta condiciones Críticas y Sensibles
--                                   por sucursal, con descripción legible.
--   3. CTE "alertas_con_gravedad" → Asigna gravedad (Rojo=2 / Amarillo=1)
--                                   y el número de orden para el ROW_NUMBER.
--   4. CTE "alertas_rankeadas"    → ROW_NUMBER() OVER(PARTITION BY sucursal
--                                   ORDER BY gravedad_orden DESC)
--                                   Limita a 3 alertas por tienda.
--   5. SELECT final               → Formato de salida listo para Excel/Metabase.
-- ============================================================
-- PREREQUISITOS: v_kpis_diarios, v_anomalias_operativas, tiendas
-- ============================================================


-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
-- VISTA PRINCIPAL: v_alertas_supervisor
-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
CREATE OR REPLACE VIEW v_alertas_supervisor AS
WITH

-- ──────────────────────────────────────────────────────────
-- CTE 1: Tiendas permitidas en esta vista (PROPIA y COFO)
-- Excluye FRANQUICIA, MASTER, etc.
-- Deduplicación por normalize_store_name (igual que el resto de vistas).
-- ──────────────────────────────────────────────────────────
tiendas_filtradas AS (
    SELECT DISTINCT ON (normalize_store_name(nombre_datalive))
        id_tienda,
        nombre_datalive,
        normalize_store_name(nombre_datalive)  AS nombre_norm,
        t.modelo,
        sh.supervisor,
        t.provincia,
        t.banner
    FROM tiendas t
    LEFT JOIN dim_supervisores_hist sh ON t.id_tienda = sh.id_tienda AND sh.fecha_hasta IS NULL
    WHERE
        -- ▼ FILTRO DE MODELO — Solo PROPIA y COFO ▼
        UPPER(TRIM(t.modelo)) IN ('PROPIA', 'COFO')
        -- Excluir placeholders o tiendas AUTO-generadas sin supervisor real
        AND sh.supervisor IS NOT NULL
        AND sh.supervisor <> ''
    ORDER BY
        normalize_store_name(nombre_datalive),
        CASE WHEN id_tienda LIKE 'AUTO-%' THEN 1 ELSE 0 END ASC,
        id_tienda DESC
),

-- ──────────────────────────────────────────────────────────
-- CTE 2: KPIs del ÚLTIMO mes cerrado por sucursal
-- Usamos el mes más reciente disponible en la tabla para
-- asegurar que la alerta sea siempre sobre datos frescos.
-- ──────────────────────────────────────────────────────────
kpis_ultimo_mes AS (
    SELECT
        k.sucursal,
        DATE_TRUNC('month', k.fecha::date)::date    AS periodo,
        SUM(k.ventas_brutas)                         AS ventas_mes,
        SUM(k.gastos_total)                          AS gastos_mes,
        ROUND(
            SUM(k.gastos_total) / NULLIF(SUM(k.ventas_brutas), 0) * 100
        , 1)                                         AS ratio_gasto_mes,
        ROUND(
            (SUM(k.ventas_brutas) - SUM(k.gastos_total))
            / NULLIF(SUM(k.ventas_brutas), 0) * 100
        , 1)                                         AS margen_mes,
        SUM(k.gastos_sin_clasificar)                 AS sin_clasificar_mes,
        COUNT(DISTINCT k.fecha::date)                AS dias_operados,
        -- Días esperados en el mes (aproximación)
        DATE_PART('days', DATE_TRUNC('month', MAX(k.fecha::date))
                        + INTERVAL '1 month' - INTERVAL '1 day')::integer AS dias_mes
    FROM v_kpis_diarios k
    -- Filtrar solo el MES más reciente de la tabla (evita duplicar alertas por múltiples meses)
    WHERE DATE_TRUNC('month', k.fecha::date) = (
        SELECT DATE_TRUNC('month', MAX(fecha::date)) FROM v_kpis_diarios
    )
    GROUP BY k.sucursal, DATE_TRUNC('month', k.fecha::date)
),

-- ──────────────────────────────────────────────────────────
-- CTE 3: Anomalías recientes (últimos 7 días) por sucursal
-- Tomadas de v_anomalias_operativas ya existente.
-- Solo las de severidad CRITICAL y WARNING (no LOW).
-- ──────────────────────────────────────────────────────────
anomalias_recientes AS (
    SELECT
        sucursal,
        COUNT(*)                                    AS total_anomalias,
        -- La anomalía más grave de los últimos 7 días
        MAX(score_riesgo)                           AS max_score_riesgo,
        -- Texto de la anomalía más importante (para descripción en alerta)
        (ARRAY_AGG(
            motivo ORDER BY score_riesgo DESC, fecha DESC
        ))[1]                                       AS motivo_principal
    FROM v_anomalias_operativas
    WHERE
        fecha >= CURRENT_DATE - INTERVAL '7 days'
        AND severidad IN ('CRITICAL', 'WARNING')
    GROUP BY sucursal
),

-- ──────────────────────────────────────────────────────────
-- CTE 4: Generación de alertas con lógica de reglas de negocio
-- Cada UNION ALL es un tipo de alerta diferente.
-- La columna gravedad_orden (2=Rojo, 1=Amarillo) controla el ranking.
-- ──────────────────────────────────────────────────────────
alertas_base AS (

    -- ┌─────────────────────────────────────────────────────┐
    -- │ ALERTA 1 — ROJO: Ratio de gasto crítico (> 60%)    │
    -- │ La tienda está gastando más del 60% de sus ventas.  │
    -- │ Riesgo de insolvencia operativa inmediata.          │
    -- └─────────────────────────────────────────────────────┘
    SELECT
        t.supervisor,
        k.sucursal                                   AS tienda,
        t.modelo,
        2                                            AS gravedad_orden,  -- 2 = Rojo (más grave, aparece primero)
        'Rojo'                                       AS gravedad,
        '🔴 CRÍTICO: Ratio de gasto del '
            || k.ratio_gasto_mes || '% — Supera el umbral crítico del 60%. '
            || 'Gastos del mes: $' || TO_CHAR(k.gastos_mes, 'FM999,999,999') || '. '
            || 'Ventas del mes: $' || TO_CHAR(k.ventas_mes, 'FM999,999,999') || '.'
                                                     AS descripcion_problema
    FROM kpis_ultimo_mes k
    JOIN tiendas_filtradas t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(k.sucursal)
    WHERE k.ratio_gasto_mes > 60

    UNION ALL

    -- ┌─────────────────────────────────────────────────────┐
    -- │ ALERTA 2 — ROJO: Margen operativo negativo          │
    -- │ La tienda perdió dinero en el mes.                  │
    -- └─────────────────────────────────────────────────────┘
    SELECT
        t.supervisor,
        k.sucursal,
        t.modelo,
        2,
        'Rojo',
        '🔴 CRÍTICO: Margen operativo NEGATIVO del '
            || k.margen_mes || '%. '
            || 'La tienda operó con pérdida en el mes. '
            || 'Pérdida estimada: $' || TO_CHAR(ABS(k.ventas_mes - k.gastos_mes), 'FM999,999,999') || '.'
    FROM kpis_ultimo_mes k
    JOIN tiendas_filtradas t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(k.sucursal)
    WHERE k.margen_mes < 0

    UNION ALL

    -- ┌─────────────────────────────────────────────────────┐
    -- │ ALERTA 3 — ROJO: Anomalía crítica detectada         │
    -- │ v_anomalias_operativas reportó CRITICAL en 7 días.  │
    -- └─────────────────────────────────────────────────────┘
    SELECT
        t.supervisor,
        a.sucursal,
        t.modelo,
        2,
        'Rojo',
        '🔴 CRÍTICO: ' || a.total_anomalias || ' anomalía(s) operativa(s) detectada(s) en los últimos 7 días. '
            || 'Detalle: ' || COALESCE(a.motivo_principal, 'Ver sistema de alertas.')
    FROM anomalias_recientes a
    JOIN tiendas_filtradas t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(a.sucursal)
    WHERE a.max_score_riesgo = 100  -- Solo score_riesgo CRITICAL = 100

    UNION ALL

    -- ┌─────────────────────────────────────────────────────┐
    -- │ ALERTA 4 — AMARILLO: Ratio de gasto elevado         │
    -- │ Ratio entre 40% y 60%: zona de atención.            │
    -- └─────────────────────────────────────────────────────┘
    SELECT
        t.supervisor,
        k.sucursal,
        t.modelo,
        1,                                           -- 1 = Amarillo
        'Amarillo',
        '🟡 SENSIBLE: Ratio de gasto del '
            || k.ratio_gasto_mes || '% — Zona de atención (40%–60%). '
            || 'Requiere seguimiento semanal para evitar deterioro.'
    FROM kpis_ultimo_mes k
    JOIN tiendas_filtradas t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(k.sucursal)
    WHERE k.ratio_gasto_mes BETWEEN 40 AND 60

    UNION ALL

    -- ┌─────────────────────────────────────────────────────┐
    -- │ ALERTA 5 — AMARILLO: Alto volumen "Sin Clasificar"  │
    -- │ Más de 10 gastos sin categoría en el mes.           │
    -- │ Impacta visibilidad financiera del CFO.             │
    -- └─────────────────────────────────────────────────────┘
    SELECT
        t.supervisor,
        k.sucursal,
        t.modelo,
        1,
        'Amarillo',
        '🟡 SENSIBLE: ' || k.sin_clasificar_mes || ' gasto(s) SIN CLASIFICAR en el mes. '
            || 'Afecta la visibilidad del CFO. Solicitar al encargado que complete las descripciones.'
    FROM kpis_ultimo_mes k
    JOIN tiendas_filtradas t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(k.sucursal)
    WHERE k.sin_clasificar_mes > 10

    UNION ALL

    -- ┌─────────────────────────────────────────────────────┐
    -- │ ALERTA 6 — AMARILLO: Baja frecuencia operativa      │
    -- │ La tienda operó menos del 60% de los días del mes.  │
    -- │ Puede indicar cierres no reportados o problema      │
    -- │ de carga de datos por el supervisor.                │
    -- └─────────────────────────────────────────────────────┘
    SELECT
        t.supervisor,
        k.sucursal,
        t.modelo,
        1,
        'Amarillo',
        '🟡 SENSIBLE: Solo ' || k.dias_operados || ' días de datos registrados '
            || 'de ' || k.dias_mes || ' días del mes ('
            || ROUND(k.dias_operados::numeric / NULLIF(k.dias_mes, 0) * 100, 0) || '% de cobertura). '
            || 'Verificar si hay cierres sin registrar o problema con la carga.'
    FROM kpis_ultimo_mes k
    JOIN tiendas_filtradas t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(k.sucursal)
    WHERE (k.dias_operados::numeric / NULLIF(k.dias_mes, 0)) < 0.60

    UNION ALL

    -- ┌─────────────────────────────────────────────────────┐
    -- │ ALERTA 7 — AMARILLO: Anomalía Warning activa        │
    -- │ Deterioro operativo detectado (no llegó a CRITICAL) │
    -- └─────────────────────────────────────────────────────┘
    SELECT
        t.supervisor,
        a.sucursal,
        t.modelo,
        1,
        'Amarillo',
        '🟡 SENSIBLE: Deterioro operativo detectado — '
            || COALESCE(a.motivo_principal, 'Ver sistema de anomalías para detalle.')
    FROM anomalias_recientes a
    JOIN tiendas_filtradas t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(a.sucursal)
    WHERE a.max_score_riesgo = 50   -- score_riesgo WARNING = 50
),

-- ──────────────────────────────────────────────────────────
-- CTE 5: Aplicar ROW_NUMBER para limitar a 3 alertas por tienda
-- Ordenar: primero Rojo (gravedad_orden=2), luego Amarillo (gravedad_orden=1)
-- Dentro del mismo color, orden de inserción (no determinístico pero estable)
-- ──────────────────────────────────────────────────────────
alertas_rankeadas AS (
    SELECT
        supervisor,
        tienda,
        modelo,
        gravedad_orden,
        gravedad,
        descripcion_problema,
        ROW_NUMBER() OVER (
            PARTITION BY tienda
            ORDER BY gravedad_orden DESC   -- Rojo primero (2 > 1)
        ) AS nro_observacion
    FROM alertas_base
)

-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
-- RESULTADO FINAL: Formato listo para Metabase / Excel
-- Una fila por alerta, máximo 3 por tienda.
-- Ordenado por: Supervisor → Gravedad (Rojo primero) → Tienda
-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
SELECT
    -- Columna de Supervisor (quien recibe el reporte)
    COALESCE(supervisor, 'SIN SUPERVISOR')           AS supervisor,

    -- Datos de la tienda
    tienda,
    modelo,

    -- Número correlativo de alerta (1, 2 o 3 por tienda)
    -- Esto es lo que garantiza matemáticamente el límite de 3
    nro_observacion                                  AS nro_observacion,

    -- Gravedad con emoji para impacto visual inmediato en Excel/Metabase
    gravedad,

    -- Descripción del problema (texto completo para el supervisor)
    descripcion_problema

FROM alertas_rankeadas

WHERE
    -- ▼ LÍMITE ESTRICTO: máximo 3 observaciones por tienda ▼
    nro_observacion <= 3

ORDER BY
    supervisor           ASC,    -- Agrupar por supervisor (para Excel con filtros)
    tienda               ASC,    -- Dentro del supervisor, por tienda
    nro_observacion      ASC;    -- Rojo primero (ya ordenado por gravedad_orden en CTE 5)

COMMENT ON VIEW v_alertas_supervisor IS
'REPORTE OPERATIVO — Alertas críticas y sensibles para supervisores de tiendas PROPIA y COFO. '
'Excluye franquicias. Máximo 3 alertas por tienda (ROW_NUMBER PARTITION BY tienda). '
'Gravedad Rojo (ratio>60%, margen<0%, anomalía CRITICAL) aparece antes que Amarillo. '
'Diseñada para exportar a Excel o mostrar en tabla Metabase con conditional formatting: '
'  gravedad = Rojo   → fondo rojo  (#FFD7D7) '
'  gravedad = Amarillo → fondo amarillo (#FFFACD) '
'Actualización automática: depende de v_kpis_diarios y v_anomalias_operativas (datos en tiempo real).';


-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
-- QUERY PARA TARJETA METABASE — Con filtro por supervisor
-- Pegar en Native Query para el dashboard del supervisor
-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
-- INSTRUCCIONES DE CONFIGURACIÓN EN METABASE:
--   1. Nueva pregunta → Native Query → pega este SQL.
--   2. Variables:
--      - "supervisor": Tipo = Text → Opcional = SÍ
--        (si está vacío, muestra TODOS los supervisores)
--   3. Visualización → Table.
--   4. En Formatting → Conditional Formatting:
--      - Regla 1: columna "gravedad" = "Rojo"   → Color de celda: #FFD7D7
--      - Regla 2: columna "gravedad" = "Amarillo"→ Color de celda: #FFF9C4
--   5. En "Table Options" → activar "Freeze first N columns" = 2
--      (para que supervisor y tienda queden fijos al hacer scroll).
--   6. Exportar a Excel: botón "Download" → .xlsx en el dashboard.
-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
SELECT
    supervisor                                       AS "Supervisor",
    tienda                                           AS "Tienda",
    modelo                                           AS "Modelo",
    nro_observacion                                  AS "N° Observación",
    gravedad                                         AS "Gravedad",
    descripcion_problema                             AS "Descripción del Problema"

FROM v_alertas_supervisor

WHERE 1=1
  -- Filtro opcional: solo las alertas del supervisor logueado
  [[AND LOWER(supervisor) ILIKE LOWER('%' || {{supervisor}} || '%')]]

ORDER BY
    supervisor,
    tienda,
    nro_observacion;


-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
-- QUERY DE VERIFICACIÓN — Control de calidad post-deploy
-- Ejecutar después de crear la vista para verificar que ninguna
-- tienda tenga más de 3 filas (invariante matemática).
-- ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
-- Si esta query devuelve CERO filas, el deploy fue exitoso.
-- Si devuelve alguna fila, hay un bug en el ROW_NUMBER.
SELECT
    tienda,
    COUNT(*) AS total_alertas,
    'ERROR: más de 3 alertas por tienda' AS mensaje_error
FROM v_alertas_supervisor
GROUP BY tienda
HAVING COUNT(*) > 3;

-- También verificar que solo existen modelos PROPIA y COFO:
SELECT DISTINCT modelo FROM v_alertas_supervisor ORDER BY modelo;
