"""
Agente de reportes.

Estrategia:
1. Llamada AJAX directa con requests (usa cookies de Playwright) — más rápido.
2. Si falla, fallback: abre la página en el browser, interactúa con la UI
   e intercepta la respuesta de red.
3. Genera Excel con openpyxl.
"""
import asyncio
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, Union

import requests
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

from core.logger import get_logger
from core.exceptions import ReportError
import config


class ReportAgent:
    def __init__(self, page):
        self.page = page
        self.log  = get_logger("ReportAgent")

    # ──────────────────────────────────────────────────────
    # MÉTODO PRINCIPAL
    # ──────────────────────────────────────────────────────
    async def descargar(self, reporte: dict, carpeta: Path, fecha_objetivo: Optional[datetime] = None) -> Optional[Path]:
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"📊 {reporte['nombre']}...")

        if fecha_objetivo:
            fecha_str = fecha_objetivo.strftime("%d/%m/%Y")
        else:
            fecha_str = (
                datetime.now() - timedelta(days=config.DIAS_ATRAS)
            ).strftime("%d/%m/%Y")

        # Obtener cookies de sesión desde Playwright
        cookies_raw = await self.page.context.cookies()
        cookies     = {c["name"]: c["value"] for c in cookies_raw}

        # 1. Intentar AJAX directo
        if reporte["id"] == "ventas":
            datos = await self._llamar_ajax_ventas_individuales(reporte, fecha_str, cookies)
        else:
            datos = await self._llamar_ajax(reporte, fecha_str, cookies)

        # 2. Fallback: browser + intercepción de red
        if datos is None:
            datos = await self._fallback_browser(reporte, fecha_str)

        if datos is None:
            raise ReportError(f"No se pudo obtener datos de {reporte['nombre']}")

        # 3. Generar Excel
        destino = self._generar_excel(datos, reporte, fecha_str, carpeta)
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"   ✅ Guardado: {destino.name}")
        return destino

    async def _llamar_ajax_ventas_individuales(self, reporte: dict, fecha: str, cookies: dict) -> Optional[dict]:
        """Consulta el endpoint AJAX sucursal por sucursal en paralelo y consolida las respuestas."""
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("   📥 Consultando sucursales en paralelo para detalle de turnos...")

        sem = asyncio.Semaphore(8)

        async def _fetch_one(sid: str) -> tuple[int, Optional[dict]]:
            async with sem:
                params = [
                    ("cod_suc_reporte[]", sid),
                    ("FechaDesde", fecha),
                    ("FechaHasta", fecha),
                ]
                for k, v in reporte.get("params_extra", {}).items():
                    if v is not None and v != "":
                        params.append((k, v))
                if not any(p[0] == "det_por_dia" for p in params):
                    params.append(("det_por_dia", ""))
                try:
                    def _fetch():
                        resp = requests.post(
                            reporte["endpoint"],
                            data=params,
                            cookies=cookies,
                            timeout=30,
                            headers={"Referer": reporte["url_pagina"]},
                        )
                        resp.raise_for_status()
                        return resp.json()
                    data = await asyncio.to_thread(_fetch)
                    if isinstance(data, dict):
                        return (1, data)
                    return (0, None)
                except Exception as e:
                    self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).warning(f"   ⚠️ Error en sucursal ID {sid}: {e}")
                    return (0, None)

        tasks = [_fetch_one(sid) for sid in config.TODAS_LAS_SUCURSALES]
        results = await asyncio.gather(*tasks)

        combined = {
            "cab_ventas": [],
            "gastos": [],
            "pagos_remitos": [],
            "ingresos": [],
            "egresos": [],
            "sueldos": [],
            "remitos_emitidos": [],
            "remitos_sinCaja": [],
            "bk_datos": [],
            "cc_datos": [],
            "totPagosRemitos": [],
            "totNotasDebito": [],
            "totNotasCredito": [],
            "MultiplesSuc": []
        }
        success_count = 0
        for ok, data in results:
            if ok and data:
                for key in combined.keys():
                    if isinstance(data.get(key), list):
                        combined[key].extend(data[key])
                success_count += 1

        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"   ✓ Éxito en {success_count}/{len(config.TODAS_LAS_SUCURSALES)} sucursales. Combinación completada.")
        if success_count == 0:
            return None
        return combined

    # ──────────────────────────────────────────────────────
    # ESTRATEGIA 1 — AJAX DIRECTO
    # ──────────────────────────────────────────────────────
    async def _llamar_ajax(
        self, reporte: dict, fecha: str, cookies: dict
    ) -> Optional[dict]:
        """Llama al endpoint PHP con requests usando las cookies de sesión."""
        # cod_suc_reporte se envía como array PHP-style
        params = []
        for sid in config.TODAS_LAS_SUCURSALES:
            params.append(("cod_suc_reporte[]", sid))
        params += [
            ("FechaDesde", fecha),
            ("FechaHasta", fecha),
        ]
        for k, v in reporte.get("params_extra", {}).items():
            if v is not None and v != "":
                params.append((k, v))

        try:
            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"   → AJAX: {reporte['endpoint']}")
            resp = requests.post(
                reporte["endpoint"],
                data=params,
                cookies=cookies,
                timeout=60,
                headers={"Referer": reporte["url_pagina"]},
            )
            resp.raise_for_status()
            data = resp.json()

            ok = (
                (isinstance(data, list) and len(data) > 0 and data[0] == "OK") or
                (isinstance(data, dict) and data.get("0") == "OK")
            )
            if ok:
                self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("   ✓ AJAX OK")
                return data
            else:
                self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).warning(f"   ⚠️ AJAX no OK: {str(data)[:120]}")
                return None

        except Exception as e:
            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).warning(f"   ⚠️ AJAX falló ({e}) — probando fallback...")
            return None

    # ──────────────────────────────────────────────────────
    # ESTRATEGIA 2 — FALLBACK BROWSER
    # ──────────────────────────────────────────────────────
    async def _fallback_browser(
        self, reporte: dict, fecha: str
    ) -> Optional[dict]:
        """Abre la página, interactúa con la UI e intercepta la respuesta AJAX."""
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("   → Fallback browser...")
        resultado = {}

        endpoint_base = reporte["endpoint"].split("/")[-1]
        reporte_id    = reporte["id"]

        async def capturar(response):
            if "_datos.php" in response.url and response.status == 200:
                try:
                    body = await response.json()
                    # Asumimos que cualquier respuesta JSON válida de _datos.php tras el clic es nuestro reporte
                    if isinstance(body, (dict, list)):
                        resultado["data"] = body
                        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"   📡 Endpoint interceptado: {response.url}")
                except Exception:
                    pass

        self.page.on("response", capturar)

        try:
            # 1. Intentar navegar vía Menú (más robusto para disparar scripts del portal)
            try:
                # El menú 'Reportes' es el 4to item en el navbar observado
                await self.page.click("a.dropdown-toggle:has-text('Reportes')", timeout=5000)
                await self.page.wait_for_timeout(500)
                
                menu_map = {
                    "ventas": "Ventas por periodo",
                    "gastos": "Gastos por periodo",
                    "decomisos": "Decomisos por periodo",
                    "ajustes": "Ajustes por periodo"
                }
                label = menu_map.get(reporte["id"], "")
                if label:
                    await self.page.click(f"a:has-text('{label}')")
                else:
                    await self.page.goto(reporte["url_pagina"], wait_until="domcontentloaded")
            except Exception:
                # 2. Fallback a navegación directa
                await self.page.goto(
                    reporte["url_pagina"], wait_until="domcontentloaded"
                )
            await self.page.wait_for_timeout(3000)
            try:
                await self.page.wait_for_selector("#loaderPagina", state="hidden", timeout=30000)
            except Exception:
                pass

            # ── NUEVO: Manejo de modal de sucursal inicial (bloqueante) ──
            try:
                # 1. Esperar a que el modal aparezca (si es que va a aparecer)
                await self.page.wait_for_selector("#changeSucID, #modalSeleccionSucursal", timeout=4000)
                
                # 2. Seleccionar sucursal principal configurada específicamente (o la primera si no existe)
                await self.page.evaluate('''
                    (targetSucName) => {
                        const sel = document.querySelector('#changeSucID select, #modalSeleccionSucursal select, select[name="sucursal"]');
                        if (sel) {
                            let targetIndex = -1;
                            for (let i = 0; i < sel.options.length; i++) {
                                if (sel.options[i].text.toLowerCase().includes(targetSucName.toLowerCase())) {
                                    targetIndex = i;
                                    break;
                                }
                            }
                            if (targetIndex !== -1) sel.selectedIndex = targetIndex;
                            else if (sel.options.length > 1) sel.selectedIndex = 1;
                            
                            sel.dispatchEvent(new Event('change'));
                        }
                    }
                ''', config.PRIMARY_SUCURSAL_NAME)
                
                # 3. Hacer clic en Confirmar
                btn = await self.page.query_selector("#btnConfirmarSucursal, .modal-content .btn-primary, button:has-text('Confirmar')")
                if btn:
                    await btn.click()
                    # 4. Esperar a que el modal desaparezca
                    await self.page.wait_for_selector("#changeSucID, .modal-backdrop", state="hidden", timeout=5000)
            except Exception:
                # Si no aparece el modal, simplemente seguimos
                pass

            # Limpieza final por si acaso quedaron restos visuales
            await self.page.evaluate('''
                document.querySelectorAll('.modal-backdrop, .modal').forEach(el => el.remove());
                document.body.classList.remove('modal-open');
            ''')
            await self.page.wait_for_timeout(1000)
            await self._seleccionar_todos_los_dropdowns()
            await self._aplicar_fecha(fecha)

            # ── NUEVO: Tildar opciones específicas si es Reporte de Ventas ──
            if reporte["id"] == "ventas":
                await self.page.evaluate('''
                    const keywords = ["discriminar costo", "sumar cupones"];
                    Array.from(document.querySelectorAll('label')).forEach(label => {
                        const text = label.textContent.toLowerCase();
                        if (keywords.some(k => text.includes(k))) {
                            const cb = label.querySelector('input[type="checkbox"]') || 
                                       (label.getAttribute('for') ? document.getElementById(label.getAttribute('for')) : null);
                            if (cb && !cb.checked) cb.click();
                        }
                    });
                ''')

            # Hacer click en Enviar / Buscar
            try:
                # Selector ampliado para cubrir variantes de Datalive
                selector_final = (
                    "button#enviar, #enviar, .btn-primary, "
                    "button:has-text('Enviar'), button:has-text('Buscar'), "
                    "button:has-text('Ver reporte'), button:has-text('Generar'), "
                    "input[type='submit'], input[type='button'][value*='Ver'], "
                    "input[type='button'][value*='Generar'], input[type='button'][value*='Buscar'], "
                    "input[type='button'][value*='Enviar'], "
                    ".btn-default[onclick], a.btn:has-text('Ver'), a.btn:has-text('Generar')"
                )
                await self.page.wait_for_selector(selector_final, timeout=10000)
                await self.page.click(selector_final)
            except Exception as e:
                self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).warning(f"   ⚠️ No se encontró botón enviar/buscar: {e}")
                # Último recurso: buscar y clickear via JS cualquier botón de acción
                try:
                    submitted = await self.page.evaluate('''
                        (function() {
                            const btns = Array.from(document.querySelectorAll('button, input[type="button"], input[type="submit"], a.btn'));
                            const keywords = ['ver reporte', 'enviar', 'buscar', 'generar', 'consultar', 'filtrar'];
                            for (const btn of btns) {
                                const text = (btn.textContent || btn.value || btn.innerText || '').toLowerCase().trim();
                                if (keywords.some(k => text.includes(k))) { btn.click(); return true; }
                            }
                            const form = document.querySelector('form');
                            if (form) { form.submit(); return 'form_submit'; }
                            return false;
                        })()
                    ''')
                    if submitted:
                        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"   ℹ️ Submit via JS: {submitted}")
                except Exception as e2:
                    self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).warning(f"   ⚠️ JS submit también falló: {e2}")
                await self._screenshot_debug(reporte["id"])
            await self.page.wait_for_timeout(15000)
        finally:
            self.page.remove_listener("response", capturar)

        return resultado.get("data")

    async def _screenshot_debug(self, nombre: str):
        from datetime import datetime
        from pathlib import Path
        import config as _cfg
        ts   = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = Path(_cfg.CARPETA_DEBUG) / f"{ts}_fallback_{nombre}.png"
        try:
            await self.page.screenshot(path=str(path), full_page=True)
            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"   📸 Screenshot: {path.name}")
        except Exception:
            pass

    async def _seleccionar_todos_los_dropdowns(self):
        """Busca todos los dropdowns (selectpicker) y hace clic en 'Todos'."""
        try:
            # Primero las sucursales (el más importante)
            await self._seleccionar_todas_sucursales()
            
            # Luego intentar con cualquier otro dropdown que use bootstrap-select
            dropdowns = await self.page.query_selector_all("button.selectpicker, button[data-toggle='dropdown']")
            for i in range(len(dropdowns)):
                try:
                    # Refrescar la lista de botones ya que el DOM puede cambiar al abrir/cerrar
                    btns = await self.page.query_selector_all("button.selectpicker, button[data-toggle='dropdown']")
                    if i >= len(btns): break
                    
                    # Ignorar el de sucursales si ya lo hicimos (o re-hacerlo no duele)
                    btn = btns[i]
                    await btn.click()
                    await self.page.wait_for_timeout(300)
                    
                    # Clic en "Todos" si existe en este dropdown abierto
                    select_all = await self.page.query_selector(".bs-select-all")
                    if select_all and await select_all.is_visible():
                        await select_all.click()
                        await self.page.wait_for_timeout(200)
                    
                    # Cerrar con Escape
                    await self.page.keyboard.press("Escape")
                    await self.page.wait_for_timeout(200)
                except Exception:
                    continue
            
            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("   ✓ Todos los selectores configurados en 'Todos'")
        except Exception as e:
            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).warning(f"   ⚠️ Error al seleccionar todos los dropdowns: {e}")

    async def _seleccionar_todas_sucursales(self):
        """Selecciona todas las sucursales en el selector múltiple."""
        try:
            # Abrir el dropdown de sucursales
            await self.page.click(
                "button[data-id='cod_suc_reporte']", timeout=5000
            )
            await self.page.wait_for_timeout(500)
            # Clic en "Todos"
            await self.page.click(".bs-select-all", timeout=3000)
            await self.page.keyboard.press("Escape")
            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("   ✓ Todas las sucursales seleccionadas")
        except Exception:
            # Alternativa JS
            try:
                ids_json = json.dumps(config.TODAS_LAS_SUCURSALES)
                await self.page.evaluate(f"""
                    var sel = document.querySelector('#cod_suc_reporte');
                    if (sel) {{
                        Array.from(sel.options).forEach(function(o) {{
                            o.selected = {ids_json}.includes(o.value);
                        }});
                        if (typeof $ !== 'undefined') {{
                            $(sel).selectpicker('refresh');
                        }}
                    }}
                """)
                self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("   ✓ Sucursales seleccionadas via JS")
            except Exception as e2:
                self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).warning(f"   ⚠️ No se pudo seleccionar sucursales: {e2}")

    async def _aplicar_fecha(self, fecha: str):
        """Inyecta la fecha directamente en los inputs del formulario."""
        try:
            rango = f"{fecha} - {fecha}"
            await self.page.evaluate("""
                (args) => {
                    const { rango, fecha } = args;
                    function setVal(sel, val) {
                        const el = document.querySelector(sel);
                        if(el) {
                            el.value = val;
                            el.dispatchEvent(new Event('input', { bubbles: true }));
                            el.dispatchEvent(new Event('change', { bubbles: true }));
                        }
                    }
                    setVal("#reportrange", rango);
                    setVal("[name='reportrange']", rango);
                    setVal("#FechaDesde", fecha);
                    setVal("[name='FechaDesde']", fecha);
                    setVal("#FechaHasta", fecha);
                    setVal("[name='FechaHasta']", fecha);
                    setVal("[name='f_desde']", fecha);
                    setVal("[name='f_hasta']", fecha);
                }
            """, {"rango": rango, "fecha": fecha})
            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"   ✓ Fecha '{fecha}' inyectada via JS")
        except Exception as e:
            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).warning(f"   ⚠️ No se pudo inyectar la fecha: {e}")

    # ──────────────────────────────────────────────────────
    # GENERAR EXCEL
    # ──────────────────────────────────────────────────────
    def _generar_excel(
        self, datos, reporte: dict, fecha: str, carpeta: Path
    ) -> Path:
        wb = Workbook()
        ws = wb.active
        ws.title = reporte["nombre"][:31]

        fill = PatternFill("solid", fgColor="80397B")
        font = Font(color="FFFFFF", bold=True)

        if reporte["id"] == "ventas":
            self._sheet_ventas(ws, datos, fill, font)
        elif reporte["id"] == "gastos":
            self._sheet_gastos(ws, datos, fill, font)
        elif reporte["id"] == "decomisos":
            self._sheet_decomisos(ws, datos, fill, font)
        elif reporte["id"] == "ajustes":
            self._sheet_ajustes(ws, datos, fill, font)
        else:
            self._sheet_generico(ws, datos, fill, font)

        # Auto-ancho
        for col in ws.columns:
            ancho = max(
                (len(str(cell.value or "")) for cell in col), default=10
            )
            ws.column_dimensions[col[0].column_letter].width = min(ancho + 4, 45)

        fecha_fmt = fecha.replace("/", "")
        destino   = carpeta / f"{fecha_fmt}_{reporte['nombre']}.xlsx"
        wb.save(destino)
        return destino

    def _cabecera(self, ws, cols, fill, font):
        ws.append(cols)
        for cell in ws[ws.max_row]:
            cell.fill      = fill
            cell.font      = font
            cell.alignment = Alignment(horizontal="center")

    def _sheet_ventas(self, ws, datos, fill, font):
        self._cabecera(ws, [
            "SUCURSAL", "COD_CAJA", "FECHA", "DÍA", "TURNO",
            "TOT_COMANDAS", "INICIO_CAJA", "TOTAL_VTAS",
            "VTAS_EFECTIVO", "VTAS_ONLINE", "COSTO_ENVIO",
            "TOTAL_GASTOS", "TOTAL_SUELDOS", "NETO_DÍA",
            "TOTAL_INGRESOS", "TOTAL_EGRESOS",
        ], fill, font)

        cab_ventas = datos.get("cab_ventas", [])
        cc_datos   = datos.get("cc_datos", []) + datos.get("bk_datos", [])
        gastos     = datos.get("gastos", [])
        sueldos    = datos.get("sueldos", [])
        ingresos   = datos.get("ingresos", [])
        egresos    = datos.get("egresos", [])

        def n(v, default=0):
            """Convierte None a default antes de float/int."""
            return v if v is not None else default

        for row in cab_ventas:
            cv = row.get("cod_ventas", "")

            efvo = sum(
                float(n(x.get("total_final")))
                for x in cc_datos
                if x.get("cod_ventas") == cv and not x.get("postnet")
            )
            online = sum(
                float(n(x.get("total_final")))
                for x in cc_datos
                if x.get("cod_ventas") == cv and x.get("postnet")
            )
            tot_gastos  = sum(float(n(x.get("gastos")))   for x in gastos   if x.get("cod_ventas") == cv)
            tot_sueldos = sum(float(n(x.get("sueldos")))  for x in sueldos  if x.get("cod_ventas") == cv)
            tot_ing     = sum(float(n(x.get("ingresos"))) for x in ingresos if x.get("cod_ventas") == cv)
            tot_egr     = sum(float(n(x.get("egresos")))  for x in egresos  if x.get("cod_ventas") == cv)
            total_vta   = float(n(row.get("TotalVenta")))
            neto        = total_vta - tot_gastos - tot_sueldos

            ws.append([
                row.get("sucursalNombre", ""),
                cv,
                row.get("fecha", ""),
                row.get("nombre_dia", ""),
                row.get("turno", ""),
                int(n(row.get("CantidadComandas"))),
                float(n(row.get("inicio_caja"))),
                total_vta,
                efvo,
                online,
                float(n(row.get("CostoEnvio"))),
                tot_gastos,
                tot_sueldos,
                neto,
                tot_ing,
                tot_egr,
            ])

    def _sheet_comandas(self, ws, datos, fill, font):
        self._cabecera(ws, [
            "SUCURSAL", "FECHA", "COD_COMANDA", "ESTADO",
            "TIPO", "TOTAL", "ORIGEN",
        ], fill, font)
        rows = datos.get("comandas", datos.get("cab_ventas", []))
        for row in rows:
            ws.append([
                row.get("sucursalNombre", row.get("NombreSucursal", "")),
                row.get("fecha", ""),
                row.get("cod_ventas", row.get("IDComanda", "")),
                row.get("estado", ""),
                row.get("tipo", ""),
                float(row.get("TotalVenta", row.get("Total", 0))),
                row.get("origen", ""),
            ])

    def _sheet_gastos(self, ws, datos, fill, font):
        self._cabecera(ws, [
            "SUCURSAL", "FECHA", "DESCRIPCION", "MONTO", "TURNO",
        ], fill, font)
        for row in datos.get("gastos", []):
            ws.append([
                row.get("sucursalNombre", row.get("IDSucursal", "")),
                row.get("fecha", ""),
                row.get("descripcion", row.get("motivo", "")),
                float(row.get("gastos", row.get("monto", 0))),
                row.get("cod_turno", ""),
            ])

    def _sheet_decomisos(self, ws, datos, fill, font):
        rows = datos.get("decomisos", datos.get("cab_ventas", datos.get("data", [])))
        if not rows:
            self._sheet_generico(ws, datos, fill, font)
            return
        primer = rows[0] if isinstance(rows[0], dict) else {}
        if primer:
            self._cabecera(ws, list(primer.keys()), fill, font)
            for row in rows:
                if isinstance(row, dict):
                    ws.append(list(row.values()))
        else:
            self._sheet_generico(ws, datos, fill, font)

    def _sheet_ajustes(self, ws, datos, fill, font):
        rows = datos.get("ajustes", datos.get("cab_ventas", datos.get("data", [])))
        if not rows:
            self._sheet_generico(ws, datos, fill, font)
            return
        primer = rows[0] if isinstance(rows[0], dict) else {}
        if primer:
            self._cabecera(ws, list(primer.keys()), fill, font)
            for row in rows:
                if isinstance(row, dict):
                    ws.append(list(row.values()))
        else:
            self._sheet_generico(ws, datos, fill, font)

    def _sheet_generico(self, ws, datos, fill, font):
        """Vuelca el JSON como tabla plana — útil para depurar."""
        if isinstance(datos, list) and len(datos) > 1:
            primer = datos[1] if isinstance(datos[1], dict) else {}
            if primer:
                self._cabecera(ws, list(primer.keys()), fill, font)
                for item in datos[1:]:
                    if isinstance(item, dict):
                        ws.append(list(item.values()))
        else:
            ws.append(["RAW_DATA"])
            ws.append([str(datos)])
