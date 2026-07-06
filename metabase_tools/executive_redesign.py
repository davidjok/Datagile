
import json
import logging
import urllib.request
import urllib.error
import os

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("executive_redesign")

# Config
MB_URL = "http://localhost:3000"
MB_USER = "david@datalive.com"
MB_PASS = "DatalivePassword2026!"
DB_ID = 2  # Datalive PostgreSQL
DASHBOARD_ID = 68

class MB:
    def __init__(self, base: str):
        self.base = base.rstrip("/")
        self._token = ""

    def _req(self, method: str, path: str, body=None):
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
                "fecha_desde": {"id": "fd", "name": "fecha_desde", "display-name": "Fecha desde", "type": "date"},
                "fecha_hasta": {"id": "fh", "name": "fecha_hasta", "display-name": "Fecha hasta", "type": "date"},
                "sucursal":    {"id": "sc", "name": "sucursal",    "display-name": "Sucursal",    "type": "text"},
                "supervisor":  {"id": "sv", "name": "supervisor",  "display-name": "Supervisor",  "type": "text"},
                "modelo":      {"id": "md", "name": "modelo",      "display-name": "Modelo",      "type": "text"},
                "provincia":   {"id": "pv", "name": "provincia",   "display-name": "Provincia",   "type": "text"}
            }
        }
    }

# SQLs for cards
SQL_REVENUE = """SELECT SUM(ventas_brutas) FROM bi_kpis_diarios WHERE 1=1 [[AND fecha >= {{fecha_desde}}]] [[AND fecha <= {{fecha_hasta}}]] [[AND sucursal = {{sucursal}}]] [[AND supervisor = {{supervisor}}]] [[AND modelo = {{modelo}}]] [[AND provincia = {{provincia}}]]"""
SQL_MARGIN = """SELECT SUM(neto_estimado) FROM bi_kpis_diarios WHERE 1=1 [[AND fecha >= {{fecha_desde}}]] [[AND fecha <= {{fecha_hasta}}]] [[AND sucursal = {{sucursal}}]] [[AND supervisor = {{supervisor}}]] [[AND modelo = {{modelo}}]] [[AND provincia = {{provincia}}]]"""
SQL_RATIO = """SELECT ROUND(COALESCE(SUM(gastos_total),0) / NULLIF(SUM(ventas_brutas),0)*100, 1) FROM bi_kpis_diarios WHERE 1=1 [[AND fecha >= {{fecha_desde}}]] [[AND fecha <= {{fecha_hasta}}]] [[AND sucursal = {{sucursal}}]] [[AND supervisor = {{supervisor}}]] [[AND modelo = {{modelo}}]] [[AND provincia = {{provincia}}]]"""
SQL_CRITICAL_STORES = """SELECT COUNT(DISTINCT sucursal) FROM bi_kpis_diarios WHERE ratio_gasto_venta > 60 [[AND fecha >= {{fecha_desde}}]] [[AND fecha <= {{fecha_hasta}}]] [[AND sucursal = {{sucursal}}]] [[AND supervisor = {{supervisor}}]] [[AND modelo = {{modelo}}]] [[AND provincia = {{provincia}}]]"""
SQL_ACTIVE_ANOMALIES = """SELECT COUNT(*) FROM bi_kpis_diarios WHERE (ratio_gasto_venta > 70 OR gastos_sin_clasificar > 5) [[AND fecha >= {{fecha_desde}}]] [[AND fecha <= {{fecha_hasta}}]] [[AND sucursal = {{sucursal}}]] [[AND supervisor = {{supervisor}}]] [[AND modelo = {{modelo}}]] [[AND provincia = {{provincia}}]]"""

SQL_TREND_REV_EXP = """SELECT fecha, SUM(ventas_brutas) as "Ventas", SUM(gastos_total) as "Gastos" FROM bi_kpis_diarios WHERE 1=1 [[AND fecha >= {{fecha_desde}}]] [[AND fecha <= {{fecha_hasta}}]] [[AND sucursal = {{sucursal}}]] [[AND supervisor = {{supervisor}}]] [[AND modelo = {{modelo}}]] [[AND provincia = {{provincia}}]] GROUP BY 1 ORDER BY 1"""
SQL_TREND_MARGIN = """SELECT fecha, SUM(neto_estimado) as "Margen" FROM bi_kpis_diarios WHERE 1=1 [[AND fecha >= {{fecha_desde}}]] [[AND fecha <= {{fecha_hasta}}]] [[AND sucursal = {{sucursal}}]] [[AND supervisor = {{supervisor}}]] [[AND modelo = {{modelo}}]] [[AND provincia = {{provincia}}]] GROUP BY 1 ORDER BY 1"""

SQL_RANKING = """SELECT sucursal, SUM(ventas_brutas) as "Ventas" FROM bi_kpis_diarios WHERE 1=1 [[AND fecha >= {{fecha_desde}}]] [[AND fecha <= {{fecha_hasta}}]] [[AND sucursal = {{sucursal}}]] [[AND supervisor = {{supervisor}}]] [[AND modelo = {{modelo}}]] [[AND provincia = {{provincia}}]] GROUP BY 1 ORDER BY 2 DESC LIMIT 20"""
SQL_HEALTH = """SELECT semaforo_gasto, COUNT(DISTINCT sucursal) FROM bi_kpis_diarios WHERE 1=1 [[AND fecha >= {{fecha_desde}}]] [[AND fecha <= {{fecha_hasta}}]] [[AND sucursal = {{sucursal}}]] [[AND supervisor = {{supervisor}}]] [[AND modelo = {{modelo}}]] [[AND provincia = {{provincia}}]] GROUP BY 1"""

SQL_SCATTER = """SELECT sucursal, AVG(ventas_brutas) as "Venta Promedio", AVG(gastos_total) as "Gasto Promedio", MAX(ratio_gasto_venta) as "Ratio Max" FROM bi_kpis_diarios WHERE 1=1 [[AND fecha >= {{fecha_desde}}]] [[AND fecha <= {{fecha_hasta}}]] [[AND sucursal = {{sucursal}}]] [[AND supervisor = {{supervisor}}]] [[AND modelo = {{modelo}}]] [[AND provincia = {{provincia}}]] GROUP BY 1"""
SQL_OUTLIERS = """SELECT fecha, sucursal, descripcion, monto, categoria FROM bi_gastos_clasificados WHERE monto > (SELECT percentile_cont(0.95) WITHIN GROUP (ORDER BY monto) FROM gastos) [[AND fecha >= {{fecha_desde}}]] [[AND fecha <= {{fecha_hasta}}]] [[AND sucursal = {{sucursal}}]] [[AND supervisor = {{supervisor}}]] [[AND modelo = {{modelo}}]] [[AND provincia = {{provincia}}]] ORDER BY monto DESC LIMIT 50"""

SQL_RECENT_SALES = """SELECT fecha, sucursal, total_vtas, tot_comandas, ticket_promedio FROM bi_ventas_enriquecidas WHERE 1=1 [[AND fecha >= {{fecha_desde}}]] [[AND fecha <= {{fecha_hasta}}]] [[AND sucursal = {{sucursal}}]] [[AND supervisor = {{supervisor}}]] [[AND modelo = {{modelo}}]] [[AND provincia = {{provincia}}]] ORDER BY fecha DESC, total_vtas DESC LIMIT 50"""
SQL_RECENT_EXPENSES = """SELECT fecha, sucursal, descripcion, monto, categoria, es_riesgo FROM bi_gastos_clasificados WHERE 1=1 [[AND fecha >= {{fecha_desde}}]] [[AND fecha <= {{fecha_hasta}}]] [[AND sucursal = {{sucursal}}]] [[AND supervisor = {{supervisor}}]] [[AND modelo = {{modelo}}]] [[AND provincia = {{provincia}}]] ORDER BY fecha DESC, monto DESC LIMIT 50"""

def main():
    mb = MB(MB_URL)
    mb.login()

    log.info("Iniciando redise\u00f1o de Dashboard 68...")

    # IDs de cards existentes para reusar (de metabase_audit.json)
    existing_ids = {
        "Revenue": 129, "Ratio": 130, "Margin": 132, "Critical": 131, "Anomalies": 135,
        "TrendRevExp": 133, "TrendMargin": 146,
        "Ranking": 134, "Health": 136, "CriticalTable": 145,
        "Scatter": None, "Outliers": None,
        "RecentSales": None, "RecentExpenses": None
    }

    cards_to_process = [
        ("Revenue", SQL_REVENUE, "scalar", {"scalar.prefix": "$"}),
        ("Margin", SQL_MARGIN, "scalar", {"scalar.prefix": "$"}),
        ("Ratio", SQL_RATIO, "scalar", {"scalar.suffix": "%"}),
        ("Critical", SQL_CRITICAL_STORES, "scalar", {}),
        ("Anomalies", SQL_ACTIVE_ANOMALIES, "scalar", {}),
        ("TrendRevExp", SQL_TREND_REV_EXP, "line", {}),
        ("TrendMargin", SQL_TREND_MARGIN, "line", {}),
        ("Ranking", SQL_RANKING, "row", {}),
        ("Health", SQL_HEALTH, "bar", {}),
        ("CriticalTable", SQL_CRITICAL_STORES.replace("COUNT(DISTINCT sucursal)", "sucursal, ratio_gasto_venta as \"Ratio %\""), "table", {}),
        ("Scatter", SQL_SCATTER, "scatter", {}),
        ("Outliers", SQL_OUTLIERS, "table", {}),
        ("RecentSales", SQL_RECENT_SALES, "table", {}),
        ("RecentExpenses", SQL_RECENT_EXPENSES, "table", {}),
    ]

    card_ids = {}
    for name, sql, display, settings in cards_to_process:
        cid = existing_ids.get(name)
        payload = {
            "name": f"[EXEC] {name}",
            "display": display,
            "dataset_query": _native_query(sql),
            "visualization_settings": settings
        }
        if cid:
            log.info(f"Actualizando card {cid}: {name}")
            mb.put(f"/api/card/{cid}", payload)
            card_ids[name] = cid
        else:
            log.info(f"Creando nueva card: {name}")
            resp = mb.post("/api/card", payload)
            card_ids[name] = resp["id"]

    # Layout (24 cols)
    # y=0: Scalars (h=3)
    # y=3: Trends (h=6)
    # y=9: Map/Ranking (h=6)
    # y=15: Gastos/Scatter (h=6)
    # y=21: Details (h=8)
    
    layout = [
        (card_ids["Revenue"], 0, 0, 5, 3),
        (card_ids["Margin"], 5, 0, 5, 3),
        (card_ids["Ratio"], 10, 0, 5, 3),
        (card_ids["Critical"], 15, 0, 4, 3),
        (card_ids["Anomalies"], 19, 0, 5, 3),
        
        (card_ids["TrendRevExp"], 0, 3, 12, 6),
        (card_ids["TrendMargin"], 12, 3, 12, 6),
        
        (card_ids["Ranking"], 0, 9, 8, 6),
        (card_ids["Health"], 8, 9, 6, 6),
        (card_ids["CriticalTable"], 14, 9, 10, 6),
        
        (card_ids["Scatter"], 0, 15, 12, 6),
        (card_ids["Outliers"], 12, 15, 12, 6),
        
        (card_ids["RecentSales"], 0, 21, 12, 8),
        (card_ids["RecentExpenses"], 12, 21, 12, 8),
    ]

    dashcards = []
    for i, (cid, col, row, sx, sy) in enumerate(layout):
        dashcards.append({
            "id": -(i+1),
            "card_id": cid,
            "col": col, "row": row, "size_x": sx, "size_y": sy,
            "parameter_mappings": []
        })

    # Parameters
    parameters = [
        {"id": "p1", "name": "Fecha desde", "slug": "fecha_desde", "type": "date/single"},
        {"id": "p2", "name": "Fecha hasta", "slug": "fecha_hasta", "type": "date/single"},
        {"id": "p3", "name": "Sucursal",    "slug": "sucursal",    "type": "string/="},
        {"id": "p4", "name": "Supervisor",  "slug": "supervisor",  "type": "string/="},
        {"id": "p5", "name": "Modelo",      "slug": "modelo",      "type": "string/="},
        {"id": "p6", "name": "Provincia",   "slug": "provincia",   "type": "string/="},
    ]

    # Map parameters to dashcards
    for dc in dashcards:
        c_id = dc["card_id"]
        mappings = []
        for p in parameters:
            tag = p["slug"]
            mappings.append({
                "parameter_id": p["id"],
                "card_id": c_id,
                "target": ["variable", ["template-tag", tag]]
            })
        dc["parameter_mappings"] = mappings

    log.info(f"Actualizando Dashboard {DASHBOARD_ID}...")
    mb.put(f"/api/dashboard/{DASHBOARD_ID}", {
        "parameters": parameters,
        "dashcards": dashcards
    })

    log.info("Dashboard 68 redise\u00f1ado exitosamente.")

if __name__ == "__main__":
    main()
