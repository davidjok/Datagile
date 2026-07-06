import os
import requests
import json

METABASE_URL = os.environ.get("METABASE_URL")
USERNAME = os.environ.get("METABASE_USER")
PASSWORD = os.environ.get("METABASE_PASS")

res = requests.post(f"{METABASE_URL}/api/session", json={"username": USERNAME, "password": PASSWORD})
token = res.json().get("id")

headers = {"X-Metabase-Session": token}

dash = requests.get(f"{METABASE_URL}/api/dashboard/78", headers=headers).json()

cards = []
for dc in dash.get("dashcards", []):
    if dc.get("card"):
        card = dc["card"]
        cards.append({
            "id": card["id"],
            "name": card["name"],
            "dataset_query": card.get("dataset_query"),
            "parameter_mappings": dc.get("parameter_mappings")
        })

print(json.dumps({"dashboard_parameters": dash.get("parameters"), "cards": cards}, indent=2))
