
import json
import logging
import urllib.request

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("dimension_mapping_fix")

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

    for dash_id in [68, 71, 74]:
        log.info(f"Corrigiendo Mapeos de Dimensiones en Dashboard {dash_id}...")
        dash = mb.get(f"/api/dashboard/{dash_id}")
        
        updated_dashcards = []
        for dc in dash.get("dashcards", []):
            mappings = dc.get("parameter_mappings", [])
            for m in mappings:
                target = m.get("target", [])
                if target and target[0] == "variable" and target[1][0] == "template-tag":
                    tag_name = target[1][1]
                    # Solo convertir a dimension los filtros categoricos/ids
                    if tag_name in ["modelo", "supervisor", "sucursal", "categoria", "provincia"]:
                        log.info(f"  Mapeando {tag_name} como 'dimension' en Card {dc['card_id']}")
                        m["target"] = ["dimension", ["template-tag", tag_name], {"stage-number": 0}]
            
            # Tambien asegurar que el widget sea category en el dashboard level
            updated_dashcards.append(dc)
            
        mb.put(f"/api/dashboard/{dash_id}", {"dashcards": updated_dashcards})

    log.info("Mapeo de dimensiones completado.")

if __name__ == "__main__":
    main()
