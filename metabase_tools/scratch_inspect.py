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
if auth_res.status_code != 200:
    print(f"Auth failed: {auth_res.status_code}")
    print(auth_res.text)
    exit(1)

token = auth_res.json()["id"]
headers = {"X-Metabase-Session": token, "Content-Type": "application/json"}

# Fetch Dashboard 78
dash_res = requests.get(
    f"{METABASE_URL}/api/dashboard/78",
    headers=headers,
    timeout=15
)
if dash_res.status_code != 200:
    print(f"Failed to fetch dashboard: {dash_res.status_code}")
    print(dash_res.text)
    exit(1)

dash = dash_res.json()
print(f"Dashboard Name: {dash.get('name')}")
print("Parameters:")
for p in dash.get("parameters", []):
    print(f"  - ID: {p['id']}, Slug: {p['slug']}, Name: {p['name']}, Type: {p['type']}")

print("\nDashcards:")
for dc in dash.get("dashcards", []):
    card = dc.get("card", {})
    card_id = dc.get("card_id")
    name = card.get("name")
    print(f"  - Card ID: {card_id}, Name: {name}, Position: (row={dc.get('row')}, col={dc.get('col')}, sizeX={dc.get('size_x')}, sizeY={dc.get('size_y')})")
    click_behavior = dc.get("visualization_settings", {}).get("click_behavior")
    if click_behavior:
        print(f"    Click Behavior: {json.dumps(click_behavior, indent=4)}")
