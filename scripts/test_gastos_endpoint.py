"""
Test rápido del endpoint de gastos de Datalive.

Prueba 3 estrategias para descargar gastos:
  [A] POST a rp_gastos_excel_sformato.php (per-sucursal, formato actual)
  [B] POST a rp_gastos_de_la_suc_por_periodo_datos.php (todas las sucursales)
  [C] POST con formato DD/MM/YYYY en lugar de YYYYMMDD

Uso:
    source venv/bin/activate
    python scripts/test_gastos_endpoint.py
"""
import asyncio
import json
import sys
import os
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import requests
import config
from core.browser import BrowserSession
from core.logger import get_logger
from agents.auth_agent import AuthAgent

log = get_logger("TestGastosEndpoint")
AYER = (datetime.now() - timedelta(days=1)).strftime("%Y%m%d")
AYER_DM = (datetime.now() - timedelta(days=1)).strftime("%d/%m/%Y")


async def get_cookies():
    session = BrowserSession()
    page = await session.start()
    auth = AuthAgent(page)
    await auth.login()
    cookies_raw = await page.context.cookies()
    cookies = {c["name"]: c["value"] for c in cookies_raw}
    await session.close()
    return cookies


def test_a_sformato(cookies):
    """[A] POST per-sucursal a rp_gastos_excel_sformato.php"""
    url = config.URL_BASE + "RP/rp_gastos_excel_sformato.php"
    # Probar con la primera sucursal
    suc_id = config.TODAS_LAS_SUCURSALES[0]
    suc_name = config.SUCURSALES_NOMBRES.get(suc_id, suc_id)
    data = {
        "FechaDesde":       AYER,
        "FechaHasta":       AYER,
        "filtroPagos":      "X",
        "filtroSueldos":    "X",
        "sucSelectedString": suc_id,
        "sucSelected":      json.dumps([{"IDSucursal": suc_id, "IDEmpresa": config.ID_EMPRESA}]),
    }
    try:
        resp = requests.post(url, data=data, cookies=cookies, timeout=30,
                             headers={"Referer": config.URL_BASE + "index.php?action=6"})
        log.info(f"[A] sformato → status={resp.status_code}, bytes={len(resp.content)}, "
                 f"content-type={resp.headers.get('Content-Type')}")
        if len(resp.content) > 1100:
            log.info(f"    ✅ {suc_name}: {len(resp.content)} bytes — con datos")
        else:
            log.info(f"    ⚠️ {suc_name}: {len(resp.content)} bytes — posiblemente vacío")
        return len(resp.content)
    except Exception as e:
        log.error(f"[A] Error: {e}")
        return 0


def test_b_datos(cookies):
    """[B] POST consolidado a rp_gastos_de_la_suc_por_periodo_datos.php"""
    url = config.URL_BASE + "RP/rp_gastos_de_la_suc_por_periodo_datos.php"
    params = []
    for sid in config.TODAS_LAS_SUCURSALES[:3]:  # Solo 3 para no saturar
        params.append(("cod_suc_reporte[]", sid))
    params += [("FechaDesde", AYER_DM), ("FechaHasta", AYER_DM)]
    try:
        resp = requests.post(url, data=params, cookies=cookies, timeout=60,
                             headers={"Referer": config.URL_BASE + "index.php?action=6"})
        log.info(f"[B] datos → status={resp.status_code}, bytes={len(resp.content)}, "
                 f"content-type={resp.headers.get('Content-Type')}")
        # Intentar parsear como JSON
        try:
            data = resp.json()
            if isinstance(data, dict) and data.get("0") == "OK":
                total_rows = sum(len(v) for v in data.values() if isinstance(v, list))
                log.info(f"    ✅ JSON OK — keys={list(data.keys())[:5]}…, filas totales={total_rows}")
            elif isinstance(data, list) and len(data) > 0:
                log.info(f"    ✅ JSON array — {len(data)} items")
            else:
                log.info(f"    ⚠️ JSON inesperado: {str(data)[:200]}")
            return data
        except json.JSONDecodeError:
            log.info(f"    ⚠️ No es JSON — sample: {resp.text[:200]}")
            return None
    except Exception as e:
        log.error(f"[B] Error: {e}")
        return None


def test_c_formato_alternativo(cookies):
    """[C] sformato con formato DD/MM/YYYY en fechas"""
    url = config.URL_BASE + "RP/rp_gastos_excel_sformato.php"
    suc_id = config.TODAS_LAS_SUCURSALES[0]
    data = {
        "FechaDesde":       AYER_DM,
        "FechaHasta":       AYER_DM,
        "filtroPagos":      "X",
        "filtroSueldos":    "X",
        "sucSelectedString": suc_id,
        "sucSelected":      json.dumps([{"IDSucursal": suc_id, "IDEmpresa": config.ID_EMPRESA}]),
    }
    try:
        resp = requests.post(url, data=data, cookies=cookies, timeout=30,
                             headers={"Referer": config.URL_BASE + "index.php?action=6"})
        log.info(f"[C] sformato (DD/MM/YYYY) → status={resp.status_code}, bytes={len(resp.content)}, "
                 f"content-type={resp.headers.get('Content-Type')}")
        if len(resp.content) > 1100:
            log.info(f"    ✅ {len(resp.content)} bytes — ¡formato DD/MM/YYYY funciona!")
        else:
            log.info(f"    ⚠️ {len(resp.content)} bytes — formato DD/MM/YYYY no funciona")
        return len(resp.content)
    except Exception as e:
        log.error(f"[C] Error: {e}")
        return 0


async def main():
    log.info("=" * 60)
    log.info("🔬 TEST GASTOS ENDPOINT — Datalive")
    log.info(f"   Sucursal test: {config.SUCURSALES_NOMBRES.get(config.TODAS_LAS_SUCURSALES[0], '?')}")
    log.info(f"   Fecha test:    {AYER}")
    log.info("=" * 60)

    log.info("\n🔑 Obteniendo cookies...")
    cookies = await get_cookies()
    log.info(f"   Cookies obtenidas: {len(cookies)}")

    log.info("\n[A] POST per-sucursal a rp_gastos_excel_sformato.php (YYYYMMDD)")
    size_a = test_a_sformato(cookies)

    log.info("\n[B] POST consolidado a rp_gastos_de_la_suc_por_periodo_datos.php")
    data_b = test_b_datos(cookies)

    log.info("\n[C] POST per-sucursal a rp_gastos_excel_sformato.php (DD/MM/YYYY)")
    size_c = test_c_formato_alternativo(cookies)

    log.info("\n" + "=" * 60)
    log.info("📊 RESUMEN")
    log.info(f"  [A] sformato (YYYYMMDD):    {'✅ ' + str(size_a) + ' bytes' if size_a > 1100 else '⚠️  ' + str(size_a) + ' bytes (vacio)'}")
    log.info(f"  [B] datos consolidado:      {'✅ JSON OK' if data_b else '⚠️  Sin datos'}")
    log.info(f"  [C] sformato (DD/MM/YYYY):  {'✅ ' + str(size_c) + ' bytes' if size_c > 1100 else '⚠️  ' + str(size_c) + ' bytes (vacio)'}")
    log.info("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
