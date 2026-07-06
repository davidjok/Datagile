import requests
import sys

METABASE_URL="http://127.0.0.1:3002"
headers = {"Content-Type": "application/json"}
token = requests.post(f"{METABASE_URL}/api/session", json={"username": "david@agilearning.net", "password": "BCNArg1990"}).json()["id"]
headers["X-Metabase-Session"] = token

card_id = 235

params_suc = {
    "parameters": [
        {"id": "test-suc2", "type": "category", "target": ["variable", ["template-tag", "sucursal"]], "value": "Agnello"}
    ]
}
res_suc = requests.post(f"{METABASE_URL}/api/card/{card_id}/query", headers=headers, json=params_suc).json()
if "error" in res_suc:
    print("Error:", res_suc["error"])
else:
    total_suc = sum(row[2] for row in res_suc["data"]["rows"])
    print(f"Total con Agnello (variable): {total_suc}")
    
