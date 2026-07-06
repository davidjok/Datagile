-- ============================================================
-- Vista: v_auditoria_nominas
-- Capa Forense — Auditoría de nóminas por colaborador/mes
-- ============================================================
-- Propósito: Detectar inconsistencias salariales y pagos
--   irregulares (exceso de pagos semanales, montos atípicos)
--   agrupando los gastos de RRHH por sucursal, colaborador y mes.
--
-- Estructura real de gastos.descripcion (datos reales 2026):
--   Formato A (genérico): "Motiviernes"
--   Formato B (con observaciones): "Franquero (Observaciones: PAGO DIARIO DE SANTIAGO CACERES)"
--   Formato C (apellido-nombre): "LANDAETA, ANNA (Observaciones: Moty a Santi y Jaz)"
--   Formato D (apellido-nombre limpio): "lescano, camila (Observaciones: moty friday camila)"
--
-- Lógica de extracción:
--   1. Si la descripcion tiene "(Observaciones: ...)", extraer el texto
--      que está dentro de los paréntesis después de "Observaciones: ".
--   2. Si comienza con "Apellido, Nombre", usar ese segmento.
--   3. Fallback: descripcion completa (categoría genérica como "Motiviernes").
--
-- PREREQUISITO: Tabla gastos con tipo_gasto, tipo_gasto_auto, descripcion.
-- ============================================================

DROP VIEW IF EXISTS v_auditoria_nominas CASCADE;
CREATE OR REPLACE VIEW v_auditoria_nominas AS
WITH gastos_rrhh AS (
    SELECT
        g.id,
        g.fecha::date                               AS fecha,
        g.sucursal,
        g.descripcion,
        g.monto,
        g.tipo_gasto,
        g.grupo_gasto,
        g.tipo_gasto_auto,

        -- Extracción del nombre del colaborador:
        -- Prioridad 1: contenido de "(Observaciones: ...)"
        -- Prioridad 2: "Apellido, Nombre" al inicio (si tiene coma antes del espacio)
        -- Fallback   : texto completo de descripcion (categorías genéricas)
        -- Normalización: REGEXP_REPLACE remueve espacios múltiples y saltos de línea intermedios.
        REGEXP_REPLACE(
            TRIM(
                CASE
                    -- Formato B/C/D: tiene "(Observaciones: TEXTO)"
                    -- Extraer el TEXTO de dentro de los paréntesis
                    WHEN descripcion LIKE '%(Observaciones:%'
                        THEN TRIM(
                            SPLIT_PART(
                                SPLIT_PART(descripcion, 'Observaciones:', 2),
                                ')', 1
                            )
                        )

                    -- Formato C apellido-nombre: "APELLIDO, NOMBRE"
                    -- Si la descripcion tiene coma Y no tiene paréntesis → es un nombre
                    WHEN descripcion LIKE '%,%' AND descripcion NOT LIKE '%(%)%'
                        THEN descripcion

                    -- Fallback: texto completo (para genéricos como "Motiviernes")
                    ELSE descripcion
                END
            ),
            '\s+', ' ', 'g'
        )                                           AS colaborador_raw,

        DATE_TRUNC('month', g.fecha::date)::date   AS mes

    FROM gastos g
    WHERE
        -- Filtro amplio para capturar todas las variantes de nómina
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
        -- Normalizar a mayúsculas para agrupar sin duplicados por capitalización
        UPPER(TRIM(colaborador_raw))                AS colaborador,
        mes,
        SUM(monto)                                  AS monto_total_pagado,
        COUNT(id)                                   AS cantidad_pagos_al_mes,
        -- NULLIF es obligatorio para evitar división por cero
        ROUND((SUM(monto) / NULLIF(COUNT(id), 0))::numeric, 2) AS monto_promedio_por_pago,
        MIN(fecha)                                  AS primer_pago_del_mes,
        MAX(fecha)                                  AS ultimo_pago_del_mes,
        MAX(fecha) - MIN(fecha)                     AS dias_entre_pagos,

        -- Flag: > 4 pagos al mes → posibles jornadas semanales irregulares
        (COUNT(id) > 4)                             AS alerta_pagos_frecuentes,

        -- Varianza entre el pago mayor y el menor del mes
        ROUND((MAX(monto) - MIN(monto))::numeric, 2)           AS varianza_monto_mes

    FROM gastos_rrhh
    GROUP BY sucursal, UPPER(TRIM(colaborador_raw)), mes
)
SELECT
    n.*,
    t.supervisor,
    t.modelo,
    t.provincia,

    -- Semáforo de alerta de nómina:
    --   ROJO    : > 4 pagos/mes (detecta pagos semanales no autorizados)
    --   AMARILLO: varianza entre pagos > 20% del promedio (detecta inconsistencias)
    --   VERDE   : pago normal (≤ 4 por mes, baja varianza)
    CASE
        WHEN n.alerta_pagos_frecuentes
            THEN 'ROJO'
        WHEN n.monto_promedio_por_pago > 0
             AND (n.varianza_monto_mes / NULLIF(n.monto_promedio_por_pago, 0)) > 0.20
            THEN 'AMARILLO'
        ELSE 'VERDE'
    END                                             AS semaforo_nomina

FROM nominas_agrupadas n
LEFT JOIN (
    -- Deduplicar tiendas (misma lógica que otras vistas de la plataforma)
    SELECT DISTINCT ON (normalize_store_name(nombre_datalive))
        modelo,
        supervisor,
        provincia,
        nombre_datalive
    FROM tiendas
    ORDER BY normalize_store_name(nombre_datalive),
             CASE WHEN id_tienda LIKE 'AUTO-%' THEN 1 ELSE 0 END ASC,
             id_tienda DESC
) t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(n.sucursal);

COMMENT ON VIEW v_auditoria_nominas IS
'CAPA FORENSE — Auditoría de nóminas por (sucursal, colaborador, mes). '
'Detecta: alerta_pagos_frecuentes=TRUE si >4 pagos/mes (jornadas semanales irregulares). '
'semaforo_nomina: ROJO=pagos frecuentes, AMARILLO=varianza monto >20%, VERDE=normal. '
'colaborador extraído de gastos.descripcion usando lógica multi-patrón con REGEXP_REPLACE '
'para eliminar múltiples espacios y evitar evasión de duplicados.';
