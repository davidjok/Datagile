
import json
import logging
import urllib.request
import urllib.error
import re

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("metabase_ux_fix")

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

def main():
    mb = MB(MB_URL)
    mb.login()

    log.info("1. Sincronizando Modelo de Datos y Field IDs...")
    # Buscamos campos en la DB 2 con metadata completa
    db_metadata = mb.get(f"/api/database/{DB_ID}?include=tables.fields")
    field_map = {}
    
    target_tables = ["bi_kpis_diarios", "bi_gastos_clasificados", "bi_ventas_enriquecidas", "bi_anomalias_operativas"]
    for t in db_metadata.get("tables", []):
        tname = t["name"]
        if tname in target_tables:
            for f in t.get("fields", []):
                fname = f["name"]
                field_map[f"{tname}.{fname}"] = f["id"]
                # Fallback por nombre de columna
                if fname not in field_map: field_map[fname] = f["id"]

    log.info(f"Field IDs mapeados: {field_map}")

    # 2. Actualizar Cards a Field Filters
    # Dashboard 68 y 74 (nuevo Centro de Gastos)
    for dash_id in [68, 74]:
        log.info(f"Procesando Dashboard {dash_id}...")
        dash = mb.get(f"/api/dashboard/{dash_id}")
        if "error" in dash: continue
        
        for dc in dash.get("dashcards", []):
            card = dc.get("card")
            if not card or card.get("dataset_query", {}).get("type") != "native": continue
            
            cid = card["id"]
            query_obj = card["dataset_query"]["native"]
            sql = query_obj.get("query", "")
            tags = query_obj.get("template-tags", {})
            
            updated_sql = sql
            updated_tags = dict(tags)
            changed = False

            for tag_name, tag_info in tags.items():
                if tag_info.get("type") == "dimension": continue
                
                # Buscamos ID del campo
                fid = field_map.get(tag_name) # Usar el fallback global
                if fid:
                    log.info(f"  Card {cid}: Transformando '{tag_name}' a Field Filter (Field {fid})")
                    updated_tags[tag_name] = {
                        "id": tag_info["id"],
                        "name": tag_name,
                        "display-name": tag_info.get("display-name", tag_name),
                        "type": "dimension",
                        "dimension": ["field", fid, None],
                        "widget-type": "id" if tag_name == "sucursal" else "category",
                        "required": False
                    }
                    # Cambiar SQL: [[AND col = {{tag}}]] -> [[AND {{tag}}]]
                    # Regex flexible para detectar la comparacion
                    pattern = rf"\[\[\s*AND\s+[\w\.]+\s*=\s*\{{\{{\s*{tag_name}\s*\}}\}}\s*\]\]"
                    if re.search(pattern, updated_sql, re.IGNORECASE):
                        updated_sql = re.sub(pattern, f"[[AND {{{{{tag_name}}}}}] ]", updated_sql, flags=re.IGNORECASE)
                    else:
                        # Si no coincide el patron AND col = {{tag}}, intentamos uno mas simple
                        updated_sql = updated_sql.replace(f"{{{{{tag_name}}}}}", f"{{{{{tag_name}}}}}")
                    changed = True
            
            if changed:
                mb.put(f"/api/card/{cid}", {
                    "dataset_query": {
                        "type": "native",
                        "native": {"query": updated_sql, "template-tags": updated_tags},
                        "database": DB_ID
                    }
                })

    # 3. Inyectar Comportamiento Power BI y Drill-Down
    for dash_id in [68, 74]:
        log.info(f"Configurando Interactividad en Dashboard {dash_id}...")
        dash = mb.get(f"/api/dashboard/{dash_id}")
        params = {p["slug"]: p["id"] for p in dash.get("parameters", [])}
        
        updated_dashcards = []
        for dc in dash.get("dashcards", []):
            card = dc.get("card", {})
            cname = card.get("name", "")
            dc.setdefault("visualization_settings", {})
            
            # Cross-filtering para graficos categoricos
            if "Trend" in cname or "Top" in cname or "Cat" in cname or "Health" in cname:
                source_col = "modelo" if "Trend" in cname else ("categoria" if "Cat" in cname else "semaforo_gasto")
                target_param = "modelo" if "Trend" in cname else ("categoria" if "Cat" in cname else None)
                
                if target_param and target_param in params:
                    log.info(f"  Add Cross-filter to {cname}")
                    dc["visualization_settings"]["click_behavior"] = {
                        "type": "crossfilter",
                        "parameter_mapping": {
                            params[target_param]: {
                                "id": params[target_param],
                                "source": {"type": "column", "name": source_col, "id": source_col},
                                "target": {"type": "parameter", "id": params[target_param]}
                            }
                        }
                    }

            # Drill-down a Ficha de Tienda (71)
            # Aplicar a cualquier tabla o ranking que tenga sucursal
            if "Ranking" in cname or "Critical" in cname or "Recent" in cname or "Detail" in cname:
                log.info(f"  Add Drill-down to {cname} -> Ficha 71")
                dc["visualization_settings"]["click_behavior"] = {
                    "type": "link",
                    "linkType": "dashboard",
                    "targetId": 71,
                    "parameterMapping": {
                        "sucursal": {
                            "id": "sucursal",
                            "source": {"type": "column", "name": "sucursal", "id": "sucursal"},
                            "target": {"type": "parameter", "id": "sucursal"}
                        }
                    }
                }

            # UI Polish
            if card.get("display") == "line":
                dc["visualization_settings"]["graph.x_axis.axis_enabled"] = "compact"
                dc["visualization_settings"]["graph.show_grid_lines"] = False
            if card.get("display") == "table":
                dc["visualization_settings"]["column_settings"] = dc["visualization_settings"].get("column_settings", {})
                for col in ["Ventas", "Gasto", "Ratio", "Total", "Monto"]:
                    dc["visualization_settings"]["column_settings"][json.dumps(col)] = {"compact_scale": True}

            updated_dashcards.append(dc)
        
        mb.put(f"/api/dashboard/{dash_id}", {"dashcards": updated_dashcards})

    log.info("UX Fix finalizado exitosamente.")

if __name__ == "__main__":
    main()
