---
name: sql_review
description: Revisión de SQL para AuditFlow. Verifica correctitud, performance, naming conventions, sintaxis PostgreSQL y reglas del modelo de datos antes de ejecutar o subir a Metabase.
---

# Skill: SQL Review

## Objetivo
Revisar un query SQL antes de ejecutarlo en producción o subirlo a Metabase.

## Inputs Requeridos
- El SQL a revisar
- Contexto de uso: ¿es para Metabase? ¿tiene template-tags?

## Checklist de Revisión

### 1. Correctitud
- [ ] Las tablas referenciadas existen en el schema (ver DATA_MODEL.md)
- [ ] Los tipos de JOIN son correctos para el modelo (LEFT vs INNER)
- [ ] El JOIN con dim_fechas usa el campo correcto:
  - DATE → `df.fecha_iso = tabla.fecha`
  - TEXT DDMMYYYY → `df.fecha_ddmmyyyy = tabla.fecha`
- [ ] `tipo_gasto` no se modifica directamente
- [ ] Se usa `COALESCE(tipo_gasto_auto, tipo_gasto, 'SIN CLASIFICAR')` para categorías

### 2. Performance
- [ ] No hay `SELECT *` en queries de producción
- [ ] Las columnas del WHERE y JOIN tienen índices (ver sql/indexes/)
- [ ] No hay funciones sobre columnas indexadas en el WHERE:
  ```sql
  -- ❌ Invalida el índice
  WHERE EXTRACT(year FROM fecha) = 2026
  -- ✅ Puede usar índice
  WHERE fecha BETWEEN '2026-01-01' AND '2026-12-31'
  ```
- [ ] Los JOINs están ordenados de menor a mayor en cardinalidad

### 3. Sintaxis PostgreSQL
- [ ] No usa `date('now', ...)` → usar `CURRENT_DATE - INTERVAL 'N days'`
- [ ] No usa `strftime()` → usar `DATE_TRUNC()` o `EXTRACT()`
- [ ] `ROUND()` con 2 argumentos es válido en PostgreSQL: `ROUND(valor, 2)`
- [ ] `NULLIF()` para evitar division por cero: `NULLIF(total_vtas, 0)`

### 4. Metabase (si aplica)
- [ ] No usa CTEs si hay template-tags → reescribir como subquery
- [ ] Template-tags con tipos correctos documentados
- [ ] Bloques opcionales `[[AND ...]]` están en el WHERE, no en SELECT o FROM
- [ ] Usa `{{doble_llave}}` (no `{simple}`)

### 5. Naming
- [ ] Aliases de tabla: 1-2 letras iniciales
- [ ] Alias de columnas: snake_case descriptivo
- [ ] Keywords: MAYÚSCULAS

## Red Flags — Rechazar Inmediatamente
```sql
-- ❌ Sin filtro de fecha en tabla grande
SELECT * FROM ventas;

-- ❌ Función en columna indexada
WHERE DATE_TRUNC('month', fecha) = '2026-05-01'
-- ✅ Fix: WHERE fecha BETWEEN '2026-05-01' AND '2026-05-31'

-- ❌ CTE con template-tag (Metabase v0.60)
WITH filtered AS (SELECT * FROM gastos WHERE sucursal = {{sucursal}})

-- ❌ Sintaxis SQLite
WHERE fecha >= date('now', '-30 days')

-- ❌ Modificar tipo_gasto
UPDATE gastos SET tipo_gasto = 'Sueldos'
-- ✅ Fix: UPDATE gastos SET tipo_gasto_auto = 'Sueldos'
```

## Output del Review
```
### SQL Review

**Estado:** ✅ Aprobado / ⚠️ Con observaciones / ❌ Rechazado

**Issues encontrados:**
1. [Prioridad Alta] ...
2. [Prioridad Media] ...

**SQL corregido:**
```sql
-- versión corregida
```
**Acción:** Ejecutar / Subir a Metabase / Corregir primero
```
