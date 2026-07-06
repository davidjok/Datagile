"""
Agente de Comprobantes de Venta.

Estrategia:
  - El endpoint de exportación Excel es un GET directo (no AJAX con body).
  - URL: RP/rp_comprobantes_SD_venta_excel.php?FechaDesde=YYYYMMDD&FechaHasta=YYYYMMDD
           &cod_tipo_comprobante=0&cod_suc_reporte=XXXX
  - Se itera UNA POR UNA por cada sucursal.
  - Se guardan archivos en ./descargas/comprobantes/YYYYMMDD_<nombre_sucursal>.xls
"""
import asyncio
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, Union

import requests

from core.logger import get_logger
from core.exceptions import ReportError
import config


class ComprobantesAgent:
    URL_EXCEL = (
        config.URL_BASE
        + "RP/rp_comprobantes_SD_venta_excel.php"
    )
    # Fallback: también existe un endpoint de datos JSON para el reporte
    URL_DATOS = (
        config.URL_BASE
        + "RP/rp_comprobantes_venta_datos.php"
    )

    def __init__(self, page):
        self.page = page
        self.log  = get_logger("ComprobantesAgent")

    # ──────────────────────────────────────────────────────
    # MÉTODO PRINCIPAL
    # ──────────────────────────────────────────────────────
    async def descargar_todas(
        self,
        carpeta: Path,
        dias_atras: int = config.DIAS_ATRAS,
        tipo_comprobante: str = "0",   # "0" = TODOS
        emitido_por: str = "S",        # "S" = sucursal, "F" = fábrica
        dias_offset: int = 1,          # 1 = terminar ayer. Usado para bloques históricos.
    ) -> list[Path]:
        """
        Descarga un Excel por cada sucursal de config.TODAS_LAS_SUCURSALES en paralelo.
        Devuelve la lista de archivos generados.
        """
        subcarpeta = carpeta / "comprobantes"
        subcarpeta.mkdir(parents=True, exist_ok=True)

        fecha_hasta = datetime.now() - timedelta(days=dias_offset)           # fin del bloque
        fecha_desde = fecha_hasta - timedelta(days=dias_atras - 1) # inicio del bloque

        desde_fmt = fecha_desde.strftime("%Y%m%d")   # YYYYMMDD para URL
        hasta_fmt  = fecha_hasta.strftime("%Y%m%d")
        desde_disp = fecha_desde.strftime("%d/%m/%Y") # para log

        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("=" * 55)
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("📋 Comprobantes de Venta")
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"   Período : {desde_disp} → {fecha_hasta.strftime('%d/%m/%Y')}")
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"   Tipo    : {tipo_comprobante} | Emitido por: {emitido_por}")
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"   Tiendas : {len(config.TODAS_LAS_SUCURSALES)}")
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("=" * 55)

        # Obtener cookies de sesión actuales de Playwright
        cookies_raw = await self.page.context.cookies()
        cookies     = {c["name"]: c["value"] for c in cookies_raw}

        sem = asyncio.Semaphore(8)

        async def _fetch_one(suc_id: str, idx: int) -> Optional[Path]:
            async with sem:
                nombre = config.SUCURSALES_NOMBRES.get(suc_id, f"SUC_{suc_id}")
                self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"  [{idx:02d}/{len(config.TODAS_LAS_SUCURSALES)}] {nombre} (ID {suc_id})...")
                destino = await self._descargar_una(
                    suc_id, nombre, desde_fmt, hasta_fmt,
                    tipo_comprobante, emitido_por,
                    cookies, subcarpeta
                )
                if destino:
                    self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"         ✅ {destino.name}")
                else:
                    self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).debug(f"         — Sin datos o error")
                return destino

        tasks = [
            _fetch_one(suc_id, i + 1)
            for i, suc_id in enumerate(config.TODAS_LAS_SUCURSALES)
        ]
        results = await asyncio.gather(*tasks)

        archivos_ok = [r for r in results if r is not None]
        archivos_error = []
        for r, (suc_id, nombre) in zip(results, [(s, config.SUCURSALES_NOMBRES.get(s, f"SUC_{s}")) for s in config.TODAS_LAS_SUCURSALES]):
            if r is None:
                archivos_error.append(nombre)

        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("-" * 55)
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"✅ OK : {len(archivos_ok)} | ❌ Error : {len(archivos_error)}")
        if archivos_error:
            for e in archivos_error:
                self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).warning(f"   - {e}")

        return archivos_ok

    # ──────────────────────────────────────────────────────
    # DESCARGA DE UNA SUCURSAL
    # ──────────────────────────────────────────────────────
    async def _descargar_una(
        self,
        suc_id: str,
        nombre: str,
        desde: str,
        hasta: str,
        tipo_comp: str,
        emitido_por: str,
        cookies: dict,
        carpeta: Path,
    ) -> Optional[Union[Path, str]]:
        """
        Descarga el Excel de una sucursal con patrón de reintentos y tolerancia a fallos.
        Devuelve el Path si tuvo éxito, "EMPTY" si se confirma que no hubo movimientos,
        o None si falló tras todos los reintentos.
        """
        params = {
            "FechaDesde":           desde,
            "FechaHasta":           hasta,
            "cod_tipo_comprobante": tipo_comp,
            "cod_suc_reporte":      suc_id,
        }

        intentos = 3
        backoff = 5
        destino = None

        for intento in range(1, intentos + 1):
            try:
                resp = await asyncio.to_thread(
                    requests.get,
                    self.URL_EXCEL,
                    params=params,
                    cookies=cookies,
                    timeout=60,
                    headers={
                        "Referer": (
                            config.URL_BASE
                            + "index.php?action=6&subaction=rp_comprobantes_de_venta"
                        ),
                        "User-Agent": (
                            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                            "AppleWebKit/537.36"
                        ),
                    },
                    allow_redirects=True,
                )
                resp.raise_for_status()

                # Verificar si es un HTML (error de sesión o ausencia de datos) en lugar de un Excel real
                content_type = resp.headers.get("Content-Type", "")
                if (
                    len(resp.content) < 200
                    or b"<html" in resp.content[:200].lower()
                    or "text/html" in content_type
                ):
                    # Intentar decodificar para verificar si es ausencia de datos legítima
                    try:
                        html_text = resp.content.decode("utf-8", errors="ignore").lower()
                    except Exception:
                        html_text = ""
                    
                    keywords_empty = ["no se encontraron", "no se econtraron", "sin registros", "sin datos", "no hay", "0 registros"]
                    if any(k in html_text for k in keywords_empty):
                        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"         — Sin movimientos en el periodo (ID {suc_id})")
                        return "EMPTY"

                    raise ReportError(f"La respuesta no es un archivo Excel válido (CT={content_type})")

                # Guardar archivo
                nombre_safe = nombre.replace("/", "-").replace(" ", "_")
                destino     = carpeta / f"{hasta}_{nombre_safe}.xls"
                destino.write_bytes(resp.content)

                # Validación de integridad post-descarga
                if destino.exists() and destino.stat().st_size > 0:
                    return destino
                else:
                    if destino.exists():
                        try:
                            destino.unlink()
                        except Exception:
                            pass
                    raise ReportError("El archivo guardado está vacío o corrupto (0 bytes).")

            except (requests.RequestException, ReportError, Exception) as e:
                self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).warning(f"   ⚠️ [Intento {intento}/{intentos}] Falló descarga para sucursal {nombre}: {e}")
                if intento < intentos:
                    await asyncio.sleep(backoff)
                else:
                    self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).error(f"   ❌ [FALLÓ FINAL] {nombre} después de {intentos} intentos.")
                    return None
        return None

    # ──────────────────────────────────────────────────────
    # RENOVAR COOKIES (si la sesión expira a mitad)
    # ──────────────────────────────────────────────────────
    async def _refrescar_cookies(self) -> dict:
        """Recarga la página de reportes para refrescar la sesión."""
        await self.page.goto(
            config.URL_BASE + "index.php?action=6",
            wait_until="networkidle",
            timeout=30000,
        )
        cookies_raw = await self.page.context.cookies()
        return {c["name"]: c["value"] for c in cookies_raw}
