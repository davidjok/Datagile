"""
metabase_audit_agent.py
─────────────────────────────────────────────────────────────────────────────
Forensic Audit Automation Agent for Metabase — Dashboard 77 "Centro de Auditoría"

Extrae y analiza:
  - Ratio Gasto/Venta (%) — Card/Metric
  - Ranking de Sucursales por Riesgo — Tabla completa
  - Top 15 Gastos / Detalle Forense — Filas marcadas 🔴 Riesgo (Top 20%)

Reglas de auditoría:
  - Sucursal con Ratio > 25% o semáforo 🔴 → critical_branches_red_flags
  - Descripción vaga ("Varios", "Ajuste", "Gastos generales") + Top 20% → suspicious_transactions
  - Cross-reference efectivo vs. online si existe columna % Efectivo

Uso:
  venv/bin/python metabase_tools/metabase_audit_agent.py \
      --fecha_desde 2026-01-01 \
      --fecha_hasta 2026-05-17 \
      --modelo "Franquicia" \
      --sucursal "Corrientes"

Output:
  audit_output.json   — JSON estructurado con hallazgos forenses
  metabase_tools/errors/timeout_YYYYMMDD_HHMMSS.png  — Screenshots de timeouts
"""

import os
import json
import argparse
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout

# ──────────────────────────────────────────────────────────────────────────────
# CONFIGURACIÓN: Variables de entorno (.env) o defaults
# ──────────────────────────────────────────────────────────────────────────────
load_dotenv()

METABASE_URL = os.getenv("METABASE_URL", "http://localhost:3000").rstrip("/")
USER         = os.getenv("METABASE_USER")
PASSWORD     = os.getenv("METABASE_PASS") or os.getenv("METABASE_PASSWORD")

# Umbral de riesgo de ratio gasto/venta (%)
RATIO_THRESHOLD = 25.0

# Keywords de descripciones vagas que elevan la sospecha de fraude
VAGUE_KEYWORDS = ["varios", "ajuste", "gastos generales", "otros", "misceláneos"]

# Directorio para screenshots de errores/timeouts
ERRORS_DIR = Path("metabase_tools/errors")


# ──────────────────────────────────────────────────────────────────────────────
# ARGUMENTOS
# ──────────────────────────────────────────────────────────────────────────────
def parse_arguments():
    parser = argparse.ArgumentParser(description="Agente de Auditoría Forense — Metabase Dashboard 77")
    parser.add_argument("--fecha_desde", type=str, default="2026-01-01",
                        help="Fecha inicio en formato YYYY-MM-DD")
    parser.add_argument("--fecha_hasta", type=str, default=datetime.now().strftime("%Y-%m-%d"),
                        help="Fecha fin en formato YYYY-MM-DD")
    parser.add_argument("--modelo", type=str, default=None,
                        help="Filtro por modelo de negocio (ej: 'Franquicia')")
    parser.add_argument("--sucursal", type=str, default=None,
                        help="Filtro por sucursal (ej: 'Corrientes')")
    parser.add_argument("--dashboard-url", type=str,
                        default="/dashboard/77-centro-de-auditoria",
                        help="Ruta del dashboard de Metabase")
    parser.add_argument("--headless", action="store_true", default=True,
                        help="Ejecutar en modo headless (sin ventana). Default: True")
    parser.add_argument("--debug", action="store_true", default=False,
                        help="Abrir navegador visible para depuración")
    return parser.parse_args()


# ──────────────────────────────────────────────────────────────────────────────
# HELPERS
# ──────────────────────────────────────────────────────────────────────────────
def log(output_data: dict, msg: str, level: str = "INFO"):
    """Registra un mensaje en consola y en execution_logs del output JSON."""
    timestamp = datetime.now().strftime("%H:%M:%S")
    entry = f"[{timestamp}] [{level}] {msg}"
    print(entry)
    output_data["execution_logs"].append(entry)


def capture_timeout_screenshot(page, card_name: str, output_data: dict):
    """Captura screenshot ante timeout de Metabase y loguea sin abortar el script."""
    ERRORS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = ERRORS_DIR / f"timeout_{ts}_{card_name.replace(' ', '_')}.png"
    try:
        page.screenshot(path=str(path))
        log(output_data, f"[TIMEOUT] Screenshot capturado: {path}", "WARN")
    except Exception as e:
        log(output_data, f"[TIMEOUT] No se pudo capturar screenshot: {e}", "ERROR")


def wait_for_cards_to_stabilize(page, output_data: dict):
    """Espera a que los spinners de Metabase desaparezcan y las tablas se rendericen."""
    try:
        # Esperar a que el spinner de carga de Metabase desaparezca
        page.wait_for_selector(
            '[data-testid="loading-spinner"], .LoadingSpinner, svg.Icon-spinner',
            state="hidden",
            timeout=30000
        )
    except PlaywrightTimeout:
        log(output_data, "Spinner no desapareció en 30s — puede ser timeout de query", "WARN")

    try:
        # Confirmar que al menos alguna celda/tabla está visible
        page.wait_for_selector(
            ".CellValue, table tr, [data-testid='cell-data']",
            timeout=15000
        )
    except PlaywrightTimeout:
        log(output_data, "No se detectaron celdas de tabla tras espera", "WARN")


def apply_metabase_filter(page, filter_label: str, value: str, output_data: dict):
    """
    Aplica un filtro del dashboard de Metabase.
    Estrategia de simulación humana:
      1. Click sobre el contenedor del filtro para abrirlo.
      2. Tipeo simulado del valor.
      3. Selección del primer resultado + Enter para confirmar.
    """
    if not value:
        return

    try:
        log(output_data, f"Aplicando filtro '{filter_label}' = '{value}'...")

        # 1. Localizar el fieldset o widget del filtro por su label (Metabase usa
        #    selectores data-testid o fieldset con el nombre del parámetro)
        filter_selectors = [
            f'fieldset:has-text("{filter_label}")',
            f'[data-testid="dashboard-filter-{filter_label}"]',
            f'.DashboardFilter:has-text("{filter_label}")',
            f'button:has-text("{filter_label}")',
        ]

        clicked = False
        for sel in filter_selectors:
            try:
                page.click(sel, timeout=3000)
                clicked = True
                break
            except Exception:
                continue

        if not clicked:
            log(output_data, f"No se encontró el widget del filtro '{filter_label}'", "WARN")
            return

        page.wait_for_timeout(600)  # Dar tiempo al popover de Metabase

        # 2. Buscar el input de búsqueda dentro del popover abierto
        input_sel = (
            'input[placeholder="Search"], '
            'input[placeholder*="Buscar"], '
            'input[type="text"]:visible'
        )
        try:
            page.wait_for_selector(input_sel, timeout=4000)
            # Tipeo simulado (más robusto que fill() para inputs de Metabase)
            page.keyboard.type(value, delay=80)
            page.wait_for_timeout(1200)  # Esperar resultados del dropdown

            # 3. Click en el primer resultado que matchee el valor
            result_sel = f'li:has-text("{value}"), [role="option"]:has-text("{value}")'
            try:
                page.click(result_sel, timeout=4000)
            except Exception:
                # Si no hay resultado en lista, confirmar con Enter
                page.keyboard.press("Enter")

        except PlaywrightTimeout:
            # Input de texto directo (ej. filtros de fecha libres)
            page.keyboard.type(value, delay=50)
            page.keyboard.press("Enter")

        # 4. Confirmar con botón "Add filter" / "Update filter" si existe
        for btn_text in ["Add filter", "Update filter", "Aplicar"]:
            try:
                page.click(f'button:has-text("{btn_text}")', timeout=2000)
                break
            except Exception:
                continue

        log(output_data, f"Filtro '{filter_label}' aplicado.")

    except Exception as e:
        log(output_data, f"Error aplicando filtro '{filter_label}': {e}", "ERROR")


# ──────────────────────────────────────────────────────────────────────────────
# EXTRACCIÓN POR COMPONENTE
# ──────────────────────────────────────────────────────────────────────────────
def extract_ratio_card(page, output_data: dict) -> str | None:
    """Extrae el valor central de la card 'Ratio Gasto/Venta (%)'."""
    card_title = "Ratio Gasto/Venta"
    log(output_data, f"Extrayendo card: {card_title}...")

    try:
        # Metabase scalar cards tienen clases .ScalarValue o .Value
        selectors = [
            f'.Card:has-text("{card_title}") .ScalarValue',
            f'.Card:has-text("{card_title}") [data-testid="scalar-value"]',
            f'.Card:has-text("{card_title}") .Value',
        ]
        for sel in selectors:
            el = page.query_selector(sel)
            if el:
                value = el.inner_text().strip()
                log(output_data, f"Ratio global encontrado: {value}")
                output_data["execution_logs"].append(
                    f"Selector exitoso: '{sel}' → URL: {page.url}"
                )
                return value

        log(output_data, f"Card '{card_title}' no encontrada en el DOM", "WARN")
        return None

    except PlaywrightTimeout:
        capture_timeout_screenshot(page, card_title, output_data)
        return None


def extract_table_rows(page, card_title: str, output_data: dict) -> list[dict]:
    """
    Extrae todas las filas de una tabla Metabase dado el título de la card.
    Retorna lista de dicts {columna: valor}.
    """
    log(output_data, f"Extrayendo tabla: '{card_title}'...")

    try:
        # Localizar la card por título
        card_sel = f'.Card:has-text("{card_title}")'
        card = page.query_selector(card_sel)

        if not card:
            log(output_data, f"Card '{card_title}' no encontrada", "WARN")
            return []

        # Esperar estabilización de la tabla dentro de la card
        page.wait_for_timeout(500)

        # Extraer encabezados
        header_els = card.query_selector_all("thead th, [data-testid='column-header']")
        headers = [h.inner_text().strip() for h in header_els if h.inner_text().strip()]

        if not headers:
            # Fallback para versiones de Metabase que usan divs en lugar de th
            header_els = card.query_selector_all(".Table-headerCell, th")
            headers = [h.inner_text().strip() for h in header_els if h.inner_text().strip()]

        log(output_data, f"Columnas detectadas en '{card_title}': {headers}")

        # Extraer filas de datos
        row_els = card.query_selector_all("tbody tr, [data-testid='table-row']")
        rows_data = []

        for row_el in row_els:
            cell_els = row_el.query_selector_all("td, .CellValue, [data-testid='cell-data']")
            cell_texts = [c.inner_text().strip() for c in cell_els]

            if not cell_texts:
                continue

            # Mapear a dict usando los headers; si los headers no coinciden, usar índice
            if headers and len(headers) == len(cell_texts):
                row_dict = dict(zip(headers, cell_texts))
            else:
                row_dict = {f"col_{i}": v for i, v in enumerate(cell_texts)}
                # Intentar mapear columnas conocidas por índice si no hay headers
                if len(cell_texts) > 9:
                    row_dict.setdefault("Sucursal",       cell_texts[0])
                    row_dict.setdefault("Semáforo",        cell_texts[-1])
                    row_dict.setdefault("Ratio % promedio", cell_texts[6] if len(cell_texts) > 6 else "N/A")
                    row_dict.setdefault("Neto Estimado",   cell_texts[9] if len(cell_texts) > 9 else "N/A")

            rows_data.append(row_dict)

        log(output_data, f"{len(rows_data)} filas extraídas de '{card_title}'")
        output_data["execution_logs"].append(
            f"Tabla '{card_title}' — Selector: '{card_sel}' — URL: {page.url}"
        )
        return rows_data

    except PlaywrightTimeout:
        capture_timeout_screenshot(page, card_title, output_data)
        return []
    except Exception as e:
        log(output_data, f"Error extrayendo '{card_title}': {e}", "ERROR")
        return []


# ──────────────────────────────────────────────────────────────────────────────
# REGLAS DE AUDITORÍA
# ──────────────────────────────────────────────────────────────────────────────
def analyze_ranking(rows: list[dict], output_data: dict):
    """
    Regla: Sucursal con Ratio > 25% o Semáforo = 🔴 → critical_branches_red_flags
    """
    for row in rows:
        semaforo = row.get("Semáforo", row.get("col_" + str(len(row) - 1), ""))
        ratio_raw = row.get("Ratio % promedio", row.get("Ratio", "0")).replace("%", "").strip()

        try:
            ratio = float(ratio_raw.replace(",", "."))
        except ValueError:
            ratio = 0.0

        is_red = "🔴" in semaforo or "Riesgo" in semaforo
        exceeds_threshold = ratio > RATIO_THRESHOLD

        if is_red or exceeds_threshold:
            output_data["critical_branches_red_flags"].append({
                "sucursal":       row.get("Sucursal", "Desconocida"),
                "ratio":          f"{ratio:.1f}%",
                "neto_estimado":  row.get("Neto Estimado", row.get("Monto", "N/A")),
            })
            output_data["audit_summary"]["total_alerts_found"] += 1


def analyze_detalle_forense(rows: list[dict], output_data: dict):
    """
    Regla: Descripción vaga (Varios, Ajuste, etc.) + clasificación 🔴 Riesgo (Top 20%)
    → suspicious_transactions
    """
    for row in rows:
        clasificacion = row.get("Clasificación", row.get("Riesgo", row.get("Semáforo", "")))
        descripcion   = row.get("Descripción", row.get("Descripcion", "")).lower()
        monto         = row.get("Monto $ (ARS)", row.get("Monto", ""))

        is_red    = "🔴" in clasificacion or "Riesgo" in clasificacion
        is_vague  = any(k in descripcion for k in VAGUE_KEYWORDS)

        # Flag: rojo Y (descripción vaga O en general en top 20%)
        if is_red and (is_vague or is_red):
            output_data["suspicious_transactions"].append({
                "date":        row.get("Fecha", ""),
                "sucursal":    row.get("Sucursal", ""),
                "description": row.get("Descripción", row.get("Descripcion", "")),
                "amount_ars":  monto,
                "risk_level":  clasificacion,
                "is_vague_description": is_vague,
            })
            output_data["audit_summary"]["total_alerts_found"] += 1


# ──────────────────────────────────────────────────────────────────────────────
# MAIN — PIPELINE DE AUDITORÍA
# ──────────────────────────────────────────────────────────────────────────────
def run_audit():
    args  = parse_arguments()
    headless = not args.debug  # --debug abre la ventana visible

    output_data = {
        "audit_summary": {
            "global_ratio":      None,
            "total_alerts_found": 0,
            "fecha_desde":       args.fecha_desde,
            "fecha_hasta":       args.fecha_hasta,
            "modelo":            args.modelo,
            "sucursal":          args.sucursal,
            "run_at":            datetime.now().isoformat(),
        },
        "critical_branches_red_flags": [],
        "suspicious_transactions":     [],
        "execution_logs":              [],
    }

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        context = browser.new_context(viewport={"width": 1920, "height": 1080})
        page    = context.new_page()

        try:
            # ── 1. AUTENTICACIÓN ────────────────────────────────────────────
            log(output_data, f"Navegando al login: {METABASE_URL}/auth/login")
            page.goto(f"{METABASE_URL}/auth/login", wait_until="networkidle")
            output_data["execution_logs"].append(f"URL login: {page.url}")

            # Si ya hay sesión activa, skip login
            if "/auth/login" in page.url:
                page.fill("input[type='email']", USER)
                page.fill("input[type='password']", PASSWORD)
                page.click("button[type='submit']")
                page.wait_for_url(f"{METABASE_URL}/**", timeout=20000)
                log(output_data, "Autenticación completada.")
            else:
                log(output_data, "Sesión activa detectada, skip login.")

            # ── 2. NAVEGACIÓN AL DASHBOARD ─────────────────────────────────
            dashboard_url = f"{METABASE_URL}{args.dashboard_url}"
            log(output_data, f"Navegando al dashboard: {dashboard_url}")
            page.goto(dashboard_url, wait_until="networkidle", timeout=60000)
            output_data["execution_logs"].append(f"Dashboard URL: {page.url}")

            # Esperar carga inicial de tarjetas
            wait_for_cards_to_stabilize(page, output_data)

            # ── 3. FILTROS ─────────────────────────────────────────────────
            apply_metabase_filter(page, "fecha_desde", args.fecha_desde, output_data)
            apply_metabase_filter(page, "fecha_hasta", args.fecha_hasta, output_data)
            apply_metabase_filter(page, "modelo",      args.modelo,      output_data)
            apply_metabase_filter(page, "sucursal",    args.sucursal,    output_data)

            # Re-estabilizar después de aplicar filtros
            page.wait_for_load_state("networkidle")
            wait_for_cards_to_stabilize(page, output_data)

            # ── 4. EXTRACCIÓN ──────────────────────────────────────────────
            # 4a. Ratio global (Card/Metric)
            output_data["audit_summary"]["global_ratio"] = extract_ratio_card(page, output_data)

            # 4b. Ranking de Sucursales por Riesgo
            ranking_rows = extract_table_rows(page, "Ranking de Sucursales por Riesgo", output_data)
            analyze_ranking(ranking_rows, output_data)

            # 4c. Detalle Forense (con fallback a Top 15 Gastos)
            forense_rows = extract_table_rows(page, "Detalle Forense", output_data)
            if not forense_rows:
                log(output_data, "Detalle Forense vacío, intentando 'Top 15 Gastos'...")
                forense_rows = extract_table_rows(page, "Top 15 Gastos", output_data)
            analyze_detalle_forense(forense_rows, output_data)

            log(output_data,
                f"Extracción completada — "
                f"{len(output_data['critical_branches_red_flags'])} sucursales críticas, "
                f"{len(output_data['suspicious_transactions'])} transacciones sospechosas.")

        except PlaywrightTimeout:
            # Timeout global (página entera o login)
            capture_timeout_screenshot(page, "GLOBAL_TIMEOUT", output_data)
            log(output_data, "TIMEOUT GLOBAL — Auditoría parcial guardada.", "ERROR")

        except Exception as e:
            log(output_data, f"Error fatal: {e}", "ERROR")
            try:
                page.screenshot(path=str(ERRORS_DIR / "fatal_error.png"))
            except Exception:
                pass

        finally:
            browser.close()

    # ── 5. OUTPUT FINAL ────────────────────────────────────────────────────
    output_path = Path("audit_output.json")
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output_data, f, indent=4, ensure_ascii=False)

    print(f"\n{'='*60}")
    print(f"✅ Auditoría completada. JSON guardado en: {output_path.resolve()}")
    print(f"   Global Ratio       : {output_data['audit_summary']['global_ratio']}")
    print(f"   Alertas Totales    : {output_data['audit_summary']['total_alerts_found']}")
    print(f"   Sucursales Críticas: {len(output_data['critical_branches_red_flags'])}")
    print(f"   Transacciones Flag : {len(output_data['suspicious_transactions'])}")
    print(f"{'='*60}\n")

    return output_data


if __name__ == "__main__":
    run_audit()
