
import json
import logging
import urllib.request
import urllib.error

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("store_360")

MB_URL = "http://localhost:3000"
MB_USER = "david@datalive.com"
MB_PASS = "DatalivePassword2026!"
DB_ID = 2
DASHBOARD_ID = 71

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
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            body_err = e.read().decode(errors="replace")
            log.error(f"HTTP {e.code} en {method} {path}: {body_err[:300]}")
            raise
    def login(self):
        resp = self._req("POST", "/api/session", {"username": MB_USER, "password": MB_PASS})
        self._token = resp["id"]
    def get(self, path: str): return self._req("GET", path)
    def post(self, path: str, body): return self._req("POST", path, body)
    def put(self, path: str, body): return self._req("PUT", path, body)

def _native_query(sql: str):
    return {
        "type": "native",
        "database": DB_ID,
        "native": {
            "query": sql,
            "template-tags": {
                "sucursal": {"id": "sc", "name": "sucursal", "display-name": "Sucursal", "type": "text", "required": True},
                "fecha_desde": {"id": "fd", "name": "fecha_desde", "display-name": "Fecha desde", "type": "date"},
                "fecha_hasta": {"id": "fh", "name": "fecha_hasta", "display-name": "Fecha hasta", "type": "date"}
            }
        }
    }

# SQLs for Store 360
SQL_HEALTH = """SELECT health_score FROM bi_store_scoring WHERE sucursal = {{sucursal}}"""
SQL_ANOMALIES = """SELECT fecha, tipo_anomalia, severidad, motivo FROM bi_anomalias_operativas WHERE sucursal = {{sucursal}} [[AND fecha >= {{fecha_desde}}]] [[AND fecha <= {{fecha_hasta}}]] ORDER BY fecha DESC LIMIT 50"""
SQL_BENCHMARK = """
SELECT 
    fecha, 
    ratio_gasto_venta as "Ratio Sucursal",
    (SELECT AVG(ratio_gasto_venta) FROM bi_kpis_diarios WHERE modelo = (SELECT modelo FROM tiendas WHERE nombre_datalive = {{sucursal}}) AND fecha = k.fecha) as "Promedio Modelo"
FROM bi_kpis_diarios k
WHERE sucursal = {{sucursal}}
[[AND fecha >= {{fecha_desde}}]]
[[AND fecha <= {{fecha_hasta}}]]
ORDER BY fecha ASC
"""
SQL_EXPLAIN = """
SELECT 
    tipo_anomalia as "Alerta",
    COUNT(*) as "Ocurrencias",
    MAX(motivo) as "Ejemplo"
FROM bi_anomalias_operativas 
WHERE sucursal = {{sucursal}} 
[[AND fecha >= {{fecha_desde}}]] 
[[AND fecha <= {{fecha_hasta}}]]
GROUP BY 1
"""

def main():
    mb = MB(MB_URL)
    mb.login()

    log.info("Evolucionando Dashboard 71 a Store 360 Digital Twin...")

    cards = [
        ("Health Score", SQL_HEALTH, "scalar", {"scalar.suffix": "/100"}),
        ("Radar de Anomalias", SQL_ANOMALIES, "table", {}),
        ("Benchmark vs Modelo", SQL_BENCHMARK, "line", {}),
        ("Explicabilidad de Riesgo", SQL_EXPLAIN, "table", {}),
    ]

    card_ids = {}
    for name, sql, display, settings in cards:
        log.info(f"Creando card: {name}")
        resp = mb.post("/api/card", {
            "name": f"[360] {name}",
            "display": display,
            "dataset_query": _native_query(sql),
            "visualization_settings": settings
        })
        card_ids[name] = resp["id"]

    # Reusar cards de ventas/gastos existentes (IDs 153, 154)
    card_ids["Ventas Evo"] = 153
    card_ids["Gastos Cat"] = 154

    layout = [
        (card_ids["Health Score"], 0, 0, 6, 3),
        (card_ids["Explicabilidad de Riesgo"], 6, 0, 18, 3),
        
        (card_ids["Ventas Evo"], 0, 3, 12, 6),
        (card_ids["Benchmark vs Modelo"], 12, 3, 12, 6),
        
        (card_ids["Radar de Anomalias"], 0, 9, 16, 7),
        (card_ids["Gastos Cat"], 16, 9, 8, 7),
    ]

    dashcards = []
    for i, (cid, col, row, sx, sy) in enumerate(layout):
        dashcards.append({"id": -(i+1), "card_id": cid, "col": col, "row": row, "size_x": sx, "size_y": sy, "parameter_mappings": []})

    parameters = [
        {"id": "p1", "name": "Sucursal",    "slug": "sucursal",    "type": "string/="},
        {"id": "p2", "name": "Fecha desde", "slug": "fecha_desde", "type": "date/single"},
        {"id": "p3", "name": "Fecha hasta", "slug": "fecha_hasta", "type": "date/single"},
    ]

    for dc in dashcards:
        mappings = []
        for p in parameters:
            mappings.append({"parameter_id": p["id"], "card_id": dc["card_id"], "target": ["variable", ["template-tag", p["slug"]]]})
        dc["parameter_mappings"] = mappings

    mb.put(f"/api/dashboard/{DASHBOARD_ID}", {"parameters": parameters, "dashcards": dashcards})
    log.info(f"Dashboard 71 evolucionado exitosamente.")

if __name__ == "__main__":
    main()
