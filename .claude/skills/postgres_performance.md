---
name: postgres_performance
description: Diagnóstico y optimización de performance PostgreSQL para AuditFlow. Ejecuta EXPLAIN ANALYZE, identifica cuellos de botella y propone índices o materialized views con justificación.
---

# Skill: PostgreSQL Performance

## Objetivo
Diagnosticar y resolver problemas de performance en PostgreSQL de AuditFlow.

## Inputs
- Query lenta (SQL)
- Contexto: ¿tabla afectada? ¿frecuencia de ejecución? ¿desde Metabase?

## Proceso en 4 Pasos

### Paso 1: Capturar el plan
```sql
EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
[query a analizar];
```

### Paso 2: Clasificar el problema
| Síntoma en EXPLAIN | Causa | Solución |
|-------------------|-------|---------|
| `Seq Scan` tabla grande | Falta índice | `CREATE INDEX` |
| Rows estimated >> actual | Stats desactualizadas | `ANALYZE tabla` |
| `Hash Join` caro | Índice faltante en outer | Índice compuesto |
| `Sort` without index | ORDER BY sin índice | Índice en col ORDER BY |
| `Nested Loop` lento | Inner sin índice | Índice en col JOIN |

### Paso 3: Intervenir
```sql
-- Índice simple
CREATE INDEX IF NOT EXISTS idx_{tabla}_{col} ON {tabla}({col});

-- Índice compuesto (más selectivo primero)
CREATE INDEX IF NOT EXISTS idx_{tabla}_{col1}_{col2} ON {tabla}({col1}, {col2});

-- Actualizar estadísticas
ANALYZE {tabla};

-- Verificar mejora
EXPLAIN (ANALYZE, BUFFERS) [query];
```

### Paso 4: Documentar
- Guardar script en `sql/indexes/`
- Documentar tiempo antes/después en `docs/PERFORMANCE_GUIDE.md`

## Quick Reference

### Índices AuditFlow (todos ya deberían existir)
```sql
idx_ventas_fecha, idx_ventas_sucursal, idx_ventas_fecha_sucursal
idx_gastos_fecha_sucursal, idx_gastos_tipo_auto, idx_gastos_monto
idx_dim_fechas_iso, idx_comandas_fecha_sucursal
```

### Materialized View: cuándo crear
- Query > 500ms que se consulta > 10x/día
- Datos no necesitan ser en tiempo real
- Refresh diario es aceptable

### Regla de decisión rápida
```
< 500ms    → OK, nada que hacer
500ms-2s   → Verificar índices
2s-5s      → Considerar materializar
> 5s       → Bug en query o falta índice crítico
```

## Output del Diagnóstico

```markdown
## Diagnóstico de Performance

**Query:** [primeras 80 chars del query]
**Tiempo actual:** Xms
**Plan type:** Seq Scan / Index Scan / etc.

**Problema identificado:** [descripción]
**Fix propuesto:** [índice / ANALYZE / reescritura]

**SQL del fix:**
```sql
[solución]
```

**Tiempo esperado después del fix:** ~Xms
**Mejora estimada:** X%
```
