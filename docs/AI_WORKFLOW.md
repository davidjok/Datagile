# AI_WORKFLOW.md — Workflow de Desarrollo Asistido por IA

> Cómo usar Claude Code como copiloto técnico principal en AuditFlow.
> Este archivo define el protocolo de colaboración humano + IA.
> Última actualización: 2026-05-12

---

## 1. Filosofía

Claude Code actúa como **arquitecto técnico residente** del proyecto. Tiene contexto completo del sistema (vía CLAUDE.md + docs/), puede ejecutar código, leer la base de datos y proponer soluciones. El humano aprueba decisiones de impacto alto (schema changes, deploys, eliminación de datos).

**División de responsabilidades:**

| Tarea | Humano | Claude Code |
|-------|--------|-------------|
| Definir objetivos de negocio | ✅ | - |
| Diseñar arquitectura | Aprueba | Propone |
| Escribir SQL | Revisa | ✅ |
| Escribir Python | Revisa | ✅ |
| Crear/modificar cards Metabase | Aprueba UI | ✅ vía API |
| Ejecutar migraciones de schema | ✅ Ejecuta | Redacta |
| Hacer deploys | ✅ | - |
| Documentar cambios | Valida | ✅ |

---

## 2. Contexto que Claude Siempre Tiene Disponible

```
CLAUDE.md                     ← instrucciones del proyecto, reglas, comandos
docs/ARCHITECTURE.md          ← arquitectura del sistema
docs/DATA_MODEL.md            ← schema completo
docs/BI_STRATEGY.md           ← KPIs y datasets
docs/METABASE_GUIDELINES.md   ← reglas de Metabase
docs/NAMING_CONVENTIONS.md    ← estándares de código
docs/ROADMAP.md               ← plan de evolución
docs/OPERATIONS_PLAYBOOK.md   ← procedimientos
docs/DEBUGGING_GUIDE.md       ← troubleshooting
architecture/SAAS_EVOLUTION.md ← plan multi-tenant
```

**Cada vez que se empieza una sesión nueva**, Claude debe leer CLAUDE.md primero y DATA_MODEL.md si la tarea involucra SQL.

---

## 3. Protocolo de Tareas

### Para tareas de SQL / Schema
```
1. Claude lee DATA_MODEL.md para entender el estado actual
2. Claude propone el DDL en un bloque SQL con comentarios
3. Humano revisa → aprueba → Claude ejecuta via docker exec
4. Claude actualiza DATA_MODEL.md y ROADMAP.md
5. Claude guarda el SQL en sql/migrations/YYYYMMDD_descripcion.sql
```

### Para tareas de Metabase
```
1. Claude lee METABASE_GUIDELINES.md
2. Claude revisa el card/dashboard afectado via GET /api/card/:id
3. Claude propone el cambio con código completo
4. Humano aprueba
5. Claude ejecuta via fix_metabase_reports.py o API directa
6. Claude verifica en la UI (si tiene acceso al browser)
```

### Para tareas de Python (scraper/ETL)
```
1. Leer config.py completo (regla del protocolo de edición de agentes)
2. Correr python src/auditor.py para baseline
3. Implementar el cambio
4. Validar con python src/main.py reportes (DIAS_ATRAS=1)
5. Comparar output del auditor
```

### Para tareas de documentación
```
1. Claude actualiza el archivo docs/ relevante
2. Si es un cambio arquitectónico: actualizar ARCHITECTURE.md
3. Si es un KPI nuevo: actualizar DATA_MODEL.md + BI_STRATEGY.md
4. Si es un bug resuelto: agregar entrada en DEBUGGING_GUIDE.md
```

---

## 4. Skills de Claude Code Disponibles

| Skill | Cuándo invocar |
|-------|---------------|
| `/audit` | Auditar integridad del proyecto completo |
| `/check-db` | Auditar datalive.db sin modificar |
| `/fix-agent <nombre>` | Reparar un agente específico de `.claude/agents/` |
| `/simplify` | Revisar código cambiado por calidad y eliminar redundancias |
| `/security-review` | Revisar seguridad del branch actual |

---

## 4b. Comandos de Auditoría del Pipeline

Estos comandos verifican el estado del sistema sin modificar datos:

```bash
# Auditoría de integridad de la DB SQLite local
python src/auditor.py

# Auditoría completa del pipeline (cuando esté disponible)
python audit_pipeline.py

# Validación post-carga diaria (cuando esté disponible)
python validate_daily_load.py

# Verificar cobertura de clasificación de gastos
python src/clasificador.py --stats

# Verificar estado de PostgreSQL directamente
docker exec -i postgres_datalive psql -U postgres -d datalive -c "
SELECT 'ventas' AS t, COUNT(*), MAX(fecha) FROM ventas
UNION ALL SELECT 'gastos', COUNT(*), MAX(fecha) FROM gastos
UNION ALL SELECT 'ventas_producto', COUNT(*), MAX(fecha) FROM ventas_producto;"
```

---

## 5. Subagentes Especializados

Ver `.claude/agents/` para definiciones completas de cada agente.

| Agente | Invocar cuando |
|--------|---------------|
| `agente_sql_architect` | Diseñar vistas, índices, migraciones de schema |
| `agente_metabase_designer` | Diseñar o reparar dashboards y cards de Metabase |
| `agente_data_quality` | Detectar anomalías, validar cobertura, diagnosticar gaps |
| `agente_performance` | EXPLAIN ANALYZE, tuning de índices, materialized views |
| `agente_documentation` | Mantener docs/ sincronizados con el estado real del sistema |
| `agente_saas_strategy` | Decisiones de arquitectura multi-tenant (ver architecture/SAAS_EVOLUTION.md) |

### Protocolo para usar un subagente
```
1. Identificar el agente correcto en la tabla de arriba
2. Invocar: /fix-agent <nombre_agente>
3. El agente lee su propia definición en .claude/agents/<nombre>.md
4. Proporcionar contexto específico del problema
5. Revisar y aprobar antes de ejecutar cambios de alto impacto
```

---

## 5b. Flujo de Diagnóstico de Problemas con AI Assistance

```
SÍNTOMA detectado (gap, error, 0 filas)
        │
        ▼
Leer sección 0b/0c de DEBUGGING_GUIDE.md
¿El síntoma está documentado?
        │
        ├── SÍ → Seguir el fix documentado
        │
        └── NO → Proceso de diagnóstico asistido:
                1. Claude lee DEBUGGING_GUIDE.md + DATA_MODEL.md
                2. Ejecutar queries de diagnóstico (sección 7 de DEBUGGING_GUIDE)
                3. Claude propone hipótesis de causa raíz
                4. Humano confirma o descarta
                5. Claude propone fix con código completo
                6. Humano revisa → ejecuta
                7. Claude agrega el bug resuelto a DEBUGGING_GUIDE.md
```

**Protocolo específico para gaps de datos:**
```
1. python src/auditor.py  → ver resumen de gaps
2. Query de cobertura (sección 7 de DEBUGGING_GUIDE.md)
3. grep en scraper.log por el período faltante
4. Si es gap de gastos: PB-09 en OPERATIONS_PLAYBOOK.md
5. Si es antifraud: PB-10 en OPERATIONS_PLAYBOOK.md
```

**Protocolo antes de editar cualquier agente ETL:**
> Definido en CLAUDE.md sección "Protocolo antes de editar cualquier agente".
> Resumen: leer config.py → baseline con auditor.py → implementar → validar → comparar.

---

## 6. Reglas de Colaboración

### Claude DEBE
- Leer el archivo relevante antes de modificarlo
- Proponer antes de ejecutar cuando el impacto es alto
- Actualizar documentación después de cada cambio
- Usar `urllib.request` (no `requests`) en metabase_tools
- Respetar las reglas de CLAUDE.md sección "NO hacer"

### Claude NO DEBE
- Ejecutar `DROP TABLE` o `DROP VIEW` sin confirmación explícita
- Modificar `tipo_gasto` (columna read-only)
- Borrar `archivos_procesados`
- Usar `networkidle` en Playwright
- Crear CTEs en cards de Metabase con template-tags
- Hardcodear selectores CSS fuera de config.py

---

## 7. Comandos Frecuentes de Claude

```bash
# Verificar estado del sistema
python src/auditor.py
docker exec -i postgres_datalive psql -U postgres -d datalive -c "SELECT COUNT(*) FROM ventas;"

# Explorar datos
docker exec -i postgres_datalive psql -U postgres -d datalive -c "
SELECT fecha, sucursal, SUM(total_vtas) FROM ventas
WHERE fecha >= CURRENT_DATE - 7 GROUP BY 1,2 ORDER BY 1 DESC, 3 DESC LIMIT 20;"

# Verificar clasificación de gastos
python src/clasificador.py --stats

# Estado de Metabase
curl -s http://localhost:3000/api/health | python3 -m json.tool
```

---

## 8. Anti-Patterns de Colaboración

- ❌ Pedir a Claude que "haga lo que sea necesario" sin especificar restricciones
- ❌ No revisar el SQL de una migración antes de ejecutarla
- ❌ Modificar directamente en la UI de Metabase sin documentar
- ❌ Agregar funcionalidad sin actualizar ROADMAP.md
- ❌ Cambiar el schema sin guardar el SQL en sql/migrations/
- ❌ Ejecutar Claude Code sin que tenga acceso a CLAUDE.md
