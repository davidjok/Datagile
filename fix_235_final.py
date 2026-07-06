import requests

METABASE_URL="http://127.0.0.1:3002"
headers = {"Content-Type": "application/json"}
token = requests.post(f"{METABASE_URL}/api/session", json={"username": "david@agilearning.net", "password": "BCNArg1990"}).json()["id"]
headers["X-Metabase-Session"] = token

card_id = 235

res_no = requests.post(f"{METABASE_URL}/api/card/{card_id}/query", headers=headers).json()
tot_no = sum(r[2] for r in res_no["data"]["rows"])

params_fecha = {"parameters": [{"id": "t1", "type": "date/month-year", "target": ["dimension", ["template-tag", "fecha_filtro"]], "value": "2026-06"}]}
res_fecha = requests.post(f"{METABASE_URL}/api/card/{card_id}/query", headers=headers, json=params_fecha).json()
tot_fech = sum(r[2] for r in res_fecha["data"]["rows"])

params_suc = {"parameters": [{"id": "t2", "type": "category", "target": ["variable", ["template-tag", "sucursal"]], "value": "Agnello"}]}
res_suc = requests.post(f"{METABASE_URL}/api/card/{card_id}/query", headers=headers, json=params_suc).json()
tot_suc = sum(r[2] for r in res_suc["data"]["rows"])

print(f"Sin filtros: {tot_no:,.2f} ARS en {len(res_no['data']['rows'])} filas")
print(f"Con Junio 2026: {tot_fech:,.2f} ARS en {len(res_fecha['data']['rows'])} filas")
print(f"Con Sucursal Agnello: {tot_suc:,.2f} ARS en {len(res_suc['data']['rows'])} filas")
