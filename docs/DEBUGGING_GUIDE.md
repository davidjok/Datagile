# DEBUGGING_GUIDE.md — Guía de Debugging

> Problemas frecuentes, diagnóstico rápido y resolución. Actualizar con cada bug nuevo resuelto.
> Última actualización: 2026-05-12

---

## 0. Hallazgos del Audit (2026-05-12) — Estado Real del Sistema

Estos hechos se verificaron directamente en producción y contradicen parte de la documentación previa:

| Hecho | Verificado |
|-------|-----------|
| `dim_fechas.nombre_dia` NO existe → columna real es `dia_semana` (TEXT) | ✅ |
| `dim_fechas.es_fin_semana` es INTEGER (0/1), no BOOLEAN | ✅ |
| `ventas.cod_caja` es NULL en el 100% de los registros | ✅ |
| `gastos.tipo_gasto_auto` es NULL en el 100% de los registros (clasificador no ejecutado) | ✅ |
| Metabase NO está conectado a PostgreSQL — solo tiene H2 Sample Database | ~~✅~~ RESUELTO 2026-05-12: ya conectado (DB id=2 "Datalive") |
| 33% de `ventas.sucursal` sin match en `tiendas.nombre_datalive` (naming: espacio vs `_`, tildes) | ✅ |
| `ventas.total_gastos` = 0 para todos los registros (el scraper no lo puebla) | ✅ |

### Síntoma: Vista SQL falla con "column df.nombre_dia does not exist"
**Causa:** `dim_fechas` no tiene columna `nombre_dia`. La columna se llama `dia_semana`.
**Fix:** Reemplazar `df.nombre_dia` por `df.dia_semana` en el SQL de la vista.

### Síntoma: `ratio_gasto_venta` siempre = 0 en vistas
**Causa:** El cálculo usaba `ventas.total_gastos` que siempre es NULL/0.
**Fix:** Calcular el ratio desde la tabla `gastos` con `SUM(monto)`, no desde `ventas.total_gastos`.

### Síntoma: `cajas_activas` siempre = 0 en v_kpis_diarios
**Causa:** `ventas.cod_caja` es NULL para todos los registros. El scraper descarga totales diarios por sucursal (no por caja).
**Fix:** La métrica fue renombrada a `registros_ventas` (siempre = 1 por sucursal/día).

### Síntoma: Sucursales sin metadata de tienda en vistas (modelo, supervisor, etc. = NULL)
**Causa:** Naming mismatch entre `tiendas.nombre_datalive` y `ventas.sucursal`:
- tiendas usa: `Canuelas`, `B_Mitre`, `Bahia_Blanca` (guiones bajos, sin tildes)
- ventas usa: `Cañuelas`, `B. Mitre`, `Bahia Blanca` (espacios, tildes, puntos)
**Fix pendiente:** Ejecutar `sql/migrations/20260512_fase1_fix_tiendas_naming.sql` (revisar mapeo primero).

### Síntoma: `gastos_sin_clasificar = cant_gastos` en v_kpis_diarios
**Causa:** `tipo_gasto_auto` = NULL para todos los gastos — `clasificador.py` nunca ejecutado.
**Fix:** Ejecutar `python src/clasificador.py --todos` (el campo `tipo_gasto` está correctamente poblado).

---

## 0b. Problemas Activos (detectados 2026-05-12)

| Problema | Estado | Playbook |
|----------|--------|---------|
| Gap de gastos: última fecha 2026-05-08, debería ser 2026-05-11 | PENDIENTE | PB-09 |
| Antifraud reports: 6/6 fallaron con "Sin datos" | PENDIENTE | PB-10 |
| `ventas_producto`: solo 8 filas históricas — cobertura insuficiente | EN INVESTIGACION | — |
| `decomisos` e `ingresos_mercaderia`: 0 filas en PostgreSQL | CONOCIDO | — |
| Scheduler crash matutino (`pandas not found` en container) | RESUELTO 2026-05-12 (2a ejecucion OK) | — |
| Orchestrator: 29 OK, 2 errores (Decomisos_por_periodo, Ajustes_por_periodo) | EN INVESTIGACION | PB-10 |

---

## 0c. Bugs Conocidos — Problemas Recurrentes (2026-05-12)

### Síntoma: `ModuleNotFoundError: No module named 'pandas'` en container Docker
**Causa:** La imagen Docker fue construida sin instalar dependencias actualizadas, o `requirements.txt` cambió después del último build.
**Fix:**
```bash
docker-compose down
docker-compose build --no-cache scraper_datalive
docker-compose up -d
```

### Síntoma: Antifraud reports devuelven "Sin datos" en todas las sucursales
**Causa más probable:** Timeout de sesión — la sesión de Playwright expira antes de completar los 6 reportes. Causa secundaria: selector de UI cambió en el portal.
**Diagnóstico:**
```bash
grep -E "AntiFraudeAgent|Sin datos|AuthError|session" scraper.log | tail -30
ls debug_screenshots/ | sort | tail -5
```
**Fix:**
```bash
# Re-intentar (re-hace login automáticamente)
python src/main.py antifraud
# Si persiste con MODO_VISIBLE para inspeccionar:
# Editar config.py → MODO_VISIBLE = True
python src/main.py antifraud
```

### Síntoma: Gap en gastos — `MAX(gastos.fecha)` varios días atrás
**Causa:** El reporte de gastos falla silenciosamente (el agente no lanza excepción pero el archivo descargado está vacío o no se descarga).
**Diagnóstico:**
```bash
# Ver los archivos descargados del período faltante
ls descargas/ | grep Gastos | sort

# Ver qué registró el consolidador para ese período
docker exec -i postgres_datalive psql -U postgres -d datalive -c "
SELECT fecha, COUNT(*) FROM gastos
WHERE fecha >= CURRENT_DATE - 10
GROUP BY 1 ORDER BY 1;"
```
**Fix:** Ver PB-09 en OPERATIONS_PLAYBOOK.md.

### Síntoma: `ventas_producto` con muy pocos registros (< 100 filas)
**Causa:** `ventas_producto` se carga únicamente vía `ComprobantesAgent` (per-sucursal), no por `ReportAgent`. Si `comprobantes` no corre o falla, esta tabla queda vacía. El pipeline con `python src/main.py reportes` no llena esta tabla.
**Fix:**
```bash
python src/main.py comprobantes
# Si necesitas histórico, ajustar COMPROBANTES_DIAS_ATRAS en config.py
```

### Síntoma: TCC macOS — `psycopg2` o `requests` cuelgan sin error
**Causa:** macOS TCC (Transparency, Consent, and Control) bloquea extensiones C de red en algunos contextos de ejecución (terminal con perfil restringido, CI, etc.).
**Fix:** Siempre usar `docker exec` para acceder a PostgreSQL y `urllib.request` para HTTP:
```bash
# CORRECTO
docker exec -i postgres_datalive psql -U postgres -d datalive -c "SELECT 1;"

# INCORRECTO en macOS — puede colgar indefinidamente
python3 -c "import psycopg2; psycopg2.connect(...)"
```

### Síntoma: Metabase muestra 0 datos después de cargar nuevos registros
**Causas posibles y checks:**
```bash
# 1. Verificar que los datos llegaron a PostgreSQL
docker exec -i postgres_datalive psql -U postgres -d datalive -c "
SELECT MAX(fecha), COUNT(*) FROM ventas;"

# 2. Verificar que las vistas existen
docker exec -i postgres_datalive psql -U postgres -d datalive -c "
SELECT viewname FROM pg_views WHERE schemaname = 'public';"

# 3. Verificar dim_fechas cubre el rango
docker exec -i postgres_datalive psql -U postgres -d datalive -c "
SELECT COUNT(*) FROM dim_fechas WHERE fecha_iso BETWEEN '2026-01-01' AND '2026-12-31';"
# Si es 0: python db/fix_db_fechas.py
```

### Síntoma: Scheduler no corrió (sin entradas en logs/scheduler.log del día)
```bash
# Verificar estado del container
docker ps | grep scraper_datalive

# Ver logs del container
docker-compose logs scraper_datalive --tail 50

# Si el container no está corriendo:
docker-compose up -d scraper_datalive

# Ejecutar pipeline manualmente como suplencia
python src/main.py
```

---

## 1. Scraper / Playwright

### Síntoma: Login falla silenciosamente
```bash
# Diagnóstico
MODO_VISIBLE=True python src/main.py reportes  # editar config.py temporalmente
# Observar el browser en pantalla
# Revisar screenshot: debug_screenshots/login_error_*.png
```
**Causas comunes:**
- Credenciales expiradas → actualizar `.env`
- Modal bloqueante → `AuthAgent` debe dismissearlo; revisar si cambió el selector
- Timeout demasiado corto → aumentar `TIMEOUT_MS` en config.py

### Síntoma: AJAX 403 / endpoint no responde
```
[WARNING] AJAX falló para ventas, usando browser fallback
```
Esto es comportamiento esperado. El `ReportAgent` usa browser fallback automáticamente. Si el fallback también falla, copiar la URL interceptada del log y actualizar config.py.

### Síntoma: `networkidle` timeout
**Nunca usar `networkidle`** — el portal tiene polling continuo. Usar `wait_for_selector` con timeout explícito.

### Síntoma: Archivo descargado corrupto / 0 bytes
- Verificar espacio en disco
- Verificar que el selector de "Descargar" no cambió
- Revisar `scraper.log` para el timestamp exacto del error

---

## 2. Consolidador / ETL

### Síntoma: "archivo ya procesado" pero datos no están en DB
```bash
# Verificar en archivos_procesados
docker exec -i postgres_datalive psql -U postgres -d datalive -c \
  "SELECT * FROM archivos_procesados ORDER BY fecha_proceso DESC LIMIT 20;"

# Si el archivo está en archivos_procesados pero los datos no están:
# Opción A: borrar el registro del archivo (NO toda la tabla)
docker exec -i postgres_datalive psql -U postgres -d datalive -c \
  "DELETE FROM archivos_procesados WHERE archivo = '12052026_Ventas_por_periodo.xlsx';"
# Luego re-correr consolidador.py
```

### Síntoma: Error de encoding al leer Excel
```python
# Los .xls de anti_fraude son HTML — leer con pd.read_html
# Los .xlsx del root son Excel real — leer con openpyxl
# Si hay confusión, revisar la extensión y la carpeta de origen
```

### Síntoma: Duplicados después de consolidar
```sql
-- Verificar constraint UNIQUE
SELECT fecha, sucursal, cod_caja, COUNT(*) FROM ventas
GROUP BY 1,2,3 HAVING COUNT(*) > 1;
-- Si hay: ver PB-05 en OPERATIONS_PLAYBOOK.md
```

---

## 3. PostgreSQL

### Síntoma: Conexión cuelga en macOS
```bash
# NO usar psycopg2 directamente desde Python en macOS (TCC)
# CORRECTO: conectar via docker exec
docker exec -i postgres_datalive psql -U postgres -d datalive -c "SELECT 1;"

# Si cuelga el docker exec: verificar que el container esté corriendo
docker ps | grep postgres_datalive
docker logs postgres_datalive --tail 20
```

### Síntoma: PostgreSQL no inicia
```bash
docker-compose up -d postgres_datalive
docker logs postgres_datalive --tail 50
# Causas: puerto 5433 ocupado, volumen corrupto, permisos
```

### Síntoma: Vista `v_ventas_tiendas` no existe
```bash
# Recrear desde init.sql
docker exec -i postgres_datalive psql -U postgres -d datalive < db/init.sql
# ATENCIÓN: esto recrea tablas — usar solo las secciones CREATE VIEW
```

### Síntoma: dim_fechas vacío → cards sin datos
```bash
python db/fix_db_fechas.py
# Regenera 2025-2027 (1,095 filas)
```

---

## 4. Metabase

### Síntoma: Card devuelve 0 filas (con datos en la tabla)
**Checklist:**
1. ¿El template-tag de fecha es tipo `"date"`? (no `"text"`)
2. ¿El JOIN usa `dim_fechas.fecha_iso` para DATE o `fecha_ddmmyyyy` para TEXT?
3. ¿`decomisos`/`ingresos_mercaderia` usan el join correcto (TEXT)?
4. ¿El rango de fechas del filtro tiene datos?

```sql
-- Probar query sin template-tags con valores fijos
SELECT COUNT(*) FROM gastos WHERE fecha BETWEEN '2026-05-01' AND '2026-05-11';
```

### Síntoma: Filtro de fecha no filtra (siempre devuelve todos los datos)
**Causa:** template-tag de tipo `"text"` en lugar de `"date"`.
**Fix:** actualizar via API o `fix_metabase_reports.py`.

### Síntoma: CTE con template-tag no filtra
**Causa:** Metabase v0.60 no aplica template-tags dentro de CTEs.
**Fix:** Reescribir como subquery o JOIN.

### Síntoma: API de Metabase devuelve 500
```python
# Verificar que la sesión no expiró
POST /api/session  # reconectar

# Para queries de test: usar type "string/=" aunque el SQL use !=
# El SQL maneja la negación; el tipo del tag es para el UI
```

### Síntoma: `fix_metabase_reports.py` cuelga
```bash
# Verificar que Metabase está corriendo
curl http://localhost:3000/api/health

# Verificar TCC (no usar requests, solo urllib)
python3 -c "import urllib.request; print(urllib.request.urlopen('http://localhost:3000/api/health').read())"
```

---

## 5. Docker

```bash
# Stack completo
docker-compose up -d
docker-compose down
docker-compose logs -f scraper_datalive

# Solo PostgreSQL
docker-compose up -d postgres_datalive

# Acceso directo a DB
docker exec -it postgres_datalive psql -U postgres -d datalive

# Reiniciar Metabase (lento, ~60s de startup)
docker-compose restart metabase

# Limpiar volúmenes (DESTRUCTIVO — pide confirmación)
# docker-compose down -v
```

---

## 6. Logs y Archivos de Diagnóstico

| Archivo | Contenido |
|---------|-----------|
| `scraper.log` | Log principal del scraper, todos los agentes |
| `logs/scheduler.log` | Log del scheduler Docker |
| `debug_screenshots/` | Screenshots en momentos de error de Playwright |
| `scratch/retry_queue.json` | Cola de scrapes pendientes de reintentar |
| `descargas/` | Archivos Excel crudos (efímeros) |

```bash
# Ver errores recientes
grep ERROR scraper.log | tail -20

# Ver actividad de hoy
grep "$(date +%Y-%m-%d)" scraper.log | tail -50
```

---

## 7. Diagnóstico de Gaps — Queries de Referencia

```sql
-- Estado general de cobertura
SELECT
    'ventas'   AS tabla, MIN(fecha) AS desde, MAX(fecha) AS hasta, COUNT(DISTINCT fecha) AS dias
FROM ventas
UNION ALL
SELECT 'gastos', MIN(fecha), MAX(fecha), COUNT(DISTINCT fecha) FROM gastos
UNION ALL
SELECT 'decomisos', MIN(fecha)::text, MAX(fecha)::text, COUNT(DISTINCT fecha) FROM decomisos;

-- Gap específico en gastos (cuántos días faltan en los últimos 14)
SELECT generate_series::date AS fecha_esperada
FROM generate_series(CURRENT_DATE - 14, CURRENT_DATE - 1, '1 day'::interval)
WHERE generate_series::date NOT IN (SELECT DISTINCT fecha FROM gastos)
ORDER BY 1;

-- Sucursales sin datos ayer
SELECT DISTINCT nombre_datalive
FROM tiendas
WHERE nombre_datalive NOT IN (
    SELECT DISTINCT sucursal FROM ventas WHERE fecha = CURRENT_DATE - 1
)
AND estado = 'Activo';
```

---

## 8. Quick Reference — Comandos de Emergencia

```bash
# Reejecutar pipeline completo
python src/main.py

# Reejecutar solo los que fallaron
python src/main.py retry

# Reprocesar archivos sin re-scraping
python src/consolidador.py

# Verificar integridad de datos
python src/auditor.py

# Reclasificar todos los gastos
python src/clasificador.py --reset

# Regenerar calendario
python db/fix_db_fechas.py

# Reparar cards de Metabase
python3 metabase_tools/fix_metabase_reports.py

# Backup PostgreSQL
docker exec postgres_datalive pg_dump -U postgres datalive > backup.sql
```

## Nota 2026-07-07 — Confiabilidad de logs de agentes
Desde el fix LOG-001/LOG-002, el campo `sucursal` de los logs estructurados de `agents/` es confiable (`suc_label` en `core/logger.py`). Los logs anteriores al 2026-07-07 pueden subreportar fallos: los NameError del patrón antiguo se registraban como "scrape fallido" genérico.
