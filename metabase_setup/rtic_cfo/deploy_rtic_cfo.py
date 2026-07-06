#!/usr/bin/env python3
"""
deploy_rtic_cfo.py
===================
Despliega automáticamente el dashboard "RTIC - Control de Mando CFO" en la instancia
local de Metabase (localhost:3001), creando las 6 preguntas (Cards) con sus
visualizaciones estilizadas, mapeando los 4 filtros globales, y ordenando
el grid en las 3 filas correspondientes.
"""

import json
import urllib.request
import urllib.error
import os
import uuid
import sys

# Configuración local de Metabase
MB_URL = "http://localhost:3001"
MB_USER = "david@datalive.com"
MB_PASS = "DatalivePassword2026!"
DB_NAME_TARGET = "AuditFlow TEST (No tocar prod)"

# Directorio de los archivos SQL
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

class MBClient:
    def __init__(self, base_url):
        self.base_url = base_url
        self.session_token = ""

    def _request(self, method, path, body=None):
        url = self.base_url + path
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Content-Type", "application/json")
        if self.session_token:
            req.add_header("X-Metabase-Session", self.session_token)
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                raw = resp.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            body_txt = e.read().decode(errors="replace")[:2000]
            print(f"[ERROR API] {method} {path} -> HTTP {e.code}: {body_txt}", file=sys.stderr)
            return {"__error__": e.code, "__body__": body_txt}
        except Exception as e:
            print(f"[ERROR RED] {method} {path}: {e}", file=sys.stderr)
            return {"__error__": -1, "__body__": str(e)}

    def login(self, username, password):
        print(f"Iniciando sesión en Metabase ({self.base_url})...")
        resp = self._request("POST", "/api/session", {"username": username, "password": password})
        if "__error__" in resp:
            print("❌ Error de autenticación. Verifica que Metabase esté corriendo.")
            return False
        self.session_token = resp["id"]
        print("✅ Sesión iniciada con éxito.")
        return True

    def get(self, path): return self._request("GET", path)
    def post(self, path, body): return self._request("POST", path, body)
    def put(self, path, body): return self._request("PUT", path, body)

def read_sql_file(filename):
    path = os.path.join(SCRIPT_DIR, filename)
    if not os.path.exists(path):
        print(f"❌ Error: No se encontró el archivo SQL en {path}")
        sys.exit(1)
    with open(path, "r", encoding="utf-8") as f:
        return f.read()

def main():
    mb = MBClient(MB_URL)
    if not mb.login(MB_USER, MB_PASS):
        sys.exit(1)

    # 1. Resolver el Database ID buscando "AuditFlow TEST"
    dbs = mb.get("/api/database")
    dbs_list = dbs["data"] if isinstance(dbs, dict) and "data" in dbs else dbs
    db_id = None
    for db in dbs_list:
        if DB_NAME_TARGET.lower() in db["name"].lower():
            db_id = db["id"]
            print(f"🎯 Base de datos encontrada: '{db['name']}' (ID: {db_id})")
            break
    
    if not db_id:
        # Fallback a ID 2 o al primero disponible si no es el de default
        db_id = 2
        print(f"⚠️ Base de datos '{DB_NAME_TARGET}' no encontrada. Usando ID fallback: {db_id}")

    # 2. Definir especificaciones de visualización y metadatos de las Cards
    cards_spec = [
        {
            "name": "EBITDA Margin (Gauge)",
            "sql_file": "01_ebitda_margin.sql",
            "display": "gauge",
            "col": 0, "row": 0, "size_x": 4, "size_y": 5,
            "viz": {
                "gauge.segments": [
                    {"min": 0, "max": 5, "color": "#E53E3E", "label": "Crítico"},
                    {"min": 5, "max": 15, "color": "#D69E2E", "label": "Marginal"},
                    {"min": 15, "max": 100, "color": "#38A169", "label": "Rentable"}
                ],
                "gauge.target_value": 15.0
            }
        },
        {
            "name": "Sales vs COGS (Combo Chart)",
            "sql_file": "02_sales_vs_cogs.sql",
            "display": "line", # Metabase combo chart es visualmente line/bar con settings de serie
            "col": 8, "row": 0, "size_x": 8, "size_y": 5,
            "viz": {
                "graph.type": "bar",
                "graph.dimensions": ["Mes"],
                "graph.metrics": ["Ventas ($)", "COGS ($)", "COGS %"],
                "graph.series_settings": {
                    "COGS %": {
                        "display": "line",
                        "y_axis": "right",
                        "color": "#F59E0B"
                    },
                    "Ventas ($)": {
                        "color": "#1E3A8A"
                    },
                    "COGS ($)": {
                        "color": "#4B5563"
                    }
                }
            }
        },
        {
            "name": "Total Cash Skimming (Number)",
            "sql_file": "03_total_cash_skimming.sql",
            "display": "scalar",
            "col": 4, "row": 0, "size_x": 4, "size_y": 5,
            "viz": {
                "column_settings": {
                    "[\"name\",\"Total Cash Skimming ($)\"]": {
                        "number_style": "currency",
                        "currency_style": "symbol",
                        "currency": "ARS",
                        "decimals": 0
                    }
                }
            }
        },
        {
            "name": "Shrinkage Stacked (Bar Chart)",
            "sql_file": "04_shrinkage_stacked.sql",
            "display": "bar",
            "col": 0, "row": 5, "size_x": 8, "size_y": 6,
            "viz": {
                "graph.type": "bar",
                "graph.stack_display": "stacked",
                "graph.dimensions": ["Sucursal / Producto"],
                "graph.metrics": ["Unidades Vendidas", "Unidades Decomisadas", "Gap Sin Explicar"],
                "graph.series_settings": {
                    "Unidades Vendidas": {"color": "#48BB78"},
                    "Unidades Decomisadas": {"color": "#ECC94B"},
                    "Gap Sin Explicar": {"color": "#F56565"}
                }
            }
        },
        {
            "name": "Supplier Price Drift (Row Chart)",
            "sql_file": "05_supplier_price_drift.sql",
            "display": "row",
            "col": 8, "row": 5, "size_x": 8, "size_y": 6,
            "viz": {
                "graph.type": "row",
                "graph.dimensions": ["Proveedor"],
                "graph.metrics": ["Drift Promedio (%)"],
                "graph.series_settings": {
                    "Drift Promedio (%)": {"color": "#EF4444"}
                }
            }
        },
        {
            "name": "Risk Matrix (Table)",
            "sql_file": "06_risk_matrix.sql",
            "display": "table",
            "col": 0, "row": 11, "size_x": 16, "size_y": 7,
            "viz": {}
        }
    ]

    # Colección destino (None representa la raíz "Our Analytics")
    collection_id = None

    # Buscar si ya existe alguna colección o cargamos a la común
    collections = mb.get("/api/collection")
    coll_list = collections["data"] if isinstance(collections, dict) and "data" in collections else collections
    if isinstance(coll_list, list):
        for c in coll_list:
            cid = c.get("id")
            if isinstance(cid, int):
                collection_id = cid
                break
            elif isinstance(cid, str) and cid.isdigit():
                collection_id = int(cid)
                break

    # Crear/Actualizar las Cards
    print("\n--- PROVISIONANDO PREGUNTAS (CARDS) ---")
    all_cards = mb.get("/api/card")
    all_cards_list = all_cards if isinstance(all_cards, list) else []

    deployed_cards = []
    for spec in cards_spec:
        sql_query = read_sql_file(spec["sql_file"])
        
        # Generar UUIDs para template tags
        tags = {
            "fecha_inicio": {
                "id": str(uuid.uuid4())[:8], "name": "fecha_inicio",
                "display-name": "Fecha Inicio", "type": "date", "required": False
            },
            "fecha_fin": {
                "id": str(uuid.uuid4())[:8], "name": "fecha_fin",
                "display-name": "Fecha Fin", "type": "date", "required": False
            },
            "sucursal": {
                "id": str(uuid.uuid4())[:8], "name": "sucursal",
                "display-name": "Sucursal", "type": "text", "required": False
            },
            "modelo": {
                "id": str(uuid.uuid4())[:8], "name": "modelo",
                "display-name": "Modelo", "type": "text", "required": False
            }
        }

        body = {
            "name": spec["name"],
            "collection_id": collection_id,
            "display": spec["display"],
            "dataset_query": {
                "database": db_id,
                "type": "native",
                "native": {
                    "query": sql_query,
                    "template-tags": tags
                }
            },
            "visualization_settings": spec["viz"]
        }

        # Comprobar si ya existe una card con el mismo nombre para actualizarla
        existing = next((c for c in all_cards_list if c["name"] == spec["name"]), None)
        if existing:
            card_id = existing["id"]
            print(f"♻️ Actualizando Card: '{spec['name']}' (ID: {card_id})")
            res = mb.put(f"/api/card/{card_id}", body)
        else:
            print(f"✨ Creando Card: '{spec['name']}'")
            res = mb.post("/api/card", body)
            card_id = res.get("id")

        if not card_id or "__error__" in res:
            print(f"❌ Error al guardar la card: {res}")
            sys.exit(1)
        
        # Conservar el ID del tag para los mapeos
        deployed_cards.append({
            "card_id": card_id,
            "tags": tags,
            **spec
        })

    # 3. Crear/Actualizar Dashboard
    print("\n--- CREANDO DASHBOARD 'RTIC - Control de Mando CFO' ---")
    dashboards = mb.get("/api/dashboard")
    dashboards_list = dashboards if isinstance(dashboards, list) else []
    
    dash_name = "RTIC - Control de Mando CFO"
    existing_dash = next((d for d in dashboards_list if d["name"] == dash_name), None)

    # Definición de Filtros del Dashboard
    dash_params = [
        {"id": "f_inicio", "name": "Fecha Inicio", "slug": "fecha_inicio", "type": "date/single"},
        {"id": "f_fin", "name": "Fecha Fin", "slug": "fecha_fin", "type": "date/single"},
        {"id": "f_modelo", "name": "Modelo", "slug": "modelo", "type": "category"},
        {"id": "f_sucursal", "name": "Sucursal", "slug": "sucursal", "type": "category"}
    ]

    dash_body = {
        "name": dash_name,
        "description": "Tablero forense de control financiero, EBITDA y detección de fugas.",
        "collection_id": collection_id,
        "parameters": dash_params
    }

    if existing_dash:
        dash_id = existing_dash["id"]
        print(f"♻️ Dashboard existente encontrado (ID: {dash_id}). Actualizando parámetros...")
        mb.put(f"/api/dashboard/{dash_id}", dash_body)
    else:
        print(f"✨ Creando Dashboard nuevo...")
        res_dash = mb.post("/api/dashboard", dash_body)
        dash_id = res_dash.get("id")
        if not dash_id or "__error__" in res_dash:
            print(f"❌ Error al crear dashboard: {res_dash}")
            sys.exit(1)

    # 4. Mapear filtros y armar Layout del Dashboard
    print("\n--- ACOMODANDO CARDS Y MAPEANDO FILTROS ---")
    
    # Obtener el estado del dashboard para recuperar los IDs reales de los parámetros (generados por Metabase)
    fresh_dash = mb.get(f"/api/dashboard/{dash_id}")
    fresh_params = fresh_dash.get("parameters", [])
    param_by_slug = {p["slug"]: p["id"] for p in fresh_params if p.get("slug")}
    print(f"   Parámetros del Dashboard resueltos: {param_by_slug}")
    
    new_dashcards = []
    
    for i, spec in enumerate(deployed_cards):
        cid = spec["card_id"]
        
        # Mapeos específicos de este card
        mappings = []
        c_tags = spec["tags"]
        
        # Mapear Fecha Inicio
        if "fecha_inicio" in c_tags and "fecha_inicio" in param_by_slug:
            mappings.append({
                "parameter_id": param_by_slug["fecha_inicio"],
                "card_id": cid,
                "target": ["variable", ["template-tag", "fecha_inicio"]]
            })
        # Mapear Fecha Fin
        if "fecha_fin" in c_tags and "fecha_fin" in param_by_slug:
            mappings.append({
                "parameter_id": param_by_slug["fecha_fin"],
                "card_id": cid,
                "target": ["variable", ["template-tag", "fecha_fin"]]
            })
        # Mapear Modelo
        if "modelo" in c_tags and "modelo" in param_by_slug:
            mappings.append({
                "parameter_id": param_by_slug["modelo"],
                "card_id": cid,
                "target": ["variable", ["template-tag", "modelo"]]
            })
        # Mapear Sucursal
        if "sucursal" in c_tags and "sucursal" in param_by_slug:
            mappings.append({
                "parameter_id": param_by_slug["sucursal"],
                "card_id": cid,
                "target": ["variable", ["template-tag", "sucursal"]]
            })

        dashcard_item = {
            "id": -100 - i,  # ID temporal
            "card_id": cid,
            "col": spec["col"],
            "row": spec["row"],
            "size_x": spec["size_x"],
            "size_y": spec["size_y"],
            "parameter_mappings": mappings,
            "visualization_settings": spec["viz"]
        }
        new_dashcards.append(dashcard_item)

    # Actualizar las cards del Dashboard usando el endpoint de cards dedicado
    final_payload = {
        "cards": new_dashcards
    }

    res_final = mb.put(f"/api/dashboard/{dash_id}/cards", final_payload)
    if "__error__" in res_final:
        print(f"❌ Error al asociar cards al dashboard: {res_final}")
        sys.exit(1)

    print("\n" + "="*60)
    print("🎉 DESPLIEGUE DEL DASHBOARD COMPLETADO CON ÉXITO")
    print(f"🔗 URL del Dashboard: {MB_URL}/dashboard/{dash_id}")
    print("="*60)

if __name__ == "__main__":
    main()
