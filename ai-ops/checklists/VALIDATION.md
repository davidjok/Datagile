# ✅ Checklist de Validación — Pipeline [Ejecución] → [Validación]

Protocolo obligatorio antes de cada commit que toque código. Copiar este bloque
en la descripción del cambio y marcar cada ítem. Si un ítem no aplica, marcar
con `N/A` y justificar en una línea.

## Pre-commit

- [ ] **pytest** — `python3 -m pytest test/ -v` en verde (mínimo:
      `test/test_consolidador.py`, 57 tests). Si el cambio toca un parser,
      añadir/actualizar su test en el MISMO commit.
- [ ] **ruff** — `python3 -m ruff check .` sin errores NUEVOS respecto al
      baseline (ver `ruff-baseline` en este directorio si existe).
- [ ] **Secrets scan** — `git diff --cached | grep -inE "(password|passwd|token|secret|api_key)\s*[=:]"`
      sin credenciales literales. Nunca commitear valores reales — solo
      lecturas de `.env` / variables de entorno.
- [ ] **Dependency scan** — si se añadió un `import` nuevo, está reflejado en
      `requirements.txt` con versión pinneada. Sin dependencias fantasma.
- [ ] **Doc update** — si el cambio altera schema, pipeline, endpoints o
      comportamiento operativo: actualizar `CLAUDE.md` / `docs/` / ADR
      correspondiente en el mismo commit.
- [ ] **Commit** — mensaje en formato convencional (`tipo(ámbito): descripción`),
      `CHANGELOG.md` actualizado en la sección `[Unreleased]`, y `git push
      origin main` (el remoto oficial es github.com/davidjok/Datagile).

## Reglas de oro (heredadas de CLAUDE.md — no negociables)

- NO tocar `tipo_gasto` (read-only) ni hacer INSERT directo en `ventas`.
- NO aplicar migraciones de `sql/migrations/` más de una vez.
- NO usar `networkidle` en Playwright.
- Cambios de schema SOLO vía migración datada en transacción atómica.
- Protocolo de agentes: baseline `src/auditor.py` antes y después del cambio.
