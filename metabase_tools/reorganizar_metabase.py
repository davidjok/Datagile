import requests
import os
import json
from dotenv import load_dotenv

load_dotenv()

# Configuración
MB_URL = "http://localhost:3000"
MB_USER = os.getenv("METABASE_USER", "david@datalive.com")
MB_PASS = os.getenv("METABASE_PASS", "DatalivePassword2026!")
DASHBOARD_ID = 3

def reorganizar_dashboard():
    print(f"🚀 Iniciando reorganización del Dashboard {DASHBOARD_ID}...")
    
    session = requests.Session()
    
    # 1. Autenticación
    try:
        resp = session.post(f"{MB_URL}/api/session", json={
            "username": MB_USER,
            "password": MB_PASS
        })
        resp.raise_for_status()
        session_id = resp.json()["id"]
        session.headers.update({"X-Metabase-Session": session_id})
        print("✅ Autenticación exitosa.")
    except Exception as e:
        print(f"❌ Error de autenticación: {e}")
        return

    # 2. Obtener estado actual del dashboard
    try:
        resp = session.get(f"{MB_URL}/api/dashboard/{DASHBOARD_ID}")
        resp.raise_for_status()
        dash_data = resp.json()
        dashcards = dash_data.get("dashcards", [])
        print(f"✅ Dashboard obtenido. Tarjetas encontradas: {len(dashcards)}")
    except Exception as e:
        print(f"❌ Error obteniendo el dashboard: {e}")
        return

    # 3. Definir el nuevo Layout (card_id -> position)
    # Formato: card_id: (row, col, size_x, size_y)
    nuevo_layout = {
        47: (0, 0, 24, 8),
        51: (8, 0, 12, 8),
        52: (8, 12, 12, 8),
        45: (16, 0, 12, 8),
        46: (16, 12, 12, 8),
        50: (24, 0, 24, 10),
        48: (34, 0, 24, 8),
        49: (42, 0, 24, 6)
    }

    # 4. Actualizar posiciones en dashcards
    actualizados = 0
    for dashcard in dashcards:
        card_id = dashcard.get("card_id")
        if card_id in nuevo_layout:
            row, col, sx, sy = nuevo_layout[card_id]
            dashcard["row"] = row
            dashcard["col"] = col
            dashcard["size_x"] = sx
            dashcard["size_y"] = sy
            actualizados += 1

    if actualizados == 0:
        print("⚠️ No se encontraron las tarjetas especificadas en el dashboard.")
        return

    # 5. Enviar actualización (PUT /api/dashboard/:id)
    try:
        # Metabase espera la lista completa de dashcards con sus cambios
        payload = {
            "dashcards": dashcards
        }
        resp = session.put(f"{MB_URL}/api/dashboard/{DASHBOARD_ID}", json=payload)
        resp.raise_for_status()
        print(f"✅ Dashboard {DASHBOARD_ID} reorganizado exitosamente ({actualizados} tarjetas actualizadas).")
    except Exception as e:
        print(f"❌ Error actualizando el dashboard: {e}")
        if hasattr(e, 'response') and e.response is not None:
            print(f"Detalle: {e.response.text}")

if __name__ == "__main__":
    reorganizar_dashboard()
