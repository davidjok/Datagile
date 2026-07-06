import requests
import json
import sys

METABASE_URL = "http://127.0.0.1:3002"
USERNAME = "david@agilearning.net"
PASSWORD = "BCNArg1990"

def run_diagnostics():
    try:
        session_res = requests.post(f"{METABASE_URL}/api/session", json={"username": USERNAME, "password": PASSWORD})
        session_res.raise_for_status()
        token = session_res.json()["id"]
    except Exception as e:
        print(f"ERROR conectando a {METABASE_URL}: {e}")
        return

    headers = {"Content-Type": "application/json", "X-Metabase-Session": token}

    print("=== ESTADO DE TARJETA 235 ===")
    card = requests.get(f"{METABASE_URL}/api/card/235", headers=headers).json()
    tags = card.get("dataset_query", {}).get("native", {}).get("template-tags", {})
    for k, v in tags.items():
        print(f"  Tag: {k} | type: {v.get('type')} | widget: {v.get('widget-type')} | dimension: {v.get('dimension')}")

    print("\n=== ESTADO DEL DASHBOARD 78 ===")
    dash = requests.get(f"{METABASE_URL}/api/dashboard/78", headers=headers).json()
    
    print("  Parámetros del Dashboard:")
    for p in dash.get("parameters", []):
        print(f"    - Nombre: {p.get('name')} | ID: {p.get('id')} | Tipo: {p.get('type')}")
        
    print("\n  Mappings de la Tarjeta 235 en el Dashboard:")
    for dcard in dash.get("dashcards", []):
        if dcard.get("card", {}).get("id") == 235:
            mappings = dcard.get("parameter_mappings", [])
            if not mappings:
                print("    (No hay mappings)")
            for m in mappings:
                print(f"    - param_id: {m.get('parameter_id')} -> target: {m.get('target')}")

if __name__ == "__main__":
    run_diagnostics()
