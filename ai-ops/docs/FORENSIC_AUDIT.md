# 🛡️ Informe Técnico Forense — Data Agile / AuditFlow

**Fecha de auditoría:** 2026-07-06
**Modo:** Read-Only absoluto (Production First) — ningún archivo de código fue modificado
**Alcance:** `config.py`, `database.py`, `agents/`, `core/`, `src/` (foco `consolidador.py`, `scheduler.py`), `scratch/`, `requirements.txt`, scripts raíz, `db/init.sql`, `test/`
**Método:** inspección estática de código + estructura de directorios. No se ejecutó ningún script ni query contra bases de datos.

> **Convención de evidencia:** todo hallazgo cita archivo y línea. Lo no demostrable con el código disponible se marca explícitamente como **Hipótesis**.

---

## Fase 1 — Resumen Ejecutivo

**Estado general:** Sistema funcional en producción con arquitectura sólida en su núcleo (pipeline de dos fases, idempotencia por `archivos_procesados`, fallback AJAX→browser, retry queue con backoff, advisory lock anti-colisión). La madurez es de **prototipo endurecido en caliente**: el motor es bueno, pero la higiene alrededor (secretos, control de versiones, código muerto, validación de datos) no acompaña a un producto con clientes.

**Nivel de madurez:** 5.5/10 — Operable, pero con deuda de gobernanza que convierte incidentes menores en incidentes graves.

**Riesgos principales (top 5):**
1. 🔴 **Credenciales de producción en texto plano** dentro de `scratch/` (password real del usuario `app_user` del VPS) — violación directa de las reglas de secretos del propio `CLAUDE.md`.
2. 🔴 **El proyecto NO es un repositorio git.** No hay control de versiones; OneDrive actúa como pseudo-VCS (con riesgo de corrupción por sincronización parcial) y los deploys por rsync no tienen trazabilidad ni rollback.
3. 🟠 **Duplicados silenciosos posibles en `ventas`**: la constraint `UNIQUE(fecha, sucursal, cod_caja)` no protege nada porque `cod_caja` es siempre NULL en producción (NULLs son distintos entre sí en PostgreSQL).
4. 🟠 **Subregistro de gastos**: el dedupe `(fecha, sucursal, descripcion, monto)` colapsa gastos legítimos idénticos del mismo día — grave en un producto cuyo pitch es anti-fraude.
5. 🟠 **Fallos silenciosos en el ETL**: montos malformados se convierten en `0` sin alerta; errores de importación solo se loguean y no alteran el exit code.

**Fortalezas:** separación scraping/consolidación, idempotencia, estrategia dual AJAX/browser, advisory lock en scheduler, pipeline shell con `set -euo pipefail` y exit codes semánticos, capa de vistas curadas en 3 niveles, pool de conexiones con wrapper de devolución.

**Prioridad inmediata (esta semana):** rotar la credencial expuesta, inicializar git con `.gitignore` correcto, y decidir sobre la constraint de `ventas`.

---

## Fase 2 — Inventario de Hallazgos

### 🔴 Críticas

---

**ID:** SEC-001
**Severidad:** Crítica
**Ubicación:** `scratch/check_db.py:13`, `scratch/check_risks.py:13`, `scratch/rotate_staging_password.py:7`
**Descripción:** Password real del usuario `app_user` de PostgreSQL (VPS, puerto 15433) hardcodeada como *default* de `os.getenv("DB_PASSWORD", "PgNB…[REDACTADA — rotada tras el hallazgo]")` en dos scripts. Además, `rotate_staging_password.py` contiene la password *anterior* de staging (`Uyjl…[REDACTADA]`) en texto plano.
**Causa raíz y evidencia:** Scripts de diagnóstico rápido escritos con la credencial embebida "para que funcionen ya". Evidencia literal en las líneas citadas. Agravante: todo el proyecto vive en OneDrive → estas passwords están sincronizadas a la nube de Microsoft.
**Impacto técnico y de negocio:** Acceso directo de lectura/escritura a la base de datos con datos de ventas de 48 sucursales del cliente. Compromiso de la cuenta OneDrive = compromiso de la DB de producción. Viola la sección "Reglas de manejo de secretos" del propio `CLAUDE.md`.
**Probabilidad:** Media (requiere acceso al filesystem/OneDrive) · **Prioridad:** #1 — rotar HOY.

---

**ID:** GOV-001
**Severidad:** Crítica
**Ubicación:** Raíz del proyecto (no existe `.git/`)
**Descripción:** El proyecto con clientes en producción no está bajo control de versiones. El "historial" es OneDrive + archivos `.bak` manuales (`src/scheduler.py.bak`).
**Causa raíz y evidencia:** El entorno reporta `Is a git repository: false`; existe `src/scheduler.py.bak` (backup manual, patrón típico de ausencia de VCS). `CLAUDE.md` menciona "no commit to git" para `deploy_patch.exp`, lo que sugiere que hubo repo en algún momento o en otra copia.
**Impacto técnico y de negocio:** Sin rollback de código tras un deploy roto; sin diff para auditar qué cambió cuando el pipeline falla; sincronización parcial de OneDrive puede dejar el código en estado inconsistente a mitad de una ejecución del scheduler; imposible aplicar el flujo `/code-review` o CI.
**Probabilidad:** Alta (el riesgo es continuo) · **Prioridad:** #2.

### 🟠 Altas

---

**ID:** DB-001
**Severidad:** Alta
**Ubicación:** `db/init.sql:49` (`UNIQUE(fecha, sucursal, cod_caja)`), `db/init.sql:135` (ídem con `cod_producto`), `src/consolidador.py:312` (`ON CONFLICT ... DO NOTHING`)
**Descripción:** En PostgreSQL, dos filas con `cod_caja = NULL` no violan la constraint UNIQUE (NULLs son distintos salvo `NULLS NOT DISTINCT`, PG15+). El propio `CLAUDE.md` documenta que `cod_caja` es **siempre NULL** en producción. Por tanto el `ON CONFLICT DO NOTHING` de `importar_ventas` nunca dispara: la única barrera anti-duplicados es `archivos_procesados` (por nombre de archivo).
**Causa raíz y evidencia:** Constraint diseñada asumiendo `cod_caja` poblado; el scraper nunca lo pobla. Evidencia: `init.sql:49` + nota "cod_caja siempre NULL" en CLAUDE.md.
**Impacto técnico y de negocio:** Si el mismo dato llega en archivos con nombres distintos (backfill histórico + descarga diaria, o un archivo "CONSOLIDADO" que solapa con archivos por sucursal), las ventas se **duplican silenciosamente** → KPIs inflados en Metabase → decisiones de negocio sobre cifras falsas. **Hipótesis sobre frecuencia:** no puedo demostrar duplicados existentes sin consultar la DB; la query de verificación está en Fase 4.
**Probabilidad:** Media · **Prioridad:** #3.

---

**ID:** DB-002
**Severidad:** Alta
**Ubicación:** `src/consolidador.py:380` (`ON CONFLICT (fecha, sucursal, descripcion, monto) DO NOTHING`)
**Descripción:** Dos gastos legítimos idénticos el mismo día en la misma sucursal (ej.: dos pagos "Varios" de $5.000 en turnos distintos) colapsan en una sola fila. La columna `turno` existe en la tabla pero no participa del dedupe.
**Causa raíz y evidencia:** La clave natural elegida no incluye `turno` ni hora. Evidencia en la query citada.
**Impacto técnico y de negocio:** **Subregistro sistemático de gastos** — exactamente la métrica que un producto anti-fraude debe medir bien. El ratio gasto/venta que alimenta `semaforo_gasto` queda sesgado a la baja en las sucursales con más gastos repetidos.
**Probabilidad:** Alta (es determinístico cuando ocurre el caso) · **Prioridad:** #4.

---

**ID:** ETL-001
**Severidad:** Alta
**Ubicación:** `src/consolidador.py:196-224` (`safe()`, `parse_currency()`), `src/consolidador.py:1263-1265` (`except Exception` genérico en `procesar_carpeta`)
**Descripción:** Tres mecanismos de fallo silencioso encadenados: (a) `safe(valor, float, 0)` convierte cualquier monto malformado en `0` sin registrar el evento; (b) `parse_currency` tiene `except:` desnudo que devuelve `0.0`; (c) el loop principal captura `Exception`, loguea con nivel *info* y continúa — la lista `errores` no afecta el exit code del proceso.
**Causa raíz y evidencia:** Diseño "que el pipeline nunca se caiga" sin canal de alerta compensatorio. Evidencia en las líneas citadas.
**Impacto técnico y de negocio:** Un cambio de formato en los Excel de Datalive (columna movida, formato monetario nuevo) produciría días enteros de ventas/gastos en `0` sin que nadie lo note hasta que el cliente pregunte. `validate_daily_load.py` mitiga parcialmente (valida presencia, no plausibilidad de valores).
**Probabilidad:** Media-Alta · **Prioridad:** #5.

---

**ID:** SEC-002
**Severidad:** Alta
**Ubicación:** `database.py:104` (`CREATE SCHEMA IF NOT EXISTS {db_schema}`), `database.py:107` (`SET search_path TO {db_schema}, public`)
**Descripción:** Interpolación f-string de `db_schema` en DDL. El valor viene de la tabla `tenants` (`database.py:94`) — un INSERT malicioso o accidental en `tenants.db_schema` (ej.: `x; DROP TABLE ventas;--`) se ejecuta con los privilegios del usuario de la app. Además, ejecutar `CREATE SCHEMA` en **cada** obtención de conexión mete una operación DDL en el camino de lectura y exige privilegios de creación permanentes.
**Causa raíz y evidencia:** Los identificadores SQL no se pueden parametrizar con `%s`, y no se usó `psycopg2.sql.Identifier`. Evidencia en las líneas citadas.
**Impacto técnico y de negocio:** Inyección SQL de segunda orden (superficie interna hoy, pero es el cimiento del multi-tenant SaaS futuro — cada tenant nuevo amplía la superficie). Privilegios excesivos del usuario de aplicación.
**Probabilidad:** Baja hoy, creciente con el roadmap SaaS · **Prioridad:** #6.

---

**ID:** QA-001
**Severidad:** Alta
**Ubicación:** `test/` (solo `test_rls*.py` y SQL de schema/views)
**Descripción:** El módulo más crítico y frágil del sistema (`consolidador.py`: 1.500 líneas, 15 parsers de formatos Excel/HTML heterogéneos) no tiene ni un test unitario. Tampoco hay CI (coherente con GOV-001).
**Causa raíz y evidencia:** `ls test/` muestra únicamente tests de RLS y validación de vistas.
**Impacto técnico y de negocio:** Cualquier refactor del consolidador (incluidos los fixes de este informe) se hace a ciegas. El "Protocolo antes de editar cualquier agente" del CLAUDE.md (correr auditor antes/después) es el único harness existente y es manual.
**Probabilidad:** Alta · **Prioridad:** #7.

### 🟡 Medias

---

**ID:** SCR-001
**Severidad:** Media
**Ubicación:** `agents/anti_fraude_agent.py` (líneas 586, 605, 691-697, 792-843), `agents/report_agent.py` (210-391), `agents/pedidos_fabrica_agent.py` (87-150), `agents/auth_agent.py` (43, 56)
**Descripción:** ~30 selectores CSS hardcodeados en los 4 agentes de scraping (`"a.dropdown-toggle:has-text('Reportes')"`, `".bs-select-all"`, `"#changeSucID, #modalSeleccionSucursal"`, `"#loaderPagina"` duplicado, etc.). `config.SELECTORS` solo centraliza login y loader.
**Causa raíz y evidencia:** Crecimiento orgánico; la regla "NO hardcodear selectores CSS en los agentes" del CLAUDE.md llegó después que el código. Evidencia: grep completo en Fase de escaneo.
**Impacto técnico y de negocio:** Un rediseño del UI de Datalive obliga a tocar 4 archivos con lógica compleja en vez de 1 diccionario. Riesgo de arreglar un agente y olvidar otro (el selector `#loaderPagina` aparece en `config.py`, `auth_agent.py` y `anti_fraude_agent.py`).
**Probabilidad:** Media · **Prioridad:** #8.

---

**ID:** SCR-002
**Severidad:** Media
**Ubicación:** `agents/anti_fraude_agent.py:41-160`
**Descripción:** El catálogo completo de 6 reportes anti-fraude (endpoints `_datos.php` y `_excel.php`) vive dentro del agente, mientras que los reportes regulares tienen su catálogo en `config.TODOS_LOS_REPORTES`. Inconsistencia de diseño: dos fuentes de verdad para el mismo concepto.
**Causa raíz y evidencia:** Líneas citadas vs `config.py:183-221`.
**Impacto y prioridad:** Igual naturaleza que SCR-001; mover junto con él. **Prioridad:** #9.

---

**ID:** SCR-003
**Severidad:** Media
**Ubicación:** `src/scheduler.py` (`subprocess.run(["python", "src/main.py", "todos"], ...)` sin `timeout=`)
**Descripción:** El scraper diario se lanza sin timeout. Un cuelgue de Playwright (sesión zombie, modal inesperado) bloquea el scheduler **para siempre**: no hay run al día siguiente, y la conexión DB + advisory lock quedan retenidos durante todo el cuelgue. Mismo patrón en los reintentos (`main.py retry`).
**Causa raíz y evidencia:** `subprocess.run` sin `timeout` en las dos invocaciones; la conexión se abre antes del scrape y se cierra en el `finally`.
**Impacto técnico y de negocio:** Pérdida de días de datos consecutivos hasta reinicio manual del contenedor. El advisory lock evita colisiones pero también impide que un segundo run "rescate" el día.
**Probabilidad:** Media (Playwright cuelga; es cuestión de tiempo) · **Prioridad:** #10.

---

**ID:** CFG-001
**Severidad:** Media (**Hipótesis** sobre intencionalidad)
**Ubicación:** `config.py:181` (`REPORTES_ACTIVOS_IDS = ["ventas"]`)
**Descripción:** Solo el reporte `ventas` está activo; `decomisos`, `ajustes` y `gastos` están definidos pero desactivados. `CLAUDE.md` afirma que `python src/main.py reportes` corre "ventas/decomisos/ajustes".
**Causa raíz y evidencia:** Puede ser intencional (decomisos/ajustes llegan hoy vía anti-fraude) o un apagado temporal que quedó olvidado. **No demostrable sin confirmar con el operador.** Evidencia faltante: histórico de `descargas/` o registros en `decomisos` con `archivo_origen` de tipo reporte regular.
**Impacto:** Si es accidental, hay series de datos que dejaron de cargarse. **Prioridad:** #11 (verificar, no corregir).

---

**ID:** DEP-001
**Severidad:** Media
**Ubicación:** `requirements.txt` vs imports reales
**Descripción:** Faltan en `requirements.txt`: **streamlit** y **plotly** (usados por `dashboard/app.py`) y **sqlalchemy** (usado por `src/upload_precios.py` y `dashboard/app.py`). Declaradas sin uso detectado: **pydantic**, **pydantic-settings** (la clase `Settings` de `config.py` es una clase plana, no usa pydantic), **schedule** sí se usa (scheduler), **structlog** solo en `core/logger.py`.
**Causa raíz y evidencia:** grep de imports vs requirements (escaneo Fase 2). El dashboard funciona hoy porque el venv local las tiene instaladas manualmente.
**Impacto técnico y de negocio:** Un `pip install -r requirements.txt` en máquina nueva o rebuild de Docker rompe el dashboard Streamlit y `upload_precios.py`. Dependencias fantasma dificultan auditorías de seguridad.
**Probabilidad:** Alta al próximo rebuild · **Prioridad:** #12.

---

**ID:** SEC-003
**Severidad:** Media
**Ubicación:** `config.py:262` (`"tu_password_seguro"` como default de `db_pass`), `dashboard/app.py:17` (ídem)
**Descripción:** Default fail-open: si el `.env` no carga (path OneDrive con espacios, contenedor sin env), la app intenta conectar con una password trivial en vez de fallar ruidosamente.
**Impacto:** Enmascara errores de configuración; si algún entorno llegara a usar esa password real, sería trivial. **Prioridad:** #13.

---

**ID:** ETL-002
**Severidad:** Media
**Ubicación:** `src/consolidador.py:227-265` (`parse_date_to_iso` — retorna `s` crudo si ningún formato matchea)
**Descripción:** Si la fecha no parsea con ninguno de los 6 formatos, la función devuelve el string original en lugar de `None` o error. En tablas donde `fecha` sigue siendo TEXT (`decomisos`, `ingresos_mercaderia`) puede entrar texto arbitrario, rompiendo después el JOIN `df.fecha_ddmmyyyy = tabla.fecha`.
**Impacto:** Filas huérfanas invisibles en dashboards. **Prioridad:** #14.

---

**ID:** ETL-003
**Severidad:** Media (eficiencia) / Baja (integridad)
**Ubicación:** `src/consolidador.py:1258-1261` (`if n > 0: marcar_procesado(...)`)
**Descripción:** Los archivos con 0 filas nunca se marcan como procesados → se re-parsean **todos los días para siempre**. Con meses de acumulación de archivos AF vacíos, el tiempo de consolidación crece linealmente. (Existe `scripts/limpiar_gastos_procesados.py`, lo que confirma que este comportamiento ya generó fricción.)
**Impacto:** Degradación progresiva del pipeline diario; ruido en logs que entierra errores reales. **Prioridad:** #15.

---

**ID:** ETL-004
**Severidad:** Media
**Ubicación:** `src/consolidador.py:223, 435, 794, 823, 905` (`except:` desnudos)
**Descripción:** Cinco `except:` sin tipo capturan también `KeyboardInterrupt`/`SystemExit` y cualquier bug de programación, tratándolos como "dato malformado".
**Impacto:** Un typo introducido en un refactor se manifestaría como "montos en 0", no como stacktrace. **Prioridad:** #16.

---

**ID:** DEAD-001
**Severidad:** Media (por su contenido, no por ser código muerto)
**Ubicación:** `scratch/` completo (8 archivos, todos de julio 2026)
**Descripción:** Código muerto post-uso: `check_db.py` y `check_risks.py` (diagnóstico one-shot **con password**, ver SEC-001), `rewrite_python.py` y `rewrite_script.py` (parcheadores regex de `scripts_satelite/reporte_rutas_criticas.py`, ya aplicados — un re-run accidental corrompería ese archivo), `rotate_staging_password.py` (rotación ya ejecutada, **con password vieja**), `test_excel_query.py`, `send_excel_model.py` (prototipo de envío de mail que duplica `send_report_email.py`), `Alertas_Loss_Prevention.xlsx` (dato, no código).
**Impacto:** `rewrite_*.py` son destructivos si se ejecutan dos veces. **Prioridad:** #17 (limpiar tras rotar credencial).

---

**ID:** DEAD-002
**Severidad:** Media
**Ubicación:** Raíz del proyecto (~22 scripts one-off)
**Descripción:** `dump_sql.py` … `dump_sql5.py` (5 variantes), `fix_235*.py` (6 variantes de un mismo fix de Metabase), `fix_dashboard_78.py`, `fix_mappings.py`, `fix_params.py`, `get_dash_info.py`, `get_fields.py`, `test_dash.py`, `test_login.py`, `wait_metabase.py`, `diag_dash.py`, `diagnose.py`, `diagnostico_metabase.py`, `sync_db.py`, `find_ventas.sh`, `backfill_gastos_mayo.py` (backfill ya aplicado). La carpeta `archive/` que CLAUDE.md documenta como destino de código muerto **no existe**.
**Impacto:** Imposible distinguir a simple vista qué es pipeline y qué es basura; scripts de fix apuntando a cards/dashboards de Metabase podrían re-ejecutarse por error. **Prioridad:** #18.

---

**ID:** DOC-001
**Severidad:** Media
**Ubicación:** `CLAUDE.md` vs realidad del repo
**Descripción:** Drift documental verificado: (a) `deploy_patch.exp` referenciado pero **no existe** (hoy: `deploy.sh`, `deploy_hostinger.sh`); (b) `archive/` documentado pero no existe; (c) scheduler documentado a las 06:00, código dice `08:00` (`src/scheduler.py`); (d) descargas documentadas en `./descargas/` raíz, código usa `./descargas/{TENANT_ID}` (`config.py:226`); (e) `config.py` documentado como single-tenant con `ID_EMPRESA`, hoy es multi-tenant con `TENANTS_CONFIG`; (f) existe dashboard 78 (`fix_dashboard_78.py`, `metabase_tools/backup_dash78/`) no mencionado.
**Impacto:** El propio asistente de IA y cualquier programador nuevo operan con un mapa desactualizado — en un proyecto sin git, la doc es el único mapa. **Prioridad:** #19.

### 🟢 Bajas / Informativas

---

**ID:** DEP-002 · **Severidad:** Baja · **Ubicación:** `requirements.txt:4`
`requests==2.31.0` tiene CVEs conocidos corregidos en 2.32.x (verificación de certificados, `Session` con `verify=False` persistente). Actualizar en ventana controlada — los agentes lo usan para los POST AJAX.

**ID:** DEAD-003 · **Severidad:** Baja · **Ubicación:** `src/scheduler.py.bak`, `datalive.db` (raíz)
Backup manual y base SQLite legacy (el sistema migró a PostgreSQL). Confunden y pesan en OneDrive.

**ID:** AGT-001 · **Severidad:** Baja · **Ubicación:** `agents/retry_agent.py:29-32`
`_save()` escribe `retry_queue.json` sin try/except: un disco lleno o un conflicto de lock de OneDrive tira una excepción no controlada dentro del flujo de manejo de errores (el peor lugar). El resto de agentes tiene cobertura try/except razonable en sus métodos principales (verificado: auth 3, comprobantes 3, orchestrator 11, report 15, AF 15).

**ID:** SEC-004 · **Severidad:** Baja · **Ubicación:** `.env`, `.env.staging` (modo 644)
Legibles por cualquier usuario local y sincronizados a OneDrive. `chmod 600` + evaluar excluir de la sincronización.

**ID:** INF-001 · **Severidad:** Informativa · **Ubicación:** `database.py:44-60`
Pool `maxconn=20` con validación `SELECT 1` por conexión: correcto. El bucle de reintentos de `get_pg_connection` no tiene backoff, pero es aceptable para conexiones locales.

**ID:** INF-002 · **Severidad:** Informativa · **Ubicación:** `config.py:39-96`
✅ Verificado: las 48 sucursales de `todas_las_sucursales` tienen entrada en `sucursales_nombres` (48/48). Los 4 reportes de `TODOS_LOS_REPORTES` tienen `endpoint` y `url_pagina` definidos.

---

## Fase 3 — Análisis de Dependencias

| Hallazgo | Módulos que dependen | Qué puede romperse al corregir | Pruebas obligatorias antes/después |
|---|---|---|---|
| SEC-001 (rotar password) | Todo lo que conecta al VPS: scraper Docker, Metabase (DB id=2), `refresh_staging_data.sh`, túneles locales | Metabase pierde conexión a la DB si no se actualiza su datasource; el contenedor `scraper_datalive` falla al arrancar si su env no se actualiza | Antes: inventariar TODOS los consumidores de `app_user` (grep + panel Metabase). Después: `SELECT 1` desde cada consumidor + run manual del scraper + refresh de un dashboard |
| GOV-001 (git init) | Ninguno en runtime | Nada en runtime. Riesgo: commitear secretos si el `.gitignore` no está listo ANTES del primer commit | Verificar `git status` no incluye `.env*`, `descargas/`, `datalive.db`, `metabase-data/`, `venv/`, `logs/`, `scratch/` |
| DB-001 (constraint ventas) | `consolidador.importar_ventas`, `v_ventas_enriquecidas` → `v_kpis_diarios` → `mv_kpis_diarios` → `bi_kpis_diarios` → dashboard 77/78; `validate_daily_load.py`; `v_ventas_tiendas`/`v_metabase_rentabilidad` | Una migración de constraint con duplicados preexistentes **falla en el ALTER**; deduplicar antes. Las vistas dependientes no cambian de definición pero sí de resultados | Antes: query de conteo de duplicados (Fase 4). Después: re-run de `validate_daily_load.py`, comparar `SUM(total_vtas)` por mes antes/después, refresh `mv_kpis_diarios` |
| DB-002 (dedupe gastos) | `importar_gastos`, `importar_gastos_af`, `importar_gastos_periodo_consolidado`, `clasificador.py`, `v_gastos_clasificados`, ratio gasto/venta de KPIs | Añadir `turno`/hora a la clave puede **duplicar históricos** al reimportar; el clasificador procesa filas nuevas (`tipo_gasto_auto IS NULL`) | Congelar baseline `SUM(monto) GROUP BY sucursal, mes` y comparar post-cambio |
| ETL-001/002/004 (consolidador) | `run_daily_pipeline.sh` interpreta exit codes; `RetryAgent` reencola en fallo | Convertir fallos silenciosos en errores duros puede hacer que archivos históricos "sucios" que hoy pasan empiecen a fallar → pipeline en WARNING permanente | Corpus de regresión: re-parsear (sin insertar) el histórico de `descargas/` y comparar conteos por parser |
| SCR-001/002 (selectores/endpoints) | Los 4 agentes + `scripts/pedidos_fabrica_sidebar.py`; protocolo CLAUDE.md de edición de agentes | Un typo al mover un selector rompe el scraping nocturno completo | Protocolo CLAUDE.md: `src/auditor.py` baseline → cambio → `main.py reportes` con `DIAS_ATRAS=1` → comparar |
| SCR-003 (timeout scheduler) | Contenedor `scraper_datalive`; advisory lock; registro `system_status` | Un timeout demasiado corto mata runs legítimos largos (backfills) | Medir duración histórica de runs en `logs/scheduler.log`; fijar timeout = p99 × 2 |
| DEP-001 (requirements) | Dockerfile del scraper (rebuild instala requirements), dashboard Streamlit | Pinnear una versión de streamlit incompatible con `app.py` actual | `pip install -r` en venv limpio + `streamlit run dashboard/app.py` + import de todos los módulos |
| DEAD-001/002 (limpieza) | Nada debería depender — verificar con grep antes de mover | `send_excel_model.py` importa de `scripts_satelite/` — confirmar que ningún cron/script lo invoca | `grep -r` del nombre de cada archivo en `*.sh`, crontabs y `docs/` antes de mover |

**Cadena crítica a memorizar:** `consolidador` → tablas → vistas Layer 1 → `v_kpis_diarios` → `mv_kpis_diarios` → `bi_*` → Metabase. Todo fix de datos debe validarse a lo largo de la cadena completa, y `mv_kpis_diarios` **no se actualiza sola**: requiere `SELECT refresh_mv_kpis()`.

---

## Fase 4 — Plan de Reparación Quirúrgica (para el próximo agente)

> Ningún paso incluye código final. Son estrategias de intervención con precauciones y rollback.

### Bug: SEC-001 — Credencial de producción expuesta
**Objetivo:** Invalidar la password filtrada y eliminar toda copia en texto plano.
**Pasos lógicos:**
1. Inventariar consumidores de `app_user`: contenedor scraper (env), Metabase datasource (Admin → Databases), scripts `refresh_staging_data.sh` / `manage_staging.sh`, cualquier túnel local al puerto 15433.
2. Generar password nueva con el procedimiento ya normado en CLAUDE.md (`secrets.token_urlsafe(32)` dentro de un proceso Python, aplicada por query parametrizada `ALTER USER ... WITH PASSWORD %s` — nunca por string ni argumento de comando).
3. Actualizar `.env`/`.env.staging` locales y del VPS por stdin/editor (no por `echo`/`sed` con el valor en el comando), y el datasource de Metabase por su UI.
4. Verificar conectividad de cada consumidor leyendo la credencial del `.env` (script reporta solo OK/tipo de error).
5. Borrar `scratch/check_db.py`, `scratch/check_risks.py`, `scratch/rotate_staging_password.py` (o vaciar las credenciales si se quieren conservar como plantilla). Buscar la password vieja con grep en todo el árbol para confirmar cero restos.
6. Revisar en el VPS `pg_hba.conf`/firewall: confirmar que 15433 no está expuesto a internet sin restricción de IP.
**Precauciones:** NO rotar en horario del scheduler (08:00 servidor); NO tocar el usuario `postgres` local (5433) — el hallazgo es del cluster VPS; NO imprimir la password nueva en chat/logs/stdout compartido.
**Rollback:** conservar la password anterior en el gestor de secretos hasta verificar los N consumidores; `ALTER USER` de vuelta si algo crítico queda fuera del inventario.
**Criterios de aceptación:** grep de ambas passwords viejas devuelve 0 resultados en el árbol; scraper nocturno corre OK; dashboards de Metabase cargan; `docker logs scraper_datalive` sin errores de auth.

### Bug: GOV-001 — Sin control de versiones
**Objetivo:** Repositorio git funcional sin filtrar secretos ni datos.
**Pasos lógicos:**
1. Redactar `.gitignore` ANTES de `git init`: `.env*` (excepto `.env.example`), `venv/`, `descargas/`, `debug_screenshots/`, `logs/`, `scratch/`, `datalive.db`, `metabase-data*/`, `*.bak`, `*.xlsx`, `looker_studio/`.
2. `git init` + commit inicial SOLO tras ejecutar SEC-001 (no fosilizar la password filtrada en el historial).
3. Remoto privado (GitHub) + push. Evaluar mover el working tree fuera de OneDrive y dejar OneDrive solo para datos, o al menos excluir `venv/` y `.git/` de la sincronización (los locks de OneDrive corrompen repos git activos).
**Precauciones:** NO commitear `deploy*.sh` sin revisarlos línea a línea por secretos; NO usar `git add .` a ciegas en el primer commit — revisar `git status` completo.
**Rollback:** trivial (`rm -rf .git` no toca el working tree).
**Criterios de aceptación:** `git log` con commit inicial limpio; `git ls-files | grep -E "\.env|\.db|xlsx"` vacío (salvo `.env.example`).

### Bug: DB-001 — Constraint de ventas inefectiva
**Objetivo:** Garantizar unicidad real por (fecha, sucursal) considerando `cod_caja` NULL, sin perder datos.
**Pasos lógicos:**
1. **Diagnóstico primero** (read-only): contar duplicados existentes — `SELECT fecha, sucursal, COUNT(*) FROM ventas WHERE cod_caja IS NULL GROUP BY 1,2 HAVING COUNT(*) > 1`. Si hay filas, cuantificar impacto en `total_vtas` por mes.
2. Decidir estrategia según versión de PostgreSQL: PG15+ permite `UNIQUE NULLS NOT DISTINCT`; alternativa universal: índice único parcial sobre `(fecha, sucursal)` `WHERE cod_caja IS NULL` + mantener la constraint actual para el caso poblado. Nota: `ON CONFLICT` debe referenciar el índice/constraint correcto — verificar compatibilidad con `ON CONFLICT (fecha, sucursal, cod_caja)` existente en `consolidador.py:312` (probablemente exija cambiar la cláusula a `ON CONFLICT ON CONSTRAINT ...` o ajustar las columnas).
3. Deduplicar ANTES del ALTER (conservando la fila de menor `fecha_carga`), dentro de una transacción con conteos de control pre/post.
4. Nueva migración datada en `sql/migrations/` (one-shot, siguiendo la convención), aplicada primero en local, luego en VPS en ventana fuera del scheduler.
5. Repetir análisis para `ventas_producto` (misma patología, `init.sql:135`).
**Precauciones:** NO modificar schema sin migración explícita en transacción atómica (regla CLAUDE.md); NO dropear `v_ventas_tiendas`/`v_metabase_rentabilidad` — si el ALTER las invalida, recrearlas en el mismo bloque; NO correr durante el run diario.
**Rollback:** la migración debe incluir sección de reversa (DROP del índice nuevo, restore de constraint); backup lógico de `ventas` (`pg_dump -t ventas`) antes de deduplicar.
**Criterios de aceptación:** query del paso 1 devuelve 0; `validate_daily_load.py` exit 0; `SUM(total_vtas)` mensual coincide con baseline salvo los duplicados removidos documentados; import de un archivo repetido con otro nombre inserta 0 filas.

### Bug: DB-002 — Dedupe de gastos colapsa gastos legítimos
**Objetivo:** Distinguir gastos idénticos reales sin duplicar el histórico.
**Pasos lógicos:**
1. Cuantificar (read-only): buscar en los Excel fuente de un mes muestral cuántas filas idénticas (fecha, sucursal, descripcion, monto) existen y comparar contra filas en DB — eso mide el subregistro real.
2. Decidir con negocio: si el subregistro es material, incluir `turno` en la clave natural (columna ya existente) o un contador de ocurrencia por archivo.
3. Migración de constraint + ajuste del `ON CONFLICT` en los tres importadores de gastos (`importar_gastos`, `importar_gastos_af`, `importar_gastos_periodo_consolidado`) en el mismo cambio.
4. NO reimportar histórico en el mismo paso — la ampliación de clave aplica hacia adelante; el backfill retroactivo es decisión separada con su propio plan.
**Precauciones:** el dedupe actual también protege contra re-scrapes solapados (ventana `AF_DIAS_ATRAS=7` reimporta 7 días cada noche) — la clave nueva debe seguir bloqueando ese caso: `turno` viene del archivo y es estable entre re-scrapes, un `ROW_NUMBER` de ocurrencia también lo sería; validar con un re-import simulado del mismo archivo. NO tocar `tipo_gasto` (read-only por regla).
**Rollback:** reversa de migración; los importadores viejos siguen funcionando con la constraint vieja.
**Criterios de aceptación:** re-import del mismo archivo → 0 filas nuevas; archivo con 2 gastos idénticos en turnos distintos → 2 filas; baseline `SUM(monto)` intacto para datos previos.

### Bug: ETL-001 — Fallos silenciosos del consolidador
**Objetivo:** Que el dato malformado se vea, sin volver frágil el pipeline.
**Pasos lógicos:**
1. Añadir contadores por archivo: filas leídas / insertadas / con defaults aplicados. `safe()` y `parse_currency()` deben poder reportar (callback o contador global) cuándo aplicaron default.
2. Definir umbral: si >X% de filas de un archivo usaron default en montos → el archivo se reporta como WARNING y NO se marca procesado (permitiendo reintento tras fix).
3. Propagar al exit code: `consolidador.py` termina con código ≠0 si `errores` no está vacío, para que `run_daily_pipeline.sh` (que ya tiene semántica 0/1/2) lo refleje.
4. Reemplazar los 5 `except:` desnudos por `except (ValueError, TypeError)` (ETL-004) y hacer que `parse_date_to_iso` devuelva `None` en vez del string crudo (ETL-002), con log del valor rechazado.
**Precauciones:** NO convertir warnings en aborts totales — un archivo malo no debe frenar los otros 200; mantener el contrato del loop (continúa por archivo). Validar contra el histórico completo de `descargas/` en modo dry-run antes de desplegar.
**Rollback:** cambio solo de código (sin schema); revertir el archivo si el pipeline entra en WARNING permanente.
**Criterios de aceptación:** archivo con monto corrupto inyectado en dry-run produce WARNING visible y exit code 1; el resto de archivos se procesa normal; corpus histórico produce los mismos conteos de inserción que antes.

### Bug: SEC-002 — DDL con f-string en `database.py`
**Objetivo:** Eliminar la interpolación insegura y sacar el DDL del camino de lectura.
**Pasos lógicos:**
1. Sustituir las f-strings por `psycopg2.sql.SQL(...).format(sql.Identifier(db_schema))` en `CREATE SCHEMA` y `SET search_path`.
2. Añadir validación de allowlist del nombre de schema (regex `^[a-z_][a-z0-9_]{0,62}$`) al leerlo de `tenants`.
3. Mover `CREATE SCHEMA IF NOT EXISTS` fuera de `get_pg_connection`: a un paso explícito de provisión de tenant (script de alta), no a cada conexión.
**Precauciones:** el flujo actual crea el schema on-demand — antes de quitarlo, confirmar que los schemas de tenants activos ya existen (`\dn` en ambos Postgres); no romper el caso `tenant_slug=None` → `public`.
**Rollback:** cambio local de un archivo; revert directo.
**Criterios de aceptación:** conexión con tenant válido funciona; slug con caracteres ilegales es rechazado con error claro; usuario de app puede operar sin privilegio `CREATE` permanente (verificación posterior de privilegios, opcional).

### Bug: QA-001 — Consolidador sin tests
**Objetivo:** Red de seguridad mínima antes de tocar ETL-001/DB-001/DB-002.
**Pasos lógicos:**
1. Fixture corpus: copiar 1-2 archivos reales (anonimizados si hace falta) por cada uno de los 15 parsers a `test/fixtures/`.
2. Tests de caracterización: para cada parser, asertar conteo de filas y suma de montos del fixture (capturan el comportamiento ACTUAL, bugs incluidos).
3. Tests unitarios de `safe`, `parse_currency` (los 4 formatos monetarios), `parse_date_to_iso` (6 formatos + caso fallido), `leer_html_xls` (HTML disfrazado vs xlsx real).
4. Runner sin DB: los tests de parsers no deben requerir PostgreSQL (separar parseo de inserción ya es posible — los importadores arman `datos` antes de `ejecutar_lote_pg`).
**Precauciones:** los `.xls` de anti_fraude son HTML — los fixtures deben conservar ese formato exacto; no commitear datos sensibles de cliente al repo nuevo.
**Criterios de aceptación:** `pytest test/` verde en venv limpio sin Docker levantado (para los parsers); los tests fallan si se altera el orden de columnas de un parser.

### Bug: SCR-003 — Scheduler sin timeout
**Objetivo:** Que un cuelgue de Playwright cueste una noche, no una semana.
**Pasos lógicos:**
1. Medir p99 de duración de runs en `logs/scheduler.log`.
2. Añadir `timeout=` a ambos `subprocess.run` (sugerencia: p99 × 2, típicamente 2-4h) y manejar `TimeoutExpired` como fallo normal (entra al flujo de reintentos existente).
3. Considerar liberar la conexión DB tras tomar el lock y reabrirla al final (el advisory lock es de sesión — requiere decidir entre lock de sesión con conexión dedicada mínima o `pg_advisory_lock` transaccional). Documentar la decisión.
**Precauciones:** NO matar runs legítimos de backfill — si `descarga_historica.py` comparte scheduler, exceptuarlo; el `finally` actual ya libera el lock, mantener esa garantía con timeout incluido.
**Rollback:** revert del archivo; el scheduler vuelve al comportamiento actual.
**Criterios de aceptación:** simular cuelgue (sleep infinito en un run de prueba) → el scheduler mata el proceso, libera lock, loguea error y el día siguiente corre normal.

---

## Fase 5 — Componentes que NO deben tocarse (Zonas Seguras)

| Componente | Por qué debe permanecer sin cambios |
|---|---|
| **Fallback AJAX→Playwright** (`report_agent.py`, `anti_fraude_agent.py`) | Diseño intencional documentado; es la resiliencia ante endpoints "inferidos". Regla explícita de CLAUDE.md. |
| **Evitar `networkidle`** en todos los agentes | El sitio Datalive tiene polling continuo; `networkidle` nunca se cumple. Cualquier "mejora" que lo reintroduzca colgará el login. |
| **`archivos_procesados`** (mecanismo y tabla) | Es la única barrera anti-duplicados efectiva hoy (ver DB-001). Borrarla o "optimizarla" antes de arreglar DB-001 multiplicaría duplicados. |
| **Advisory lock del scheduler** (`SCRAPER_LOCK_ID`) | Previene colisiones scraper manual vs programado. El patrón lock→try→finally→unlock está correcto. |
| **`RetryAgent` + `scratch/retry_queue.json`** | Backoff exponencial y re-login en AuthError funcionan; solo AGT-001 (try en `_save`) es mejorable, sin rediseño. |
| **Lectura dual `.xls`-HTML / `.xlsx`** (`leer_html_xls`) | Los `.xls` de anti_fraude son HTML disfrazado; el orden de intentos (read_html → read_excel) es deliberado. |
| **`metabase_tools/fix_metabase_reports.py` con `urllib`** | `import requests` cuelga en macOS por TCC. Regla explícita: nunca reescribir con requests. |
| **Orden de aplicación de vistas** (`v_ventas_enriquecidas` → `v_gastos_clasificados` → `v_kpis_diarios`) | Dependencia de capas; alterar el orden rompe la creación. |
| **`tipo_gasto` (columna original)** | Read-only por contrato; la clasificación vive en `tipo_gasto_auto`. |
| **`run_daily_pipeline.sh`** | `set -euo pipefail`, trap de cleanup y exit codes semánticos correctos. Solo se le añadirá la propagación del exit code del consolidador (ETL-001), nada más. |
| **Pool de conexiones + `PooledConnectionWrapper`** (`database.py:13-70`) | Devolución al pool en `close()` y rollback en `__exit__` correctos. |

---

## Fase 6 — Quick Wins

1. **Rotar la credencial filtrada y borrar los 3 scripts de `scratch/`** (SEC-001) — 1-2 h, riesgo bajo con el inventario de consumidores hecho, elimina el riesgo #1 del proyecto.
2. **Completar `requirements.txt`** (streamlit, plotly, sqlalchemy; quitar pydantic si se confirma sin uso) (DEP-001) — 15 min + prueba en venv limpio.
3. **`git init` con `.gitignore` correcto** (GOV-001) — 1 h, cero riesgo runtime, habilita todo lo demás (CI, code review, rollback).
4. **`timeout=` en los `subprocess.run` del scheduler** (SCR-003) — cambio de 2 líneas tras medir p99 en logs.
5. **Crear `archive/` y mover los ~22 scripts one-off de la raíz + limpiar `scratch/`** (DEAD-001/002/003) — 30 min con grep previo de referencias; reduce drásticamente el riesgo de re-ejecución accidental de `rewrite_*.py` y `fix_235*.py`.
6. **Reemplazar los 5 `except:` desnudos por excepciones tipadas** (ETL-004) — 20 min, riesgo casi nulo, gran mejora de diagnosticabilidad.
7. **Sincronizar CLAUDE.md con la realidad** (DOC-001: deploy scripts, hora del scheduler, multi-tenant, carpeta descargas, dashboard 78) — 1 h; en un proyecto sin git, la doc es el único mapa confiable.
8. **`chmod 600 .env .env.staging`** (SEC-004) — 1 min.

---

## Fase 7 — Backlog Priorizado

| Prioridad | ID | Problema | Esfuerzo | Riesgo de aplicar | Beneficio esperado |
|---|---|---|---|---|---|
| P0 | SEC-001 | Password de producción en texto plano en `scratch/` (×3 archivos) | 1-2 h | Bajo (con inventario de consumidores) | Cierra exposición directa de la DB del cliente |
| P0 | GOV-001 | Sin repositorio git | 1 h | Nulo en runtime | Rollback, trazabilidad, habilita CI y review |
| P1 | DB-001 | UNIQUE de `ventas`/`ventas_producto` inefectiva con `cod_caja` NULL | 0.5 día (diagnóstico) + 0.5 día (migración) | Medio (migración + dedupe) | Integridad real de la tabla core; KPIs confiables |
| P1 | QA-001 | Consolidador (15 parsers) sin ningún test | 1-2 días | Nulo | Red de seguridad para P1/P2; requisito previo de ETL-001 |
| P1 | ETL-001 | Montos malformados → 0 silencioso; errores no afectan exit code | 1 día (tras QA-001) | Medio (falsos WARNING iniciales) | Fin de la pérdida silenciosa de datos |
| P1 | DB-002 | Dedupe de gastos colapsa gastos legítimos idénticos | 0.5 día (cuantificar) + 0.5 día (migración) | Medio | Cifra de gastos correcta — core del producto anti-fraude |
| P2 | SEC-002 | f-string en `CREATE SCHEMA`/`search_path` (`database.py`) | 2-3 h | Bajo | Elimina inyección de 2ª orden; base sana para SaaS multi-tenant |
| P2 | SCR-003 | Scheduler sin timeout en subprocess; lock/conexión retenidos en cuelgues | 2 h | Bajo | Un cuelgue cuesta 1 noche, no días |
| P2 | DEP-001 | `requirements.txt` incompleto (streamlit/plotly/sqlalchemy) + deps fantasma | 1 h | Bajo | Rebuilds de Docker y onboarding reproducibles |
| P2 | DEAD-001/002 | ~30 scripts one-off en raíz y `scratch/` (algunos destructivos si se re-ejecutan) | 0.5 día | Bajo (grep previo) | Superficie de error accidental reducida; repo legible |
| P2 | CFG-001 | `REPORTES_ACTIVOS_IDS=["ventas"]` — ¿decomisos/ajustes apagados a propósito? | 1 h (verificar con operador + datos) | Nulo (solo verificar) | Confirma o descarta pérdida de series de datos |
| P3 | ETL-002 | `parse_date_to_iso` devuelve string crudo si falla | 1 h (con QA-001) | Bajo | Evita basura en columnas fecha TEXT |
| P3 | ETL-003 | Archivos vacíos re-parseados eternamente | 2 h (decisión de diseño) | Bajo | Pipeline diario más rápido; logs limpios |
| P3 | ETL-004 | 5 `except:` desnudos en consolidador | 20 min | Casi nulo | Bugs visibles como bugs, no como "dato en 0" |
| P3 | SCR-001/002 | ~30 selectores CSS + 6 endpoints AF hardcodeados en agentes | 1 día (con protocolo de validación) | Medio (typo rompe scraping) | Mantenimiento centralizado ante cambios del sitio |
| P3 | SEC-003 | Defaults fail-open `"tu_password_seguro"` | 30 min | Bajo | Errores de config fallan ruidosamente |
| P3 | DOC-001 | CLAUDE.md desincronizado (6 drifts verificados) | 1 h | Nulo | El mapa vuelve a coincidir con el territorio |
| P4 | DEP-002 | `requests==2.31.0` con CVEs conocidos | 1 h + regresión de agentes | Medio (los agentes dependen de requests) | Higiene de seguridad |
| P4 | AGT-001 | `retry_agent._save()` sin try/except | 15 min | Nulo | Robustez del flujo de error |
| P4 | SEC-004 | `.env` con permisos 644 + sincronizado a OneDrive | 15 min | Nulo | Menor exposición local/nube |

**Regla de secuencia:** QA-001 (tests) va ANTES que ETL-001, DB-001 y DB-002. GOV-001 (git) va después de SEC-001 (no fosilizar la password en el historial) y antes de cualquier cambio de código.

---

## Fase 8 — Riesgos Estratégicos

### Impacto ALTO / Probabilidad ALTA
- **Fragilidad estructural del scraping (dependencia total de un tercero):** todo el negocio depende de que Datalive no cambie su HTML/endpoints. Los ~30 selectores dispersos (SCR-001) y los endpoints "inferidos" amplifican el golpe cuando ocurra. Mitigación existente (fallback browser, retry) es buena pero reactiva. **Recomendación:** centralizar selectores + monitoreo de "shape" de los datos descargados (conteo de columnas/filas esperadas por reporte).
- **Operación unipersonal sin versionado ni CI (GOV-001 + QA-001):** el bus factor es 1 y el entorno de trabajo (OneDrive) puede corromper el estado. Cualquier incidente serio hoy se debuggea sin diff, sin historial y sin tests.

### Impacto ALTO / Probabilidad MEDIA
- **Integridad de datos como riesgo reputacional (DB-001, DB-002, ETL-001):** el producto vende auditoría anti-fraude; un cliente que detecte que los propios números del auditor están duplicados o subregistrados es un churn casi seguro. Este es el riesgo de negocio dominante del backlog.
- **Seguridad de credenciales (SEC-001, SEC-004):** patrón cultural, no incidente aislado — el proyecto ya tiene reglas escritas de secretos que el código de `scratch/` viola. Sin un gestor de secretos y sin git hooks (imposibles sin git), se repetirá.

### Impacto MEDIO / Probabilidad MEDIA
- **Escalabilidad del modelo multi-tenant naciente (SEC-002 + `core/tenant_manager.py`):** la base multi-tenant (schemas por tenant, RLS con `app.current_tenant_id`) ya se está construyendo sobre `database.py` con DDL interpolado y `CREATE SCHEMA` en el camino caliente. Corregir SEC-002 ahora cuesta horas; con 10 tenants costará semanas. La ruta SaaS (docs de `architecture/`) depende de este cimiento.
- **Rendimiento del pipeline diario (ETL-003 + crecimiento lineal de `descargas/`):** el re-parseo eterno de archivos vacíos y el `rglob` sobre una carpeta que solo crece degradarán el run nocturno de forma gradual e invisible hasta que choque con la ventana horaria.
- **Deriva documental (DOC-001):** en un flujo asistido por IA (este proyecto usa Claude Code con CLAUDE.md como contrato), la doc desactualizada no es cosmética: produce acciones automatizadas equivocadas (ej.: buscar `deploy_patch.exp` inexistente, asumir hora 06:00).

### Impacto MEDIO / Probabilidad BAJA
- **Dependencias desactualizadas (DEP-002):** requests/playwright/pandas pinneados a versiones de 2024; el riesgo crece con el tiempo. Programar una ventana trimestral de actualización con la regresión de agentes como gate.
- **Metabase como SPOF de entrega:** los dashboards 77/78 y sus reparaciones viven en scripts one-off contra una instancia concreta (v0.60). Sin export/versionado de definiciones de cards (imposible bien hecho sin git), reconstruir Metabase desde cero depende de `build_forensic_dashboard.py` estando al día.

---

*Informe generado en modo Read-Only absoluto. Ningún archivo de código, base de datos, contenedor o configuración fue modificado durante esta auditoría. Único artefacto producido: este documento.*

---

## Addendum 2026-07-07 — Hallazgos posteriores al informe original

**ID:** LOG-001 · **Severidad:** Alta · **Estado: ✅ RESUELTO** (rama `fix/log-001-sucursal-nameerror`)
El patrón de logging inyectado por `refactor.py` (03-jul) en los 7 agentes evaluaba `sucursal.get(...)` con el nombre desnudo cuando `sucursal` no existía en el scope → NameError latente en 139 llamadas, absorbido por los `try/except` amplios (scraper "ciego" al reportar). Detectado por el baseline de ruff (254× F821). Fix: helper `core.logger.suc_label(locals())`, seguro por contrato y cubierto por `test/test_logger.py`.

**ID:** LOG-002 · **Severidad:** Alta · **Estado: ✅ RESUELTO** (misma rama)
`anti_fraude_agent.py:892` usaba la variable inexistente `carpeta` (el parámetro real de `_browser_export` es `destino`) → todo scrape exitoso de la vía fallback-browser crasheaba al guardar el Excel y el dato se perdía en silencio. Estaba enterrado entre los 254 F821. Fix: `destino.parent`.

**Lección para Fase 8:** confirma el riesgo "reescrituras masivas sin verificación" — `refactor.py` introdujo LOG-001 exactamente así. Toda reescritura mecánica futura exige el gate `ruff --select F821` = 0 y pytest en verde (ya codificado en `ai-ops/checklists/VALIDATION.md`).
