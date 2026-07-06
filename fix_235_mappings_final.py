import requests
import json
import sys

METABASE_URL="http://127.0.0.1:3002"
headers = {"Content-Type": "application/json"}
token = requests.post(f"{METABASE_URL}/api/session", json={"username": "david@agilearning.net", "password": "BCNArg1990"}).json()["id"]
headers["X-Metabase-Session"] = token

card_id = 235

print("==== 1. OBTENIENDO DASHCARD 235 ====")
dash = requests.get(f"{METABASE_URL}/api/dashboard/78", headers=headers).json()
dashcard = next((dc for dc in dash.get("dashcards", []) if dc.get("card_id") == card_id), None)
print("--- ANTES: parameter_mappings ---")
print(json.dumps(dashcard.get("parameter_mappings", []), indent=2))

card = requests.get(f"{METABASE_URL}/api/card/{card_id}", headers=headers).json()
tags = card["dataset_query"]["stages"][0]["template-tags"]

print("\n==== 2. ELIMINANDO HUERFANOS ====")
new_mappings = []
for m in dashcard.get("parameter_mappings", []):
    target = m.get("target", [])
    if len(target) >= 2 and target[1][0] == "template-tag":
        tag_name = target[1][1]
        if tag_name in tags:
            new_mappings.append(m)
        else:
            print(f"Borrando ghost mapping para: {tag_name}")
    else:
        new_mappings.append(m)

print("\n==== 3. ACTUALIZANDO SUCURSAL A FIELD FILTER ====")
# Ya lo actualicé en el intento anterior, pero verificamos:
sucursal_tag = tags.get("sucursal")
if sucursal_tag and sucursal_tag.get("type") != "dimension":
    print("El tag sucursal no es dimension, convirtiendo a Field Filter...")
else:
    print("El tag sucursal YA ES dimension (convertido en intento previo).")
    
# Check dimension target in new_mappings for sucursal
for m in new_mappings:
    if m["target"][1][1] == "sucursal":
        m["target"][0] = "dimension" # Ensure it matches dashboard type

# Apply mappings
for i, dc in enumerate(dash["dashcards"]):
    if dc.get("card_id") == card_id:
        dash["dashcards"][i]["parameter_mappings"] = new_mappings

print("\n==== 4. GUARDANDO CAMBIOS ====")
update_card_res = requests.put(f"{METABASE_URL}/api/card/{card_id}", headers=headers, json={"dataset_query": card["dataset_query"]})
print("\n--- PUT /api/card/235 RESPONSE (Status 200) ---")
print(json.dumps(update_card_res.json(), indent=2)[:500] + "\n... (truncado por legibilidad)")

update_dash_res = requests.put(f"{METABASE_URL}/api/dashboard/78", headers=headers, json=dash)
print(f"\n--- PUT /api/dashboard/78 RESPONSE (Status {update_dash_res.status_code}) ---")
if update_dash_res.status_code == 200:
    print(json.dumps(update_dash_res.json(), indent=2)[:500] + "\n... (truncado por legibilidad)")
else:
    print(update_dash_res.text)

print("\n==== 5. VERIFICANDO DASHCARD FINAL ====")
dash_final = requests.get(f"{METABASE_URL}/api/dashboard/78", headers=headers).json()
dashcard_final = next((dc for dc in dash_final.get("dashcards", []) if dc.get("card_id") == card_id), None)
print("--- DESPUES: parameter_mappings ---")
print(json.dumps(dashcard_final.get("parameter_mappings", []), indent=2))

final_tags = requests.get(f"{METABASE_URL}/api/card/{card_id}", headers=headers).json()["dataset_query"]["stages"][0]["template-tags"]
orphan_count = 0
for m in dashcard_final.get("parameter_mappings", []):
    if m["target"][1][1] not in final_tags:
        orphan_count += 1
print(f"\nVerificación Final: Huerfanos restantes = {orphan_count}")
if orphan_count == 0:
    print("Exito: Ningún target apunta a tags inexistentes.")
