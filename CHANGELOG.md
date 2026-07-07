# Changelog — Data Agile / AuditFlow

Formato basado en [Keep a Changelog](https://keepachangelog.com/es/1.1.0/).
Repositorio oficial: https://github.com/davidjok/Datagile

## [Unreleased]

### Fixed
- **LOG-001**: 139 llamadas de logging en los 7 agentes (`agents/`) evaluaban
  `sucursal.get(...)` con el nombre sin definir → NameError latente que los
  `try/except` amplios disfrazaban de "scrape fallido". Sustituidas por
  `core.logger.suc_label(locals())` (helper seguro por contrato). Gate de
  validación: `ruff check agents/ core/ --select F821` pasó de 254 errores a 0.
- **LOG-002** (descubierto por el gate): en `anti_fraude_agent._browser_export`
  la ruta de guardado usaba la variable inexistente `carpeta` → cada scrape
  exitoso del fallback browser crasheaba al guardar y se perdía el dato en
  silencio. Corregido a `destino.parent`.

### Added
- `ai-ops/docs/WORKPLAN.md` — plan operativo por días (Día 1–7 + semana 2)
  con asignación de modelo por tarea (Gemini diseño / Claude Code ejecución /
  humano decisiones) derivado del backlog forense.
- `test/test_logger.py`: 16 tests — contrato de `suc_label` + humo de
  compilación de los 7 agentes + verificación de patrón inseguro erradicado.
- `ai-ops/` — Engineering OS: verdad arquitectónica (`docs/`), biblioteca de
  agentes (`prompts/`) y protocolos de validación (`checklists/`).
- `ai-ops/docs/FORENSIC_AUDIT.md` — auditoría forense integral de 8 fases
  (2026-07-06), con credenciales citadas ya redactadas.
- `ai-ops/docs/ADR-001-PostgreSQL.md` — primera Architecture Decision Record.
- `ai-ops/checklists/VALIDATION.md` — checklist obligatorio pre-commit.
- `pyproject.toml` — configuración de `ruff` (linting) y `pytest`.
- `CHANGELOG.md` — este archivo.

## [Sprint 2] — 2026-07-07 — `bd78138`

### Added
- `test(consolidador)`: 57 tests unitarios de caracterización para
  `parse_currency`, `parse_date_to_iso` y `safe` (`test/test_consolidador.py`).
  Fijan el comportamiento actual — incluidos los defectos conocidos ETL-001 y
  ETL-002 del informe forense — como red de seguridad previa a refactors.
  No requieren PostgreSQL.

## [Sprint 1] — 2026-07-07 — `182cc67`

### Security
- Eliminados `scratch/check_db.py`, `scratch/check_risks.py` y
  `scratch/rotate_staging_password.py` (credenciales PostgreSQL en texto plano).
- Eliminado el default hardcodeado de `DB_PASSWORD` en
  `src/generate_risk_excel.py` — ahora exige la variable en `.env`.
- `scripts/rotate_db_pass.py`: generador de SQL de rotación de password
  (no se conecta a la DB; ejecución manual del `ALTER USER`).
- `.gitignore` estricto: `.env*` (salvo `.env.example`), `venv/`, `descargas/`,
  `logs/`, `scratch/`, `*.db`, `metabase-data*/`, `*.bak`, `archive/`,
  datos de negocio `*.xlsx`/`*.xls`. Corregidos dos bugs del `.gitignore`
  previo (`*.sql` excluía el código fuente SQL; entradas fusionadas).

### Added
- Repositorio git inicializado (commit inicial, 304 archivos, sin secretos
  ni datos de cliente en el índice — verificado con escaneo pre-commit).

### Pendiente (no cerrado por estos sprints)
- ⚠️ Rotación efectiva de la credencial filtrada (`scripts/rotate_db_pass.py`
  generado; el `ALTER USER` en el VPS es manual).
- Purga de los archivos borrados en la papelera/historial de versiones de OneDrive.
