"""
Agente para extraer el Reporte de Pedidos a Fábrica Histórico.

Workflow:
  Rubro=todos → Sucursal=todos → Fecha → generar → exportar CON detalle

Integrado vía Orchestrator:
  agent = PedidosFabricaAgent(page)
  await agent.descargar(carpeta=config.CARPETA_SALIDA, fecha_objetivo=...)

Uso standalone:
  python agents/pedidos_fabrica_agent.py
"""
import asyncio
from datetime import datetime
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin

from core.logger import get_logger
from core.exceptions import ReportError, AuthError
from core.browser import BrowserSession
from agents.auth_agent import AuthAgent
import config


class PedidosFabricaAgent:
    REPORT_URL = urljoin(
        config.URL_BASE,
        "index.php?action=5&subaction=pc_reporte_00&verhistorico=1",
    )

    def __init__(self, page):
        self.page = page
        self.log = get_logger("PedidosFabricaAgent")

    async def descargar(
        self, carpeta: Optional[Path] = None,
        fecha_objetivo: Optional[datetime] = None
    ) -> Optional[Path]:
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("🏭 Pedidos a Fábrica — iniciando extracción...")

        base = Path(carpeta or config.CARPETA_SALIDA)
        stock_dir = base / "stock_fabrica"
        stock_dir.mkdir(parents=True, exist_ok=True)

        fecha_str = (
            fecha_objetivo.strftime("%d/%m/%Y")
            if fecha_objetivo else "01/01/2026"
        )
        fecha_archivo = fecha_str.replace("/", "")
        archivo_salida = stock_dir / f"{fecha_archivo}_pedidos_fabrica.xlsx"

        import os
        try:
            # Cambiar de usuario al usuario de fábrica (forest) ya que el principal no tiene permisos
            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("🔐 Cambiando de usuario al de fábrica (forest)...")
            await self.page.context.clear_cookies()
            
            old_user = config.USUARIO
            old_pass = config.PASSWORD
            config.USUARIO = os.getenv("WAREHOUSE_USER", "forest.tienda.central")
            config.PASSWORD = os.getenv("WAREHOUSE_PASS", "Forest1269")
            
            auth = AuthAgent(self.page)
            await auth.login()
            
            # Restaurar credenciales originales
            config.USUARIO = old_user
            config.PASSWORD = old_pass

            await self._ir_al_reporte()
            await self._configurar_formulario(fecha_str)
            await self._generar_reporte()
            await self._exportar_excel(archivo_salida)
            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"   ✅ Pedidos a fábrica descargado: {archivo_salida.name}")
            return archivo_salida
        except Exception as e:
            await self._screenshot_debug("pedidos_fabrica")
            raise ReportError(f"Pedidos a fábrica falló: {e}") from e

    async def _ir_al_reporte(self):
        await self.page.goto(self.REPORT_URL, wait_until="domcontentloaded")
        await self.page.wait_for_timeout(2000)

        try:
            await self.page.wait_for_selector(
                "#loaderPagina", state="hidden", timeout=30000
            )
        except Exception:
            pass

        await self.page.wait_for_selector("#form1", timeout=15000)
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("   ✅ Formulario listo")

    async def _configurar_formulario(self, fecha: str):
        # Rubro → todos
        await self.page.evaluate(
            "$('#filtro_Rubro').selectpicker('selectAll')"
        )
        await self._cerrar_dropdowns()
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("   ✓ Rubro: todos")

        # Sucursal → todos
        await self.page.evaluate(
            "$('#filtro_sucursal').selectpicker('selectAll')"
        )
        await self._cerrar_dropdowns()
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("   ✓ Sucursal: todos")

        # Fecha
        await self.page.evaluate("""
            f => {
                var el = document.getElementById('Fecha');
                if (!el) return;
                el.readOnly = false;
                el.value = f;
                el.dispatchEvent(new Event('input', { bubbles: true }));
                el.dispatchEvent(new Event('change', { bubbles: true }));
                el.readOnly = true;
                if (typeof $ !== 'undefined' && $.fn.datepicker) {
                    $(el).datepicker('setDate', f);
                }
            }
        """, fecha)
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"   ✓ Fecha: {fecha}")

    async def _generar_reporte(self):
        await self._cerrar_dropdowns()
        await self.page.wait_for_timeout(300)
        await self.page.evaluate("actualizar_tabla()")

        try:
            await self.page.wait_for_selector(
                "#loaderPagina", state="hidden", timeout=120000
            )
        except Exception:
            pass

        await self.page.wait_for_timeout(2000)
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("   ✅ Tabla cargada")

    async def _exportar_excel(self, destino: Path):
        btn = self.page.locator(
            "#tablas .btn-group button.dropdown-toggle:has-text('Exportar')"
        )
        await btn.click(force=True)
        await self.page.wait_for_timeout(500)

        enlace = self.page.locator(
            "#tablas .btn-group .dropdown-menu li:nth-child(2) "
            "a:has-text('CON detalle')"
        )

        async with self.page.expect_download() as download_info:
            await enlace.click(force=True)

        download = await download_info.value
        await download.save_as(str(destino))
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"   💾 Guardado: {destino.name}")

    async def _cerrar_dropdowns(self):
        await self.page.evaluate("""
            document.querySelectorAll('.dropdown-menu.open, .dropdown.open')
                .forEach(function(el) {
                    el.classList.remove('open');
                    el.style.display = 'none';
                });
            document.querySelectorAll('.dropdown-backdrop')
                .forEach(function(el) { el.remove(); });
        """)

    async def _screenshot_debug(self, nombre: str):
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = Path(config.CARPETA_DEBUG) / f"{ts}_{nombre}.png"
        try:
            await self.page.screenshot(path=str(path), full_page=True)
            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"   📸 Screenshot: {path.name}")
        except Exception:
            pass


async def main():
    session = BrowserSession()
    try:
        page = await session.start()
        auth = AuthAgent(page)
        await auth.login()
        agent = PedidosFabricaAgent(page)
        carpeta = Path(config.CARPETA_SALIDA)
        carpeta.mkdir(parents=True, exist_ok=True)
        Path(config.CARPETA_DEBUG).mkdir(parents=True, exist_ok=True)
        await agent.descargar(carpeta=carpeta)
    except (AuthError, ReportError) as e:
        print(f"❌ {e}")
        raise
    finally:
        await session.close()


if __name__ == "__main__":
    asyncio.run(main())
