import requests
import json
METABASE_URL="http://127.0.0.1:3002"
headers = {"Content-Type": "application/json"}
res = requests.post(f"{METABASE_URL}/api/session", json={"username": "david@agilearning.net", "password": "BCNArg1990"})
token = res.json()["id"]
headers["X-Metabase-Session"] = token

res_sync = requests.post(f"{METABASE_URL}/api/database/2/sync_schema", headers=headers)
if res_sync.status_code == 200:
    print("Schema synced successfully")
else:
    print(f"Failed to sync schema: {res_sync.text}")

res_scan = requests.post(f"{METABASE_URL}/api/database/2/rescan_values", headers=headers)
if res_scan.status_code == 200:
    print("Values rescanned successfully")
else:
    print(f"Failed to rescan values: {res_scan.text}")
