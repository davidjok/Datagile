
import json
import logging
import urllib.request

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("dashboard_param_fix")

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
        log.info(f"Forzando Widget Types en Dashboard {dash_id}...")
        dash = mb.get(f"/api/dashboard/{dash_id}")
        params = dash.get("parameters", [])
        
        for p in params:
            slug = p["slug"]
            if slug in ["modelo", "supervisor"]:
                p["type"] = "category"
            if slug == "sucursal":
                p["type"] = "id"
            if slug == "categoria":
                p["type"] = "category"
                
        # Metabase a veces rechaza el PUT si enviamos todo el objeto dash.
        # Solo enviamos lo necesario.
        mb.put(f"/api/dashboard/{dash_id}", {"parameters": params})

    log.info("Proceso de forzado completado.")

if __name__ == "__main__":
    main()
