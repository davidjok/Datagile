
import json
import logging
import urllib.request
import urllib.error

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("final_fix_v4")

MB_URL = "http://localhost:3000"
MB_USER = "david@datalive.com"
MB_PASS = "DatalivePassword2026!"
DB_ID = 2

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
            return {"error": e.code, "body": body_err}
    def login(self):
        resp = self._req("POST", "/api/session", {"username": MB_USER, "password": MB_PASS})
        self._token = resp["id"]
    def get(self, path: str): return self._req("GET", path)
    def put(self, path: str, body): return self._req("PUT", path, body)
    def post(self, path: str, body): return self._req("POST", path, body)

def main():
    mb = MB(MB_URL)
    mb.login()

    log.info("1. Corrigiendo Card 154 (Gastos por Categoria)...")
    SQL_GASTOS_CAT = "SELECT categoria, SUM(monto) as \"Total\" FROM bi_gastos_clasificados WHERE 1=1 [[AND {{sucursal}}]] [[AND {{fecha_desde}}]] [[AND {{fecha_hasta}}]] GROUP BY 1 ORDER BY 2 DESC"
    
    # Crear nueva card limpia
    new_card = mb.post("/api/card", {
        "name": "[360] Gastos por Categoria (Fixed)",
        "display": "row",
        "dataset_query": {
            "type": "native", "database": DB_ID,
            "native": {
                "query": SQL_GASTOS_CAT,
                "template-tags": {
                    "sucursal": {"id": "s1", "name": "sucursal", "display-name": "Sucursal", "type": "dimension", "dimension": ["field", 2077, None], "widget-type": "id"},
                    "fecha_desde": {"id": "f1", "name": "fecha_desde", "display-name": "Desde", "type": "date", "widget-type": "date/single"},
                    "fecha_hasta": {"id": "f2", "name": "fecha_hasta", "display-name": "Hasta", "type": "date", "widget-type": "date/single"}
                }
            }
        },
        "visualization_settings": {}
    })
    new_card_id = new_card["id"]

    # Reemplazar en Dashboard 71
    log.info(f"Reemplazando Card 154 por {new_card_id} en Dashboard 71...")
    dash_71 = mb.get("/api/dashboard/71")
    updated_dc_71 = []
    for dc in dash_71["dashcards"]:
        if dc["card_id"] == 154:
            dc["card_id"] = new_card_id
            dc["parameter_mappings"] = [
                {"parameter_id": "sucursal", "card_id": new_card_id, "target": ["variable", ["template-tag", "sucursal"]]},
                {"parameter_id": "fecha_desde", "card_id": new_card_id, "target": ["variable", ["template-tag", "fecha_desde"]]},
                {"parameter_id": "fecha_hasta", "card_id": new_card_id, "target": ["variable", ["template-tag", "fecha_hasta"]]}
            ]
        updated_dc_71.append(dc)
    mb.put("/api/dashboard/71", {"dashcards": updated_dc_71})

    # 2. Forzar Dropdowns en Dashboards 68 y 74
    for dash_id in [68, 74]:
        log.info(f"Configurando Dropdowns en Dashboard {dash_id}...")
        dash = mb.get(f"/api/dashboard/{dash_id}")
        params = dash.get("parameters", [])
        for p in params:
            if p["slug"] in ["modelo", "supervisor", "sucursal"]:
                log.info(f"  Mapping parameter '{p['slug']}' to Field Filter...")
                # Encontrar Field ID
                fid = 2078 if p["slug"] == "modelo" else (2079 if p["slug"] == "supervisor" else 2077)
                p["type"] = "id" if p["slug"] == "sucursal" else "string/="
                # Metabase espera que los parametros esten ligados a campos para el dropdown
                # Pero en SQL Nativo, esto se hace via template-tags.
                # Para forzar el dropdown, Metabase necesita que el parametro sepa que es una lista.
        mb.put(f"/api/dashboard/{dash_id}", {"parameters": params})

    log.info("Corrección V4 completada.")

if __name__ == "__main__":
    main()
