import requests
import json
METABASE_URL="http://127.0.0.1:3002"
headers = {"Content-Type": "application/json"}
res = requests.post(f"{METABASE_URL}/api/session", json={"username": "david@agilearning.net", "password": "BCNArg1990"})
token = res.json()["id"]
headers["X-Metabase-Session"] = token

dash = requests.get(f"{METABASE_URL}/api/dashboard/78", headers=headers).json()
for dc in dash.get("dashcards", []):
    card_id = dc.get("card_id")
    if card_id:
        card = requests.get(f"{METABASE_URL}/api/card/{card_id}", headers=headers).json()
        query = card.get("dataset_query", {}).get("native", {}).get("query", "")
        if "DATE_TRUNC" in query or "{{mes}}" in query or "fecha_filtro" in query:
            print(f"--- Card {card_id}: {card.get('name')} ---")
            print(query)
            print("\n")
