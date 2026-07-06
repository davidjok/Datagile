
import json
import logging
import urllib.request
import urllib.error

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("card_dimension_fix")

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
            with urllib.request.urlopen(req) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as e:
            log.error(f"Error {e.code}: {e.read().decode()}")
            raise
    def login(self):
        resp = self._req("POST", "/api/session", {"username": MB_USER, "password": MB_PASS})
        self._token = resp["id"]
    def get(self, path: str): return self._req("GET", path)
    def put(self, path: str, body): return self._req("PUT", path, body)

def main():
    mb = MB(MB_URL)
    mb.login()

    FIELD_MAP = {
        "sucursal": 2077,
        "modelo": 2078,
        "supervisor": 2079,
        "categoria": 2062
    }

    # 1. Asegurar Metadatos de Campos
    log.info("Configurando metadatos de campos...")
    for name, fid in FIELD_MAP.items():
        mb.put(f"/api/field/{fid}", {
            "semantic_type": "type/Category" if name != "sucursal" else "type/Name",
            "has_field_values": "list"
        })

    # 2. Actualizar TODAS las cards de los dashboards
    for dash_id in [68, 71, 74]:
        log.info(f"Actualizando Cards del Dashboard {dash_id}...")
        dash = mb.get(f"/api/dashboard/{dash_id}")
        for dc in dash.get("dashcards", []):
            card = dc.get("card")
            if not card or card.get("dataset_query", {}).get("type") != "native": continue
            
            cid = card["id"]
            tags = card.get("dataset_query", {}).get("native", {}).get("template-tags", {})
            changed = False
            for tname, tinfo in tags.items():
                if tname in FIELD_MAP and tinfo.get("type") != "dimension":
                    log.info(f"  Card {cid}: {tname} -> dimension")
                    tinfo["type"] = "dimension"
                    tinfo["dimension"] = ["field", FIELD_MAP[tname], None]
                    tinfo["widget-type"] = "id" if tname == "sucursal" else "category"
                    changed = True
            
            if changed:
                mb.put(f"/api/card/{cid}", {
                    "dataset_query": {
                        "type": "native",
                        "native": {
                            "query": card["dataset_query"]["native"]["query"],
                            "template-tags": tags
                        },
                        "database": DB_ID
                    }
                })

    log.info("Fix de Cards completado.")

if __name__ == "__main__":
    main()
