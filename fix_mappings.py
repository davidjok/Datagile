import requests
import json

METABASE_URL="http://127.0.0.1:3002"
headers = {"Content-Type": "application/json"}
res = requests.post(f"{METABASE_URL}/api/session", json={"username": "david@agilearning.net", "password": "BCNArg1990"})
token = res.json()["id"]
headers["X-Metabase-Session"] = token

dash = requests.get(f"{METABASE_URL}/api/dashboard/78", headers=headers).json()
params = dash.get("parameters", [])
tabs = dash.get("tabs", [])
dashcards = dash.get("dashcards", [])

param_mes_id = None
param_fecha_filtro_id = "filter-fecha-filtro-new"
param_sucursal_id = "filter-sucursal-id"

for p in params:
    slug = p.get("slug")
    if slug == "mes":
        param_mes_id = p.get("id")
    if slug == "fecha_filtro":
        param_fecha_filtro_id = p.get("id")
    if slug == "sucursal":
        param_sucursal_id = p.get("id")

for dc in dashcards:
    card_id = dc.get("card_id")
    if not card_id:
        continue
    
    # Get the updated tags
    card = requests.get(f"{METABASE_URL}/api/card/{card_id}", headers=headers).json()
    tags = card.get("dataset_query", {}).get("stages", [{}])[0].get("template-tags", {})
    
    mappings = []
    # Keep existing mappings that are not mes/fecha_filtro/sucursal
    for m in dc.get("parameter_mappings", []):
        param_id = m.get("parameter_id")
        if param_id not in [param_mes_id, param_fecha_filtro_id, param_sucursal_id]:
            mappings.append(m)
            
    # Add fecha_filtro mapping if tag exists
    if "fecha_filtro" in tags:
        mappings.append({
            "parameter_id": param_fecha_filtro_id,
            "card_id": card_id,
            "target": ["dimension", ["template-tag", "fecha_filtro"]]
        })
        
    # Add sucursal mapping if tag exists
    if "sucursal" in tags:
        mappings.append({
            "parameter_id": param_sucursal_id,
            "card_id": card_id,
            "target": ["dimension", ["template-tag", "sucursal"]]
        })
        
    dc["parameter_mappings"] = mappings

res_dash = requests.put(f"{METABASE_URL}/api/dashboard/78", headers=headers, json={"tabs": tabs, "dashcards": dashcards})
if res_dash.status_code == 200:
    print("✅ Dashboard 78 mappings updated successfully!")
else:
    print(f"❌ Failed to update Dashboard mappings: {res_dash.text}")

