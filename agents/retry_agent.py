"""Cola persistente de reintentos para sucursales/reportes que fallaron."""
import asyncio
import json
from datetime import datetime
from pathlib import Path

from core.logger import get_logger

QUEUE_PATH = Path("scratch/retry_queue.json")
MAX_INTENTOS = 3
BACKOFF_BASE = 1  # segundos


class RetryAgent:
    def __init__(self):
        self.log = get_logger("RetryAgent")
        QUEUE_PATH.parent.mkdir(exist_ok=True)

    # ── Cola ──────────────────────────────────────────────────────────────────

    def _load(self) -> list:
        if not QUEUE_PATH.exists():
            return []
        try:
            return json.loads(QUEUE_PATH.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return []

    def _save(self, queue: list) -> None:
        QUEUE_PATH.write_text(
            json.dumps(queue, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def add_failed(self, sucursal: str, report_type: str, reason: str) -> None:
        queue = self._load()
        entry = {
            "sucursal": sucursal,
            "report_type": report_type,
            "reason": reason,
            "intentos": 0,
            "timestamp": datetime.now().isoformat(),
        }
        # Evitar duplicados exactos (misma sucursal + tipo ya en cola)
        existing = {(e["sucursal"], e["report_type"]) for e in queue}
        if (sucursal, report_type) not in existing:
            queue.append(entry)
            self._save(queue)
            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"   ➕ Cola: {sucursal} / {report_type} — {reason}")

    def get_pending(self) -> list:
        return self._load()

    def clear_success(self, sucursal: str, report_type: str) -> None:
        queue = self._load()
        queue = [
            e for e in queue
            if not (e["sucursal"] == sucursal and e["report_type"] == report_type)
        ]
        self._save(queue)

    # ── Reintentos ────────────────────────────────────────────────────────────

    async def run_pending(self, orchestrator) -> None:
        queue = self._load()
        if not queue:
            self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("✅ Cola de reintentos vacía — nada que hacer.")
            return

        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"🔁 Iniciando reintentos: {len(queue)} entradas en cola")

        recuperados = []
        siguen_fallando = []

        for entry in queue:
            sucursal = entry["sucursal"]
            report_type = entry["report_type"]
            reason = entry.get("reason", "")

            # Re-autenticar si la razón sugiere sesión expirada
            if any(kw in reason.lower() for kw in ("login", "session", "sesion", "auth")):
                self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"   🔐 Sesión expirada detectada — re-autenticando...")
                try:
                    from agents.auth_agent import AuthAgent
                    auth = AuthAgent(orchestrator.session.page)
                    await auth.login()
                except Exception as e:
                    self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).warning(f"   ⚠️  Re-autenticación falló: {e}")

            exito = False
            for intento in range(1, MAX_INTENTOS + 1):
                delay = BACKOFF_BASE * (2 ** (intento - 1))
                self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(
                    f"   ↩️  {sucursal}/{report_type} — intento {intento}/{MAX_INTENTOS}"
                )
                try:
                    await orchestrator.run_single(sucursal, report_type)
                    self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"   ✅ {sucursal}/{report_type} recuperado")
                    exito = True
                    break
                except Exception as e:
                    self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).warning(
                        f"   ⚠️  Intento {intento} falló: {e} — esperando {delay}s"
                    )
                    if intento < MAX_INTENTOS:
                        await asyncio.sleep(delay)

            if exito:
                recuperados.append((sucursal, report_type))
                self.clear_success(sucursal, report_type)
            else:
                siguen_fallando.append((sucursal, report_type))

        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("=" * 60)
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"🔁 Reintentos completos:")
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"   ✅ Recuperados  : {len(recuperados)}")
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info(f"   ❌ Siguen falla : {len(siguen_fallando)}")
        if siguen_fallando:
            for s, r in siguen_fallando:
                self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).warning(f"      - {s} / {r}")
        self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).info("=" * 60)
