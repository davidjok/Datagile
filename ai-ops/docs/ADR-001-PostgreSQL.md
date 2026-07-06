# ADR-001 — PostgreSQL como base de datos única (sustituyendo SQLite)

| Campo | Valor |
|---|---|
| **Estado** | ✅ Aceptada (implementada; ADR retroactivo) |
| **Fecha decisión** | ~2026-05 (migración completada; documentada 2026-07-07) |
| **Decisores** | David (owner) |
| **Contexto técnico** | Pipeline diario de scraping → consolidación → BI para 48 sucursales |

## Contexto

El sistema nació con **SQLite** (`datalive.db`) como almacén único: suficiente
para el prototipo local de un solo proceso. Al evolucionar a plataforma de
Inteligencia Operativa con clientes reales, aparecieron límites duros:

1. **Concurrencia**: SQLite serializa escrituras a nivel de archivo. El sistema
   necesita escritores/lectores simultáneos: scheduler nocturno, consolidador,
   Metabase refrescando dashboards, scripts satélite y validaciones.
2. **BI**: Metabase y las vistas analíticas (window functions, vistas
   materializadas con `refresh_mv_kpis()`, `dim_fechas`) requieren un motor SQL
   completo. SQLite no soporta vistas materializadas ni `to_date()` nativo.
3. **Despliegue**: la producción vive en un VPS (Hostinger) con Docker; un
   archivo `.db` compartido entre contenedores es frágil (locks NFS/bind-mount).
4. **Multi-tenant (roadmap SaaS)**: el aislamiento por cliente exige schemas
   por tenant y Row-Level Security (`app.current_tenant_id`) — inexistentes
   en SQLite.
5. **Integridad**: constraints `ON CONFLICT`, tipos `DATE` nativos y advisory
   locks (`pg_try_advisory_lock` en `src/scheduler.py`) para evitar dobles
   ejecuciones.

## Decisión

Usar **PostgreSQL** (contenedor `postgres_datalive`, puerto host 5433 en local;
cluster `postgres_cluster` en el VPS) como **única base de datos de escritura**.
Todo insert pasa por `database.py` (`ejecutar_lote_pg`, pool de conexiones
`ThreadedConnectionPool` 1–20 con wrapper de devolución al pool).

Durante la transición existió doble escritura SQLite+PG
(`ejecutar_doble_escritura*`, hoy marcadas DEPRECATED en `database.py`); la
fase de doble escritura terminó y SQLite quedó fuera del camino de datos.

## Consecuencias

**Positivas**
- Concurrencia real: scheduler, consolidador, Metabase y scripts conviven.
- Capa BI completa: vistas curadas en 3 niveles → `mv_kpis_diarios` → tablas
  `Bi_*` para Metabase con respuesta sub-segundo.
- Camino directo al SaaS multi-tenant (schemas + RLS ya iniciados).
- Tipos `DATE` nativos en `ventas`/`gastos`/`ventas_producto` (migración
  parcial: `decomisos` e `ingresos_mercaderia` siguen TEXT — deuda registrada).

**Negativas / deuda asumida**
- Dependencia de Docker y de credenciales gestionadas (origen del hallazgo
  SEC-001 del informe forense — mitigado en Sprint 1).
- `datalive.db` legacy sigue en la raíz como artefacto muerto (limpieza
  pendiente, hallazgo DEAD-003).
- Complejidad operativa: backups, `pg_hba.conf`, pooling y dos entornos
  (local 5433 / VPS 15433) que deben mantenerse alineados.

## Referencias

- `database.py` (pool, deprecations de doble escritura)
- `db/init.sql` (schema autoritativo)
- `ai-ops/docs/FORENSIC_AUDIT.md` (hallazgos SEC-001, DB-001, DEAD-003)
- `docs/ARCHITECTURE.md`, `docs/DATA_MODEL.md`
