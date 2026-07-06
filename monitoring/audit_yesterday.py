
import json
import logging
import subprocess
import datetime
import urllib.request
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("audit_yesterday")

MB_URL = "http://localhost:3000"
MB_USER = "david@datalive.com"
MB_PASS = "DatalivePassword2026!"

class MB:
    def __init__(self, base: str):
        self.base = base.rstrip("/")
        self._token = ""
    def _req(self, method: str, path: str, body=None):
        url = self.base + path
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Content-Type", "application/json")
        if self._token: req.add_header("X-Metabase-Session", self._token)
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read())
    def login(self):
        resp = self._req("POST", "/api/session", {"username": MB_USER, "password": MB_PASS})
        self._token = resp["id"]
    def post(self, path: str, body): return self._req("POST", path, body)

def run_validation(fecha: str):
    log.info(f"Ejecutando validate_daily_load.py para {fecha}...")
    cmd = ["python3", "validate_daily_load.py", "--fecha", fecha]
    result = subprocess.run(cmd, capture_output=True, text=True)
    return result.stdout

def check_unclassified(fecha: str):
    log.info("Buscando gastos sin clasificar...")
    # Usamos docker exec para consultar PG directamente
    sql = f"SELECT sucursal, descripcion, monto FROM v_gastos_clasificados WHERE fecha = '{fecha}'::date AND categoria = 'SIN CLASIFICAR';"
    cmd = ["docker", "exec", "postgres_datalive", "psql", "-U", "postgres", "-d", "datalive", "-t", "-A", "-F", ",", "-c", sql]
    result = subprocess.run(cmd, capture_output=True, text=True)
    return result.stdout.strip().splitlines()

def main():
    yesterday = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
    log.info(f"Iniciando auditoria para {yesterday}")

    # 1. Pipeline Validation
    val_output = run_validation(yesterday)
    
    # 2. Classification Health
    unclassified = check_unclassified(yesterday)
    
    # 3. Metabase Health (Test a key card)
    mb = MB(MB_URL)
    mb.login()
    # Card 129 is Revenue
    card_resp = mb.post("/api/card/129/query", {
        "parameters": [{"type": "date/single", "target": ["variable", ["template-tag", "fecha_desde"]], "value": yesterday}]
    })
    revenue_rows = card_resp.get("data", {}).get("rows", [])
    revenue_val = revenue_rows[0][0] if revenue_rows else 0

    # Report
    report = f"""# Auditoria de Datos — {yesterday}

## 1. Pipeline Status
```
{val_output}
```

## 2. Calidad de Datos
- **Gastos sin clasificar**: {len(unclassified)} registros.
- **Revenue Metabase (Yesterday)**: ${revenue_val:,.0f}

## 3. Hallazgos
"""
    if len(unclassified) > 10:
        report += "- [ALERTA] Cobertura de clasificacion baja. Ejecutar `python src/clasificador.py --todos`.\n"
    if revenue_val == 0:
        report += "- [CRITICO] Metabase no muestra ventas para ayer. Posible fallo de sincronizacion.\n"
    else:
        report += "- [OK] Metabase sincronizado correctamente.\n"

    report_path = Path("artifacts/audit_report_yesterday.md")
    report_path.parent.mkdir(exist_ok=True)
    report_path.write_text(report)
    log.info(f"Auditoria finalizada. Reporte en {report_path}")

if __name__ == "__main__":
    main()
