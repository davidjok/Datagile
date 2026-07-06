-- ============================================================
-- 20260605_fase2_dim_colaboradores.sql
-- Tabla maestra de colaboradores con benchmark salarial
-- Base para detección de ghost employees y wage inflation
-- en v_auditoria_nominas_v2
-- ============================================================

CREATE TABLE IF NOT EXISTS dim_colaboradores (
    nombre_normalizado  TEXT PRIMARY KEY,
    -- Nombre en UPPER(TRIM()) exactamente como aparece en gastos.descripcion
    -- Ejemplos: 'GARCIA, MARIO', 'PEREZ, ANA', 'FRANQUERO TURNO MAÑANA'
    sucursal_principal  TEXT,
    rol                 TEXT,
    -- Roles válidos: FRANQUERO | ENCARGADO | CAJERA | JORNAL | LIMPIEZA | ADMINISTRATIVO
    salario_aprobado    NUMERIC(12,2),
    -- Referencia: monto mensual aprobado por RRHH
    salario_min         NUMERIC(12,2),
    -- Mínimo aceptable (por debajo: posible error de carga)
    salario_max         NUMERIC(12,2),
    -- Máximo aceptable (por encima × 1.15: wage inflation alert)
    activo              BOOLEAN DEFAULT TRUE,
    fecha_alta          DATE DEFAULT CURRENT_DATE,
    updated_at          TIMESTAMPTZ DEFAULT NOW()
);

COMMENT ON TABLE dim_colaboradores IS
'Tabla maestra de colaboradores con benchmark salarial. '
'nombre_normalizado: UPPER(TRIM()) del nombre tal como aparece en gastos.descripcion. '
'Crítico: si un colaborador no está aquí y cobra en gastos → GHOST EMPLOYEE en v_auditoria_nominas_v2. '
'salario_max × 1.15 es el umbral de WAGE_INFLATION. '
'Poblar manualmente desde RRHH o desde la vista v_auditoria_nominas (colaboradores actuales).';

COMMENT ON COLUMN dim_colaboradores.nombre_normalizado IS
'Debe coincidir EXACTAMENTE con UPPER(TRIM(colaborador_raw)) de v_auditoria_nominas. '
'Verificar con: SELECT DISTINCT UPPER(TRIM(colaborador)) FROM v_auditoria_nominas ORDER BY 1;';

-- ── Índices ───────────────────────────────────────────────────
CREATE INDEX IF NOT EXISTS idx_dim_colab_sucursal ON dim_colaboradores(sucursal_principal);
CREATE INDEX IF NOT EXISTS idx_dim_colab_rol      ON dim_colaboradores(rol);
CREATE INDEX IF NOT EXISTS idx_dim_colab_activo   ON dim_colaboradores(activo) WHERE activo = TRUE;

-- ── Trigger: actualizar updated_at automáticamente ────────────
CREATE OR REPLACE FUNCTION update_dim_colaboradores_ts()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_dim_colab_updated_at ON dim_colaboradores;
CREATE TRIGGER trg_dim_colab_updated_at
    BEFORE UPDATE ON dim_colaboradores
    FOR EACH ROW EXECUTE FUNCTION update_dim_colaboradores_ts();

DO $$ BEGIN
    RAISE NOTICE '✓ Tabla dim_colaboradores creada en producción';
    RAISE NOTICE '  Poblar con: SELECT DISTINCT UPPER(TRIM(colaborador)) FROM v_auditoria_nominas ORDER BY 1;';
    RAISE NOTICE '  Luego agregar salario_aprobado, salario_min, salario_max para cada uno.';
END $$;
