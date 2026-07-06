"""Punto de entrada del scraper Datalive.

Uso:
  python main.py                    → todos los reportes + comprobantes + antifraud + pedidos fábrica
  python main.py reportes           → solo ventas/comandas/gastos
  python main.py comprobantes       → solo comprobantes de venta (1 por sucursal)
  python main.py antifraud          → 6 reportes anti-fraude (stock, decomisos, ingresos...)
  python main.py pedidos            → solo reporte de pedidos a fábrica histórico
"""
import asyncio
import sys
from agents.orchestrator import Orchestrator

MODOS_VALIDOS = ("todos", "reportes", "comprobantes", "antifraud", "retry", "pedidos")

if __name__ == "__main__":
    modo = sys.argv[1] if len(sys.argv) > 1 else "todos"
    if modo not in MODOS_VALIDOS:
        print(f"❌ Modo desconocido: '{modo}'")
        print(f"   Usá: {' | '.join(MODOS_VALIDOS)}")
        sys.exit(1)
    print(f"🚀 Iniciando modo: {modo}")
    if modo == "retry":
        from agents.retry_agent import RetryAgent

        async def _run_retry():
            orchestrator = Orchestrator(modo="todos")
            await RetryAgent().run_pending(orchestrator)

        asyncio.run(_run_retry())
    else:
        asyncio.run(Orchestrator(modo=modo).run())

