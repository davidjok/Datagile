import os
import json
import logging
from typing import Any, Dict

# Configuración de logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger("upgrade_metabase_ui")

# ---------------------------------------------------------------------------
# Carga de variables de entorno
# ---------------------------------------------------------------------------

def _load_env(path: str = ".env") -> dict:
    env = {}
    if os.path.exists(path):
        with open(path) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    env[k.strip()] = v.strip()
    return env

_env = _load_env()
MB_URL  = _env.get("METABASE_URL", "http://localhost:3000")
MB_USER = _env.get("METABASE_USER", "david@datalive.com")
MB_PASS = _env.get("METABASE_PASS", "DatalivePassword2026!")

# ---------------------------------------------------------------------------
# Cliente Metabase API (usando urllib para minimizar dependencias)
# ---------------------------------------------------------------------------

import urllib.request
import urllib.error

class MBClient:
    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        self.token = ""

    def _request(self, method: str, path: str, body: Any = None) -> Dict:
        url = f"{self.base_url}{path}"
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Content-Type", "application/json")
        if self.token:
            req.add_header("X-Metabase-Session", self.token)
        
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            body_err = e.read().decode(errors="replace")
            log.error(f"HTTP {e.code} en {method} {path}: {body_err[:200]}")
            return {"__error__": e.code, "__body__": body_err}
        except Exception as e:
            log.error(f"Error en {method} {path}: {str(e)}")
            return {"__error__": "exception", "__body__": str(e)}

    def login(self, username, password):
        resp = self._request("POST", "/api/session", {"username": username, "password": password})
        if "id" in resp:
            self.token = resp["id"]
            log.info("Autenticación exitosa.")
            return True
        return False

    def get(self, path: str) -> Dict:
        return self._request("GET", path)

    def put(self, path: str, body: Dict) -> Dict:
        return self._request("PUT", path, body)

# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

def deep_merge(base: dict, update: dict) -> dict:
    """Realiza un merge profundo de dos diccionarios."""
    for key, value in update.items():
        if isinstance(value, dict) and key in base and isinstance(base[key], dict):
            deep_merge(base[key], value)
        else:
            base[key] = value
    return base

# ---------------------------------------------------------------------------
# Tareas de Actualización
# ---------------------------------------------------------------------------

def update_card_settings(mb: MBClient, card_id: int, settings_update: dict):
    print(f"Modificando Card {card_id}...")
    card = mb.get(f"/api/card/{card_id}")
    if "__error__" in card:
        log.error(f"No se pudo obtener la Card {card_id}")
        return

    current_settings = card.get("visualization_settings", {})
    new_settings = deep_merge(dict(current_settings), settings_update)
    
    # Preparamos el payload de actualización con campos que Metabase suele requerir
    payload = {
        "dataset_query": card.get("dataset_query"),
        "name": card.get("name"),
        "display": card.get("display"),
        "description": card.get("description"),
        "visualization_settings": new_settings
    }
    
    # Ejecutamos el PUT
    resp = mb.put(f"/api/card/{card_id}", payload)
    if "__error__" not in resp:
        log.info(f"Card {card_id} actualizada correctamente.")
    else:
        log.error(f"Error al actualizar Card {card_id}: {resp.get('__body__')[:200]}")

def task_1_semaphores(mb: MBClient):
    log.info("--- Tarea 1: Formato Condicional (Semáforos) ---")
    
    # Card 47: ratio_pct > 30 (Rojo), 15-30 (Amarillo), < 15 (Green)
    # Usamos reglas de tipo 'single' porque permiten definir rangos precisos fácilmente
    settings_47 = {
        "table.column_formatting": [
            {
                "columns": ["ratio_pct"],
                "type": "single",
                "operator": ">",
                "value": 30,
                "color": "#EF8C8C" # Rojo
            },
            {
                "columns": ["ratio_pct"],
                "type": "single",
                "operator": "between",
                "value": 15,
                "value2": 30,
                "color": "#F59E0B" # Amarillo/Naranja
            },
            {
                "columns": ["ratio_pct"],
                "type": "single",
                "operator": "<",
                "value": 15,
                "color": "#84BB4C" # Verde
            }
        ]
    }
    update_card_settings(mb, 47, settings_47)

    # Card 50: monto > 50000 resalte rojo tenue
    settings_50 = {
        "table.column_formatting": [
            {
                "columns": ["monto"],
                "type": "single",
                "operator": ">",
                "value": 50000,
                "color": "#FEE2E2", # Rojo muy tenue para fondo
                "highlight_row": False
            }
        ]
    }
    update_card_settings(mb, 50, settings_50)

def task_2_goals_and_colors(mb: MBClient):
    log.info("--- Tarea 2: Líneas de Objetivo y Colores ---")
    
    # Card 54: Línea de objetivo en 30
    settings_54 = {
        "graph.show_goal": True,
        "graph.goal_value": 30,
        "graph.goal_label": "Objetivo (30%)"
    }
    update_card_settings(mb, 54, settings_54)

    # Card 52: Colores de series
    settings_52 = {
        "series_settings": {
            "sin_clasificar": {"color": "#EF8C8C"},
            "clasificado": {"color": "#84BB4C"}
        }
    }
    update_card_settings(mb, 52, settings_52)

    # Card 49: 100% Apilado
    settings_49 = {
        "stackable.stack_type": "100%"
    }
    update_card_settings(mb, 49, settings_49)

def task_3_number_cleanup(mb: MBClient):
    log.info("--- Tarea 3: Limpieza de Números ---")
    
    money_cols = ["total_monto", "total_gastos", "total_ventas", "monto", "gastos_total", "ventas_total"]
    fmt = {
        "number_style": "currency",
        "currency": "ARS",
        "currency_style": "symbol",
        "compact_scale": True,
        "decimals": 0
    }

    # Card 46 (Bar Chart): Usa series_settings
    update_card_settings(mb, 46, {
        "series_settings": {col: fmt for col in money_cols}
    })

    # Cards 82, 91 (Tables): Usa column_settings con keys que Metabase entienda
    for cid in [82, 91]:
        col_settings = {}
        for col in money_cols:
            # En Metabase, las keys de column_settings suelen ser strings que contienen JSON
            # Para un nombre de columna simple, debe ser '"columna"' (con comillas internas)
            json_key = json.dumps(col) # Esto genera '"monto"'
            col_settings[json_key] = fmt
            
            # También intentamos con la referencia completa
            ref_key = json.dumps(["ref", ["field", col, None]])
            col_settings[ref_key] = fmt
            
        update_card_settings(mb, cid, {"column_settings": col_settings})

def task_4_interactivity(mb: MBClient):
    log.info("--- Tarea 4: Interactividad (Click Behavior) ---")
    print("Modificando Dashboard 3...")
    
    dash = mb.get("/api/dashboard/3")
    if "__error__" in dash:
        log.error("No se pudo obtener el Dashboard 3")
        return

    dashcards = dash.get("dashcards", [])
    updated = False
    
    for dc in dashcards:
        if dc.get("card_id") == 46:
            # Encontramos la dashcard del Ranking de Sucursales
            # Inyectamos el click_behavior
            click_behavior = {
                "type": "link",
                "linkType": "dashboard",
                "targetId": 4,
                "parameterMapping": {
                    "det_sucursal": { # ID del parámetro en el Dashboard de destino
                        "id": "det_sucursal",
                        "source": {
                            "type": "column",
                            "id": "sucursal",
                            "name": "sucursal"
                        },
                        "target": {
                            "type": "parameter",
                            "id": "det_sucursal"
                        }
                    }
                }
            }
            
            if "visualization_settings" not in dc:
                dc["visualization_settings"] = {}
            
            dc["visualization_settings"]["click_behavior"] = click_behavior
            updated = True
            log.info("Dashcard 46 en Dashboard 3 actualizada con Click Behavior.")

    if updated:
        resp = mb.put("/api/dashboard/3", {"dashcards": dashcards})
        if "__error__" not in resp:
            log.info("Dashboard 3 guardado con éxito.")
        else:
            log.error("Error al guardar el Dashboard 3.")
    else:
        log.warning("No se encontró la Card 46 en el Dashboard 3.")

# ---------------------------------------------------------------------------
# Ejecución Principal
# ---------------------------------------------------------------------------

def main():
    log.info("Iniciando upgrade_metabase_ui.py...")
    mb = MBClient(MB_URL)
    if not mb.login(MB_USER, MB_PASS):
        log.error("Fallo al autenticar. Abortando.")
        return

    task_1_semaphores(mb)
    task_2_goals_and_colors(mb)
    task_3_number_cleanup(mb)
    task_4_interactivity(mb)

    log.info("Proceso finalizado.")

if __name__ == "__main__":
    main()
