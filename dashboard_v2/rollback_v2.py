import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import MB, MB_URL, MB_USER, MB_PASS, DB_ID, V2_COLLECTION_NAME, log

def rollback():
    log.info("Starting V2 Rollback...")
    mb = MB(MB_URL)
    try:
        mb.login()
    except Exception as e:
        log.error("Metabase login failed. Check .env")
        return

    # Find V2 Collection
    cols = mb.get("/api/collection")
    col_id = None
    for c in cols:
        if c.get("name") == V2_COLLECTION_NAME:
            col_id = c["id"]
            break
    
    if not col_id:
        log.info(f"Collection {V2_COLLECTION_NAME} not found. Nothing to do.")
        return

    # Get items in collection
    items = mb.get(f"/api/collection/{col_id}/items")
    models = items.get("data", [])
    
    cards_deleted = 0
    dashboards_deleted = 0
    
    # Delete items (Dashboards first, then Cards to avoid dependency issues)
    for item in models:
        if item.get("model") == "dashboard":
            mb.delete(f"/api/dashboard/{item['id']}")
            dashboards_deleted += 1
            
    for item in models:
        if item.get("model") == "card":
            mb.delete(f"/api/card/{item['id']}")
            cards_deleted += 1

    # Delete collection
    # Note: Metabase usually archives collections instead of deleting
    mb.put(f"/api/collection/{col_id}", {"archived": True})
    
    log.info(f"Rollback Complete: Archived collection, deleted {dashboards_deleted} dashboards and {cards_deleted} cards.")

if __name__ == "__main__":
    rollback()
