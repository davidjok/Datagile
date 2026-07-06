"""Orquestador principal."""
import asyncio
from datetime import datetime
from pathlib import Path

from core.browser import BrowserSession
from core.logger import get_logger
from core.exceptions import ScraperError, AuthError
import config

from agents.auth_agent import AuthAgent
from agents.report_agent import ReportAgent
from agents.comprobantes_agent import ComprobantesAgent
from agents.anti_fraude_agent import AntiFraudeAgent
from agents.pedidos_fabrica_agent import PedidosFabricaAgent
from src.exporter_looker import export_to_looker


class Orchestrator:
    def __init__(self, modo: str = "todos"):
        """
        modo:
          "todos"         → reportes ventas/comandas/gastos + comprobantes + antifraud + pedidos fábrica
          "reportes"      → solo ventas/comandas/gastos (ReportAgent)
          "comprobantes"  → solo Comprobantes de Venta por sucursal
          "antifraud"     → 6 reportes anti-fraude (stock, decomisos, ingresos, etc.)
          "pedidos"       → solo Reporte de Pedidos a Fábrica Histórico
        """
        self.log     = get_logger("Orchestrator")
        self.session = BrowserSession()
        self.modo    = modo
        self.ok      = []
        self.error   = []

    async def run(self):
        carpeta = Path(config.CARPETA_SALIDA)
        carpeta.mkdir(exist_ok=True)
        Path(config.CARPETA_DEBUG).mkdir(parents=True, exist_ok=True)
        # Ensure the simple (non-tenant) paths also exist for cross-compatibility
        Path("./debug_screenshots").mkdir(parents=True, exist_ok=True)

        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("=" * 60)
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("🚀 Scraper Datalive iniciado")
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"   Modo       : {self.modo}")
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"   Sucursales : {len(config.TODAS_LAS_SUCURSALES)}")
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"   Días atrás : {config.DIAS_ATRAS} (ayer)")
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("=" * 60)

        import os
        from datetime import datetime
        fecha_env = os.getenv("FECHA_OBJETIVO")
        fecha_obj = None
        if fecha_env:
            try:
                fecha_obj = datetime.strptime(fecha_env, "%Y-%m-%d")
                self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"   📅 Fecha objetivo (override): {fecha_env}")
            except Exception:
                pass

        try:
            page = await self.session.start()
            auth = AuthAgent(page)
            await auth.login()

            # ── Reportes consolidados (ventas/comandas/gastos) ──
            if self.modo in ("todos", "reportes"):
                report = ReportAgent(page)
                for rep in config.REPORTES:
                    try:
                        await report.descargar(rep, carpeta, fecha_objetivo=fecha_obj)
                        self.ok.append(rep["nombre"])
                    except ScraperError as e:
                        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).error(f"❌ {rep['nombre']}: {e}")
                        self.error.append(rep["nombre"])
                        await self._screenshot(page, rep["nombre"])

            # ── Comprobantes de venta (una por sucursal) ──
            if self.modo in ("todos", "comprobantes"):
                comp = ComprobantesAgent(page)
                try:
                    archivos = await comp.descargar_todas(
                        carpeta,
                        dias_atras=config.COMPROBANTES_DIAS_ATRAS,
                        tipo_comprobante=config.COMPROBANTES_TIPO,
                        emitido_por=config.COMPROBANTES_EMITIDO_POR,
                    )
                    self.ok.extend([a.name for a in archivos])
                except Exception as e:
                    self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).error(f"❌ Comprobantes: {e}")
                    self.error.append("Comprobantes")

            # ── Reportes anti-fraude (stock, decomisos, ingresos...) ──
            if self.modo in ("todos", "antifraud"):
                af = AntiFraudeAgent(page)
                try:
                    resultados = await af.descargar_todos(
                        carpeta,
                        dias_atras=config.AF_DIAS_ATRAS,
                        reportes_ids=config.AF_REPORTES_ACTIVOS,
                    )
                    for archivos in resultados.values():
                        self.ok.extend([a.name for a in archivos])
                except Exception as e:
                    self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).error(f"❌ AntiFragile: {e}")
                    self.error.append("AntiFraude")

            # ── Pedidos a Fábrica (stock_fabrica) ──
            if self.modo in ("todos", "pedidos"):
                pf = PedidosFabricaAgent(page)
                try:
                    archivo = await pf.descargar(
                        carpeta, fecha_objetivo=fecha_obj
                    )
                    if archivo:
                        self.ok.append(archivo.name)
                except Exception as e:
                    self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).error(f"❌ PedidosFabrica: {e}")
                    self.error.append("PedidosFabrica")

        except AuthError as e:
            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).error(f"❌ Login falló: {e}")
            try:
                from alerts import send_alert
                send_alert(f"Fallo de autenticación en orquestador (modo: {self.modo})", e)
            except Exception as alert_err:
                self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).error(f"Error al enviar alerta de login: {alert_err}")
            raise e
        except Exception as e:
            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).error(f"❌ Error inesperado: {e}")
            try:
                from alerts import send_alert
                send_alert(f"Error inesperado en orquestador (modo: {self.modo})", e)
            except Exception as alert_err:
                self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).error(f"Error al enviar alerta de error inesperado: {alert_err}")
            raise e
        finally:
            await self.session.close()
            self._resumen()

            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("🗄️  Consolidando en base de datos...")
            try:
                from src.consolidador import conectar_db, procesar_carpeta, mostrar_resumen
                conn = conectar_db()
                # Consolidar desde CARPETA_SALIDA (tenant) y desde ./descargas/ (legacy)
                procesar_carpeta(conn, config.CARPETA_SALIDA)
                if str(config.CARPETA_SALIDA) != "./descargas":
                    procesar_carpeta(conn, "./descargas")
                mostrar_resumen(conn)
                conn.close()
                
                # --- Exportar para Looker Studio ---
                self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("📊 Exportando para Looker Studio...")
                export_to_looker()
                
            except Exception as e:
                self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).error(f"❌ Error al consolidar/exportar: {e}")
                try:
                    from alerts import send_alert
                    send_alert("Error crítico durante la consolidación de datos o exportación a Looker Studio", e)
                except Exception as alert_err:
                    self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).error(f"Error al enviar alerta de consolidación: {alert_err}")
                raise e

    async def _screenshot(self, page, nombre):
        ts   = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = Path(config.CARPETA_DEBUG) / f"{ts}_{nombre}.png"
        try:
            await page.screenshot(path=str(path), full_page=True)
            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"   📸 Screenshot guardado: {path.name}")
        except Exception:
            pass

    def _resumen(self):
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("=" * 60)
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"✅ OK     : {len(self.ok)}")
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"❌ Errores: {len(self.error)}")
        if self.error:
            for e in self.error:
                self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).warning(f"   - {e}")
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("Archivos en: ./descargas/")
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("=" * 60)
