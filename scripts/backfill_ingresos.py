"""
Backfill histórico de Ingresos de Mercadería — solo descarga/extracción.

Recorre un rango de fechas día por día usando AntiFraudeAgent,
descarga los Excel a ./descargas/anti_fraude/, respeta rate limiting.
NO consolida en PostgreSQL (desacoplado).

Uso:
  python scripts/backfill_ingresos.py --desde 2026-01-01 --hasta 2026-05-27
"""
import argparse
import asyncio
import os
import random
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
import requests

# Configurar el path del proyecto para importar módulos
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in (_PROJECT_ROOT, os.path.join(_PROJECT_ROOT, "src")):
    if p not in sys.path:
        sys.path.insert(0, p)

import config
# Ensure store credentials are used for report access instead of warehouse central credentials
config.USUARIO = "tienda.empanadas.josem"
config.PASSWORD = "Inicio2026"

from core.browser import BrowserSession
from core.logger import get_logger
from agents.auth_agent import AuthAgent
from core.exceptions import AuthError, ReportError
from agents.anti_fraude_agent import REPORTES_AF

RATE_MIN = 3.0
RATE_MAX = 7.0


async def backfill(start_date: datetime, end_date: datetime):
    log = get_logger("BackfillIngresos")
    
    # Directorio de descarga directo: descargas/anti_fraude/
    anti_fraude_dir = Path(_PROJECT_ROOT) / "descargas" / "anti_fraude"
    anti_fraude_dir.mkdir(parents=True, exist_ok=True)
    
    debug_dir = Path(config.CARPETA_DEBUG)
    debug_dir.mkdir(parents=True, exist_ok=True)

    total_dias = (end_date - start_date).days + 1
    descargados = 0
    existentes = 0
    fallidos = 0

    log.info("=" * 60)
    log.info(f"INICIANDO BACKFILL DE INGRESOS DE MERCADERÍA")
    log.info(f"Período: {start_date.strftime('%d/%m/%Y')} → {end_date.strftime('%d/%m/%Y')}")
    log.info(f"Días totales a procesar: {total_dias}")
    log.info(f"Carpeta destino: {anti_fraude_dir}")
    log.info("=" * 60)

    # Iniciar sesión de navegador y autenticación
    session = BrowserSession()
    try:
        page = await session.start()
        auth = AuthAgent(page)
        await auth.login()

        # Extraer cookies para requests directos (GET a rp_ingresos_excel.php)
        cookies_raw = await page.context.cookies()
        cookies = {c["name"]: c["value"] for c in cookies_raw}

        dia = start_date
        idx = 1
        while dia <= end_date:
            date_str = dia.strftime("%d/%m/%Y")
            date_compact = dia.strftime("%Y%m%d")
            
            # Nombre esperado con .xls o .xlsx
            expected_name_xls = f"{date_compact}_Ingresos_de_mercaderia_TODAS.xls"
            expected_name_xlsx = f"{date_compact}_Ingresos_de_mercaderia_TODAS.xlsx"
            
            path_xls = anti_fraude_dir / expected_name_xls
            path_xlsx = anti_fraude_dir / expected_name_xlsx

            if path_xls.exists() or path_xlsx.exists():
                log.info(f"⏭️  [{idx}/{total_dias}] {date_str} — Ya existe localmente, omitiendo")
                existentes += 1
                dia += timedelta(days=1)
                idx += 1
                continue

            log.info(f"📥 [{idx}/{total_dias}] {date_str} — Descargando reporte consolidado...")
            try:
                # Construir parámetros del reporte
                params = [
                    ("tipo_ingreso", ""),
                    ("detalleDias", "0"),
                    ("FechaDesde", date_str),
                    ("FechaHasta", date_str),
                ]
                for sid in config.TODAS_LAS_SUCURSALES:
                    params.append(("cod_suc_reporte[]", sid))

                url_excel = config.URL_BASE + "RP/rp_ingresos_excel.php"
                resp = requests.get(
                    url_excel, 
                    params=params, 
                    cookies=cookies, 
                    timeout=120,
                    headers={"Referer": config.URL_BASE + "index.php?action=6"}
                )
                resp.raise_for_status()

                # Guardar la respuesta si es válida
                if len(resp.content) > 200 and b"Sin permiso" not in resp.content:
                    path_xls.write_bytes(resp.content)
                    descargados += 1
                    log.info(f"   ✅ Descarga completada: {expected_name_xls} ({len(resp.content)} bytes)")
                else:
                    fallidos += 1
                    if b"Sin permiso" in resp.content:
                        log.error("   ❌ Error: Sin permiso para ver la sucursal elegida. Verifique credenciales.")
                    else:
                        log.warning(f"   ⚠️ Respuesta vacía o inválida del servidor ({len(resp.content)} bytes).")

            except Exception as e:
                fallidos += 1
                log.error(f"   ❌ Error descargando {date_str}: {e}")

            # Rate limiting entre descargas para evitar bloqueos por IP
            if dia < end_date:
                delay = random.uniform(RATE_MIN, RATE_MAX)
                log.info(f"   ⏳ Esperando {delay:.1f} segundos...")
                await asyncio.sleep(delay)

            dia += timedelta(days=1)
            idx += 1

    finally:
        await session.close()

    log.info("=" * 60)
    log.info(f"RESUMEN FINAL DE DESCARGAS:")
    log.info(f"  - Nuevos descargados : {descargados}")
    log.info(f"  - Ya existían        : {existentes}")
    log.info(f"  - Fallidos / Vacíos   : {fallidos}")
    log.info(f"  - Total procesados   : {total_dias}")
    log.info("=" * 60)


def main():
    parser = argparse.ArgumentParser(description="Backfill histórico de Ingresos de Mercadería")
    parser.add_argument("--desde", type=str, default="2026-01-01", help="Fecha inicio YYYY-MM-DD (default: 2026-01-01)")
    parser.add_argument("--hasta", type=str, default="2026-05-27", help="Fecha fin YYYY-MM-DD (default: 2026-05-27)")
    args = parser.parse_args()

    try:
        start = datetime.strptime(args.desde, "%Y-%m-%d")
        end = datetime.strptime(args.hasta, "%Y-%m-%d")
    except ValueError as e:
        print(f"❌ Formato de fecha inválido: {e}. Use YYYY-MM-DD.")
        sys.exit(1)

    if end < start:
        print("❌ Rango de fecha inválido: la fecha hasta es anterior a la fecha desde.")
        sys.exit(1)

    asyncio.run(backfill(start, end))


if __name__ == "__main__":
    main()
