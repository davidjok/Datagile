
import json
import logging
import urllib.request

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("dropdown_nuclear_fix")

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

    # Field IDs (from previous debug)
    # bi_kpis_diarios.sucursal: 2077
    # bi_kpis_diarios.modelo: 2078
    # bi_kpis_diarios.supervisor: 2079
    # bi_gastos_clasificados.categoria: 2062
    
    FIELD_MAP = {
        "sucursal": 2077,
        "modelo": 2078,
        "supervisor": 2079,
        "categoria": 2062
    }

    for dash_id in [68, 71, 74]:
        log.info(f"Fixing Dropdowns for Dashboard {dash_id}...")
        dash = mb.get(f"/api/dashboard/{dash_id}")
        params = dash.get("parameters", [])
        
        for p in params:
            slug = p["slug"]
            if slug in FIELD_MAP:
                fid = FIELD_MAP[slug]
                log.info(f"  Parameter '{slug}' -> Field {fid}")
                # Forzar que el parametro sea de tipo dimension y use el widget correcto
                # Nota: Metabase requiere que el parametro en el DASHBOARD este configurado
                # pero tambien que las Cards lo acepten como Field Filter.
                
                # Actualizar el parametro del dashboard
                p["type"] = "id" if slug == "sucursal" else "string/="
                # Intentamos a\u00f1adir field_id si Metabase lo permite en el payload
                p["values_source_type"] = "field"
                p["values_source_config"] = {"field_id": fid}
        
        mb.put(f"/api/dashboard/{dash_id}", {"parameters": params})

    # Reparar Card Ratio (D68: 130, D74: 178)
    # Reparar Card Gasto Promedio (D74: 179)
    log.info("Reparando Cards con errores...")
    
    # 130: Ratio Exec
    SQL_130 = "SELECT ROUND((SUM(gastos_total) / NULLIF(SUM(ventas_brutas), 0) * 100)::numeric, 1) FROM bi_kpis_diarios WHERE 1=1 [[AND {{fecha_desde}}]] [[AND {{fecha_hasta}}]] [[AND {{sucursal}}]] [[AND {{modelo}}]] [[AND {{supervisor}}]]"
    # 178: Ratio Exp
    SQL_178 = "SELECT ROUND((SUM(monto) / NULLIF((SELECT SUM(total_vtas) FROM bi_ventas_enriquecidas WHERE 1=1 [[AND {{fecha_desde}}]] [[AND {{fecha_hasta}}]] [[AND {{sucursal}}]] [[AND {{modelo}}]] [[AND {{supervisor}}]]), 0) * 100)::numeric, 1) FROM bi_gastos_clasificados WHERE 1=1 [[AND {{fecha_desde}}]] [[AND {{fecha_hasta}}]] [[AND {{sucursal}}]] [[AND {{modelo}}]] [[AND {{supervisor}}]]"
    # 179: Gasto Promedio
    SQL_179 = "SELECT ROUND(AVG(total_gasto)::numeric, 0) FROM (SELECT sucursal, SUM(monto) as total_gasto FROM bi_gastos_clasificados WHERE 1=1 [[AND {{fecha_desde}}]] [[AND {{fecha_hasta}}]] [[AND {{sucursal}}]] [[AND {{modelo}}]] [[AND {{supervisor}}]] GROUP BY 1) sub"

    cards = {
        130: SQL_130,
        178: SQL_178,
        179: SQL_179
    }
    
    for cid, sql in cards.items():
        log.info(f"  Fixing Card {cid}...")
        card = mb.get(f"/api/card/{cid}")
        # Asegurar que los tags son dimension
        tags = card.get("dataset_query", {}).get("native", {}).get("template-tags", {})
        for name, info in tags.items():
            if name in FIELD_MAP:
                info["type"] = "dimension"
                info["dimension"] = ["field", FIELD_MAP[name], None]
        
        mb.put(f"/api/card/{cid}", {
            "dataset_query": {
                "type": "native", "database": DB_ID,
                "native": {"query": sql, "template-tags": tags}
            }
        })

    log.info("Fix completado.")

if __name__ == "__main__":
    main()
