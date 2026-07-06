
import json
import logging
import urllib.request
import urllib.error
import re

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("final_fix_v2")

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

    log.info("Mapeando Field IDs...")
    db_metadata = mb.get(f"/api/database/{DB_ID}?include=tables.fields")
    field_map = {}
    for t in db_metadata.get("tables", []):
        tname = t["name"]
        for f in t.get("fields", []):
            field_map[f"{tname}.{f['name']}"] = f["id"]
            if f["name"] not in field_map: field_map[f["name"]] = f["id"]

    # SQLs Corregidos (Sintaxis Field Filter: [[AND {{tag}}]])
    SQL_RATIO_EXEC = "SELECT ROUND(SUM(gastos_total) / NULLIF(SUM(ventas_brutas), 0) * 100, 1) FROM bi_kpis_diarios WHERE 1=1 [[AND {{fecha_desde}}]] [[AND {{fecha_hasta}}]] [[AND {{sucursal}}]] [[AND {{modelo}}]] [[AND {{supervisor}}]]"
    
    # Para el ratio de gastos, necesitamos asegurar que ambos SUM se filtren igual
    SQL_RATIO_EXP = """
    SELECT ROUND(SUM(monto) / NULLIF(
        (SELECT SUM(total_vtas) FROM bi_ventas_enriquecidas WHERE 1=1 [[AND {{fecha_desde}}]] [[AND {{fecha_hasta}}]] [[AND {{sucursal}}]] [[AND {{modelo}}]] [[AND {{supervisor}}]]), 
    0) * 100, 1) 
    FROM bi_gastos_clasificados 
    WHERE 1=1 [[AND {{fecha_desde}}]] [[AND {{fecha_hasta}}]] [[AND {{sucursal}}]] [[AND {{modelo}}]] [[AND {{supervisor}}]]
    """
    
    SQL_12W_EVO = "SELECT date_trunc('week', fecha) as \"Semana\", SUM(ventas_brutas) as \"Ventas\" FROM bi_kpis_diarios WHERE 1=1 [[AND {{sucursal}}]] GROUP BY 1 ORDER BY 1 ASC"

    # Actualizar Cards
    card_updates = {
        130: (SQL_RATIO_EXEC, "bi_kpis_diarios"),
        178: (SQL_RATIO_EXP, "bi_gastos_clasificados"),
        153: (SQL_12W_EVO, "bi_kpis_diarios")
    }

    for cid, (sql, table) in card_updates.items():
        log.info(f"Actualizando Card {cid} ({table})...")
        updated_tags = {}
        for tag_name in re.findall(r"\{\{\s*(\w+)\s*\}\}", sql):
            fid = field_map.get(f"{table}.{tag_name}") or field_map.get(tag_name)
            is_date = "fecha" in tag_name
            updated_tags[tag_name] = {
                "id": str(hash(tag_name + str(cid))), "name": tag_name, "display-name": tag_name.replace("_", " ").capitalize(),
                "type": "date" if is_date else "dimension",
                "dimension": ["field", fid, None] if not is_date else None,
                "widget-type": "date/single" if is_date else ("id" if tag_name == "sucursal" else "category")
            }
        mb.put(f"/api/card/{cid}", {
            "dataset_query": {
                "type": "native", "database": DB_ID,
                "native": {"query": sql, "template-tags": updated_tags}
            }
        })

    # Forzar rescan de dimensiones clave
    log.info("Forzando rescan de dimensiones...")
    for dim in ["modelo", "supervisor", "sucursal"]:
        fid = field_map.get(f"bi_kpis_diarios.{dim}")
        if fid: mb.post(f"/api/field/{fid}/rescan_values", {})

    log.info("Corrección V2 completada.")

if __name__ == "__main__":
    main()
