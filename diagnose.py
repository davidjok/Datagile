import requests
import json
import re
import sys

METABASE_URL="http://127.0.0.1:3002"
headers = {"Content-Type": "application/json"}
res = requests.post(f"{METABASE_URL}/api/session", json={"username": "david@agilearning.net", "password": "BCNArg1990"})
if res.status_code != 200:
    print("Auth failed")
    sys.exit(1)
token = res.json()["id"]
headers["X-Metabase-Session"] = token

dash = requests.get(f"{METABASE_URL}/api/dashboard/78", headers=headers).json()
dashcards = dash.get("dashcards", [])

# Fetch all fields to map field_id to table_name.field_name
fields_map = {}
tables = requests.get(f"{METABASE_URL}/api/table", headers=headers).json()
for t in tables:
    try:
        t_id = t["id"]
        t_name = t["name"]
        fields = requests.get(f"{METABASE_URL}/api/table/{t_id}/query_metadata", headers=headers).json().get("fields", [])
        for f in fields:
            fields_map[f["id"]] = f"{t_name}.{f['name']}"
    except Exception:
        pass

print("| ID | Nombre Tarjeta | Tabla/Vista (FROM) | `fecha_filtro` (Field Filter) | Mapeo Dashboard (Fecha) | `sucursal` (Filter) | Mapeo (Sucursal) | Alias/Bug `sucursal` | Diagnóstico |")
print("|---|---|---|---|---|---|---|---|---|")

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
    name = card.get("name", "")
    
    # 2. Extract FROM table
    from_match = re.search(r'FROM\s+([a-zA-Z0-9_.]+)', native, re.IGNORECASE)
    from_table = from_match.group(1) if from_match else "Desconocida"
    from_table = from_table.replace("public.", "")
    
    # 3. Check fecha_filtro
    fecha_tag = tags.get("fecha_filtro", {})
    fecha_status = "No declarada"
    fecha_target_table = None
    if fecha_tag:
        if fecha_tag.get("type") == "dimension":
            dim = fecha_tag.get("dimension", [])
            if len(dim) >= 2 and dim[0] == "field":
                field_id = dim[1]
                # Handle {"lib/uuid": ...} or direct ID
                if isinstance(field_id, list) or isinstance(field_id, dict):
                    if len(dim) >= 3:
                        field_id = dim[2]
                
                target_str = fields_map.get(field_id, f"ID:{field_id}")
                fecha_target_table = target_str.split('.')[0] if '.' in target_str else target_str
                fecha_status = f"Sí ({target_str}, {fecha_tag.get('widget-type')})"
            else:
                fecha_status = "Mal configurada (no es field)"
        else:
            fecha_status = f"Mal tipo ({fecha_tag.get('type')})"
            
    # 4. Check parameter mappings for fecha
    fecha_mapped = "No"
    sucursal_mapped = "No"
    for m in dc.get("parameter_mappings", []):
        target = m.get("target", [])
        if len(target) >= 2 and target[0] in ["dimension", "variable"]:
            if target[1][1] == "fecha_filtro":
                fecha_mapped = "Sí"
            elif target[1][1] == "sucursal":
                sucursal_mapped = "Sí"
                
    # 5. Check sucursal
    suc_tag = tags.get("sucursal", {})
    suc_status = "Sí" if suc_tag else "No"
    
    # Look for alias issues in sucursal
    alias_issue = "No"
    if "{{sucursal}}" in native:
        lines = [l.strip() for l in native.split('\n') if "{{sucursal}}" in l]
        for l in lines:
            if "k.sucursal" in l or "v.sucursal" in l or "d.sucursal" in l or "COALESCE" in l:
                alias_issue = "Sí (usa alias/coalesce)"
                break
    
    # DIAGNOSIS
    diag = []
    if fecha_status == "No declarada":
        if "DATE_TRUNC" in native:
            diag.append("Regex no aplicó")
        else:
            diag.append("OK (no filtra mes)")
    else:
        if fecha_mapped == "No":
            diag.append("Falta mapeo fecha")
        if fecha_target_table and fecha_target_table != from_table:
            # If from_table is a view, it technically should map to base table, but user asked to flag it
            diag.append(f"Mal Field ({fecha_target_table} vs {from_table})")
            
    if suc_status == "Sí" and sucursal_mapped == "No":
        diag.append("Falta mapeo suc")
    if alias_issue != "No":
        diag.append("Alias rompe inyección")
        
    if not diag:
        diag = ["OK"]
        
    print(f"| {card_id} | {name} | {from_table} | {fecha_status} | {fecha_mapped} | {suc_status} | {sucursal_mapped} | {alias_issue} | {', '.join(diag)} |")

