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

for card_id in [237, 245, 246]:
    res = requests.get(f"{METABASE_URL}/api/card/{card_id}", headers=headers, timeout=15)
    if res.status_code == 200:
        c = res.json()
        print(f"\n================ CARD #{card_id}: {c.get('name')} ================")
        print("Dataset Query:")
        print(json.dumps(c.get("dataset_query"), indent=2))
        print("Result Metadata / Columns:")
        for col in c.get("result_metadata", [])[:10]:
            print(f"  - {col.get('name')} ({col.get('display_name')}): {col.get('base_type')}")
    else:
        print(f"Failed to fetch card #{card_id}: {res.status_code}")
