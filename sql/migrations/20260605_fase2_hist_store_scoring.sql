-- ============================================================
-- 20260605_fase2_hist_store_scoring.sql
-- Tabla de historial diario de scores por sucursal
-- Requerida por v_store_scoring_v2 para cálculo de momentum
-- ============================================================

CREATE TABLE IF NOT EXISTS hist_store_scoring (
    fecha         DATE         NOT NULL,
    sucursal      TEXT         NOT NULL,
    health_score  NUMERIC(5,2),
    status        TEXT,
    avg_ratio     NUMERIC(5,2),
    risk_index    NUMERIC(5,2),
    dias_rojo_7d  INTEGER DEFAULT 0,
    created_at    TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (fecha, sucursal)
);

COMMENT ON TABLE hist_store_scoring IS
'Snapshot diario del scoring operativo por sucursal. '
'Se llena automáticamente vía run_daily_pipeline.sh (ver instrucciones abajo). '
'Sin historial aquí, v_store_scoring_v2 no puede calcular score_delta_7d ni momentum. '
'Retención recomendada: 365 días (limpiar con DELETE WHERE fecha < CURRENT_DATE - 365).';

-- ── Índices ───────────────────────────────────────────────────
CREATE INDEX IF NOT EXISTS idx_hist_score_sucursal_fecha
    ON hist_store_scoring(sucursal, fecha DESC);

CREATE INDEX IF NOT EXISTS idx_hist_score_fecha
    ON hist_store_scoring(fecha DESC);

-- ── Inserción inicial desde v_store_scoring (datos históricos de hoy) ────────
-- Esto backfill el snapshot de hoy para arrancar el historial
INSERT INTO hist_store_scoring (fecha, sucursal, health_score, status, avg_ratio, risk_index)
SELECT
    CURRENT_DATE,
    sucursal,
    health_score,
    status,
    ratio_7d,
    risk_index_7d
FROM v_store_scoring
ON CONFLICT (fecha, sucursal) DO UPDATE SET
    health_score = EXCLUDED.health_score,
    status       = EXCLUDED.status,
    avg_ratio    = EXCLUDED.avg_ratio,
    risk_index   = EXCLUDED.risk_index;

DO $$ BEGIN
    RAISE NOTICE '✓ Tabla hist_store_scoring creada en producción';
    RAISE NOTICE '  Snapshot inicial de hoy insertado desde v_store_scoring';
    RAISE NOTICE '';
    RAISE NOTICE '  IMPORTANTE: agregar a run_daily_pipeline.sh (después de validar vistas):';
    RAISE NOTICE '  INSERT INTO hist_store_scoring (fecha, sucursal, health_score, status, avg_ratio, risk_index)';
    RAISE NOTICE '  SELECT CURRENT_DATE, sucursal, health_score, status, ratio_7d, risk_index_7d';
    RAISE NOTICE '  FROM v_store_scoring';
    RAISE NOTICE '  ON CONFLICT (fecha, sucursal) DO UPDATE SET health_score=EXCLUDED.health_score, ...;';
END $$;
