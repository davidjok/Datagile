
import json
import logging
import urllib.request
import re

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("card_sql_fix")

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
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read())
    def login(self):
        resp = self._req("POST", "/api/session", {"username": MB_USER, "password": MB_PASS})
        self._token = resp["id"]
    def get(self, path: str): return self._req("GET", path)
    def put(self, path: str, body): return self._req("PUT", path, body)

def main():
    mb = MB(MB_URL)
    mb.login()

    FIELD_MAP = {"sucursal": 2077, "modelo": 2078, "supervisor": 2079}
    
    SQL_130 = "SELECT ROUND((SUM(gastos_total) / NULLIF(SUM(ventas_brutas), 0) * 100)::numeric, 1) FROM bi_kpis_diarios WHERE 1=1 [[AND {{fecha_desde}}]] [[AND {{fecha_hasta}}]] [[AND {{sucursal}}]] [[AND {{modelo}}]] [[AND {{supervisor}}]]"
    SQL_178 = "SELECT ROUND((SUM(monto) / NULLIF((SELECT SUM(total_vtas) FROM bi_ventas_enriquecidas WHERE 1=1 [[AND {{fecha_desde}}]] [[AND {{fecha_hasta}}]] [[AND {{sucursal}}]] [[AND {{modelo}}]] [[AND {{supervisor}}]]), 0) * 100)::numeric, 1) FROM bi_gastos_clasificados WHERE 1=1 [[AND {{fecha_desde}}]] [[AND {{fecha_hasta}}]] [[AND {{sucursal}}]] [[AND {{modelo}}]] [[AND {{supervisor}}]]"
    SQL_179 = "SELECT ROUND(AVG(total_gasto)::numeric, 0) FROM (SELECT sucursal, SUM(monto) as total_gasto FROM bi_gastos_clasificados WHERE 1=1 [[AND {{fecha_desde}}]] [[AND {{fecha_hasta}}]] [[AND {{sucursal}}]] [[AND {{modelo}}]] [[AND {{supervisor}}]] GROUP BY 1) sub"

    cards = {130: SQL_130, 178: SQL_178, 179: SQL_179}

    for cid, sql in cards.items():
        log.info(f"Refijando SQL en Card {cid}...")
        
        # Tags
        tags = {}
        for tag_name in re.findall(r"\{\{\s*(\w+)\s*\}\}", sql):
            is_date = "fecha" in tag_name
            tags[tag_name] = {
                "id": str(hash(tag_name + str(cid))),
                "name": tag_name,
                "display-name": tag_name.replace("_", " ").capitalize(),
                "type": "date" if is_date else "dimension",
                "dimension": ["field", FIELD_MAP.get(tag_name), None] if not is_date else None,
                "widget-type": "date/single" if is_date else ("id" if tag_name == "sucursal" else "category")
            }

        mb.put(f"/api/card/{cid}", {
            "dataset_query": {
                "database": DB_ID,
                "type": "native",
                "native": {"query": sql, "template-tags": tags}
            }
        })

    log.info("Fix de SQL completado.")

if __name__ == "__main__":
    main()
