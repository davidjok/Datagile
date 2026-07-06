-- ============================================================
-- 03_validate_views.sql
-- Suite de validación automatizada — AuditFlow v2.0
-- 15 assertions cubriendo los 5 patrones de fraude embebidos
--
-- Cada assertion devuelve: test_name | resultado | detalle
-- Resultado: PASS | FAIL
-- Un FAIL significa que la vista NO detectó el patrón que debía detectar.
-- ============================================================

\echo '══════════════════════════════════════════════════════════'
\echo ' AuditFlow v2.0 — Suite de Validación de Detección'
\echo '══════════════════════════════════════════════════════════'

-- ──────────────────────────────────────────────────────────────
-- BLOQUE 1: v_reconciliacion_caja — Patrón [F1]
-- TIENDA_NORTE debe tener brecha ~9% (CRÍTICO)
-- ──────────────────────────────────────────────────────────────
\echo ''
\echo '--- BLOQUE 1: Reconciliación POS vs IVA ---'

SELECT
    'T01_brecha_critica_norte' AS test,
    CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END AS resultado,
    'v_reconciliacion_caja debe marcar TIENDA NORTE como CRÍTICO por brecha > 5%%' AS descripcion,
    COUNT(*) AS registros_detectados
FROM v_reconciliacion_caja
WHERE normalize_store_name(sucursal) = 'tiendan orte'   -- normalizado
  AND flag_brecha = 'CRÍTICO';

SELECT
    'T02_brecha_valor_correcto' AS test,
    CASE WHEN MAX(brecha_pct) BETWEEN 5 AND 15 THEN 'PASS' ELSE 'FAIL' END AS resultado,
    'Brecha de TIENDA NORTE debe estar entre 5%% y 15%%' AS descripcion,
    ROUND(MAX(brecha_pct)::numeric, 2) AS brecha_max_detectada
FROM v_reconciliacion_caja
WHERE normalize_store_name(sucursal) = normalize_store_name('TIENDA NORTE');

SELECT
    'T03_otras_tiendas_normal' AS test,
    CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END AS resultado,
    'TIENDA SUR y TIENDA CENTRO NO deben ser marcadas como CRÍTICO' AS descripcion,
    COUNT(*) AS tiendas_criticas_erroneas
FROM v_reconciliacion_caja
WHERE normalize_store_name(sucursal) IN (
        normalize_store_name('TIENDA SUR'),
        normalize_store_name('TIENDA CENTRO')
      )
  AND flag_brecha = 'CRÍTICO';

SELECT
    'T04_exposicion_acumulada_positiva' AS test,
    CASE WHEN SUM(brecha_caja) > 0 THEN 'PASS' ELSE 'FAIL' END AS resultado,
    'La exposición acumulada de TIENDA NORTE debe ser positiva (dinero no facturado)' AS descripcion,
    ROUND(SUM(brecha_caja)::numeric, 2) AS exposicion_total_ars
FROM v_reconciliacion_caja
WHERE normalize_store_name(sucursal) = normalize_store_name('TIENDA NORTE');

-- ──────────────────────────────────────────────────────────────
-- BLOQUE 2: v_auditoria_nominas_v2 — Patrón [F2]
-- FANTASMA JUAN debe aparecer como GHOST en TIENDA_NORTE
-- ──────────────────────────────────────────────────────────────
\echo ''
\echo '--- BLOQUE 2: Auditoría de Nóminas (Ghost Employees) ---'

SELECT
    'T05_ghost_detectado' AS test,
    CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END AS resultado,
    'FANTASMA JUAN debe ser detectado como ghost employee' AS descripcion,
    COUNT(*) AS meses_detectados
FROM v_auditoria_nominas_v2
WHERE colaborador ILIKE '%FANTASMA%'
  AND es_ghost_employee = TRUE;

SELECT
    'T06_ghost_semaforo_correcto' AS test,
    CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END AS resultado,
    'semaforo_nomina de FANTASMA JUAN debe ser GHOST' AS descripcion,
    COUNT(*) AS registros
FROM v_auditoria_nominas_v2
WHERE colaborador ILIKE '%FANTASMA%'
  AND semaforo_nomina = 'GHOST';

SELECT
    'T07_empleados_reales_no_ghost' AS test,
    CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END AS resultado,
    'GARCIA MARIO no debe ser marcado como ghost (está en dim_colaboradores)' AS descripcion,
    COUNT(*) AS falsos_positivos
FROM v_auditoria_nominas_v2
WHERE colaborador ILIKE '%GARCIA, MARIO%'
  AND es_ghost_employee = TRUE;

-- ──────────────────────────────────────────────────────────────
-- BLOQUE 3: v_auditoria_proveedores — Patrón [F3]
-- DISTRIBUIDORA OMEGA debe mostrar drift > 8% en mayo
-- ──────────────────────────────────────────────────────────────
\echo ''
\echo '--- BLOQUE 3: Auditoría de Proveedores (Drift de Precios) ---'

SELECT
    'T08_omega_drift_detectado' AS test,
    CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END AS resultado,
    'DISTRIBUIDORA OMEGA debe aparecer con WARNING_DRIFT en mayo' AS descripcion,
    COUNT(*) AS meses_con_drift
FROM v_auditoria_proveedores
WHERE razon_social ILIKE '%OMEGA%'
  AND flag_proveedor IN ('WARNING_DRIFT', 'DRIFT_AISLADO')
  AND mes = '2026-05-01';

SELECT
    'T09_omega_drift_pct_correcto' AS test,
    CASE WHEN MAX(drift_pct) > 8 THEN 'PASS' ELSE 'FAIL' END AS resultado,
    'Drift de OMEGA en mayo debe ser > 8%% (real: ~14%%)' AS descripcion,
    ROUND(MAX(drift_pct)::numeric, 2) AS drift_pct_detectado
FROM v_auditoria_proveedores
WHERE razon_social ILIKE '%OMEGA%'
  AND mes = '2026-05-01';

-- ──────────────────────────────────────────────────────────────
-- BLOQUE 4: v_triangulacion_merma — Patrón [F4]
-- TIENDA_CENTRO debe mostrar gap en EMPANADA DE CARNE
-- ──────────────────────────────────────────────────────────────
\echo ''
\echo '--- BLOQUE 4: Triangulación de Merma (Gap de Stock) ---'

SELECT
    'T10_gap_centro_detectado' AS test,
    CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END AS resultado,
    'TIENDA CENTRO debe tener gap en EMPANADA DE CARNE' AS descripcion,
    COUNT(*) AS productos_con_gap
FROM v_triangulacion_merma
WHERE normalize_store_name(sucursal) = normalize_store_name('TIENDA CENTRO')
  AND producto = 'EMPANADA DE CARNE'
  AND gap_unidades > 0;

SELECT
    'T11_gap_pct_flag_warning' AS test,
    CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END AS resultado,
    'El gap de TIENDA CENTRO debe ser WARNING o CRÍTICO (> 5%%)' AS descripcion,
    COUNT(*) AS gaps_flaggeados
FROM v_triangulacion_merma
WHERE normalize_store_name(sucursal) = normalize_store_name('TIENDA CENTRO')
  AND flag_gap IN ('WARNING', 'CRÍTICO');

SELECT
    'T12_gap_valor_monetario' AS test,
    CASE WHEN SUM(gap_valor_costo) > 0 THEN 'PASS' ELSE 'FAIL' END AS resultado,
    'El gap debe tener valor monetario positivo en costo' AS descripcion,
    ROUND(SUM(gap_valor_costo)::numeric, 2) AS valor_gap_ars
FROM v_triangulacion_merma
WHERE normalize_store_name(sucursal) = normalize_store_name('TIENDA CENTRO')
  AND gap_unidades > 0;

-- ──────────────────────────────────────────────────────────────
-- BLOQUE 5: v_store_scoring_v2 — Patrón [F5]
-- TIENDA_SUR debe estar DETERIORANDO con alerta mensual activa
-- ──────────────────────────────────────────────────────────────
\echo ''
\echo '--- BLOQUE 5: Store Scoring v2 (Momentum Temporal) ---'

SELECT
    'T13_sur_deteriorando' AS test,
    CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END AS resultado,
    'TIENDA SUR debe tener momentum = DETERIORANDO' AS descripcion,
    COUNT(*) AS tiendas_detectadas
FROM v_store_scoring_v2
WHERE normalize_store_name(sucursal) = normalize_store_name('TIENDA SUR')
  AND momentum = 'DETERIORANDO';

SELECT
    'T14_alerta_deterioro_mensual' AS test,
    CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END AS resultado,
    'TIENDA SUR debe tener alerta_deterioro_mensual = TRUE (cayó > 15pts en 28 días)' AS descripcion,
    COUNT(*) AS alertas_activas
FROM v_store_scoring_v2
WHERE normalize_store_name(sucursal) = normalize_store_name('TIENDA SUR')
  AND alerta_deterioro_mensual = TRUE;

-- ──────────────────────────────────────────────────────────────
-- BLOQUE 6: v_ebitda_operativo — Integridad del modelo CFO
-- ──────────────────────────────────────────────────────────────
\echo ''
\echo '--- BLOQUE 6: EBITDA Operativo (Integridad del Modelo CFO) ---'

SELECT
    'T15_ebitda_estructura_valida' AS test,
    CASE WHEN COUNT(*) = 3 THEN 'PASS' ELSE 'FAIL' END AS resultado,
    'Deben aparecer las 3 tiendas en v_ebitda_operativo' AS descripcion,
    COUNT(DISTINCT sucursal) AS tiendas_en_ebitda
FROM v_ebitda_operativo;

-- ──────────────────────────────────────────────────────────────
-- RESUMEN FINAL
-- ──────────────────────────────────────────────────────────────
\echo ''
\echo '══════════════════════════════════════════════════════════'
\echo ' RESUMEN FINAL'
\echo '══════════════════════════════════════════════════════════'

WITH resultados AS (
    -- T01
    SELECT 'T01_brecha_critica_norte' AS test,
           CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END AS resultado
    FROM v_reconciliacion_caja
    WHERE normalize_store_name(sucursal) = normalize_store_name('TIENDA NORTE') AND flag_brecha = 'CRÍTICO'
    UNION ALL
    -- T02
    SELECT 'T02_brecha_valor_correcto',
           CASE WHEN MAX(brecha_pct) BETWEEN 5 AND 15 THEN 'PASS' ELSE 'FAIL' END
    FROM v_reconciliacion_caja WHERE normalize_store_name(sucursal) = normalize_store_name('TIENDA NORTE')
    UNION ALL
    -- T03
    SELECT 'T03_otras_tiendas_normal',
           CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
    FROM v_reconciliacion_caja
    WHERE normalize_store_name(sucursal) IN (normalize_store_name('TIENDA SUR'), normalize_store_name('TIENDA CENTRO'))
      AND flag_brecha = 'CRÍTICO'
    UNION ALL
    -- T04
    SELECT 'T04_exposicion_acumulada', CASE WHEN SUM(brecha_caja) > 0 THEN 'PASS' ELSE 'FAIL' END
    FROM v_reconciliacion_caja WHERE normalize_store_name(sucursal) = normalize_store_name('TIENDA NORTE')
    UNION ALL
    -- T05
    SELECT 'T05_ghost_detectado', CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END
    FROM v_auditoria_nominas_v2 WHERE colaborador ILIKE '%FANTASMA%' AND es_ghost_employee = TRUE
    UNION ALL
    -- T06
    SELECT 'T06_ghost_semaforo', CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END
    FROM v_auditoria_nominas_v2 WHERE colaborador ILIKE '%FANTASMA%' AND semaforo_nomina = 'GHOST'
    UNION ALL
    -- T07
    SELECT 'T07_no_falsos_positivos_ghost', CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
    FROM v_auditoria_nominas_v2 WHERE colaborador ILIKE '%GARCIA, MARIO%' AND es_ghost_employee = TRUE
    UNION ALL
    -- T08
    SELECT 'T08_omega_drift_detectado', CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END
    FROM v_auditoria_proveedores WHERE razon_social ILIKE '%OMEGA%' AND flag_proveedor IN ('WARNING_DRIFT','DRIFT_AISLADO') AND mes = '2026-05-01'
    UNION ALL
    -- T09
    SELECT 'T09_omega_drift_pct', CASE WHEN MAX(drift_pct) > 8 THEN 'PASS' ELSE 'FAIL' END
    FROM v_auditoria_proveedores WHERE razon_social ILIKE '%OMEGA%' AND mes = '2026-05-01'
    UNION ALL
    -- T10
    SELECT 'T10_gap_centro_detectado', CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END
    FROM v_triangulacion_merma WHERE normalize_store_name(sucursal) = normalize_store_name('TIENDA CENTRO') AND gap_unidades > 0
    UNION ALL
    -- T11
    SELECT 'T11_gap_pct_flag', CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END
    FROM v_triangulacion_merma WHERE normalize_store_name(sucursal) = normalize_store_name('TIENDA CENTRO') AND flag_gap IN ('WARNING','CRÍTICO')
    UNION ALL
    -- T12
    SELECT 'T12_gap_monetario', CASE WHEN SUM(gap_valor_costo) > 0 THEN 'PASS' ELSE 'FAIL' END
    FROM v_triangulacion_merma WHERE normalize_store_name(sucursal) = normalize_store_name('TIENDA CENTRO') AND gap_unidades > 0
    UNION ALL
    -- T13
    SELECT 'T13_sur_deteriorando', CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END
    FROM v_store_scoring_v2 WHERE normalize_store_name(sucursal) = normalize_store_name('TIENDA SUR') AND momentum = 'DETERIORANDO'
    UNION ALL
    -- T14
    SELECT 'T14_alerta_mensual', CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END
    FROM v_store_scoring_v2 WHERE normalize_store_name(sucursal) = normalize_store_name('TIENDA SUR') AND alerta_deterioro_mensual = TRUE
    UNION ALL
    -- T15
    SELECT 'T15_ebitda_3_tiendas', CASE WHEN COUNT(DISTINCT sucursal) = 3 THEN 'PASS' ELSE 'FAIL' END
    FROM v_ebitda_operativo
)
SELECT
    test,
    resultado,
    CASE resultado WHEN 'PASS' THEN '✓' ELSE '✗' END AS icono
FROM resultados
ORDER BY test;

SELECT
    COUNT(*) FILTER (WHERE resultado = 'PASS') AS tests_pasados,
    COUNT(*) FILTER (WHERE resultado = 'FAIL') AS tests_fallados,
    COUNT(*)                                   AS total_tests,
    CASE WHEN COUNT(*) FILTER (WHERE resultado = 'FAIL') = 0
         THEN '✓ SUITE COMPLETA — LISTO PARA PRODUCCIÓN'
         ELSE '✗ HAY FALLOS — REVISAR VISTAS ANTES DE MIGRAR'
    END AS veredicto
FROM (
    SELECT 'T01' AS t, CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END AS resultado FROM v_reconciliacion_caja WHERE normalize_store_name(sucursal) = normalize_store_name('TIENDA NORTE') AND flag_brecha = 'CRÍTICO'
    UNION ALL SELECT 'T05', CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END FROM v_auditoria_nominas_v2 WHERE colaborador ILIKE '%FANTASMA%' AND es_ghost_employee = TRUE
    UNION ALL SELECT 'T08', CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END FROM v_auditoria_proveedores WHERE razon_social ILIKE '%OMEGA%' AND flag_proveedor IN ('WARNING_DRIFT','DRIFT_AISLADO') AND mes = '2026-05-01'
    UNION ALL SELECT 'T10', CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END FROM v_triangulacion_merma WHERE normalize_store_name(sucursal) = normalize_store_name('TIENDA CENTRO') AND gap_unidades > 0
    UNION ALL SELECT 'T13', CASE WHEN COUNT(*) > 0 THEN 'PASS' ELSE 'FAIL' END FROM v_store_scoring_v2 WHERE normalize_store_name(sucursal) = normalize_store_name('TIENDA SUR') AND momentum = 'DETERIORANDO'
) sub;
