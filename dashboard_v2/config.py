import json
import logging
import os
import urllib.error
import urllib.request
import uuid

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("dashboard_v2")

def _load_env(path=".env"):
    env = {}
    try:
        with open(path) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    env[k.strip()] = v.strip()
    except FileNotFoundError:
        pass
    return env

_env = _load_env(os.path.join(os.path.dirname(__file__), '..', '.env'))

MB_URL = _env.get("METABASE_URL", "http://localhost:3000")
MB_USER = _env.get("METABASE_USER", "david@datalive.com")
MB_PASS = _env.get("METABASE_PASS", "DatalivePassword2026!")
DB_ID = 2

V2_COLLECTION_NAME = "V2 — Draft"

DASHBOARD_NAMES = {
    1: "Panel Ejecutivo",
    2: "Control de Operaciones",
    3: "Centro Forense",
    4: "Vista 360 de Sucursal"
}

class MB:
    def __init__(self, base):
        self.base = base.rstrip("/")
        self._token = ""

    def _req(self, method, path, body=None):
        url = self.base + path
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Content-Type", "application/json")
        if self._token:
            req.add_header("X-Metabase-Session", self._token)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            txt = e.read().decode(errors="replace")[:500]
            log.error("%s %s → HTTP %d: %s", method, path, e.code, txt)
            return {"__error__": e.code, "__body__": txt}

    def login(self):
        resp = self._req("POST", "/api/session", {"username": MB_USER, "password": MB_PASS})
        if "__error__" in resp:
            raise Exception(f"Login failed: {resp}")
        self._token = resp.get("id")
        log.info("Auth OK")

    def get(self, path): return self._req("GET", path)
    def post(self, path, body=None): return self._req("POST", path, body)
    def put(self, path, body): return self._req("PUT", path, body)
    def delete(self, path): return self._req("DELETE", path)

def date_tag(name, display):
    return {
        "id": str(uuid.uuid4()),
        "name": name,
        "display-name": display,
        "type": "date",
        "widget-type": "date/single",
        "required": False,
        "default": None,
    }

def text_tag(name, display):
    return {
        "id": str(uuid.uuid4()),
        "name": name,
        "display-name": display,
        "type": "text",
        "required": False,
        "default": None,
    }

def native_query(sql, tags=None):
    return {
        "type": "native",
        "database": DB_ID,
        "native": {
            "query": sql,
            "template-tags": tags or {},
        },
    }

COMMON_TAGS = {
    "fecha_desde": date_tag("fecha_desde", "Fecha Desde"),
    "fecha_hasta": date_tag("fecha_hasta", "Fecha Hasta"),
    "modelo": text_tag("modelo", "Modelo"),
    "sucursal": text_tag("sucursal", "Sucursal"),
    "supervisor": text_tag("supervisor", "Supervisor"),
    "provincia": text_tag("provincia", "Provincia")
}
