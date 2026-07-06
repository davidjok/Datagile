# Tech Debt Log

- Credencial Datalive expuesta en backup histórico, rotación pendiente del lado del cliente/tercero, riesgo aceptado documentado el 2026-07-02.
- RLS retirado de public.ventas — no aplica sin columna tenant_id; aislamiento multi-tenant es por schema. Revisar en Etapa 9 si se adopta RLS con tenant_id real.

- **~~Columna `public.ventas.fecha` y `fecha_carga` de tipo TEXT~~ → ✅ RESUELTO EN STAGING (2026-07-04)**
  - **Migración ejecutada:** [`20260704_staging_fecha_text_to_date.sql`](file:///Users/david.jok/Library/CloudStorage/OneDrive-Personal/04-%20Softwares/DataAgile/sql/migrations/20260704_staging_fecha_text_to_date.sql)
  - **Alcance:** `ventas.fecha` → DATE, `ventas.fecha_carga` → TIMESTAMPTZ, `gastos.fecha` → DATE, `decomisos.fecha` → DATE
  - **Conteos validados:** ventas 6.079, gastos 6.468, decomisos 4.017 — sin pérdida de datos.
  - **Backup pre-migración:** `/root/AuditFlow/backups/staging_pre_migration_fecha_20260704_181050.sql`
  - **Hallazgo:** `public.dim_fechas.fecha_iso` es TEXT — los JOINs en las vistas usan `fecha::text` para compatibilidad. Pendiente evaluar migrar `dim_fechas.fecha_iso` a DATE también.
  - **Vistas extra eliminadas por CASCADE (no en repo):** `v_ebitda_operativo`, `v_store_scoring_v2`, `v_auditoria_nominas_v2`, `v_alertas_auditoria`, `v_auditoria_gastos_duplicados`, `v_auditoria_proveedores`, `v_gastos_niif`, `v_gastos_niif_resumen`, `v_metabase_mermas`, `v_metabase_rentabilidad`, `v_reconciliacion_caja`, `v_triangulacion_merma`, `v_ventas_tiendas`, `v_productos_clasificados`, y vistas en schema `cliente_tde`. Recrear antes de migrar a producción.
  - **⚠️ Pendiente producción:** Validar en staging por ≥1 semana antes de ejecutar en `postgres_datalive`.
