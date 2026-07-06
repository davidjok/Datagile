import os
import requests
import json
from dotenv import load_dotenv

load_dotenv()

METABASE_URL = os.getenv("METABASE_URL", "http://localhost:3000").rstrip("/")
USERNAME     = os.getenv("METABASE_USER", "david@datalive.com")
PASSWORD     = os.getenv("METABASE_PASS", "DatalivePassword2026!")

# Auth
auth_res = requests.post(
    f"{METABASE_URL}/api/session",
    json={"username": USERNAME, "password": PASSWORD},
    timeout=15
)
token = auth_res.json()["id"]
headers = {"X-Metabase-Session": token, "Content-Type": "application/json"}

res = requests.get(f"{METABASE_URL}/api/dashboard/78", headers=headers, timeout=15)
dash = res.json()

for dc in dash.get("dashcards", []):
    card = dc.get("card", {})
    card_id = dc.get("card_id")
    name = card.get("name")
    print(f"\n================ Card #{card_id}: {name} ================")
    print("Parameter Mappings:")
    print(json.dumps(dc.get("parameter_mappings"), indent=2))
