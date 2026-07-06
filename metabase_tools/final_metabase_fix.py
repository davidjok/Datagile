
import json
import logging
import urllib.request
import urllib.error
import re

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("final_fix")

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

    log.info("1. Mapeando Field IDs...")
    db_metadata = mb.get(f"/api/database/{DB_ID}?include=tables.fields")
    field_map = {}
    for t in db_metadata.get("tables", []):
        tname = t["name"]
        for f in t.get("fields", []):
            fname = f["name"]
            field_map[f"{tname}.{fname}"] = f["id"]
            if fname not in field_map: field_map[fname] = f["id"]

    # 2. Corregir SQLs y Field Filters
    log.info("2. Corrigiendo SQLs y Field Filters...")
    
    # SQL Templates Robustos
    SQL_RATIO_EXEC = "SELECT ROUND(SUM(gastos_total) / NULLIF(SUM(ventas_brutas), 0) * 100, 1) FROM bi_kpis_diarios WHERE 1=1 [[AND {{sucursal}}]] [[AND {{modelo}}]] [[AND {{supervisor}}]] [[AND {{fecha_desde}}]] [[AND {{fecha_hasta}}]]"
    SQL_RATIO_EXP = "SELECT ROUND(SUM(g.monto) / NULLIF(SUM(v.total_vtas), 0) * 100, 1) FROM bi_gastos_clasificados g JOIN bi_ventas_enriquecidas v ON g.fecha = v.fecha AND g.sucursal = v.sucursal WHERE 1=1 [[AND {{sucursal}}]] [[AND {{modelo}}]] [[AND {{supervisor}}]] [[AND {{fecha_desde}}]] [[AND {{fecha_hasta}}]]"
    SQL_12W_EVO = "SELECT date_trunc('week', fecha) as semana, SUM(ventas_brutas) as ventas FROM bi_kpis_diarios WHERE sucursal = {{sucursal}} GROUP BY 1 ORDER BY 1 DESC LIMIT 12"

    card_updates = {
        130: SQL_RATIO_EXEC, # [EXEC] Ratio
        178: SQL_RATIO_EXP,  # [EXP] Ratio Gasto/Venta
        153: SQL_12W_EVO,    # FICHA Ventas — Evolucion 12 Semanas
    }

    for cid, sql in card_updates.items():
        log.info(f"  Actualizando Card {cid}...")
        card = mb.get(f"/api/card/{cid}")
        tags = card.get("dataset_query", {}).get("native", {}).get("template-tags", {})
        
        updated_tags = {}
        for tag_name in re.findall(r"\{\{\s*(\w+)\s*\}\}", sql):
            fid = field_map.get(tag_name)
            updated_tags[tag_name] = {
                "id": str(hash(tag_name)), "name": tag_name, "display-name": tag_name.capitalize(),
                "type": "dimension" if tag_name not in ["fecha_desde", "fecha_hasta"] else "date",
                "dimension": ["field", fid, None] if tag_name not in ["fecha_desde", "fecha_hasta"] else None,
                "widget-type": "id" if tag_name == "sucursal" else ("date/single" if "fecha" in tag_name else "category")
            }
        
        mb.put(f"/api/card/{cid}", {
            "dataset_query": {
                "type": "native", "database": DB_ID,
                "native": {"query": sql, "template-tags": updated_tags}
            }
        })

    # 3. Reparar Navegación (Dashboard 68 -> 71)
    log.info("3. Reparando Navegación y Click Behavior...")
    dash_68 = mb.get("/api/dashboard/68")
    params_68 = {p["slug"]: p["id"] for p in dash_68.get("parameters", [])}
    
    updated_dashcards = []
    for dc in dash_68.get("dashcards", []):
        card = dc.get("card", {})
        cname = card.get("name", "")
        
        if any(x in cname for x in ["Ranking", "Critical", "Recent"]):
            log.info(f"  Configurando salto 360 para {cname}")
            dc.setdefault("visualization_settings", {})
            dc["visualization_settings"]["click_behavior"] = {
                "type": "link", "linkType": "dashboard", "targetId": 71,
                "parameterMapping": {
                    "sucursal": {
                        "id": "sucursal", "source": {"type": "column", "name": "sucursal", "id": "sucursal"},
                        "target": {"type": "parameter", "id": "sucursal"}
                    },
                    "fecha_desde": {
                        "id": "fecha_desde", "source": {"type": "parameter", "id": params_68.get("fecha_desde")},
                        "target": {"type": "parameter", "id": "fecha_desde"}
                    },
                    "fecha_hasta": {
                        "id": "fecha_hasta", "source": {"type": "parameter", "id": params_68.get("fecha_hasta")},
                        "target": {"type": "parameter", "id": "fecha_hasta"}
                    }
                }
            }
        updated_dashcards.append(dc)
    
    mb.put("/api/dashboard/68", {"dashcards": updated_dashcards})

    # 4. Forzar Rescan de Valores
    log.info("4. Forzando re-escaneo de valores para desplegables...")
    for tid in [field_map.get("bi_kpis_diarios.modelo"), field_map.get("bi_kpis_diarios.supervisor")]:
        if tid: mb.post(f"/api/field/{tid}/rescan_values", {})

    log.info("Corrección final completada.")

if __name__ == "__main__":
    main()
