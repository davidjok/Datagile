---
name: migration_planning
description: Planificar y redactar migraciones de schema PostgreSQL para AuditFlow. Genera DDL atómico, evalúa riesgos, propone estrategia de rollback y documenta el cambio en DATA_MODEL.md.
---

# Skill: Migration Planning

## Objetivo
Planificar y redactar una migración de schema PostgreSQL de forma segura, atómica y documentada.

## Inputs Requeridos
- Descripción del cambio deseado
- Tablas afectadas
- ¿Hay datos existentes que migrar?

## Evaluación de Riesgo

### Riesgo Bajo (ejecutar directamente)
- `ADD COLUMN` nullable
- `CREATE INDEX CONCURRENTLY`
- `CREATE VIEW` o `CREATE MATERIALIZED VIEW`
- `CREATE TABLE` nueva

### Riesgo Medio (probar en SQLite primero / pedir confirmación)
- `ADD COLUMN NOT NULL` con DEFAULT
- `ALTER COLUMN TYPE` compatible (TEXT → TEXT)
- `CREATE UNIQUE INDEX`

### Riesgo Alto (pedir confirmación explícita del humano)
- `DROP TABLE` o `DROP VIEW`
- `ALTER COLUMN TYPE` incompatible
- `UPDATE` masivo de datos
- Cualquier cambio en tablas con UNIQUE constraints activos

## Template de Migración

```sql
-- ============================================================
-- Migración: [Descripción clara en una línea]
-- Archivo: sql/migrations/YYYYMMDD_descripcion_snake_case.sql
-- Fecha: YYYY-MM-DD
-- Riesgo: [Bajo / Medio / Alto]
-- Tablas afectadas: [lista]
-- Reversible: [Sí / No / Parcialmente]
-- ============================================================

BEGIN;

-- [DDL del cambio]

-- Verificación post-migración:
SELECT COUNT(*) FROM tabla_afectada;
-- Resultado esperado: [descripción]

COMMIT;

-- Para revertir (si es reversible):
-- BEGIN;
-- [DDL de rollback]
-- COMMIT;
```

## Checklist Pre-Migración

- [ ] Leer DATA_MODEL.md para entender el estado actual
- [ ] Verificar que la tabla/columna target existe: `\dt` + `\d tabla`
- [ ] Estimar tiempo: ¿cuántas filas tiene la tabla?
  ```sql
  SELECT COUNT(*) FROM tabla_afectada;
  ```
- [ ] Si hay UNIQUE constraint: verificar que los datos cumplen antes de agregar
  ```sql
  -- Verificar duplicados antes de agregar UNIQUE
  SELECT col, COUNT(*) FROM tabla GROUP BY col HAVING COUNT(*) > 1;
  ```
- [ ] Si es `ADD COLUMN NOT NULL`: ¿qué valor tienen las filas existentes?
- [ ] Comunicar al humano si el riesgo es Medio o Alto

## Restricciones AuditFlow

### NO modificar sin migración explícita
- `ventas` — tabla crítica, tiene UNIQUE(fecha, sucursal, cod_caja)
- `gastos` — tiene UNIQUE(fecha, sucursal, descripcion, monto)
- `dim_fechas` — calendario; regenerar con fix_db_fechas.py si se toca

### Casos especiales
- Para cambiar el tipo de `decomisos.fecha` o `ingresos_mercaderia.fecha` de TEXT a DATE:
  ```sql
  -- Requiere transformación de datos: DDMMYYYY → DATE
  -- Patrón: TO_DATE(fecha, 'DDMMYYYY')
  -- Verificar que todos los valores son 8 dígitos válidos antes
  SELECT fecha FROM decomisos WHERE fecha !~ '^\d{8}$';
  ```

- Para `v_ventas_tiendas` y `v_metabase_rentabilidad`:
  ```sql
  -- Siempre recrear en el mismo bloque
  DROP VIEW IF EXISTS v_metabase_rentabilidad;
  DROP VIEW IF EXISTS v_ventas_tiendas;
  CREATE OR REPLACE VIEW v_ventas_tiendas AS ...;
  CREATE OR REPLACE VIEW v_metabase_rentabilidad AS ...;
  ```

## Output de la Migración

```markdown
## Plan de Migración: [Nombre]

**Riesgo:** Bajo / Medio / Alto
**Tiempo estimado de ejecución:** < 1s / 5s / 30s / minutos
**Requiere downtime:** Sí / No
**Reversible:** Sí / No

**Cambios en DATA_MODEL.md:**
- Tabla X: agregar columna Y de tipo Z

**Script:**
```sql
[script completo]
```

**Comando de ejecución:**
```bash
docker exec -i postgres_datalive psql -U postgres -d datalive <<'EOF'
[script]
EOF
```

**Verificación:**
```bash
docker exec -i postgres_datalive psql -U postgres -d datalive -c "SELECT ...;"
```
```
