import json
import os
import uuid
import logging
import urllib.request
import urllib.error

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger("reparar_filtros")

def _load_env(path: str = ".env") -> dict:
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

_env = _load_env()
MB_URL  = _env.get("METABASE_URL",  "http://localhost:3000").rstrip("/")
MB_USER = _env.get("METABASE_USER", "david@datalive.com")
MB_PASS = _env.get("METABASE_PASS", "DatalivePassword2026!")

# Detect if running inside VPS Docker network
if os.environ.get("DB_HOST") == "postgres-cluster":
    MB_URL = "http://metabase-tde:3000"
    log.info("Docker environment detected. Overriding Metabase URL to: %s", MB_URL)

class MB:
    def __init__(self, base: str):
        self.base = base
        self._token = ""

    def _req(self, method: str, path: str, body=None) -> dict:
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
            body_txt = e.read().decode(errors="replace")[:1000]
            log.error("%s %s → HTTP %d: %s", method, path, e.code, body_txt)
            return {"__error__": e.code, "__body__": body_txt}
        except Exception as e:
            log.error("Network Error: %s", e)
            return {"__error__": -1, "__body__": str(e)}

    def login(self) -> bool:
        resp = self._req("POST", "/api/session", {"username": MB_USER, "password": MB_PASS})
        if "__error__" in resp:
            return False
        self._token = resp["id"]
        log.info("Auth Metabase OK. Token: %s…", self._token[:8])
        return True

    def get(self, path: str) -> dict:
        return self._req("GET", path)

    def put(self, path: str, body: dict) -> dict:
        return self._req("PUT", path, body)

    def post(self, path: str, body=None) -> dict:
        return self._req("POST", path, body)

def patch_dashboard_77(mb: MB):
    log.info("=== REPARANDO DASHBOARD 77 (1 - TDE — AuditFlow) ===")
    dash = mb.get("/api/dashboard/77")
    if "__error__" in dash:
        log.error("No se pudo obtener Dashboard 77")
        return
        
    parameters = dash.get("parameters", [])
    
    # 1. Modificar fecha_desde de date/range a date/single
    for p in parameters:
        if p.get("slug") == "fecha_desde":
            if p.get("type") != "date/single":
                p["type"] = "date/single"
                log.info("  -> Cambiado tipo de filtro 'fecha_desde' a 'date/single'")
                
    # 2. Agregar provincia si no existe
    has_provincia = any(p.get("slug") == "provincia" for p in parameters)
    if not has_provincia:
        prov_param = {
            "id": "p-provincia",
            "type": "string/=",
            "name": "Provincia",
            "slug": "provincia",
            "sectionId": "string",
            "default": None
        }
        parameters.append(prov_param)
        log.info("  -> Agregado filtro 'provincia' al dashboard")
        
    # Crear lookup de parámetros por slug para mapear
    param_by_slug = {p["slug"]: p["id"] for p in parameters}
    
    # Sincronizar parameter_mappings para cada tarjeta en el dashcards original
    dashcards = dash.get("dashcards", [])
    
    for dc in dashcards:
        card_id = dc.get("card_id")
        card_info = dc.get("card", {})
        card_name = card_info.get("name", "?") if card_info else "?"
        
        if not card_id or card_id <= 0:
            continue
            
        # Obtener los template tags de la tarjeta
        c_detail = mb.get(f"/api/card/{card_id}")
        if "__error__" in c_detail:
            log.warning("  No se pudo leer detalle de tarjeta %d (%s)", card_id, card_name)
            continue
            
        dq = c_detail.get("dataset_query", {})
        stages = dq.get("stages", [])
        tags = {}
        if stages:
            tags = stages[0].get("template-tags", {})
        else:
            tags = dq.get("native", {}).get("template-tags", {})
            
        if not tags:
            log.info("  Tarjeta %d (%s) sin template tags, se mantiene mappings originales", card_id, card_name)
            continue
            
        # Reconstruir mappings basándose en los tags de la query
        new_mappings = []
        for tag_name, tag_val in tags.items():
            param_id = None
            
            # Buscar el parámetro correcto en el dashboard
            if tag_name in param_by_slug:
                param_id = param_by_slug[tag_name]
            elif tag_name == "categoria_niif" and "gasto" in param_by_slug:
                param_id = param_by_slug["gasto"]
                
            if param_id:
                new_mappings.append({
                    "parameter_id": param_id,
                    "card_id": card_id,
                    "target": ["variable", ["template-tag", tag_name]]
                })
                
        if new_mappings:
            dc["parameter_mappings"] = new_mappings
            log.info("  Tarjeta %d (%s): Mapeados filtros %s", card_id, card_name, [m["target"][1][1] for m in new_mappings])
        else:
            dc["parameter_mappings"] = []
            log.info("  Tarjeta %d (%s): No se crearon nuevos mappings", card_id, card_name)
            
    # Guardar cambios en el dashboard en un solo paso
    put_dash = mb.put("/api/dashboard/77", {
        "dashcards": dashcards,
        "parameters": parameters,
        "ordered_tabs": dash.get("ordered_tabs", []),
        "tabs": dash.get("tabs", [])
    })
    
    if "__error__" not in put_dash:
        log.info("=== DASHBOARD 77 REPARADO EXITOSAMENTE ===")
    else:
        log.error("=== ERROR AL GUARDAR DASHBOARD 77 ===")

def patch_dashboard_78(mb: MB):
    log.info("=== REPARANDO DASHBOARD 78 (TDE - Dashboard) ===")
    dash = mb.get("/api/dashboard/78")
    if "__error__" in dash:
        log.error("No se pudo obtener Dashboard 78")
        return
        
    parameters = dash.get("parameters", [])
    param_by_slug = {p["slug"]: p["id"] for p in parameters}
    
    # Asegurar dropdowns y tipo de parámetros
    for p in parameters:
        slug = p.get("slug")
        if slug in ["fecha_desde", "fecha_hasta"] and p.get("type") != "date/single":
            p["type"] = "date/single"
            log.info("  Forzado tipo date/single para %s", slug)
        elif slug in ["modelo", "sucursal"]:
            p["type"] = "category"
            p["values_query_type"] = "list"
            log.info("  Habilitado dropdown de categoría para %s", slug)
            
    dashcards = dash.get("dashcards", [])
    
    # Lista de IDs de tarjetas nuevas que no tenían mappings
    target_card_ids = [247, 248, 249, 250, 252]
    
    for dc in dashcards:
        card_id = dc.get("card_id")
        card_info = dc.get("card", {})
        card_name = card_info.get("name", "?") if card_info else "?"
        
        if not card_id or card_id <= 0:
            continue
            
        # Reconstruir parameter_mappings
        c_detail = mb.get(f"/api/card/{card_id}")
        if "__error__" in c_detail:
            continue
            
        dq = c_detail.get("dataset_query", {})
        stages = dq.get("stages", [])
        tags = {}
        if stages:
            tags = stages[0].get("template-tags", {})
        else:
            tags = dq.get("native", {}).get("template-tags", {})
            
        if not tags:
            continue
            
        new_mappings = []
        for tag_name, tag_val in tags.items():
            if tag_name in param_by_slug:
                new_mappings.append({
                    "parameter_id": param_by_slug[tag_name],
                    "card_id": card_id,
                    "target": ["variable", ["template-tag", tag_name]]
                })
                
        # Para las tarjetas objetivo, si los mappings actuales están vacíos o incompletos, los reemplazamos
        if card_id in target_card_ids or not dc.get("parameter_mappings"):
            dc["parameter_mappings"] = new_mappings
            log.info("  Tarjeta %d (%s) [RECONSTRUIDO]: Mapeados filtros %s", card_id, card_name, [m["target"][1][1] for m in new_mappings])
        else:
            # Mantener mappings existentes pero complementarlos si falta alguno
            existing_params = {m.get("parameter_id") for m in dc.get("parameter_mappings", [])}
            mappings_to_add = [m for m in new_mappings if m.get("parameter_id") not in existing_params]
            if mappings_to_add:
                dc["parameter_mappings"].extend(mappings_to_add)
                log.info("  Tarjeta %d (%s) [COMPLEMENTADO]: Agregados filtros %s", card_id, card_name, [m["target"][1][1] for m in mappings_to_add])
                
    # Guardar cambios en el dashboard en un solo paso
    put_dash = mb.put("/api/dashboard/78", {
        "dashcards": dashcards,
        "parameters": parameters,
        "ordered_tabs": dash.get("ordered_tabs", []),
        "tabs": dash.get("tabs", [])
    })
    
    if "__error__" not in put_dash:
        log.info("=== DASHBOARD 78 REPARADO EXITOSAMENTE ===")
    else:
        log.error("=== ERROR AL GUARDAR DASHBOARD 78 ===")

def main():
    mb = MB(MB_URL)
    if not mb.login():
        log.error("Autenticación fallida. No se pudo iniciar el proceso.")
        return
        
    patch_dashboard_77(mb)
    patch_dashboard_78(mb)
    
    # Forzar un rescan para actualizar la caché de los filtros
    log.info("Disparando rescan de la base de datos...")
    mb.post("/api/database/2/rescan_values")
    log.info("Rescan disparado OK. Proceso de reparación de filtros concluido.")

if __name__ == "__main__":
    main()
