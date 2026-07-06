import asyncio
import time
from pathlib import Path

import config
from core.browser import BrowserSession
from core.logger import get_logger
from agents.auth_agent import AuthAgent
from agents.anti_fraude_agent import AntiFraudeAgent

async def carga_historica_gastos(dias=90):
    log = get_logger("HistoricoGastos")
    carpeta = Path(config.CARPETA_SALIDA)
    carpeta.mkdir(exist_ok=True)
    Path(config.CARPETA_DEBUG).mkdir(exist_ok=True)

    log.info("=" * 60)
    log.info(f"🚀 INICIANDO DESCARGA HISTÓRICA GASTOS: {dias} DÍAS")
    log.info("=" * 60)

    session = BrowserSession()
    try:
        page = await session.start()
        auth = AuthAgent(page)
        await auth.login()

        log.info(f"\n🔍 Procesando Anti-Fraude (Solo Gastos, Rango de {dias} días)")
        af_agent = AntiFraudeAgent(page)
        
        # Forzar solo gastos
        await af_agent.descargar_todos(
            carpeta,
            dias_atras=dias,
            reportes_ids=["gastos"],
        )

    except Exception as e:
        log.error(f"❌ Error crítico: {e}")
    finally:
        await session.close()
        
        log.info("\n🗄️  Consolidando en la base de datos...")
        try:
            from consolidador import conectar_db, procesar_carpeta, mostrar_resumen
            conn = conectar_db()
            procesar_carpeta(conn, config.CARPETA_SALIDA)
            mostrar_resumen(conn)
            conn.close()
            log.info("✅ Carga histórica de gastos completada con éxito.")
        except Exception as e:
            log.error(f"❌ Error al consolidar: {e}")

if __name__ == "__main__":
    asyncio.run(carga_historica_gastos(dias=90))
