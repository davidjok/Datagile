# Deploy Log

## 2026-06-04 — Fix database view dependencies & Metabase dashboard restoration

### Problem
After modifying and subsequently rolling back `v_gastos_clasificados` using `DROP VIEW ... CASCADE`, PostgreSQL automatically dropped the dependent view `v_kpis_diarios` (Layer 2 KPIs). This caused 6 critical Metabase cards to fail with the error: `relation "v_kpis_diarios" does not exist`.

### Diagnosis
- The drop statement on Layer 1 view used `CASCADE`, cascading drops to all downstream structures (including `v_kpis_diarios` and dependent structures).
- The existing utility script `scratch/deploy_and_materialize.py` was configured with incorrect staging container settings (`postgres_datalive` instead of `postgres_cluster`, database user `postgres` instead of `auditflow_admin`, and database name `datalive` instead of `postgres_datalive`), causing automatic deployments to fail.

### Changes Deployed

| File | Change |
|------|--------|
| `scratch/deploy_and_materialize.py` | Updated docker container to `postgres_cluster`, database user to `auditflow_admin`, and database name to `postgres_datalive` to match the Hostinger VPS configuration. |

### Verification
- **Execution**: Ran `python3 scratch/deploy_and_materialize.py` to restore all core views (`v_ventas_enriquecidas`, `v_gastos_clasificados`, `v_kpis_diarios`, `v_anomalias_operativas`, `v_store_scoring`) and rebuild their corresponding `bi_*` tables.
- **Audit**: Ran `scratch/_audit_dashboard.py` on the VPS to test all 30 dashboard cards in Metabase (Dashboard 78) across all tabs (Venta, Gastos, Variaciones, Stock, Finance).
- **Result**: Confirmed 30/30 cards returned data successfully (0 errors, 0 empty).
- **Git**: Committed and pushed `scratch/deploy_and_materialize.py` to the main repository branch.

---

## 2026-05-30 — Dynamic Pedidos a Fábrica Parsing & Detail Ingestion

### Problem
The factory dispatches/orders file format contains dynamic columns corresponding to stores. The store names and count can vary dynamically per file, and columns like "RESTANTE", "HACER", and "Prod. total" can be optionally present or shifted. The previous parser was hardcoded to specific columns and did not ingest individual store dispatch details.

### Diagnosis
- `pedidos_fabrica` only tracked the summary of factory orders.
- No detail table existed to store the quantity dispatched to each specific sucursal.
- Column headers shift depending on which stores sent orders that day.

### Changes deployed

| File | Change |
|------|--------|
| `src/consolidador.py` | Rewrote `importar_pedidos_fabrica` to dynamically locate the indices of "Producto", "STOCK", "TOTAL Pedido", "RESTANTE", "HACER", and "Prod. total". Dynamic mapping of store columns between "STOCK" and "TOTAL Pedido". Writes summaries to `pedidos_fabrica` and details to a new `pedidos_fabrica_detalle` table. Added try/except rollback for clasificador to prevent connection hangs. |
| `sql/migrations/20260530_fix_pedidos_fabrica_dynamic.sql` | Created tenant-aware migration that sets search path to `cliente_tde, public`, creates `pedidos_fabrica_detalle` table with indices, truncates old data, and resets `archivos_procesados` for factory order spreadsheets to trigger a clean backfill. |

### Deployment & Verification
- **Method**: Synced files to VPS `145.223.81.127` under `/root/AuditFlow/`.
- **Database Migration**: Executed migration script on VPS `postgres_cluster` container.
- **Consolidador Backfill**: Ran `docker exec -it scraper_datalive python src/consolidador.py` on the VPS to re-process historical files.
- **Verification**: Confirmed successful ingestion of summary and detail records (e.g. 11,512 rows loaded into `cliente_tde.pedidos_fabrica_detalle`).

---

## 2026-05-26 — Gastos pipeline fix + multi-tenant refactor

### Problem
Gastos stopped updating on May 8, 2026 (18 days stale). The Datalive portal's
per-sucursal gastos endpoint (`rp_gastos_excel_sformato.php`) returns empty HTML
templates (809 bytes) for all dates since May 9. Ventas continues updating
normally.

### Diagnosis
- `gastos.MAX(fecha) = 2026-05-08`, `ventas.MAX(fecha) = 2026-05-25`
- Datalive endpoint test: 3 strategies all return empty (sformato YYYYMMDD,
  _datos.php consolidated, sformato DD/MM/YYYY)
- Root cause: Datalive server-side — scraper can't fix what the server
  doesn't provide

### Changes deployed

| File | Change |
|------|--------|
| `agents/orchestrator.py` | `Path.mkdir(parents=True)` to fix crash on missing dirs; dual-path consolidation (tenant `CARPETA_SALIDA` + legacy `./descargas`) |
| `agents/report_agent.py` | Added gastos routing (`_sheet_gastos`), menu map entry "Gastos por periodo", consolidated AJAX endpoint as alternative download path |
| `config.py` | Multi-tenant refactor (`CARPETA_SALIDA`, `TODOS_LOS_REPORTES`); added gastos to `REPORTES_ACTIVOS_IDS` with consolidated endpoint |
| `src/consolidador.py` | Only mark files as processed when `n > 0` — empty gastos files stay unmarked and can be retried |
| `scripts/test_gastos_endpoint.py` | 3-strategy endpoint test (sformato YYYYMMDD, _datos.php, sformato DD/MM/YYYY) |
| `scripts/limpiar_gastos_procesados.py` | Dry-run cleanup of `archivos_procesados` for empty AF gastos |

### Deployment

- **Method**: rsync → Docker rebuild → container restart
- **Host**: 145.223.81.127 (Hostinger KVM)
- **Container**: `scraper_datalive` (auditflow-scraper image)
- **Compose file**: `docker-compose.staging.yml`
- **Fix applied**: `chown -R 10001:10001 /root/AuditFlow/logs/` for scheduler.log
  permission error (volume mount ownership mismatch)

### Current status
- Scraper running and actively scraping on VPS
- Gastos endpoint still empty from Datalive — no data expected until Datalive
  restores the gastos data on their side
- Ventas continues to update daily

### Rollback
```bash
git revert HEAD
git push origin main
# Then re-deploy via deploy_patch.exp
```
