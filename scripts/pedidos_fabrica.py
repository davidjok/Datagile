"""
Extrae el Reporte de Pedidos a Fábrica Histórico desde Datalive.

Workflow:
  Rubro=todos → click fuera → Sucursal=todos → click fuera → Fecha → generar

Exporta a ./descargas/stock_fabrica/historico.xlsx.

Uso:
  python scripts/pedidos_fabrica.py
  FECHA_DESDE=01/03/2026 python scripts/pedidos_fabrica.py   # personalizar fecha
"""
import asyncio
import os
from pathlib import Path
from urllib.parse import urljoin

from dotenv import load_dotenv
from playwright.async_api import async_playwright, TimeoutError as PwTimeout

load_dotenv()

URL_LOGIN = (
    os.getenv("DATALIVE_URL")
    or "https://vm2.zona.dlsrvz.com/gen003/sistema/prd/index.php"
)
URL_BASE = os.getenv("URL_BASE", "https://vm2.zona.dlsrvz.com/gen003/sistema/prd/")
USUARIO = os.getenv("DATALIVE_USER", "forest.tienda.central")
PASSWORD = os.getenv("DATALIVE_PASS")

URL_REPORTE = urljoin(URL_BASE, "index.php?action=5&subaction=pc_reporte_00&verhistorico=1")
FECHA_DESDE = os.getenv("FECHA_DESDE", "01/01/2026")

FECHA_ARCHIVO = FECHA_DESDE.replace("/", "")
OUTPUT_DIR = Path("./descargas/stock_fabrica")
OUTPUT_FILE = OUTPUT_DIR / f"{FECHA_ARCHIVO}_pedidos_fabrica.xlsx"
DEBUG_DIR = Path("./debug_screenshots")


async def cerrar_overlays(page):
    await page.evaluate("""
        document.querySelectorAll('.dropdown-menu.open, .dropdown.open').forEach(function(el) {
            el.classList.remove('open');
            el.style.display = 'none';
        });
        document.querySelectorAll('.dropdown-backdrop, .bs-searchbox, .bs-actionsbox').forEach(function(el) {
            if (el) el.style.display = 'none';
        });
    """)


async def resolver_modal_sucursal(page):
    try:
        await page.wait_for_selector("#changeSucID", timeout=8000)
        await page.evaluate("""
            (function() {
                var sel = document.querySelector('#changeSucID');
                if (!sel) return;
                for (var i = 0; i < sel.options.length; i++) {
                    if (sel.options[i].value !== '') {
                        sel.value = sel.options[i].value;
                        sel.dispatchEvent(new Event('change'));
                        break;
                    }
                }
            })();
        """)
        await page.wait_for_timeout(300)
        await page.evaluate("fcn_changeSuc('CONF1')")
        await page.wait_for_timeout(500)
        await page.evaluate("""
            (function() {
                var sel = document.querySelector('#changeSucID');
                if (!sel) return;
                fcn_changeSuc('CONF2', 0, sel.value, sel.options[sel.selectedIndex].text);
            })();
        """)
        await page.wait_for_load_state("domcontentloaded", timeout=15000)
        return True
    except PwTimeout:
        return False


async def main():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=False)
        context = await browser.new_context(viewport={"width": 1920, "height": 1080})
        page = await context.new_page()
        page.set_default_timeout(60000)

        try:
            print("🔐 Iniciando sesión...")
            await page.goto(URL_LOGIN, wait_until="domcontentloaded")
            await page.wait_for_timeout(1500)

            if await page.query_selector("#usu"):
                await page.fill("#usu", USUARIO)
                await page.fill("#pass", PASSWORD)
                await page.evaluate("fcn_ini_sesion()")
                await page.wait_for_load_state("domcontentloaded")
                await page.wait_for_timeout(3000)
                print("   ✅ Login OK")

            await resolver_modal_sucursal(page)

            print("🚀 Navegando al reporte histórico...")
            await page.goto(URL_REPORTE, wait_until="domcontentloaded")
            await page.wait_for_timeout(2000)

            await resolver_modal_sucursal(page)

            try:
                await page.wait_for_selector("#loaderPagina", state="hidden", timeout=30000)
            except PwTimeout:
                pass

            await page.wait_for_selector("#form1", timeout=15000)
            print("   ✅ Formulario listo")

            # ── Rubro → seleccionar todos ──
            await page.evaluate("$('#filtro_Rubro').selectpicker('selectAll')")
            await page.wait_for_timeout(300)
            await cerrar_overlays(page)
            await page.wait_for_timeout(200)
            print("   ✓ Rubro: todos")

            # ── Sucursal → seleccionar todos ──
            await page.evaluate("$('#filtro_sucursal').selectpicker('selectAll')")
            await page.wait_for_timeout(300)
            await cerrar_overlays(page)
            await page.wait_for_timeout(200)
            print("   ✓ Sucursal: todos")

            # ── Fecha: click en el input → datepicker → elegir fecha ──
            await page.evaluate("""
                (function() {
                    var el = document.getElementById('Fecha');
                    if (!el) return;
                    el.readOnly = false;
                    el.value = '%s';
                    el.dispatchEvent(new Event('input', { bubbles: true }));
                    el.dispatchEvent(new Event('change', { bubbles: true }));
                    el.readOnly = true;
                    if (typeof $ !== 'undefined' && $.fn.datepicker) {
                        $(el).datepicker('setDate', '%s');
                    }
                })();
            """ % (FECHA_DESDE, FECHA_DESDE))

            # Click en el input de fecha para refrescar el datepicker visual
            try:
                await page.click("#Fecha", timeout=5000)
                await page.wait_for_timeout(500)
                await page.keyboard.press("Escape")
                await page.wait_for_timeout(200)
            except Exception:
                pass

            print("   ✓ Fecha:", FECHA_DESDE)

            # ── Generar reporte ──
            print("⏳ Generando reporte...")
            await cerrar_overlays(page)
            await page.wait_for_timeout(300)

            await page.evaluate("actualizar_tabla()")

            try:
                await page.wait_for_selector("#loaderPagina", state="hidden", timeout=120000)
            except PwTimeout:
                pass

            await page.wait_for_timeout(2000)

            # Verificar resultado
            tabla_html = await page.evaluate("""
                (function() {
                    var t = document.getElementById('tablas');
                    if (!t) return 'NO_TABLAS';
                    return t.innerHTML.substring(0, 1000);
                })();
            """)
            print(f"   #tablas: {tabla_html[:400]}")

            hay_datos = await page.query_selector("#tablas table, #tablas tr, #tablas .table")
            if hay_datos:
                print("   ✅ Tabla cargada")
            else:
                alerta = await page.evaluate("""
                    (function() {
                        var t = document.getElementById('tablas');
                        if (!t) return '';
                        var al = t.querySelector('.alert, .error, .text-danger, .text-warning');
                        return al ? al.textContent.trim() : '';
                    })();
                """)
                if alerta:
                    print(f"   ⚠️ {alerta[:200]}")

            # ── Exportar: dropdown → "CON detalle de sucursales" ──
            OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

            # 1. Abrir dropdown Exportar
            export_btn = page.locator("#tablas .btn-group button.dropdown-toggle:has-text('Exportar')")
            try:
                await export_btn.click(force=True)
                await page.wait_for_timeout(500)

                # 2. Elegir "CON detalle de sucursales" (segunda opción, sin "COMPRIMIDO")
                enlace = page.locator("#tablas .btn-group .dropdown-menu li:nth-child(2) a:has-text('CON detalle')")

                async with page.expect_download() as download_info:
                    await enlace.click(force=True)

                download = await download_info.value
                await download.save_as(str(OUTPUT_FILE))
                print(f"   ✅ Descargado: {OUTPUT_FILE}")
            except Exception as e:
                print(f"   ⚠️ Export: {e}")
                DEBUG_DIR.mkdir(parents=True, exist_ok=True)
                await page.screenshot(path=str(DEBUG_DIR / "export_error.png"), full_page=True)

        finally:
            await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
