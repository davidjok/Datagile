import requests
import json

METABASE_URL="http://127.0.0.1:3002"
headers = {"Content-Type": "application/json"}
token = requests.post(f"{METABASE_URL}/api/session", json={"username": "david@agilearning.net", "password": "BCNArg1990"}).json()["id"]
headers["X-Metabase-Session"] = token

# Get card 235
card = requests.get(f"{METABASE_URL}/api/card/235", headers=headers).json()
print("=== SQL Original ===")
print(card["dataset_query"]["stages"][0]["native"])

# Find bi_kpis_diarios table id
tables = requests.get(f"{METABASE_URL}/api/table", headers=headers).json()
target_table_id = None
for t in tables:
    if t["name"] == "bi_kpis_diarios":
        target_table_id = t["id"]
        break

if not target_table_id:
    print("Table bi_kpis_diarios not found!")
else:
    fields = requests.get(f"{METABASE_URL}/api/table/{target_table_id}/query_metadata", headers=headers).json().get("fields", [])
    for f in fields:
        if f["name"] == "fecha":
            print(f"=== Field ID found ===")
            print(f"Table: bi_kpis_diarios, Field: fecha, Field ID: {f['id']}")
