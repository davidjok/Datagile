#!/usr/bin/env python3
"""
crear_grafico_gastos.py
──────────────────────────────────────────────────────────────────────────────
Este script crea una nueva tarjeta SQL nativa llamada '[N1] GASTOS POR MODELO — MENSUAL'
en Metabase, la ubica en el Dashboard 78 al lado de '[N1] VENTAS POR MODELO — MENSUAL',
y guarda los cambios en el dashboard.
"""

import os
import sys
import json
import uuid
import requests
from dotenv import load_dotenv

load_dotenv()

METABASE_URL = os.getenv("METABASE_URL", "http://localhost:3000").rstrip("/")
USERNAME     = os.getenv("METABASE_USER", "tu_usuario@empresa.com")
PASSWORD     = os.getenv("METABASE_PASS", "tu_password")
DASHBOARD_ID = 78
COLLECTION_ID = 12  # Misma colección que la card de ventas
DB_ID = 2  # Database "Datalive"

def sep(title: str) -> None:
    print(f"\n{'─'*60}\n  {title}\n{'─'*60}")

def log_error(label: str, res: requests.Response) -> None:
    print(f"  🔴 {label}  [HTTP {res.status_code}]")
    try:
        print(f"     {json.dumps(res.json(), indent=6, ensure_ascii=False)}")
    except Exception:
        print(f"     {res.text[:600]}")

def main():
    print("=" * 60)
    print("  🚀 CREAR GRÁFICO DE GASTOS — Metabase REST API")
    print(f"  Dashboard: #{DASHBOARD_ID} | {METABASE_URL}")
    print("=" * 60)

    # 1. Autenticación
    sep("PASO 1 — Autenticación")
    auth_res = requests.post(
        f"{METABASE_URL}/api/session",
        json={"username": USERNAME, "password": PASSWORD},
        timeout=15
    )
    if auth_res.status_code != 200:
        log_error("Autenticación fallida", auth_res)
        sys.exit(1)
    
    token = auth_res.json()["id"]
    headers = {"X-Metabase-Session": token, "Content-Type": "application/json"}
    print(f"  ✅ Sesión iniciada. Token: {token[:8]}…")

    # 2. SQL y Parámetros
    sql_query = """SELECT
    DATE_TRUNC('month', fecha)               AS "Mes",
    modelo                                   AS "Modelo",
    SUM(gastos_total)                        AS "Gastos (ARS)",
    ROUND(
        (SUM(gastos_total) / NULLIF(SUM(ventas_brutas), 0) * 100)::numeric,
    1)                                       AS "Ratio %"
FROM v_kpis_diarios
WHERE 1=1
  [[AND fecha >= {{fecha_desde}}]]
  [[AND fecha <= {{fecha_hasta}}]]
  [[AND modelo = {{modelo}}]]
  [[AND sucursal = {{sucursal}}]]
GROUP BY DATE_TRUNC('month', fecha), modelo
ORDER BY DATE_TRUNC('month', fecha), modelo;"""

    template_tags = {
        "fecha_desde": {
            "type": "date",
            "display-name": "Fecha Desde",
            "name": "fecha_desde",
            "id": str(uuid.uuid4()),
            "widget-type": "date/single"
        },
        "fecha_hasta": {
            "type": "date",
            "display-name": "Fecha Hasta",
            "name": "fecha_hasta",
            "id": str(uuid.uuid4()),
            "widget-type": "date/single"
        },
        "modelo": {
            "display-name": "Modelo",
            "type": "text",
            "name": "modelo",
            "id": str(uuid.uuid4()),
            "widget-type": "category"
        },
        "sucursal": {
            "display-name": "Sucursal",
            "type": "text",
            "name": "sucursal",
            "id": str(uuid.uuid4()),
            "widget-type": "category"
        }
    }

    viz_settings = {
        "graph.show_goal": False,
        "table.cell_column": "Gastos (ARS)",
        "graph.series_order_dimension": "Modelo",
        "graph.metrics": [
            "Gastos (ARS)",
            "Ratio %"
        ],
        "graph.label_value_formatting": "auto",
        "graph.series_order": [
            {
                "key": "COFO",
                "color": "#F2A86F",
                "enabled": True,
                "name": "COFO"
            },
            {
                "key": "FRANQUICIA",
                "color": "#7172AD",
                "enabled": True,
                "name": "FRANQUICIA"
            },
            {
                "key": "PROPIA",
                "color": "#98D9D9",
                "enabled": True,
                "name": "PROPIA"
            },
            {
                "name": "TEST",
                "enabled": False,
                "color": "#A989C5",
                "key": "TEST"
            }
        ],
        "table.pivot_column": "Mes",
        "graph.x_axis.scale": "timeseries",
        "graph.dimensions": [
            "Mes",
            "Modelo"
        ],
        "stackable.stack_type": "stacked",
        "graph.split_panels": False
    }

    # 3. Buscar o Crear Card
    sep("PASO 2 — Buscando o Creando la Card [N1] GASTOS POR MODELO — MENSUAL")
    cards_res = requests.get(f"{METABASE_URL}/api/card", headers=headers, timeout=15)
    existing_card_id = None
    if cards_res.status_code == 200:
        for card in cards_res.json():
            if card.get("name") == "[N1] GASTOS POR MODELO — MENSUAL":
                existing_card_id = card.get("id")
                break
    
    if existing_card_id:
        print(f"  ℹ️ Card ya existe. Reutilizando ID: {existing_card_id}")
        new_card_id = existing_card_id
        # Actualizar el SQL y viz_settings de la card existente
        card_body = {
            "name": "[N1] GASTOS POR MODELO — MENSUAL",
            "collection_id": COLLECTION_ID,
            "display": "bar",
            "dataset_query": {
                "database": DB_ID,
                "type": "native",
                "native": {
                    "query": sql_query,
                    "template-tags": template_tags
                }
            },
            "visualization_settings": viz_settings
        }
        put_card_res = requests.put(f"{METABASE_URL}/api/card/{new_card_id}", json=card_body, headers=headers, timeout=15)
        if put_card_res.status_code == 200:
            print("  🔄 Card actualizada con el SQL y configuración visual.")
        else:
            log_error("Error al actualizar la Card de Gastos", put_card_res)
            sys.exit(1)
    else:
        # Crear Card
        card_body = {
            "name": "[N1] GASTOS POR MODELO — MENSUAL",
            "collection_id": COLLECTION_ID,
            "display": "bar",
            "dataset_query": {
                "database": DB_ID,
                "type": "native",
                "native": {
                    "query": sql_query,
                    "template-tags": template_tags
                }
            },
            "visualization_settings": viz_settings
        }
        card_res = requests.post(f"{METABASE_URL}/api/card", json=card_body, headers=headers, timeout=15)
        if card_res.status_code not in (200, 201, 202):
            log_error("No se pudo crear la Card de Gastos", card_res)
            sys.exit(1)
        new_card = card_res.json()
        new_card_id = new_card["id"]
        print(f"  ✅ ¡Card creada con éxito! ID: {new_card_id}")

    # 4. Descargar Dashboard 78 y actualizar Layout
    sep("PASO 3 — Modificando Layout del Dashboard 78")
    dash_res = requests.get(f"{METABASE_URL}/api/dashboard/{DASHBOARD_ID}", headers=headers, timeout=15)
    if dash_res.status_code != 200:
        log_error(f"Error al descargar Dashboard {DASHBOARD_ID}", dash_res)
        sys.exit(1)

    dash = dash_res.json()
    dashcards = dash.get("dashcards", [])

    # Redimensionar la card #235 (Ventas por Modelo - Mensual) a ancho 12
    # Y agregar la nueva card de Gastos a su lado (col 12, row 0, width 12, height 7)
    encontrado_ventas = False
    for dc in dashcards:
        card = dc.get("card", {})
        card_id = dc.get("card_id")
        
        if card_id == 235 or (card and "ventas por modelo" in card.get("name", "").lower()):
            dc["size_x"] = 12
            dc["col"] = 0
            dc["row"] = 0
            dc["size_y"] = 7
            encontrado_ventas = True
            print(f"  🔧 Redimensionada Card de Ventas #{card_id} a size_x: 12, col: 0, row: 0")

    if not encontrado_ventas:
        print("  ⚠️ ADVERTENCIA: No se encontró la Card de Ventas (ID 235) en el Dashboard. Verifique si existe.")

    # Verificar si la nueva card ya está en el dashboard para evitar duplicados
    ya_agregada = False
    for dc in dashcards:
        if dc.get("card_id") == new_card_id:
            ya_agregada = True
            dc["size_x"] = 12
            dc["col"] = 12
            dc["row"] = 0
            dc["size_y"] = 7
            print(f"  ℹ️ Card #{new_card_id} ya estaba en el Dashboard. Actualizado layout a size_x: 12, col: 12.")
            break

    if not ya_agregada:
        # Crear el nuevo objeto de dashcard con id: -1
        nueva_dashcard = {
            "id": -1,
            "card_id": new_card_id,
            "row": 0,
            "col": 12,
            "size_x": 12,
            "size_y": 7,
            "visualization_settings": {},
            "parameter_mappings": []
        }
        dashcards.append(nueva_dashcard)
        print(f"  ➕ Añadida nueva dashcard para Card #{new_card_id} en col: 12, row: 0, size_x: 12, size_y: 7")

    # 5. Guardar Dashboard mediante PUT
    sep("PASO 4 — Guardando cambios en el Dashboard")
    put_res = requests.put(
        f"{METABASE_URL}/api/dashboard/{DASHBOARD_ID}",
        headers=headers,
        json={
            "dashcards":    dashcards,
            "parameters":   dash.get("parameters", []),
            "ordered_tabs": dash.get("ordered_tabs", [])
        },
        timeout=30
    )

    if put_res.status_code == 200:
        print("  ✅ Dashboard actualizado y guardado exitosamente.")
    else:
        log_error("Error al guardar el dashboard", put_res)
        sys.exit(1)

    print("\n" + "=" * 60)
    print(f"  🎉 PROCESO CONCLUIDO EXITOSAMENTE (Card ID: {new_card_id})")
    print("=" * 60)

if __name__ == "__main__":
    main()
