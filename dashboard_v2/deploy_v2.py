import sys
import os
import glob

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import MB, MB_URL, MB_USER, MB_PASS, DB_ID, V2_COLLECTION_NAME, log

import importlib

# Import dashboards dynamically since they start with digits
p1 = importlib.import_module("dashboards.01_panel_ejecutivo")
p2 = importlib.import_module("dashboards.02_control_operaciones")
p3 = importlib.import_module("dashboards.03_centro_forense")
p4 = importlib.import_module("dashboards.04_store_360")

def deploy():
    log.info("Starting V2 Deployment...")
    mb = MB(MB_URL)
    try:
        mb.login()
    except Exception as e:
        log.error("Metabase login failed. Check .env")
        return

    # 1. Ensure V2 Collection Exists
    cols = mb.get("/api/collection")
    col_id = None
    for c in cols:
        if c.get("name") == V2_COLLECTION_NAME:
            col_id = c["id"]
            break
    
    if not col_id:
        log.info(f"Creating Collection: {V2_COLLECTION_NAME}")
        resp = mb.post("/api/collection", {"name": V2_COLLECTION_NAME, "color": "#509EE3"})
        col_id = resp.get("id")
    else:
        log.info(f"Collection {V2_COLLECTION_NAME} already exists (ID: {col_id})")

    # 2. Execute SQL scripts
    # Note: These should ideally be executed in Postgres directly,
    # but since this is Metabase configuration, the SQL scripts
    # are meant to be applied to the Data Warehouse by the DBA.
    log.info("NOTE: Please ensure the 5 SQL files in sql/ have been applied to Postgres before using these dashboards.")

    # 3. Create Dashboards
    dash_ids = {}
    try:
        dash_ids[1] = p1.create_panel_ejecutivo(mb, col_id)
        dash_ids[2] = p2.create_control_operaciones(mb, col_id)
        dash_ids[3] = p3.create_centro_forense(mb, col_id)
        dash_ids[4] = p4.create_store_360(mb, col_id)
    except Exception as e:
        log.error(f"Error creating dashboards: {e}")
        return

    # 4. Link Dashboard 1 to Dashboard 4 (Store 360) via Click Behavior
    log.info("Setting up click behaviors...")
    try:
        d1 = mb.get(f"/api/dashboard/{dash_ids[1]}")
        dashcards = d1.get("dashcards", [])
        updated = False
        for dc in dashcards:
            # Look for Top 10 Riesgo (we don't have its exact card ID, but we know it's in tab -3 or we can find by name if we fetched the card)
            # A more robust way is fetching the card details, but for now we look for the dashcard with size_x=24, size_y=10 on tab 3 (which is -3)
            if dc.get("size_x") == 24 and dc.get("size_y") == 10 and dc.get("dashboard_tab_id") == -3:
                dc["visualization_settings"] = dc.get("visualization_settings", {})
                dc["visualization_settings"]["column_settings"] = dc["visualization_settings"].get("column_settings", {})
                
                # Add click behavior to the Sucursal column
                dc["visualization_settings"]["column_settings"]['["name","Sucursal"]'] = {
                    "click_behavior": {
                        "type": "link",
                        "linkType": "dashboard",
                        "targetId": dash_ids[4],
                        "parameterMapping": {
                            "p1": { # sucursal
                                "source": {
                                    "type": "column",
                                    "id": "Sucursal",
                                    "name": "Sucursal"
                                },
                                "target": {
                                    "type": "parameter",
                                    "id": "p1"
                                }
                            }
                        }
                    }
                }
                updated = True
                
        if updated:
            mb.put(f"/api/dashboard/{dash_ids[1]}", {"dashcards": dashcards})
            log.info("Click behavior configured successfully.")
    except Exception as e:
        log.warning(f"Failed to set click behaviors: {e}")

    log.info("Deployment Complete! Dashboards are in V2 — Draft collection.")

if __name__ == "__main__":
    deploy()
