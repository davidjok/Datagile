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

res = requests.get(f"{METABASE_URL}/api/card/239", headers=headers, timeout=15)
if res.status_code == 200:
    c = res.json()
    print(f"Name: {c.get('name')}")
    print("Dataset Query:")
    print(json.dumps(c.get("dataset_query"), indent=2))
else:
    print(f"Error: {res.status_code}")
