"""
Pedidos a Fábrica — extracción vía navegación por sidebar.

Workflow:
  Login → sidebar → Producción → "Reporte pedidos históricos"
  → configurar fecha/rubro/sucursal → Buscar → exportar Excel

Diferencias con agents/pedidos_fabrica_agent.py:
  - Navega por el menú hamburguesa + sidebar (no URL directa)
  - Interactúa con bootstrap-select via clicks DOM (no JS selectpicker)
  - Usa rango de fechas (desde → hoy)

Usage:
  python scripts/pedidos_fabrica_sidebar.py
  FECHA_DESDE=01/03/2026 python scripts/pedidos_fabrica_sidebar.py
"""

import asyncio
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

from core.browser import BrowserSession
from core.logger import get_logger
from core.exceptions import AuthError, ReportError
from agents.auth_agent import AuthAgent
import config


class PedidosFabricaSidebarAgent:
    def __init__(self, page):
        self.page = page
        self.log = get_logger("PedidosFabricaSidebar")

    async def descargar(self, fecha_desde: str = "01/01/2026") -> Optional[Path]:
        self.log.info("Pedidos a Fábrica (sidebar) — iniciando extracción...")

        fecha_hasta = datetime.now().strftime("%d/%m/%Y")
        fecha_archivo = fecha_desde.replace("/", "")

        stock_dir = Path(config.CARPETA_STOCK_FABRICA)
        stock_dir.mkdir(parents=True, exist_ok=True)
        destino = stock_dir / f"{fecha_archivo}_pedidos_fabrica.xlsx"

        try:
            await self._navegar_sidebar()
            await self._configurar_formulario(fecha_desde, fecha_hasta)
            await self._generar_reporte()
            
            exito = await self._exportar_excel(destino)
            if exito:
                self.log.info(f"Descargado: {destino.name}")
                return destino
            else:
                self.log.info("Proceso completado exitosamente sin descarga (no se encontraron registros).")
                return None
        except Exception as e:
            await self._screenshot_debug("pedidos_fabrica_sidebar")
            raise ReportError(f"Pedidos fábrica (sidebar) falló: {e}") from e

    async def _navegar_sidebar(self):
        # Asegurar un viewport móvil para forzar de forma determinista el diseño responsive con menú hamburguesa
        await self.page.set_viewport_size({"width": 768, "height": 1024})
        await self.page.wait_for_timeout(1000)

        # 0. Esperar que el dashboard termine de cargar y se estabilice después del login/redirección de sucursal
        try:
            await self.page.wait_for_selector(
                "#loaderPagina", state="hidden", timeout=20000
            )
        except Exception:
            pass

        # 1. Menu lateral
        # Comprobar si el sidebar ya está desplegado para evitar cerrarlo por error
        sidebar_visible = await self.page.locator("#divMenuLeftContainer .divMenuLeftMain").is_visible()
        if not sidebar_visible:
            # Usar selector :visible para evitar seleccionar elementos ocultos en el DOM
            hamburger = self.page.locator(
                "#divMenuOpen:visible, .fa-bars:visible, [data-target='#divMenuLeftContainer']:visible"
            )
            await hamburger.first.wait_for(state="visible", timeout=20000)
            await hamburger.first.click()
            
            # Esperar que el contenedor y su contenido se desplieguen y rendericen
            await self.page.wait_for_selector(
                "#divMenuLeftContainer .divMenuLeftMain", state="visible", timeout=15000
            )

        # 2. Acordeón "Producción"
        # Usar locators específicos de clase para evitar colisiones con elementos fijados (Pinned Actions)
        reporte_link = self.page.locator("#divMenuLeftContainer .menuItem:has-text('Reporte pedidos históricos')")
        reporte_visible = await reporte_link.first.is_visible()
        
        if not reporte_visible:
            produccion = self.page.locator("#divMenuLeftContainer .menuTitle:has-text('Producción')")
            await produccion.first.wait_for(state="visible", timeout=10000)
            await produccion.first.click()
            
            # Esperar a que el link del reporte sea visible
            await reporte_link.first.wait_for(state="visible", timeout=10000)

        # 3. Click en "Reporte pedidos históricos"
        # Usar no_wait_after=True para evitar quedar bloqueados por peticiones pendientes/polling del dashboard
        await reporte_link.first.click(no_wait_after=True)

        # 4. Esperar que cargue el formulario y se oculte el loader
        try:
            await self.page.wait_for_selector(
                "#loaderPagina", state="hidden", timeout=30000
            )
        except Exception:
            pass
        await self.page.wait_for_selector("#form1", state="visible", timeout=20000)
        self.log.info("Formulario listo")

    async def _configurar_formulario(self, fecha_desde: str, fecha_hasta: str):
        # Esperar a que jQuery y JQuery UI Datepicker estén cargados y listos en el navegador
        await self.page.wait_for_function(
            "() => typeof window.$ !== 'undefined' && typeof window.$.fn !== 'undefined' && typeof window.$.fn.datepicker !== 'undefined'",
            timeout=20000
        )

        # Asegurar que el selector de fecha esté listo e inicializado por jQuery UI (esperando la clase 'hasDatepicker')
        await self.page.wait_for_selector("#Fecha.hasDatepicker", state="attached", timeout=15000)

        # ── Fecha desde ──
        await self.page.evaluate("""
            f => {
                var el = document.getElementById('Fecha');
                if (!el) return;
                el.readOnly = false;
                el.value = f;
                el.dispatchEvent(new Event('input', { bubbles: true }));
                el.dispatchEvent(new Event('change', { bubbles: true }));
                if (typeof $ !== 'undefined') {
                    if ($.fn.datepicker) {
                        try {
                            $(el).datepicker('setDate', f);
                            $.datepicker._selectDate(el, f);
                        } catch (e) {
                            $(el).datepicker('hide');
                        }
                    }
                    $(el).trigger('change');
                }
                el.readOnly = true;
            }
        """, fecha_desde)
        self.log.info(f"Fecha desde configurada: {fecha_desde}")

        # Trigger visual datepicker focus/click and close it programmatically to run validators
        try:
            await self.page.click("#Fecha", timeout=3000)
            await self.page.wait_for_timeout(300)
            await self.page.evaluate("$('#Fecha').datepicker('hide')")
        except Exception:
            pass

        # ── Fecha hasta (si existe campo Fecha2 en el formulario) ──
        tiene_fecha2 = await self.page.evaluate(
            "document.getElementById('Fecha2') !== null"
        )
        if tiene_fecha2:
            # Esperar a que el datepicker esté inicializado en Fecha2
            await self.page.wait_for_selector("#Fecha2.hasDatepicker", state="attached", timeout=10000)
            await self.page.evaluate("""
                f => {
                    var el = document.getElementById('Fecha2');
                    if (!el) return;
                    el.readOnly = false;
                    el.value = f;
                    el.dispatchEvent(new Event('input', { bubbles: true }));
                    el.dispatchEvent(new Event('change', { bubbles: true }));
                    if (typeof $ !== 'undefined') {
                        if ($.fn.datepicker) {
                            try {
                                $(el).datepicker('setDate', f);
                                $.datepicker._selectDate(el, f);
                            } catch (e) {
                                $(el).datepicker('hide');
                            }
                        }
                        $(el).trigger('change');
                    }
                    el.readOnly = true;
                }
            """, fecha_hasta)
            self.log.info(f"Fecha hasta configurada: {fecha_hasta}")

            # Trigger visual datepicker focus/click and close it programmatically
            try:
                await self.page.click("#Fecha2", timeout=3000)
                await self.page.wait_for_timeout(300)
                await self.page.evaluate("$('#Fecha2').datepicker('hide')")
            except Exception:
                pass

        # ── Rubro → seleccionar todos ──
        await self._bootstrap_select_all("filtro_Rubro")
        self.log.info("Rubro: todos")

        # ── Sucursal → seleccionar todos ──
        await self._bootstrap_select_all("filtro_sucursal")
        self.log.info("Sucursal: todos")

    async def _bootstrap_select_all(self, field_id: str):
        self.log.info(f"Seleccionando todos los elementos de {field_id} via jQuery API...")
        try:
            await self.page.evaluate("""
                id => {
                    var el = document.getElementById(id);
                    if (el && typeof $ !== 'undefined' && $.fn.selectpicker) {
                        $(el).selectpicker('selectAll');
                        $(el).trigger('change');
                        $(el).selectpicker('refresh');
                    } else {
                        throw new Error('jQuery o selectpicker no inicializado');
                    }
                }
            """, field_id)
            await self.page.wait_for_timeout(300)
        except Exception as e:
            self.log.warning(f"No se pudo seleccionar vía API para {field_id}: {e}. Intentando fallback visual...")
            # Fallback visual clásico si la API falla
            try:
                btn = self.page.locator(f'button[data-id="{field_id}"]')
                await btn.wait_for(state="visible", timeout=5000)
                await btn.click()
                await self.page.wait_for_timeout(500)
                container = self.page.locator(f"div.bootstrap-select:has(button[data-id='{field_id}'])")
                select_all = container.locator("button.bs-select-all")
                await select_all.wait_for(state="visible", timeout=5000)
                await select_all.click(force=True)
                await self.page.wait_for_timeout(300)
                await self._cerrar_dropdowns()
            except Exception as visual_err:
                self.log.error(f"Fallback visual también falló para {field_id}: {visual_err}")
                await self._screenshot_debug(f"error_select_{field_id}")

    async def _generar_reporte(self):
        await self._cerrar_dropdowns()
        await self.page.wait_for_timeout(300)

        # Llamar directamente a la función JS de actualización del ERP
        # Esto evita cualquier colisión con botones de búsqueda globales o del header
        await self.page.evaluate("actualizar_tabla()")

        # Esperar que aparezca el loader si hay delay en el inicio de la petición
        try:
            await self.page.wait_for_selector("#loaderPagina", state="visible", timeout=1500)
        except Exception:
            pass

        # Esperar que se oculte el loader (hasta 2 minutos)
        try:
            await self.page.wait_for_selector(
                "#loaderPagina", state="hidden", timeout=120000
            )
        except Exception as e:
            self.log.warning(f"Timeout esperando ocultamiento de loaderPagina: {e}")

        # Esperar a que el contenedor de resultados esté listo y se actualice
        await self.page.wait_for_selector("#tablas", state="visible", timeout=30000)
        
        # Esperar a que el mensaje inicial de advertencia desaparezca (indicando que el AJAX terminó)
        try:
            await self.page.wait_for_function(
                "() => { var t = document.getElementById('tablas'); return t && !t.innerText.includes('Seleccione una fecha!'); }",
                timeout=15000
            )
        except Exception:
            pass

        await self.page.wait_for_timeout(1000)

        error_msg = await self.page.evaluate("""
            (function() {
                var t = document.getElementById('tablas');
                if (!t) return '';
                var al = t.querySelector('.alert, .error, .text-danger, .text-warning');
                return al ? al.textContent.trim() : '';
            })()
        """)
        if error_msg:
            self.log.warning(f"Mensaje en tabla: {error_msg[:200]}")

        self.log.info("Tabla cargada")

    async def _exportar_excel(self, destino: Path) -> bool:
        export_btn = self.page.locator(
            "#tablas .btn-group button.dropdown-toggle:has-text('Exportar')"
        )
        try:
            await export_btn.wait_for(state="visible", timeout=10000)
        except Exception:
            # El botón no está visible. Verificar si es por estado vacío.
            tiene_alert = await self.page.locator("#tablas .alert, #tablas .error, #tablas .text-danger, #tablas .text-warning").count() > 0
            texto_tabla = await self.page.locator("#tablas").inner_text()
            texto_tabla_lower = texto_tabla.lower()
            
            palabras_vacio = [
                "no se encontraron", "no hay datos", "sin registros", 
                "no existen registros", "no hay resultados", "0 registros",
                "no se encontraron registros"
            ]
            es_vacio = tiene_alert or any(kw in texto_tabla_lower for kw in palabras_vacio)
            
            if es_vacio:
                self.log.warning("No hay datos disponibles para exportar (se detectó estado vacío o mensaje sin registros).")
                return False
            else:
                raise ReportError("El botón de exportación a Excel no apareció y no se detectó un mensaje de estado vacío.")

        await export_btn.click(force=True)
        await self.page.wait_for_timeout(500)

        enlace = self.page.locator(
            "#tablas .btn-group .dropdown-menu li:nth-child(2) "
            "a:has-text('CON detalle')"
        )
        await enlace.wait_for(state="visible", timeout=5000)

        # Descarga asíncrona robusta con timeout de 120s
        try:
            async with self.page.expect_download(timeout=120000) as download_info:
                await enlace.click(force=True)
            download = await download_info.value
            
            failure = await download.failure()
            if failure:
                raise ReportError(f"Descarga fallida desde el servidor: {failure}")
                
            await download.save_as(str(destino))
            self.log.info(f"Excel guardado en: {destino}")
            return True
        except Exception as e:
            raise ReportError(f"Error durante el proceso de descarga de Excel: {e}") from e

    async def _cerrar_dropdowns(self):
        await self.page.evaluate("""
            document.querySelectorAll('.dropdown-menu.open, .dropdown.open, .bootstrap-select.open')
                .forEach(function(el) {
                    el.classList.remove('open');
                });
            document.querySelectorAll('.dropdown-backdrop')
                .forEach(function(el) { el.remove(); });
            document.querySelectorAll('.bs-searchbox, .bs-actionsbox')
                .forEach(function(el) { if (el) el.style.display = 'none'; });
            
            // Cerrar datepicker de JQuery UI
            var dp = document.getElementById('ui-datepicker-div');
            if (dp) {
                dp.style.display = 'none';
            }
        """)

    async def _screenshot_debug(self, nombre: str):
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = Path(config.CARPETA_DEBUG) / f"{ts}_{nombre}.png"
        try:
            await self.page.screenshot(path=str(path), full_page=True)
            self.log.info(f"Screenshot: {path.name}")
        except Exception:
            pass


async def main():
    fecha_desde = os.getenv("FECHA_DESDE", "01/01/2026")
    log = get_logger("PedidosFabricaSidebarMain")
    session = BrowserSession()
    try:
        page = await session.start()
        
        # Override config credentials with warehouse (forest) user for this script
        config.USUARIO = os.getenv("WAREHOUSE_USER", "forest.tienda.central")
        config.PASSWORD = os.getenv("WAREHOUSE_PASS", "Forest1269")
        
        auth = AuthAgent(page)
        await auth.login()
        agent = PedidosFabricaSidebarAgent(page)
        Path(config.CARPETA_DEBUG).mkdir(parents=True, exist_ok=True)
        archivo = await agent.descargar(fecha_desde=fecha_desde)
        if archivo:
            print(f"OK - {archivo}")
        else:
            print("OK - Sin datos")
    except Exception as e:
        log.error(f"Error crítico en ejecución de pedidos_fabrica_sidebar: {e}", exc_info=True)
        print(f"ERROR - {e}")
        sys.exit(1)
    finally:
        await session.close()


if __name__ == "__main__":
    asyncio.run(main())
