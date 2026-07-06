import requests
import json
import sys

METABASE_URL="http://127.0.0.1:3002"
headers = {"Content-Type": "application/json"}
token = requests.post(f"{METABASE_URL}/api/session", json={"username": "david@agilearning.net", "password": "BCNArg1990"}).json()["id"]
headers["X-Metabase-Session"] = token

dash = requests.get(f"{METABASE_URL}/api/dashboard/78", headers=headers).json()
for dc in dash["dashcards"]:
    if dc["card_id"] == 235:
        print(f"dashcard 235 keys: {list(dc.keys())}")
        print(f"dashboard_tab_id: {dc.get('dashboard_tab_id')}")

# Try PUT dashboard directly (not /cards)
update_dash_res = requests.put(f"{METABASE_URL}/api/dashboard/78", headers=headers, json={"dashcards": dash["dashcards"]})
print(f"Status PUT dashboard: {update_dash_res.status_code}")
