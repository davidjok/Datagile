import requests
import json
import sys

METABASE_URL="http://127.0.0.1:3002"
headers = {"Content-Type": "application/json"}
token = requests.post(f"{METABASE_URL}/api/session", json={"username": "david@agilearning.net", "password": "BCNArg1990"}).json()["id"]
headers["X-Metabase-Session"] = token

dash = requests.get(f"{METABASE_URL}/api/dashboard/78", headers=headers).json()

print("--- PUNTO 1: parameter_mappings de la tarjeta 235 ---")
for dc in dash.get("dashcards", []):
    if dc.get("card_id") == 235:
        print(json.dumps(dc.get("parameter_mappings", []), indent=2))
        break

print("\n--- PUNTO 2: Definición completa de parámetros de fecha a nivel dashboard ---")
date_params = []
for p in dash.get("parameters", []):
    if p.get("type", "").startswith("date") or "fecha" in p.get("slug", "").lower() or "mes" in p.get("slug", "").lower():
        date_params.append(p)
        print(json.dumps(p, indent=2))

print("\n--- PUNTO 3: Comparación de parameter_id ---")
dashcard_mappings = [dc.get("parameter_mappings", []) for dc in dash.get("dashcards", []) if dc.get("card_id") == 235][0]
mapping_ids = [m.get("parameter_id") for m in dashcard_mappings if "fecha" in m.get("target", [])[-1][-1] or "mes" in m.get("target", [])[-1][-1]]
param_ids = [p.get("id") for p in date_params]
print(f"IDs en el mapping de la tarjeta 235 relacionados con fecha/mes: {mapping_ids}")
print(f"IDs de los parámetros de fecha del dashboard: {param_ids}")
for mid in mapping_ids:
    if mid in param_ids:
        print(f"MATCH: {mid}")
    else:
        print(f"MISMATCH: {mid} (está en la tarjeta pero no en los parámetros del dashboard!)")

print("\n--- PUNTO 4: bi_kpis_diarios en Metabase ---")
tables = requests.get(f"{METABASE_URL}/api/table", headers=headers).json()
bi_table = next((t for t in tables if t["name"] == "bi_kpis_diarios"), None)
if bi_table:
    fields = requests.get(f"{METABASE_URL}/api/table/{bi_table['id']}/query_metadata", headers=headers).json().get("fields", [])
    print(f"En Metabase: id={bi_table['id']}, db_id={bi_table['db_id']}, schema={bi_table['schema']}, name={bi_table['name']}, type={bi_table.get('entity_type')}")
    print(f"Cantidad de campos poblados en Metabase: {len(fields)}")
else:
    print("No se encontró bi_kpis_diarios en Metabase.")

print("\n--- PUNTO 5: Múltiples parámetros de fecha ---")
print(f"Cantidad de parámetros de fecha/mes: {len(date_params)}")
for p in date_params:
    print(f" - {p.get('name')} (Slug: {p.get('slug')}, ID: {p.get('id')})")

