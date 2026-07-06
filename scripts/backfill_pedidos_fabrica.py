"""
Backfill histórico de Pedidos a Fábrica — solo extracción.

Recorre un rango de fechas día por día usando PedidosFabricaSidebarAgent,
descarga los Excel a ./descargas/stock_fabrica/, respeta rate limiting.
NO consolida en PostgreSQL (se hace aparte).

Uso:
  python scripts/backfill_pedidos_fabrica.py                          # default: 2026-01-01 → ayer
  python scripts/backfill_pedidos_fabrica.py --desde 2026-03-01       # desde fecha → ayer
  python scripts/backfill_pedidos_fabrica.py --desde 2026-01-01 --hasta 2026-05-27
  python scripts/backfill_pedidos_fabrica.py --dias 30                # últimos 30 días
"""
import argparse
import asyncio
import os
import random
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in (_PROJECT_ROOT, os.path.join(_PROJECT_ROOT, "src")):
    if p not in sys.path:
        sys.path.insert(0, p)

import config
from core.browser import BrowserSession
from core.logger import get_logger
from agents.auth_agent import AuthAgent
from core.exceptions import AuthError, ReportError
from agents.pedidos_fabrica_agent import PedidosFabricaAgent

RATE_MIN = 3.0
RATE_MAX = 7.0


async def backfill(start_date: datetime, end_date: datetime):
    log = get_logger("BackfillPedidos")
    stock_dir = Path(config.CARPETA_STOCK_FABRICA)
    stock_dir.mkdir(parents=True, exist_ok=True)
    debug_dir = Path(config.CARPETA_DEBUG)
    debug_dir.mkdir(parents=True, exist_ok=True)

    total = (end_date - start_date).days + 1
    ok = 0
    fail = 0

    log.info("=" * 60)
    log.info(f"BACKFILL PEDIDOS FÁBRICA: {start_date.strftime('%d/%m/%Y')} → {end_date.strftime('%d/%m/%Y')}")
    log.info(f"Días totales: {total}")
    log.info("=" * 60)

    session = BrowserSession()
    try:
        page = await session.start()
        auth = AuthAgent(page)
        await auth.login()

        agent = PedidosFabricaAgent(page)

        dia = start_date
        while dia <= end_date:
            date_str = dia.strftime("%d/%m/%Y")
            date_compact = dia.strftime("%d%m%Y")
            expected_name = f"{date_compact}_pedidos_fabrica.xlsx"
            expected_path = stock_dir / expected_name

            if expected_path.exists():
                log.info(f"⏭️  {date_str} — ya existe {expected_name}, skip")
                ok += 1
                dia += timedelta(days=1)
                continue

            log.info(f"📅 {date_str} — descargando... ({ok+fail+1}/{total})")
            try:
                await agent.descargar(carpeta=stock_dir.parent, fecha_objetivo=dia)
                ok += 1
                log.info(f"   ✅ {date_str} OK")

            except (AuthError, ReportError, Exception) as e:
                fail += 1
                log.error(f"   ❌ {date_str} falló: {e}")

            if dia < end_date:
                delay = random.uniform(RATE_MIN, RATE_MAX)
                log.info(f"   ⏳ esperando {delay:.1f}s...")
                time.sleep(delay)

            dia += timedelta(days=1)

    finally:
        await session.close()

    log.info("=" * 60)
    log.info(f"RESUMEN: {ok} OK, {fail} fallos, {total} total")
    log.info("=" * 60)


def main():
    parser = argparse.ArgumentParser(description="Backfill histórico de Pedidos a Fábrica")
    parser.add_argument("--desde", type=str, default=None, help="Fecha inicio YYYY-MM-DD")
    parser.add_argument("--hasta", type=str, default=None, help="Fecha fin YYYY-MM-DD")
    parser.add_argument("--dias", type=int, default=None, help="Últimos N días")
    args = parser.parse_args()

    now = datetime.now()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)

    if args.dias is not None:
        end = today - timedelta(days=1)
        start = end - timedelta(days=args.dias - 1)
    elif args.desde:
        start = datetime.strptime(args.desde, "%Y-%m-%d")
        raw_end = datetime.strptime(args.hasta, "%Y-%m-%d") if args.hasta else now
        end = min(raw_end, today - timedelta(days=1))
    else:
        start = datetime(2026, 1, 1)
        end = today - timedelta(days=1)

    if end < start:
        print("⚠️  Rango inválido: fecha fin anterior a fecha inicio.")
        sys.exit(1)

    asyncio.run(backfill(start, end))


if __name__ == "__main__":
    main()
