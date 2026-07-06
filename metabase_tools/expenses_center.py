
import json
import logging
import urllib.request
import urllib.error
import os

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("expenses_center")

# Config
MB_URL = "http://localhost:3000"
MB_USER = "david@datalive.com"
MB_PASS = "DatalivePassword2026!"
DB_ID = 2
DASHBOARD_NAME = "Centro de Gastos Inteligente"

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

    def post(self, path: str, body): return self._req("POST", path, body)
    def put(self, path: str, body): return self._req("PUT", path, body)

def _native_query(sql: str):
    return {
        "type": "native",
        "database": DB_ID,
        "native": {
            "query": sql,
            "template-tags": {
                "fecha_desde": {"id": "fd", "name": "fecha_desde", "display-name": "Fecha desde", "type": "date"},
                "fecha_hasta": {"id": "fh", "name": "fecha_hasta", "display-name": "Fecha hasta", "type": "date"},
                "sucursal":    {"id": "sc", "name": "sucursal",    "display-name": "Sucursal",    "type": "text"},
                "supervisor":  {"id": "sv", "name": "supervisor",  "display-name": "Supervisor",  "type": "text"},
                "modelo":      {"id": "md", "name": "modelo",      "display-name": "Modelo",      "type": "text"},
                "categoria":   {"id": "ct", "name": "categoria",   "display-name": "Categor\u00eda",   "type": "text"}
            }
        }
    }

# SQLs
SQL_TOTAL = """SELECT SUM(monto) FROM bi_gastos_clasificados WHERE 1=1 [[AND fecha >= {{fecha_desde}}]] [[AND fecha <= {{fecha_hasta}}]] [[AND sucursal = {{sucursal}}]] [[AND supervisor = {{supervisor}}]] [[AND modelo = {{modelo}}]] [[AND categoria = {{categoria}}]]"""
SQL_RATIO = """SELECT ROUND(SUM(g.monto) / NULLIF(SUM(v.total_vtas), 0)*100, 1) FROM bi_gastos_clasificados g JOIN bi_ventas_enriquecidas v ON g.fecha = v.fecha AND g.sucursal = v.sucursal WHERE 1=1 [[AND g.fecha >= {{fecha_desde}}]] [[AND g.fecha <= {{fecha_hasta}}]] [[AND g.sucursal = {{sucursal}}]] [[AND g.supervisor = {{supervisor}}]] [[AND g.modelo = {{modelo}}]] [[AND g.categoria = {{categoria}}]]"""
SQL_AVG_STORE = """SELECT ROUND(AVG(monto_total),0) FROM (SELECT sucursal, SUM(monto) as monto_total FROM bi_gastos_clasificados WHERE 1=1 [[AND fecha >= {{fecha_desde}}]] [[AND fecha <= {{fecha_hasta}}]] [[AND sucursal = {{sucursal}}]] [[AND supervisor = {{supervisor}}]] [[AND modelo = {{modelo}}]] [[AND categoria = {{categoria}}]] GROUP BY 1) sub"""
SQL_UNCLASSIFIED = """SELECT COUNT(*) FROM bi_gastos_clasificados WHERE categoria = 'SIN CLASIFICAR' [[AND fecha >= {{fecha_desde}}]] [[AND fecha <= {{fecha_hasta}}]] [[AND sucursal = {{sucursal}}]] [[AND supervisor = {{supervisor}}]] [[AND modelo = {{modelo}}]]"""

SQL_EVO = """SELECT fecha, SUM(monto) as "Gasto" FROM bi_gastos_clasificados WHERE 1=1 [[AND fecha >= {{fecha_desde}}]] [[AND fecha <= {{fecha_hasta}}]] [[AND sucursal = {{sucursal}}]] [[AND supervisor = {{supervisor}}]] [[AND modelo = {{modelo}}]] [[AND categoria = {{categoria}}]] GROUP BY 1 ORDER BY 1"""
SQL_TOP_CAT = """SELECT categoria, SUM(monto) as "Total" FROM bi_gastos_clasificados WHERE 1=1 [[AND fecha >= {{fecha_desde}}]] [[AND fecha <= {{fecha_hasta}}]] [[AND sucursal = {{sucursal}}]] [[AND supervisor = {{supervisor}}]] [[AND modelo = {{modelo}}]] GROUP BY 1 ORDER BY 2 DESC"""
SQL_HEATMAP = """SELECT sucursal, categoria, SUM(monto) as "Total" FROM bi_gastos_clasificados WHERE 1=1 [[AND fecha >= {{fecha_desde}}]] [[AND fecha <= {{fecha_hasta}}]] [[AND sucursal = {{sucursal}}]] [[AND supervisor = {{supervisor}}]] [[AND modelo = {{modelo}}]] GROUP BY 1, 2 ORDER BY 1, 3 DESC"""

SQL_DETAIL = """SELECT fecha, sucursal, descripcion, monto, categoria, es_riesgo FROM bi_gastos_clasificados WHERE 1=1 [[AND fecha >= {{fecha_desde}}]] [[AND fecha <= {{fecha_hasta}}]] [[AND sucursal = {{sucursal}}]] [[AND supervisor = {{supervisor}}]] [[AND modelo = {{modelo}}]] [[AND categoria = {{categoria}}]] ORDER BY fecha DESC, monto DESC LIMIT 100"""

def main():
    mb = MB(MB_URL)
    mb.login()

    log.info("Creando cards para Centro de Gastos...")
    cards = [
        ("Gasto Total", SQL_TOTAL, "scalar", {"scalar.prefix": "$"}),
        ("Ratio Gasto/Venta", SQL_RATIO, "scalar", {"scalar.suffix": "%"}),
        ("Gasto Promedio Store", SQL_AVG_STORE, "scalar", {"scalar.prefix": "$"}),
        ("Gastos Sin Clasificar", SQL_UNCLASSIFIED, "scalar", {}),
        ("Evolucion Diaria", SQL_EVO, "line", {}),
        ("Top Categorias", SQL_TOP_CAT, "row", {}),
        ("Heatmap Sucursal/Categoria", SQL_HEATMAP, "table", {}),
        ("Detalle de Gastos", SQL_DETAIL, "table", {}),
    ]

    card_ids = {}
    for name, sql, display, settings in cards:
        log.info(f"Creando card: {name}")
        resp = mb.post("/api/card", {
            "name": f"[EXP] {name}",
            "display": display,
            "dataset_query": _native_query(sql),
            "visualization_settings": settings
        })
        card_ids[name] = resp["id"]

    log.info(f"Creando dashboard: {DASHBOARD_NAME}")
    dash_resp = mb.post("/api/dashboard", {"name": DASHBOARD_NAME})
    dash_id = dash_resp["id"]

    layout = [
        (card_ids["Gasto Total"], 0, 0, 6, 3),
        (card_ids["Ratio Gasto/Venta"], 6, 0, 6, 3),
        (card_ids["Gasto Promedio Store"], 12, 0, 6, 3),
        (card_ids["Gastos Sin Clasificar"], 18, 0, 6, 3),
        
        (card_ids["Evolucion Diaria"], 0, 3, 12, 6),
        (card_ids["Top Categorias"], 12, 3, 12, 6),
        
        (card_ids["Heatmap Sucursal/Categoria"], 0, 9, 24, 8),
        (card_ids["Detalle de Gastos"], 0, 17, 24, 10),
    ]

    dashcards = []
    for i, (cid, col, row, sx, sy) in enumerate(layout):
        dashcards.append({
            "id": -(i+1), "card_id": cid, "col": col, "row": row, "size_x": sx, "size_y": sy,
            "parameter_mappings": []
        })

    parameters = [
        {"id": "p1", "name": "Fecha desde", "slug": "fecha_desde", "type": "date/single"},
        {"id": "p2", "name": "Fecha hasta", "slug": "fecha_hasta", "type": "date/single"},
        {"id": "p3", "name": "Sucursal",    "slug": "sucursal",    "type": "string/="},
        {"id": "p4", "name": "Supervisor",  "slug": "supervisor",  "type": "string/="},
        {"id": "p5", "name": "Modelo",      "slug": "modelo",      "type": "string/="},
        {"id": "p6", "name": "Categoria",   "slug": "categoria",   "type": "string/="},
    ]

    for dc in dashcards:
        c_id = dc["card_id"]
        mappings = []
        for p in parameters:
            tag = p["slug"]
            if c_id == card_ids["Gastos Sin Clasificar"] and tag == "categoria": continue
            mappings.append({"parameter_id": p["id"], "card_id": c_id, "target": ["variable", ["template-tag", tag]]})
        dc["parameter_mappings"] = mappings

    mb.put(f"/api/dashboard/{dash_id}", {"parameters": parameters, "dashcards": dashcards})
    log.info(f"Dashboard {dash_id} creado: {MB_URL}/dashboard/{dash_id}")

if __name__ == "__main__":
    main()
