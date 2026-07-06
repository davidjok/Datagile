---
name: data_quality_audit
description: Auditoría completa de calidad de datos de AuditFlow. Ejecuta los 8 checks estándar de cobertura, duplicados, clasificación y anomalías. Retorna reporte con semáforo de estado.
---

# Skill: Data Quality Audit

## Objetivo
Ejecutar una auditoría completa de calidad de datos y generar un reporte con semáforo.

## Cuándo Usar
- Inicio de cada semana (Monday check)
- Después de una carga masiva de datos históricos
- Cuando se sospecha de datos faltantes o duplicados
- Antes de presentar un dashboard a stakeholders

## Comandos a Ejecutar

```bash
# 1. Auditoría del sistema
python src/auditor.py

# 2. Stats de clasificación
python src/clasificador.py --stats

# 3. Checks SQL en PostgreSQL
docker exec -i postgres_datalive psql -U postgres -d datalive
```

## Los 8 Checks (con SQL)

Ver agente_data_quality.md para los queries completos.

```
Check 1: Cobertura sucursales hoy
Check 2: Gaps de fechas (últimos 30 días)
Check 3: Duplicados en ventas
Check 4: Duplicados en gastos
Check 5: Cobertura de clasificación de gastos
Check 6: Anomalías en gastos (extremos)
Check 7: Ratios gasto/venta fuera de rango
Check 8: Sucursales sin match en tiendas
```

## Umbrales

| Check | 🟢 OK | 🟡 Advertencia | 🔴 Crítico |
|-------|-------|--------------|----------|
| Cobertura sucursales | 48/48 | 44-47 | < 44 |
| Duplicados | 0 | 1-5 | > 5 |
| SIN CLASIFICAR | < 5% | 5-10% | > 10% |
| Ratio gasto/venta | < 30% | 30-35% | > 35% |
| Gaps de fechas | 0 días | 1-2 días | > 2 días |
| Sin match tiendas | 0 | 1-2 | > 2 |

## Formato de Reporte

```markdown
# Reporte de Calidad — [FECHA]

## Semáforo General: 🟢 / 🟡 / 🔴

| Check | Estado | Resultado | Acción |
|-------|--------|-----------|--------|
| Cobertura sucursales | 🟢 | 48/48 | — |
| Gaps de fechas | 🟡 | 2 días faltantes | Reintentar scraper |
| Duplicados ventas | 🟢 | 0 | — |
| Duplicados gastos | 🟢 | 0 | — |
| Clasificación gastos | 🟡 | 6.2% sin clasificar | Agregar reglas |
| Anomalías gastos | 🟡 | 3 gastos extremos | Revisar manualmente |
| Ratios anómalos | 🟢 | 0 > 35% | — |
| Match tiendas | 🟢 | 0 sin match | — |

## Acciones Recomendadas (priorizadas)

### Prioridad Alta
1. **Gap de fechas:** Sucursales Belgrano y Rosario sin datos 2026-05-10
   → `python src/main.py retry` o scraping manual
   
### Prioridad Media
2. **Clasificación:** 6.2% SIN CLASIFICAR (objetivo < 5%)
   → Revisar top 10 descripciones sin clasificar y agregar reglas
   
### No urgente
3. **Gastos extremos:** 3 gastos > 2x percentil 99
   → Verificar con supervisor si son legítimos
```

## Anti-patterns
- No ejecutar solo un check y declarar "todo OK"
- No modificar datos para "limpiar" durante el audit (solo detectar)
- No comparar con períodos sin data suficiente (< 30 días de historia)
