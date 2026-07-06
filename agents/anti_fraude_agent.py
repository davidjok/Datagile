"""
AntiFraudeAgent — Descarga los 6 reportes clave para detección de fraude.

Reportes cubiertos:
  1. rp_productos      → Reporte por productos (Beta) — volumen de unidades
  2. rp_gastos         → Gastos por periodo — detectar "Varios" sospechosos
  3. rp_comandas       → Reporte de comandas — ratio app vs. mostrador
  4. rp_decomisos      → Reporte decomisos — detectar decomiso mentiroso
  5. rp_stock_modif    → Modificaciones manuales de stock — CRÍTICO (alfombra de faltantes)
  6. rp_ingresos       → Ingresos de mercadería — validar recepciones vs despacho planta

Estrategia por reporte:
  - Llamada AJAX/GET directa con cookies de sesión (igual que ReportAgent y ComprobantesAgent)
  - Fallback a browser si el endpoint no responde
  - Algunos reportes son POR SUCURSAL (iterar), otros son CONSOLIDADOS (todas a la vez)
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

# ──────────────────────────────────────────────────────────────────────────────
# DEFINICIÓN DE TODOS LOS REPORTES ANTI-FRAUDE
# ──────────────────────────────────────────────────────────────────────────────
REPORTES_AF = [
    {
        "id":          "productos",
        "nombre":      "Productos_Beta",
        "prioridad":   "ALTA",
        "descripcion": "Volumen de unidades vendidas por producto — cruzar con stock",
        # ✅ Endpoint real confirmado por intercepción Playwright
        "endpoint":    config.URL_BASE + "RP/rp_reporte_por_productos_datos.php",
        "endpoint_excel": config.URL_BASE + "RP/rp_reporte_por_productos_excel.php",
        "subaction":   "rp_reporte_por_productos",
        "por_sucursal": True,           # Individual para evitar errores de permisos "No tiene acceso"
        "usa_browser_fallback": True,
        # Params para "Todos los productos"
        "params_base": {
            "tipo":              "MOSTRAR_DATOS",
            "horaDesde":         "00:00",
            "horaHasta":         "23:59",
            "filtro_turno":      "",
            "filtro_mostrador":  "",
            "tipo_venta":        "",
            "platOrig":          "",        # "" = Todos los orígenes
            "tipo_cte":          "",
            "tipoReporte":       "VENTAS",
            "filtro_rubro":      "",        # "" = Todos los rubros
            "filtro_prodDesc":   "",        # "" = Todos los productos
            "filtro_cantValor":  "VOLUM",   # VOLUM = unidades
            "filtro_empleado":   "",        # "" = Todos los empleados
        },
        "param_fecha":    "FechaDesde_Hasta",
        "param_sucursal": "cod_suc_reporte",
    },
    {
        "id":          "gastos",
        "nombre":      "Gastos_por_periodo",
        "prioridad":   "ALTA",
        "descripcion": "Gastos por sucursal — detectar cuentas 'Varios' infladas",
        # ✅ Endpoint real confirmado por intercepción Playwright (Mayo 2026)
        # Datos: rp_gastos_de_la_suc_por_periodo_datos.php
        # Excel: rp_gastos_excel_sformato.php (POST con sucSelected como JSON)
        "endpoint":    config.URL_BASE + "RP/rp_gastos_de_la_suc_por_periodo_datos.php",
        "endpoint_excel": config.URL_BASE + "RP/rp_gastos_excel_sformato.php",
        "subaction":   "rp_gastos_de_la_suc_por_periodo_01",
        "por_sucursal": True,           # Individual para evitar errores de permisos "No tiene acceso"
        "usa_browser_fallback": True,
        "params_base": {
            "filtroPagos":   "X",
            "filtroSueldos": "X",
        },
        "param_fecha":    "YYYYMMDD",
        "param_sucursal": "id_empresa_suc",
    },
    {
        "id":          "comandas",
        "nombre":      "Reporte_de_comandas",
        "prioridad":   "CRÍTICA",
        "descripcion": "Comandas por origen — ratio app vs mostrador (fraude en efectivo)",
        # ✅ Endpoint real con tipo=GETDATOS (capturado por Playwright)
        "endpoint":    config.URL_BASE + "RP/rp_reporte_comandas_ajax.php",
        "endpoint_excel": config.URL_BASE + "RP/rp_reporte_comandas_excel.php",
        "subaction":   "rp_reporte_comandas_nuevo",
        "por_sucursal": False,          # Consolidado: Todas las sucursales juntas
        "usa_browser_fallback": True,
        # Params reales (tipo GETDATOS = datos reales de comandas)
        "params_base": {
            "tipo":                  "GETDATOS",
            "turnocaja":             "",        # "" = Todas las cajas
            "origen":                "",        # "" = Todos los orígenes
            "formapago":             "",        # "" = Todas las formas de pago
            "estado_comanda":        "",
            "estado_comanda_2":      "",
            "tipo_comanda":          "",
            "descuentos":            "",
            "emp_tomaPedidos":       "",
            "emp_motoquero":         "",
            "estado_factura":        "0",
            "adicionales_comanda":   "",
            "IDSectorRestaurante":   "",        # "" = Todos los sectores
        },
        "param_fecha":    "fecha_ddmmyyyy",     # fechaDesde + fechaHasta DD/MM/YYYY
        "param_sucursal": "id_empresa_suc",     # cod_suc_reporte[IDEmpresas]=189 + IDSucursales=ID
    },
    {
        "id":          "decomisos",
        "nombre":      "Reporte_decomisos",
        "prioridad":   "ALTA",
        "descripcion": "Decomisos — detectar picos irreales en días de alta venta",
        "endpoint":    config.URL_BASE + "RP/rp_decomisos_datos.php",
        "endpoint_excel": config.URL_BASE + "RP/rp_decomisos_excel.php",
        "subaction":   "rp_decomisos_nuevo",
        "por_sucursal": False,          # Consolidado: Todas las sucursales juntas
        "usa_browser_fallback": True,
        "params_base": {
            "h_desde":       "00:00",
            "h_hasta":       "23:59",
            "tipo_decomiso": "",
            "detallar_tipos": "on",     # Opciones solicitadas por el usuario
            "ver_eliminados": "on",
            "detallar_obs":   "on",
            "desagrupado":    "on",
        },
        "param_fecha":    "FechaDesde_Hasta",
        "param_sucursal": "cod_suc_reporte",
    },
    {
        "id":          "stock_modif",
        "nombre":      "Modificaciones_manuales_stock",
        "prioridad":   "CRÍTICA ⚠️",
        "descripcion": "Ajustes manuales de stock — la alfombra donde se esconden faltantes",
        "endpoint":    config.URL_BASE + "RP/rp_modificaciones_stock_detallado_datos.php",
        "endpoint_excel": config.URL_BASE + "RP/rp_modificaciones_stock_detallado_excel.php",
        "subaction":   "rp_modificaciones_stock_detallado",
        "por_sucursal": False,          # soporta "TODAS" → consolidado
        "params_base": {
            "verUtilizacionMp": "0",    # "0" = no mostrar, "1" = mostrar MP
            "tipoAjuste":       "",     # "" = Todos los tipos
        },
        "param_fecha":    "FechaDesde_Hasta",
        "param_sucursal": "cod_suc_reporte",  # value="" o "TODAS" = todas
        "usa_browser_fallback": True,
    },
    {
        "id":          "ingresos",
        "nombre":      "Ingresos_de_mercaderia",
        "prioridad":   "ALTA",
        "descripcion": "Recepciones de mercadería — cruzar con despacho de planta",
        "endpoint":    config.URL_BASE + "RP/rp_ingresos_datos.php",
        "endpoint_excel": config.URL_BASE + "RP/rp_ingresos_excel.php",
        "subaction":   "rp_ingresos",
        "por_sucursal": False,
        "params_base": {
            "tipo_ingreso": "",
            "detalleDias":  "0",
        },
        "param_fecha":    "FechaDesde_Hasta",
        "param_sucursal": "cod_suc_reporte",
    },
]



class AntiFraudeAgent:
    FILL_CRITICO = PatternFill("solid", fgColor="C0392B")   # rojo — crítico
    FILL_ALTO    = PatternFill("solid", fgColor="E67E22")   # naranja — alto
    FILL_NORMAL  = PatternFill("solid", fgColor="27AE60")   # verde — normal
    FONT_HDR     = Font(color="FFFFFF", bold=True)

    def __init__(self, page):
        self.page = page
        self.log  = get_logger("AntiFraudeAgent")

    # ──────────────────────────────────────────────────────
    # MÉTODO PRINCIPAL
    # ──────────────────────────────────────────────────────
    async def descargar_todos(
        self,
        carpeta: Path,
        dias_atras: int = 7,
        reportes_ids: Optional[list] = None,   # None = todos
        dias_offset: int = 1,
    ) -> dict:
        """
        Descarga todos los reportes anti-fraude.
        Devuelve dict {id: [lista de paths descargados]}.
        """
        subcarpeta = carpeta / "anti_fraude"
        subcarpeta.mkdir(parents=True, exist_ok=True)

        fecha_hasta = datetime.now() - timedelta(days=dias_offset)
        fecha_desde = fecha_hasta - timedelta(days=dias_atras - 1)


        cookies_raw = await self.page.context.cookies()
        cookies     = {c["name"]: c["value"] for c in cookies_raw}

        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("=" * 60)
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("🔍 AntiFraudeAgent — Descarga de reportes críticos")
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"   Período  : {fecha_desde.strftime('%d/%m/%Y')} → {fecha_hasta.strftime('%d/%m/%Y')}")
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"   Días     : {dias_atras}")
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("=" * 60)

        resultados = {}
        seleccionados = [
            r for r in REPORTES_AF
            if reportes_ids is None or r["id"] in reportes_ids
        ]

        for rep in seleccionados:
            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"\n📋 [{rep['prioridad']}] {rep['nombre']}")
            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"   {rep['descripcion']}")

            try:
                if rep["por_sucursal"]:
                    archivos = await self._descargar_por_sucursal(
                        rep, fecha_desde, fecha_hasta, cookies, subcarpeta
                    )
                else:
                    archivos = await self._descargar_consolidado(
                        rep, fecha_desde, fecha_hasta, cookies, subcarpeta
                    )
                resultados[rep["id"]] = archivos
                self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"   → {len(archivos)} archivo(s) generado(s)")
            except Exception as e:
                self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).error(f"   ❌ Error en {rep['nombre']}: {e}")
                resultados[rep["id"]] = []

        self._imprimir_resumen(resultados)
        return resultados

    # ──────────────────────────────────────────────────────
    # DESCARGA CONSOLIDADA (todas las sucursales a la vez)
    # ──────────────────────────────────────────────────────
    async def _descargar_consolidado(
        self, rep, fecha_desde, fecha_hasta, cookies, carpeta
    ) -> list[Path]:
        """Para reportes que aceptan array de sucursales con patrón de reintentos."""
        params = self._build_params(rep, fecha_desde, fecha_hasta, multi=True)

        destino = carpeta / (
            f"{fecha_hasta.strftime('%Y%m%d')}_{rep['nombre']}_TODAS.xls"
        )

        intentos = 3
        backoff = 5

        for intento in range(1, intentos + 1):
            try:
                # 1. Intentar endpoint Excel directo
                resultado = self._get_excel(rep["endpoint_excel"], params, cookies, destino)
                if resultado and destino.exists() and destino.stat().st_size > 1000:
                    return [resultado]

                # 2. Fallback: endpoint _datos → generar Excel propio
                datos = self._get_datos(rep["endpoint"], params, cookies)
                if datos and "_html_" not in datos:
                    ruta = self._guardar_excel_generico(datos, rep, fecha_hasta, carpeta, "TODAS")
                    if ruta and ruta.exists() and ruta.stat().st_size > 1000:
                        # Validación post-descarga: ¿Tiene filas de datos reales?
                        if self._validar_contenido_basico(datos):
                            return [ruta]
                        else:
                            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).warning(f"   ⚠️ El reporte {rep['nombre']} se descargó pero parece estar VACÍO.")
                            return []

                # 3. Nuevo: Browser fallback para reportes consolidados (ej. Gastos "Todas")
                if rep.get("usa_browser_fallback"):
                    self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"   → Fallback browser para consolidado...")
                    # Si es consolidado y el campo es cod_suc_reporte, intentar con valor vacío para "Todas"
                    ps_name = rep["param_sucursal"].replace("[]", "")
                    v_suc = "" if ps_name == "cod_suc_reporte" else "0"
                    resultado = await self._browser_export(
                        rep=rep,
                        suc_id=v_suc,
                        fecha_desde=fecha_desde,
                        fecha_hasta=fecha_hasta,
                        destino=destino,
                        suc_field=rep["param_sucursal"].split("[")[0],
                    )
                    
                    if resultado == "EMPTY":
                        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"   — Reporte {rep['nombre']} consolidado sin movimientos.")
                        return []
                    
                    if resultado and resultado.exists() and resultado.stat().st_size > 0:
                        return [resultado]

                raise ReportError("La descarga del reporte consolidado falló o quedó vacía.")

            except Exception as e:
                self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).warning(f"   ⚠️ [Intento {intento}/{intentos}] Falló consolidado {rep['nombre']}: {e}")
                if intento < intentos:
                    await asyncio.sleep(backoff)
                else:
                    self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).error(f"   ❌ [FALLÓ CONSOLIDADO FINAL] {rep['nombre']} después de {intentos} intentos.")

        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).warning(f"   ⚠️ Sin datos para {rep['nombre']} consolidado")
        return []


    # ──────────────────────────────────────────────────────
    # DESCARGA POR SUCURSAL (una por una)
    # ──────────────────────────────────────────────────────
    async def _descargar_por_sucursal(
        self, rep, fecha_desde, fecha_hasta, cookies, carpeta
    ) -> list[Path]:
        """Para reportes que solo aceptan una sucursal por vez — en paralelo."""
        total    = len(config.TODAS_LAS_SUCURSALES)
        sem      = asyncio.Semaphore(5)

        async def _fetch_one(suc_id: str, idx: int) -> Optional[Path]:
            async with sem:
                nombre_suc = config.SUCURSALES_NOMBRES.get(suc_id, f"SUC_{suc_id}")
                self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"   [{idx:02d}/{total}] {nombre_suc}...")

                nombre_safe = nombre_suc.replace("/", "-").replace(" ", "_")
                destino = carpeta / (
                    f"{fecha_hasta.strftime('%Y%m%d')}_{rep['nombre']}_{nombre_safe}.xls"
                )

                resultado = None
                intentos = 3
                backoff = 5

                for intento in range(1, intentos + 1):
                    try:
                        usa_browser = rep.get("usa_browser_fallback", False)
                        es_gastos   = rep.get("id") == "gastos"

                        if es_gastos:
                            resultado = await asyncio.to_thread(
                                self._get_gastos_sformato,
                                fecha_desde, fecha_hasta, suc_id, cookies, destino,
                            )
                        else:
                            params = self._build_params(rep, fecha_desde, fecha_hasta, suc_id=suc_id)
                            resultado = await asyncio.to_thread(
                                self._get_excel, rep["endpoint_excel"], params, cookies, destino,
                            )
                            if not resultado:
                                datos = await asyncio.to_thread(
                                    self._get_datos, rep["endpoint"], params, cookies,
                                )
                                if datos and "_html_" not in datos:
                                    resultado = self._guardar_excel_generico(
                                        datos, rep, fecha_hasta, carpeta, nombre_suc,
                                    )

                        if not resultado and usa_browser:
                            resultado = await self._browser_export(
                                rep=rep,
                                suc_id=suc_id,
                                fecha_desde=fecha_desde,
                                fecha_hasta=fecha_hasta,
                                destino=destino,
                                suc_field=rep["param_sucursal"].rstrip("[]"),
                            )

                        # Validación de integridad
                        if resultado == "EMPTY":
                            # Ausencia de datos legítima
                            break
                        
                        if resultado and isinstance(resultado, Path) and resultado.exists() and resultado.stat().st_size > 0:
                            # Descarga correcta
                            break
                        
                        # Si falló o el archivo quedó vacío, eliminarlo e intentar de nuevo
                        if resultado and isinstance(resultado, Path) and resultado.exists():
                            try:
                                resultado.unlink()
                            except Exception:
                                pass
                        
                        resultado = None
                        raise ReportError("Archivo corrupto, vacío o error al descargar.")

                    except Exception as e:
                        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).warning(f"   ⚠️ [Intento {intento}/{intentos}] Falló descarga para {nombre_suc}: {e}")
                        if intento < intentos:
                            await asyncio.sleep(backoff)
                        else:
                            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).error(f"   ❌ [FALLÓ FINAL] {nombre_suc} después de {intentos} intentos.")
                            resultado = None

                if resultado:
                    if resultado == "EMPTY":
                        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"         — Sin movimientos en el periodo")
                        return None
                    self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"         ✅ {resultado.name}")
                else:
                    self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).debug(f"         — Sin datos")

                return resultado if isinstance(resultado, Path) else None

        tasks = [
            _fetch_one(suc_id, i + 1)
            for i, suc_id in enumerate(config.TODAS_LAS_SUCURSALES)
        ]
        results = await asyncio.gather(*tasks)
        archivos = [r for r in results if r is not None]
        return archivos


    # ──────────────────────────────────────────────────────
    # HELPERS DE HTTP
    # ──────────────────────────────────────────────────────
    def _build_params(self, rep, fecha_desde, fecha_hasta, multi=False, suc_id=None):
        """Construye los parámetros del request según el tipo de reporte."""
        
        # Eliminada optimización forzada a AYER para permitir recuperación histórica (Gap 6 días)
        params = list(rep["params_base"].items())

        fmt_dm  = lambda d: d.strftime("%d/%m/%Y")   # DD/MM/YYYY
        fmt_ym  = lambda d: d.strftime("%Y%m%d")     # YYYYMMDD (sin barras)

        pf = rep["param_fecha"]
        if pf == "reportrange":
            params.append(("reportrange", f"{fmt_dm(fecha_desde)} - {fmt_dm(fecha_hasta)}"))
            params.append(("FechaDesde", fmt_dm(fecha_desde)))
            params.append(("FechaHasta", fmt_dm(fecha_hasta)))
        elif pf == "f_desde_hasta":
            params.append(("f_desde", fmt_dm(fecha_desde)))
            params.append(("f_hasta", fmt_dm(fecha_hasta)))
        elif pf == "FechaDesde_Hasta":
            params.append(("FechaDesde", fmt_dm(fecha_desde)))
            params.append(("FechaHasta", fmt_dm(fecha_hasta)))
        elif pf == "YYYYMMDD":
            # Gastos: fecha sin barras
            params.append(("FechaDesde", fmt_ym(fecha_desde)))
            params.append(("FechaHasta", fmt_ym(fecha_hasta)))
        elif pf == "fecha_ddmmyyyy":
            # Comandas: fechaDesde + fechaHasta (DD/MM/YYYY)
            params.append(("fechaDesde", fmt_dm(fecha_desde)))
            params.append(("fechaHasta", fmt_dm(fecha_hasta)))

        ps = rep["param_sucursal"]
        if ps == "id_empresa_suc" or rep.get("id") == "gastos":
            # Gastos: estructura IDSucursal+IDEmpresa (confirmada por intercepción Playwright)
            if suc_id:
                params.append(("sucursalesSeleccionadas[0][IDSucursal]", suc_id))
                params.append(("sucursalesSeleccionadas[0][IDEmpresa]",  config.ID_EMPRESA))
                params.append(("sucursalesSeleccionadasFormato[IDEmpresas]",   config.ID_EMPRESA))
                params.append(("sucursalesSeleccionadasFormato[IDSucursales]", suc_id))  # sin []
            elif multi:
                for i, sid in enumerate(config.TODAS_LAS_SUCURSALES):
                    params.append((f"sucursalesSeleccionadas[{i}][IDSucursal]", sid))
                    params.append((f"sucursalesSeleccionadas[{i}][IDEmpresa]",  config.ID_EMPRESA))
                    params.append(("cod_suc_reporte[]", sid))
            else:
                params.append(("cod_suc_reporte[]", ""))
                params.append(("sucursalesSeleccionadas[0][IDSucursal]", ""))
        elif suc_id:
            key = ps if ps.endswith("[]") else ps + "[]"
            params.append((key, suc_id))
        elif multi:
            if ps == "cod_suc_reporte":
                # Para reportes consolidados, enviar todos los IDs (estilo ReportAgent)
                key = "cod_suc_reporte[]"
                for sid in config.TODAS_LAS_SUCURSALES:
                    params.append((key, sid))
            else:
                key = ps if ps.endswith("[]") else ps + "[]"
                for sid in config.TODAS_LAS_SUCURSALES:
                    params.append((key, sid))
        else:
            params.append((ps, ""))

        return params


    def _get_gastos_sformato(self, fecha_desde, fecha_hasta, suc_id: str, cookies: dict, destino: Path) -> Optional[Path]:
        """POST al endpoint rp_gastos_excel_sformato.php (confirmado Mayo 2026).
        
        Parámetros reales capturados por intercepción de Playwright:
          FechaDesde / FechaHasta: YYYYMMDD
          filtroPagos: 'X'
          filtroSueldos: 'X'
          sucSelectedString: IDSucursal (string)
          sucSelected: JSON string '[{"IDSucursal":"...","IDEmpresa":"..."}]'
        """
        url = config.URL_BASE + "RP/rp_gastos_excel_sformato.php"
        data = {
            "FechaDesde":       fecha_desde.strftime("%Y%m%d"),
            "FechaHasta":       fecha_hasta.strftime("%Y%m%d"),
            "filtroPagos":      "X",
            "filtroSueldos":    "X",
            "sucSelectedString": suc_id,
            "sucSelected":      json.dumps([{"IDSucursal": suc_id, "IDEmpresa": config.ID_EMPRESA}]),
        }
        try:
            resp = requests.post(
                url, data=data, cookies=cookies, timeout=60,
                headers={"Referer": config.URL_BASE + "index.php?action=6"},
            )
            resp.raise_for_status()
            ct = resp.headers.get("Content-Type", "")
            # Respuesta válida: al menos 1200 bytes y no HTML puro
            if len(resp.content) > 1100:
                destino.write_bytes(resp.content)
                return destino
            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).debug(f"     sformato vacío ({len(resp.content)} bytes) para suc {suc_id}")
        except Exception as e:
            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).debug(f"     sformato POST falló: {e}")
        return None

    def _get_excel(self, url, params, cookies, destino: Path) -> Optional[Path]:
        """GET al endpoint Excel del servidor. Retorna Path si hay archivo válido."""
        try:
            resp = requests.get(
                url, params=params, cookies=cookies,
                timeout=120,   # Aumentado para soportar todas las sucursales juntas
                headers={"Referer": config.URL_BASE + "index.php?action=6"},
            )
            resp.raise_for_status()
            ct = resp.headers.get("Content-Type", "")
            if (
                len(resp.content) > 200
                and b"<html" not in resp.content[:200].lower()
                and "text/html" not in ct
            ):
                destino.write_bytes(resp.content)
                return destino
        except Exception as e:
            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).debug(f"     GET Excel falló: {e}")
        return None

    def _get_datos(self, url, params, cookies) -> Optional[dict]:
        """POST al endpoint _datos.php. Retorna JSON si responde OK."""
        try:
            resp = requests.post(
                url, data=params, cookies=cookies,
                timeout=60,
                headers={"Referer": config.URL_BASE + "index.php?action=6"},
            )
            resp.raise_for_status()
            ct = resp.headers.get("Content-Type", "")
            if "html" in ct and len(resp.content) > 10000:
                # HTML completo → contiene el reporte renderizado
                return {"_html_": resp.text}
            data = resp.json()
            if (isinstance(data, list) and len(data) > 0 and data[0] == "OK") or (isinstance(data, dict) and data.get("0") == "OK"):
                return data
            return data
        except Exception as e:
            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).debug(f"     POST datos falló: {e}")
        return None

    # ──────────────────────────────────────────────────────
    # FALLBACK BROWSER — para reportes sin endpoint AJAX directo
    # ──────────────────────────────────────────────────────
    async def _browser_export(
        self,
        rep: dict,
        suc_id: str,
        fecha_desde: datetime,
        fecha_hasta: datetime,
        destino: Path,
        suc_field: str = "cod_suc_reporte",
    ) -> Optional[Path]:
        """
        Usa Playwright para navegar al reporte, llenar el form y
        descargar el Excel mediante intercepción de la respuesta Excel.
        """
        subaction = rep["subaction"]
        url     = f"{config.URL_BASE}index.php?action=6&subaction={subaction}"
        fmt_dm  = lambda d: d.strftime("%d/%m/%Y")
        desde   = fmt_dm(fecha_desde)
        hasta   = fmt_dm(fecha_hasta)
        rango   = f"{desde} - {hasta}"

        try:
            # 1. Navegación vía Menú
            try:
                await self.page.click("a.dropdown-toggle:has-text('Reportes')", timeout=5000)
                await self.page.wait_for_timeout(300)
                
                menu_map = {
                    "rp_decomisos_nuevo": "Decomisos por periodo",
                    "rp_ajustes_datos": "Ajustes por periodo",
                    "rp_gastos_de_la_suc_por_periodo_01": "Gastos por periodo",
                    "rp_ingresos_mercaderia": "Ingresos de mercaderia",
                    "rp_reporte_por_productos": "Productos Beta",
                    "rp_reporte_comandas_nuevo": "Reporte de comandas",
                    # Aliases for older subaction names
                    "rp_decomisos": "Decomisos por periodo",
                    "rp_ajustes": "Ajustes por periodo",
                    "rp_gastos": "Gastos por periodo",
                    "rp_ingresos": "Ingresos de mercaderia",
                    "rp_beta_productos": "Productos Beta",
                    "rp_comandas_detalladas": "Reporte de comandas"
                }
                label = menu_map.get(subaction, subaction)
                await self.page.click(f"a:has-text('{label}')")
            except Exception:
                await self.page.goto(url, wait_until="domcontentloaded", timeout=60000)

            await self.page.wait_for_timeout(3000)

            # ── NUEVO: Manejo de modal de sucursal inicial (bloqueante) ──
            try:
                modal_visible = await self.page.evaluate('''() => {
                    const selectEl = document.querySelector("#changeSucID");
                    return selectEl && selectEl.getBoundingClientRect().height > 0;
                }''')
                
                if modal_visible:
                    self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("   [Modal] Modal detected. Confirming via JS functions...")
                    await self.page.evaluate('''() => {
                        var sel = document.querySelector('#changeSucID');
                        if (!sel) return;
                        for (var i = 0; i < sel.options.length; i++) {
                            if (sel.options[i].value !== '') {
                                sel.value = sel.options[i].value;
                                sel.dispatchEvent(new Event('change'));
                                break;
                            }
                        }
                    }''')
                    await self.page.wait_for_timeout(500)
                    await self.page.evaluate("fcn_changeSuc('CONF1');")
                    await self.page.wait_for_timeout(1000)
                    await self.page.evaluate("""
                        (function() {
                            var sel = document.querySelector('#changeSucID');
                            if (sel) {
                                var v_IDSucNew = sel.value;
                                var v_sucName  = sel.querySelector('option:checked').text;
                                fcn_changeSuc('CONF2', 0, v_IDSucNew, v_sucName);
                            }
                        })();
                    """)
                    await self.page.wait_for_load_state("domcontentloaded")
                    await self.page.wait_for_timeout(3000)
                    self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("   [Modal] Modal dismissed successfully.")
            except Exception as e:
                self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).warning(f"   [Modal Bypass Warning] {e}")

            # Clean up modal leftovers
            await self.page.evaluate('''() => {
                document.querySelectorAll('.modal-backdrop, .modal').forEach(el => el.remove());
                document.body.classList.remove('modal-open');
                document.body.style.overflow = 'auto';
            }''')
            await self.page.wait_for_timeout(1000)
            await self.page.wait_for_timeout(1000)

            # Setear sucursal y otros dropdowns
            await self.page.evaluate(f'''
                (function() {{
                    const sVal = "{suc_id}";
                    const sField = "{suc_field}";
                    
                    // 1. Selector estándar
                    const sel = document.querySelector("#" + sField + ", [name='" + sField + "'], [name='" + sField + "[]']");
                    if (sel) {{
                        if (sVal && sVal !== "0" && sVal !== "TODAS") {{
                            sel.value = sVal;
                        }} else {{
                            const optTodas = Array.from(sel.options).find(o => o.text.toLowerCase().includes('todas'));
                            if (optTodas) {{
                                sel.value = optTodas.value;
                            }} else if (sel.options.length > 0) {{
                                if (sel.multiple) {{
                                    for (let i = 0; i < sel.options.length; i++) {{
                                        sel.options[i].selected = true;
                                    }}
                                }} else {{
                                    sel.selectedIndex = 0;
                                }}
                            }}
                        }}
                        sel.dispatchEvent(new Event("change", {{ bubbles: true }}));
                    }}
                }})();
            ''')

            # Manejo de Bootstrap Select (Selectpicker) - Fuera del evaluate para usar await
            btn_selector = f'button[data-id="{suc_field}"]'
            if await self.page.query_selector(btn_selector):
                await self.page.click(btn_selector)
                await self.page.wait_for_selector('div.dropdown-menu.show', timeout=5000)
                
                if not suc_id or suc_id in ("0", "TODAS", ""):
                    # Clic en "Todos" si existe
                    all_btn = await self.page.query_selector(".bs-select-all")
                    if all_btn:
                        await all_btn.click()
                else:
                    # Buscar la sucursal específica en el menú
                    await self.page.evaluate(f'''
                        (function() {{
                            const items = document.querySelectorAll('div.dropdown-menu.show li a');
                            items.forEach(item => {{
                                if (item.innerText.includes("{suc_id}")) item.click();
                            }});
                        }})();
                    ''')
                
                # Cerrar dropdown con Escape
                await self.page.keyboard.press("Escape")
                await self.page.wait_for_timeout(500)

            # Setear fechas (Prioridad a click en 'Ayer' si existe)
            await self.page.evaluate(f'''
                // 1. Intentar clickear el botón 'Ayer' en el daterangepicker
                var ranges = document.querySelectorAll('.ranges li');
                var clickeado = false;
                ranges.forEach(function(li) {{
                    if (li.innerText.toLowerCase().includes('ayer')) {{
                        li.click();
                        clickeado = true;
                    }}
                }});
                
                // 2. Si no hay botones de rango o falló, inyectar fechas manualmente
                if (!clickeado) {{
                    var r = document.querySelector("#reportrange, [name='reportrange']");
                    if(r) r.value = "{rango}";
                    var fd = document.querySelector("#FechaDesde, [name='FechaDesde']");
                    if(fd) fd.value = "{desde}";
                    var fh = document.querySelector("#FechaHasta, [name='FechaHasta']");
                    if(fh) fh.value = "{hasta}";
                    var fd2 = document.querySelector("[name='f_desde']");
                    if(fd2) fd2.value = "{desde}";
                    var fh2 = document.querySelector("[name='f_hasta']");
                    if(fh2) fh2.value = "{hasta}";
                }}
            ''')
            await self.page.wait_for_timeout(500)

            # Tildar pagos y sueldos para el reporte de gastos
            if "gastos" in subaction:
                await self.page.evaluate('''
                    Array.from(document.querySelectorAll('input[type="checkbox"]')).forEach(cb => {
                        var label = cb.closest('label');
                        if (!label && cb.id) {
                            label = document.querySelector('label[for="'+cb.id+'"]');
                        }
                        var text = "";
                        if (label) text = label.textContent.toLowerCase();
                        var name = cb.name ? cb.name.toLowerCase() : "";
                        var id = cb.id ? cb.id.toLowerCase() : "";
                        
                        if (text.includes("pago") || text.includes("sueldo") || 
                            name.includes("pago") || name.includes("sueldo") ||
                            id.includes("pago") || id.includes("sueldo")) {
                            if (!cb.checked) cb.click();
                        }
                    });
                ''')
                await self.page.wait_for_timeout(500)

            # Tildar opciones específicas para el reporte de decomisos
            if "decomisos" in subaction:
                await self.page.evaluate('''
                    const keywords = ["detallar", "eliminado", "observacion", "desagrupado"];
                    Array.from(document.querySelectorAll('input[type="checkbox"]')).forEach(cb => {
                        const label = cb.closest('label') || document.querySelector('label[for="'+cb.id+'"]');
                        const text = label ? label.textContent.toLowerCase() : "";
                        if (keywords.some(k => text.includes(k))) {
                            if (!cb.checked) cb.click();
                        }
                    });
                ''')
                await self.page.wait_for_timeout(500)

            # Hacer click en "Ver reporte" / "Enviar"
            # Ampliado para cubrir variantes de Datalive: input[type='button'], btn-default, onclick handlers
            selector_btn = (
                "button#enviar, #enviar, "
                "button:has-text('Ver reporte'), button:has-text('Enviar'), "
                "button:has-text('Buscar'), button:has-text('Generar'), "
                "input[type='submit'], input[type='button'][value*='Ver'], "
                "input[type='button'][value*='Generar'], input[type='button'][value*='Buscar'], "
                "input[type='button'][value*='Enviar'], "
                ".btn-primary, .btn-default[onclick], "
                "a.btn:has-text('Ver'), a.btn:has-text('Generar')"
            )
            try:
                await self.page.wait_for_selector(selector_btn, timeout=10000)
                await self.page.click(selector_btn)
            except Exception as e:
                # Último intento: ejecutar submit via JS en el primer formulario
                self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).warning(f"      ⚠️ No se encontró botón para generar reporte: {e}")
                try:
                    submitted = await self.page.evaluate('''
                        (function() {
                            // Buscar cualquier botón que tenga texto relacionado con generar reporte
                            const btns = Array.from(document.querySelectorAll('button, input[type="button"], input[type="submit"], a.btn'));
                            const keywords = ['ver reporte', 'enviar', 'buscar', 'generar', 'consultar', 'filtrar'];
                            for (const btn of btns) {
                                const text = (btn.textContent || btn.value || btn.innerText || '').toLowerCase().trim();
                                if (keywords.some(k => text.includes(k))) {
                                    btn.click();
                                    return true;
                                }
                            }
                            // Si no se encontró ninguno, hacer submit del formulario
                            const form = document.querySelector('form');
                            if (form) { form.submit(); return 'form_submit'; }
                            return false;
                        })()
                    ''')
                    if submitted:
                        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"      ℹ️ Submit via JS: {submitted}")
                except Exception as e2:
                    self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).warning(f"      ⚠️ JS submit también falló: {e2}")

            # Esperar a que la tabla aparezca y tenga datos (o alert de error/sin datos)
            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("      ⌛ Esperando resultados en pantalla...")
            try:
                # 1. Esperar brevemente a que aparezca el loader (si se muestra)
                try:
                    await self.page.wait_for_selector("#loaderPagina", state="visible", timeout=2000)
                except Exception:
                    pass

                # 2. Esperar a que el loader se oculte con timeout de 180s
                try:
                    await self.page.wait_for_selector("#loaderPagina", state="hidden", timeout=180000)
                except Exception as e:
                    self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).warning(f"      ⚠️ Timeout esperando ocultamiento de loader: {e}")

                # 3. Esperar por la tabla o un alert o texto indicativo
                await self.page.wait_for_selector(
                    ".panel-primary table, .table, .alert, .alert-danger, .alert-warning, :has-text('No se encontraron'), :has-text('caducado')",
                    timeout=15000
                )
                
                # Verificar si apareció la tabla o si es un mensaje de error/sin datos
                has_table = await self.page.query_selector(".panel-primary table, .table")
                if not has_table:
                    # Detectar si hay alerta o mensaje de que no hay datos
                    alerta_text = await self.page.evaluate('''() => {
                        const alertEl = document.querySelector('.alert, .alert-danger, .alert-warning');
                        if (alertEl) return alertEl.innerText;
                        if (document.body.innerText.includes('No se encontraron') || document.body.innerText.includes('No se econtraron')) {
                            return 'Sin registros';
                        }
                        return null;
                    }''')
                    if alerta_text:
                        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"      — Ausencia de datos confirmada: {alerta_text.strip()}")
                        return "EMPTY"
                    
                    self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).warning("      ⚠️ No se encontró la tabla de datos.")
                    return None
                
                await self.page.wait_for_timeout(2000)
            except Exception as e:
                self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).warning(f"      ⚠️ Tiempo de espera agotado para los resultados: {e}")
                return None

            # Scrapear la tabla vía JavaScript (genérico: lista de listas de celdas)
            datos_raw = await self.page.evaluate(r'''() => {
                const table = document.querySelector('.panel-primary table, .table');
                if (!table) return null;
                
                const rows = Array.from(table.querySelectorAll('tr'));
                const results = [];
                
                rows.forEach(row => {
                    // Ignorar cabeceras del buscador o filtros que contengan controles interactivos
                    if (row.querySelector('input, select, button')) return;
                    
                    const cells = Array.from(row.querySelectorAll('td, th')).map(c => c.innerText.trim());
                    // Ignorar la fila si contiene mensaje de error / sin datos
                    if (cells.length > 0 && cells.some(text => text.toLowerCase().includes("no se encontraron") || text.toLowerCase().includes("no se econtraron"))) {
                        return;
                    }
                    if (cells.length > 0) {
                        results.push(cells);
                    }
                });
                return results;
            }''')

            if datos_raw and len(datos_raw) > 0:
                ruta = self._guardar_excel_generico(
                    datos_raw, rep, fecha_hasta, carpeta, config.SUCURSALES_NOMBRES.get(suc_id, f"SUC_{suc_id}")
                )
                return ruta

            # Debug: Screenshot si no hay datos
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            debug_path = Path(config.CARPETA_DEBUG) / f"{ts}_nodata_{rep['id']}_{suc_id}.png"
            await self.page.screenshot(path=str(debug_path))
            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"      📸 Screenshot guardado (sin datos): {debug_path.name}")
            
            return None

        except Exception as e:
            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).debug(f"     Browser export falló: {e}")
            return None


    # ──────────────────────────────────────────────────────
    # GENERADOR EXCEL GENÉRICO (para cuando el servidor
    # no tiene endpoint Excel propio y devuelve JSON)
    # ──────────────────────────────────────────────────────
    def _guardar_excel_generico(self, datos, rep, fecha, carpeta, sufijo) -> Path:
        wb = Workbook()
        ws = wb.active
        ws.title = rep["nombre"][:31]

        fill = self.FILL_CRITICO if "CRÍT" in rep["prioridad"] else self.FILL_ALTO
        font = self.FONT_HDR

        # Si datos es una lista de listas/tuplas (formato genérico)
        if isinstance(datos, list) and datos and isinstance(datos[0], (list, tuple)):
            # La primera fila actúa como cabecera para los estilos
            ws.append(list(datos[0]))
            for cell in ws[ws.max_row]:
                cell.fill = fill
                cell.font = font
                cell.alignment = Alignment(horizontal="center")
            for row in datos[1:]:
                ws.append(list(row))
        else:
            # Formato legacy: lista de diccionarios
            rows = []
            if isinstance(datos, list):
                rows = [r for r in datos if isinstance(r, dict)]
            elif isinstance(datos, dict):
                for v in datos.values():
                    if isinstance(v, list):
                        rows += [r for r in v if isinstance(r, dict)]

            if rows:
                cols = list(rows[0].keys())
                ws.append(cols)
                for cell in ws[ws.max_row]:
                    cell.fill = fill
                    cell.font = font
                    cell.alignment = Alignment(horizontal="center")
                for row in rows:
                    ws.append(list(row.values()))
            else:
                ws.append(["RAW_DATA"])
                ws.append([str(datos)[:500]])

        # Auto-ancho
        for col in ws.columns:
            ancho = max((len(str(c.value or "")) for c in col), default=10)
            ws.column_dimensions[col[0].column_letter].width = min(ancho + 4, 50)

        nombre_safe = sufijo.replace("/", "-").replace(" ", "_")
        destino = carpeta / f"{fecha.strftime('%Y%m%d')}_{rep['nombre']}_{nombre_safe}.xlsx"
        wb.save(destino)
        return destino

    # ──────────────────────────────────────────────────────
    # VALIDACIONES POST-DESCARGA
    # ──────────────────────────────────────────────────────
    def _validar_contenido_basico(self, datos) -> bool:
        """Verifica si el JSON de datos tiene registros reales."""
        if not datos: return False
        
        if isinstance(datos, list):
            if datos and isinstance(datos[0], (list, tuple)):
                return len(datos) > 1
            rows = [r for r in datos if isinstance(r, dict)]
        elif isinstance(datos, dict):
            rows = []
            for v in datos.values():
                if isinstance(v, list):
                    rows += [r for r in v if isinstance(r, dict)]
        else:
            rows = []
        
        return len(rows) > 0

    # ──────────────────────────────────────────────────────
    # RESUMEN FINAL
    # ──────────────────────────────────────────────────────
    def _imprimir_resumen(self, resultados: dict):
        total = sum(len(v) for v in resultados.values())
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("\n" + "=" * 60)
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("📊 RESUMEN ANTI-FRAUDE")
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("=" * 60)
        for rep in REPORTES_AF:
            archivos = resultados.get(rep["id"], [])
            estado   = f"✅ {len(archivos)} archivos" if archivos else "❌ Sin datos"
            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"  [{rep['prioridad']:12}] {rep['nombre']:40} {estado}")
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("-" * 60)
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"  Total archivos generados: {total}")
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("=" * 60)
