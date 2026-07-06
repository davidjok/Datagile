import requests
import json
METABASE_URL="http://127.0.0.1:3002"
headers = {"Content-Type": "application/json"}
res = requests.post(f"{METABASE_URL}/api/session", json={"username": "david@agilearning.net", "password": "BCNArg1990"})
token = res.json()["id"]
headers["X-Metabase-Session"] = token

tables = requests.get(f"{METABASE_URL}/api/table", headers=headers).json()
for t in tables:
    if t.get("name") in ["ventas", "gastos", "bi_kpis_diarios"]:
        print(f"Table: {t['name']} (ID: {t['id']})")
        fields = requests.get(f"{METABASE_URL}/api/table/{t['id']}/query_metadata", headers=headers).json().get("fields", [])
        for f in fields:
            if f["name"] in ["fecha", "sucursal"]:
                print(f"  Field {f['name']}: {f['id']}")
