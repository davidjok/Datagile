import requests
import json

METABASE_URL="http://127.0.0.1:3002"
headers = {"Content-Type": "application/json"}
res = requests.post(f"{METABASE_URL}/api/session", json={"username": "david@agilearning.net", "password": "BCNArg1990"})
token = res.json()["id"]
headers["X-Metabase-Session"] = token

dash = requests.get(f"{METABASE_URL}/api/dashboard/78", headers=headers).json()
params = dash.get("parameters", [])

new_params = []
param_mes_id = None
param_fecha_filtro_id = "filter-fecha-filtro-new"
param_sucursal_id = "filter-sucursal-id"

for p in params:
    slug = p.get("slug")
    if slug == "mes":
        param_mes_id = p.get("id")
        continue # Remove it
    if slug == "fecha_filtro":
        param_fecha_filtro_id = p.get("id")
    if slug == "sucursal":
        param_sucursal_id = p.get("id")
    new_params.append(p)

if not any(p.get("slug") == "fecha_filtro" for p in new_params):
    new_params.append({
        "id": param_fecha_filtro_id,
        "name": "Mes",
        "slug": "fecha_filtro",
        "type": "date/month-year",
        "default": None
    })

if not any(p.get("slug") == "sucursal" for p in new_params):
    new_params.append({
        "id": param_sucursal_id,
        "name": "Sucursal",
        "slug": "sucursal",
        "type": "category",
        "values_query_type": "list",
        "default": None
    })

# Only send parameters!
res_dash = requests.put(f"{METABASE_URL}/api/dashboard/78", headers=headers, json={"parameters": new_params})
if res_dash.status_code == 200:
    print("✅ Dashboard 78 parameters updated successfully!")
else:
    print(f"❌ Failed to update Dashboard parameters: {res_dash.text}")

