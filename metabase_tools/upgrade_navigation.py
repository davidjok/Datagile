
import json
import logging
import urllib.request
import urllib.error

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("upgrade_navigation")

MB_URL = "http://localhost:3000"
MB_USER = "david@datalive.com"
MB_PASS = "DatalivePassword2026!"
TARGET_DASHBOARD_ID = 71  # Ficha de Sucursal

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
    def put(self, path: str, body): return self._req("PUT", path, body)

def apply_navigation(mb: MB, dash_id: int):
    log.info(f"Aplicando navegacion al Dashboard {dash_id}...")
    dash = mb.get(f"/api/dashboard/{dash_id}")
    dashcards = dash.get("dashcards", [])
    updated = False

    for dc in dashcards:
        # Solo aplicar si tiene una columna 'sucursal'
        # Buscamos en los visualization_settings o inferimos de la card
        card_id = dc.get("card_id")
        if not card_id: continue
        
        # Click Behavior payload
        click_behavior = {
            "type": "link",
            "linkType": "dashboard",
            "targetId": TARGET_DASHBOARD_ID,
            "parameterMapping": {
                "sucursal": {
                    "id": "sucursal",
                    "source": {"type": "column", "name": "sucursal", "id": "sucursal"},
                    "target": {"type": "parameter", "id": "sucursal"}
                }
            }
        }
        
        # Aplicamos el click_behavior
        if "visualization_settings" not in dc: dc["visualization_settings"] = {}
        dc["visualization_settings"]["click_behavior"] = click_behavior
        updated = True

    if updated:
        mb.put(f"/api/dashboard/{dash_id}", {"dashcards": dashcards})
        log.info(f"Dashboard {dash_id} actualizado con navegacion drill-down.")
    else:
        log.warning(f"No se realizaron cambios en Dashboard {dash_id}.")

def main():
    mb = MB(MB_URL)
    mb.login()
    
    for did in [68, 73]:
        apply_navigation(mb, did)

if __name__ == "__main__":
    main()
