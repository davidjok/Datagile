import requests
import json
import re

METABASE_URL="http://127.0.0.1:3002"
headers = {"Content-Type": "application/json"}
res = requests.post(f"{METABASE_URL}/api/session", json={"username": "david@agilearning.net", "password": "BCNArg1990"})
token = res.json()["id"]
headers["X-Metabase-Session"] = token

# IDs
FIELD_VENTAS_FECHA = 1802
FIELD_GASTOS_FECHA = 606

dash = requests.get(f"{METABASE_URL}/api/dashboard/78", headers=headers).json()
dashcards = dash.get("dashcards", [])

# Regex patterns to find bad month filters
mes_pattern = re.compile(r'\[\[AND DATE_TRUNC\(\'month\',[^=]+=\s*DATE_TRUNC\(\'month\', \{\{mes\}\}(?:::date)?\)\s*\]\]', re.IGNORECASE)

print("Starting migration of Dashboard 78 filters...")

# Track audit info for sucursal
audit_sucursal_missing = []
audit_sucursal_fixed = []

for dc in dashcards:
    card_id = dc.get("card_id")
    if not card_id:
        continue
    
    card = requests.get(f"{METABASE_URL}/api/card/{card_id}", headers=headers).json()
    query = card.get("dataset_query", {})
    if "stages" not in query:
        continue
    
    native = query["stages"][0].get("native", "")
    tags = query["stages"][0].get("template-tags", {})
    card_name = card.get("name", "")
    
    changed = False
    
    # 1. Apply native field filter for month
    if mes_pattern.search(native) or "{{mes}}" in native:
        native = mes_pattern.sub('[[AND {{fecha_filtro}}]]', native)
        # If it was somewhere else just replace it
        native = native.replace('[[AND DATE_TRUNC(\'month\', fecha) = DATE_TRUNC(\'month\', {{mes}}::date)]]', '[[AND {{fecha_filtro}}]]')
        native = native.replace('[[AND DATE_TRUNC(\'month\', k.fecha) = DATE_TRUNC(\'month\', {{mes}}::date)]]', '[[AND {{fecha_filtro}}]]')
        native = native.replace('[[AND DATE_TRUNC(\'month\', fecha::date) = DATE_TRUNC(\'month\', {{mes}}::date)]]', '[[AND {{fecha_filtro}}]]')
        
        # Decide which field to map to
        field_id = FIELD_GASTOS_FECHA if "v_gastos" in native or "bi_gastos" in native else FIELD_VENTAS_FECHA
        
        if "mes" in tags:
            del tags["mes"]
            
        tags["fecha_filtro"] = {
            "type": "dimension",
            "name": "fecha_filtro",
            "display-name": "Filtro Mensual Nativo",
            "dimension": ["field", field_id, None],
            "widget-type": "date/month-year"
        }
        changed = True
        print(f"✅ Card {card_id} ({card_name}): Migrated {{mes}} to {{fecha_filtro}} (Field {field_id})")
        
    # 2. Audit & Fix Sucursal
    if "{{sucursal}}" not in native and "sucursal_filtro" not in native:
        audit_sucursal_missing.append(f"{card_id} - {card_name}")
        # Let's add it intelligently before GROUP BY, or at the end of WHERE
        if "GROUP BY" in native:
            native = native.replace("GROUP BY", "  [[AND sucursal = {{sucursal}}]]\nGROUP BY", 1)
        elif "ORDER BY" in native:
            native = native.replace("ORDER BY", "  [[AND sucursal = {{sucursal}}]]\nORDER BY", 1)
        else:
            native += "\n  [[AND sucursal = {{sucursal}}]]"
        
        tags["sucursal"] = {
            "type": "text",
            "name": "sucursal",
            "display-name": "Sucursal",
            "widget-type": "category"
        }
        changed = True
        audit_sucursal_fixed.append(f"{card_id} - {card_name}")
    elif "{{sucursal}}" in native and "sucursal" not in tags:
        tags["sucursal"] = {
            "type": "text",
            "name": "sucursal",
            "display-name": "Sucursal",
            "widget-type": "category"
        }
        changed = True

    if changed:
        query["stages"][0]["native"] = native
        query["stages"][0]["template-tags"] = tags
        res_put = requests.put(f"{METABASE_URL}/api/card/{card_id}", headers=headers, json={"dataset_query": query})
        if res_put.status_code != 200:
            print(f"❌ Failed to save Card {card_id}: {res_put.text}")

print("\n--- AUDIT SUCURSAL ---")
print("Cards that were MISSING sucursal filter:", audit_sucursal_missing)
print("Cards that were FIXED to add sucursal filter:", audit_sucursal_fixed)

# Now fix Dashboard parameters and mappings
print("\nFixing Dashboard 78 parameters and mappings...")
dash = requests.get(f"{METABASE_URL}/api/dashboard/78", headers=headers).json()
params = dash.get("parameters", [])

# Remove old mes, ensure fecha_filtro
new_params = []
param_mes_id = None
param_fecha_filtro_id = "filter-fecha-filtro-new"
param_sucursal_id = "filter-sucursal-id"

for p in params:
    slug = p.get("slug")
    if slug == "mes":
        param_mes_id = p.get("id")
        continue # Remove it
    if slug == "fecha_filtro":
        param_fecha_filtro_id = p.get("id")
    if slug == "sucursal":
        param_sucursal_id = p.get("id")
    new_params.append(p)

if not any(p.get("slug") == "fecha_filtro" for p in new_params):
    new_params.append({
        "id": param_fecha_filtro_id,
        "name": "Mes",
        "slug": "fecha_filtro",
        "type": "date/month-year",
        "default": None
    })

if not any(p.get("slug") == "sucursal" for p in new_params):
    new_params.append({
        "id": param_sucursal_id,
        "name": "Sucursal",
        "slug": "sucursal",
        "type": "category",
        "values_query_type": "list",
        "default": None
    })

# Now update mappings for all cards
for dc in dash.get("dashcards", []):
    card_id = dc.get("card_id")
    if not card_id:
        continue
    
    # Get the updated tags
    card = requests.get(f"{METABASE_URL}/api/card/{card_id}", headers=headers).json()
    tags = card.get("dataset_query", {}).get("stages", [{}])[0].get("template-tags", {})
    
    mappings = []
    # Keep existing mappings that are not mes/fecha_filtro/sucursal
    for m in dc.get("parameter_mappings", []):
        param_id = m.get("parameter_id")
        if param_id not in [param_mes_id, param_fecha_filtro_id, param_sucursal_id]:
            mappings.append(m)
            
    # Add fecha_filtro mapping if tag exists
    if "fecha_filtro" in tags:
        mappings.append({
            "parameter_id": param_fecha_filtro_id,
            "card_id": card_id,
            "target": ["dimension", ["template-tag", "fecha_filtro"]]
        })
        
    # Add sucursal mapping if tag exists
    if "sucursal" in tags:
        mappings.append({
            "parameter_id": param_sucursal_id,
            "card_id": card_id,
            "target": ["dimension", ["template-tag", "sucursal"]]
        })
        
    dc["parameter_mappings"] = mappings

res_dash = requests.put(f"{METABASE_URL}/api/dashboard/78", headers=headers, json={"parameters": new_params, "dashcards": dash.get("dashcards")})
if res_dash.status_code == 200:
    print("✅ Dashboard 78 updated successfully!")
else:
    print(f"❌ Failed to update Dashboard: {res_dash.text}")

