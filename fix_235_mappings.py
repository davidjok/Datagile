import requests
import json
import sys

METABASE_URL="http://127.0.0.1:3002"
headers = {"Content-Type": "application/json"}
token = requests.post(f"{METABASE_URL}/api/session", json={"username": "david@agilearning.net", "password": "BCNArg1990"}).json()["id"]
headers["X-Metabase-Session"] = token

card_id = 235

# 1. Traer dashcard
dash = requests.get(f"{METABASE_URL}/api/dashboard/78", headers=headers).json()
dashcard = next((dc for dc in dash.get("dashcards", []) if dc.get("card_id") == card_id), None)

# Traer tarjeta
card = requests.get(f"{METABASE_URL}/api/card/{card_id}", headers=headers).json()
tags = card["dataset_query"]["stages"][0]["template-tags"]

# 2. ELIMINAR mappings huerfanos
new_mappings = []
for m in dashcard.get("parameter_mappings", []):
    target = m.get("target", [])
    if len(target) >= 2 and target[1][0] == "template-tag":
        tag_name = target[1][1]
        if tag_name in tags:
            new_mappings.append(m)
    else:
        new_mappings.append(m)

# Update dash object locally
for i, dc in enumerate(dash["dashcards"]):
    if dc.get("card_id") == card_id:
        dash["dashcards"][i]["parameter_mappings"] = new_mappings

# Guardar cambios
update_dash_res = requests.put(f"{METABASE_URL}/api/dashboard/78", headers=headers, json=dash)
print("\n--- PUT API DASHBOARD RESPONSE ---")
print(f"Status: {update_dash_res.status_code}")
if update_dash_res.status_code != 200:
    print(update_dash_res.text)
else:
    print(json.dumps(update_dash_res.json(), indent=2)[:500] + "... (truncado)")
