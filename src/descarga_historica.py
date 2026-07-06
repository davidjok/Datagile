"""
Descarga histórica de reportes Datalive.

Uso:
  python src/descarga_historica.py                          → últimos 11 días
  python src/descarga_historica.py --dias 30                → últimos 30 días
  python src/descarga_historica.py --desde 2026-03-01       → desde fecha hasta hoy
  python src/descarga_historica.py --desde 2026-03-01 --hasta 2026-03-31  → rango exacto
"""
import argparse
import asyncio
import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

import config
from core.browser import BrowserSession
from core.logger import get_logger
from agents.auth_agent import AuthAgent
from agents.report_agent import ReportAgent
from agents.comprobantes_agent import ComprobantesAgent
from agents.anti_fraude_agent import AntiFraudeAgent


async def carga_por_rango(start_date: datetime, end_date: datetime):
    """Descarga reportes en un rango de fechas exacto (start_date ≤ fecha ≤ end_date)."""
    log = get_logger("Rango")
    carpeta = Path(config.CARPETA_SALIDA)
    carpeta.mkdir(exist_ok=True)
    Path(config.CARPETA_DEBUG).mkdir(exist_ok=True)

    total_dias = (end_date - start_date).days + 1
    log.info("=" * 60)
    log.info(f"🚀 DESCARGA POR RANGO: {start_date.strftime('%d/%m/%Y')} → {end_date.strftime('%d/%m/%Y')}")
    log.info(f"   Total días: {total_dias}")
    log.info("=" * 60)

    session = BrowserSession()
    try:
        page = await session.start()
        auth = AuthAgent(page)
        await auth.login()

        # ── 1. REPORTES GENERALES: Día por día ──
        report_agent = ReportAgent(page)
        dia_actual = start_date
        while dia_actual <= end_date:
            log.info(f"\n📅 Procesando Reportes Generales para: {dia_actual.strftime('%d/%m/%Y')}")
            for rep in config.REPORTES:
                try:
                    await report_agent.descargar(rep, carpeta, fecha_objetivo=dia_actual)
                except Exception as e:
                    log.error(f"❌ Error en {rep['nombre']} {dia_actual.date()}: {e}")
            dia_actual += timedelta(days=1)
            time.sleep(1)

        # ── 2. COMPROBANTES: Rango completo en bloques de 7 días ──
        log.info(f"\n🎫 Procesando Comprobantes ({total_dias} días)")
        comp_agent = ComprobantesAgent(page)
        now = datetime.now()
        bloque = 7
        cursor = start_date
        while cursor <= end_date:
            bloque_fin = min(cursor + timedelta(days=bloque - 1), end_date)
            dias_atras = (bloque_fin - cursor).days + 1
            dias_offset = (now - bloque_fin).days
            log.info(f"   ▶️  Bloque {cursor.strftime('%d/%m/%Y')} → {bloque_fin.strftime('%d/%m/%Y')} (offset={dias_offset})")
            try:
                await comp_agent.descargar_todas(
                    carpeta, dias_atras=dias_atras, dias_offset=dias_offset,
                    tipo_comprobante=config.COMPROBANTES_TIPO,
                    emitido_por=config.COMPROBANTES_EMITIDO_POR,
                )
            except Exception as e:
                log.error(f"❌ Error en Comprobantes bloque {cursor.date()}–{bloque_fin.date()}: {e}")
            cursor = bloque_fin + timedelta(days=1)

        # ── 3. ANTI-FRAUDE: Rango completo ──
        log.info(f"\n🔍 Procesando Anti-Fraude ({total_dias} días)")
        af_agent = AntiFraudeAgent(page)
        dias_offset = (now - end_date).days
        dias_atras = total_dias
        log.info(f"   ▶️  Rango completo: offset={dias_offset}, dias_atras={dias_atras}")
        try:
            await af_agent.descargar_todos(
                carpeta, dias_atras=dias_atras,
                reportes_ids=config.AF_REPORTES_ACTIVOS,
                dias_offset=dias_offset,
            )
        except Exception as e:
            log.error(f"❌ Error en Anti-Fraude histórico: {e}")

    except Exception as e:
        log.error(f"❌ Error crítico durante descarga: {e}")
    finally:
        await session.close()
        log.info("\n🗄️  Consolidando todo en la base de datos...")
        try:
            from consolidador import conectar_db, procesar_carpeta, mostrar_resumen
            conn = conectar_db()
            procesar_carpeta(conn, config.CARPETA_SALIDA)
            mostrar_resumen(conn)
            conn.close()
            log.info("✅ Carga por rango completada.")
        except Exception as e:
            log.error(f"❌ Error al consolidar: {e}")


async def carga_historica(dias=11):
    """Descarga histórica clásica: N días hacia atrás desde hoy."""
    end = datetime.now()
    start = end - timedelta(days=dias)
    await carga_por_rango(start, end)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Descarga histórica Datalive")
    parser.add_argument("--dias", type=int, default=None, help="Días hacia atrás desde hoy")
    parser.add_argument("--desde", type=str, default=None, help="Fecha inicio YYYY-MM-DD")
    parser.add_argument("--hasta", type=str, default=None, help="Fecha fin YYYY-MM-DD")
    args = parser.parse_args()

    if args.desde:
        start = datetime.strptime(args.desde, "%Y-%m-%d")
        if args.hasta:
            end = datetime.strptime(args.hasta, "%Y-%m-%d")
        else:
            end = datetime.now()
        asyncio.run(carga_por_rango(start, end))
    elif args.dias is not None:
        asyncio.run(carga_historica(dias=args.dias))
    else:
        asyncio.run(carga_historica(dias=11))
