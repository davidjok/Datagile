import requests
import json

METABASE_URL="http://127.0.0.1:3002"
headers = {"Content-Type": "application/json"}
token = requests.post(f"{METABASE_URL}/api/session", json={"username": "david@agilearning.net", "password": "BCNArg1990"}).json()["id"]
headers["X-Metabase-Session"] = token

# 1. Card 235 tags
card = requests.get(f"{METABASE_URL}/api/card/235", headers=headers).json()
print("=== TAGS EN LA TARJETA 235 ===")
try:
    tags = card["dataset_query"]["native"]["template-tags"]
    for k, v in tags.items():
        print(f"Tag: {k}, type: {v.get('type')}, widget: {v.get('widget-type')}, dimension: {v.get('dimension')}")
except Exception as e:
    print(f"Error reading tags: {e}")

# 2. Dashboard 78 parameters and mapping
dash = requests.get(f"{METABASE_URL}/api/dashboard/78", headers=headers).json()
print("\n=== PARAMETROS DEL DASHBOARD ===")
for p in dash.get("parameters", []):
    print(f"Param: {p['name']} (ID: {p['id']}), type: {p['type']}")

print("\n=== MAPPINGS PARA LA TARJETA 235 EN DASHBOARD 78 ===")
for dcard in dash.get("dashcards", []):
    if dcard.get("card", {}).get("id") == 235:
        mappings = dcard.get("parameter_mappings", [])
        for m in mappings:
            print(json.dumps(m, indent=2))
