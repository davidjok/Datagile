from __future__ import annotations
"""
configurar_click_behavior.py
──────────────────────────────────────────────────────────────────────────────
Este script automatiza la inyección del comportamiento al hacer clic ("Click Behavior")
para habilitar filtros cruzados (cross-filtering) interactivos en el Dashboard 78.

Casos de Uso configurados:
1. Al hacer clic en un "Modelo" dentro de "VENTAS POR MODELO — MENSUAL" (#235):
   - Se actualiza el filtro global de "Modelo" del dashboard.
2. Al hacer clic en una "Sucursal" dentro de "Focos de Incendio" (#236):
   - Se actualiza el filtro global de "Sucursal" del dashboard.

Uso:
  python3 metabase_tools/configurar_click_behavior.py
"""

import os
import sys
import json
import requests
from dotenv import load_dotenv

# ──────────────────────────────────────────────────────────────────────────────
# CONFIGURACIÓN E INICIALIZACIÓN
# ──────────────────────────────────────────────────────────────────────────────
load_dotenv()

METABASE_URL = os.getenv("METABASE_URL", "http://localhost:3000").rstrip("/")
USERNAME     = os.getenv("METABASE_USER", "tu_usuario@empresa.com")
PASSWORD     = os.getenv("METABASE_PASS", "tu_password")
DASHBOARD_ID = 78

def sep(title: str) -> None:
    print(f"\n{'─'*60}\n  {title}\n{'─'*60}")

def log_error(label: str, res: requests.Response) -> None:
    print(f"  🔴 {label}  [HTTP {res.status_code}]")
    try:
        print(f"     {json.dumps(res.json(), indent=6, ensure_ascii=False)}")
    except Exception:
        print(f"     {res.text[:600]}")

# ──────────────────────────────────────────────────────────────────────────────
# PROCESO PRINCIPAL
# ──────────────────────────────────────────────────────────────────────────────
def inyectar_click_behavior() -> None:
    print("=" * 60)
    print("  🚀 CONFIGURAR CLICK BEHAVIOR — Metabase REST API")
    print(f"  Dashboard: #{DASHBOARD_ID} | {METABASE_URL}")
    print("=" * 60)

    # 1. Autenticación
    sep("PASO 1 — Autenticación en la API de Metabase")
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
    print(f"  ✅ Sesión iniciada con éxito. Token: {token[:8]}…")

    # 2. Descargar Dashboard
    sep(f"PASO 2 — Descargando estructura del Dashboard #{DASHBOARD_ID}")
    dash_res = requests.get(
        f"{METABASE_URL}/api/dashboard/{DASHBOARD_ID}",
        headers=headers, timeout=15
    )
    if dash_res.status_code != 200:
        log_error(f"No se pudo descargar Dashboard #{DASHBOARD_ID}", dash_res)
        sys.exit(1)

    dash      = dash_res.json()
    dashcards = dash.get("dashcards", [])
    params    = dash.get("parameters", [])

    # Extraer IDs dinámicos de los parámetros globales del Dashboard
    param_by_slug = {p["slug"]: p["id"] for p in params}
    print(f"  📊 Dashboard: '{dash.get('name')}'")
    print(f"  🔑 Parámetros globales mapeados: {param_by_slug}")

    id_modelo   = param_by_slug.get("modelo")
    id_sucursal = param_by_slug.get("sucursal")
    id_rubro    = param_by_slug.get("rubro_gasto")

    if not id_modelo or not id_sucursal:
        print("  ❌ ERROR: No se encontraron los parámetros globales 'modelo' o 'sucursal' en el dashboard.")
        sys.exit(1)

    # 3. Mutar dashcards
    sep("PASO 3 — Mutando configuraciones de visualización en las dashcards")
    cambios_aplicados = 0

    for dc in dashcards:
        card = dc.get("card", {})
        card_id = dc.get("card_id")
        if not card_id:
            continue
        
        name = card.get("name", "").strip().lower()
        viz_settings = dc.setdefault("visualization_settings", {})

        # TARGET 1: VENTAS POR MODELO (#235) y GASTOS POR MODELO -> Filtro cruzado de "Modelo"
        if "ventas por modelo" in name or "gastos por modelo" in name:
            viz_settings["click_behavior"] = {
                "type": "crossfilter",
                "parameterMapping": {
                    id_modelo: {
                        "source": {
                            "type": "column",
                            "id": "Modelo",
                            "name": "Modelo"
                        },
                        "target": {
                            "type": "parameter",
                            "id": id_modelo
                        },
                        "id": id_modelo
                    }
                }
            }
            print(f"  🟢 Inyectado Click Behavior (Modelo) en Card #{card_id} '{card.get('name')}'")
            cambios_aplicados += 1

        # TARGET 2: FOCOS DE INCENDIO (#236) -> Filtro cruzado de "Sucursal"
        elif "focos de incendio" in name:
            viz_settings["click_behavior"] = {
                "type": "crossfilter",
                "parameterMapping": {
                    id_sucursal: {
                        "source": {
                            "type": "column",
                            "id": "Sucursal",
                            "name": "Sucursal"
                        },
                        "target": {
                            "type": "parameter",
                            "id": id_sucursal
                        },
                        "id": id_sucursal
                    }
                }
            }
            print(f"  🟢 Inyectado Click Behavior (Sucursal) en Card #{card_id} '{card.get('name')}'")
            cambios_aplicados += 1

        # TARGET 3: AUDITORIA (#246) -> Filtro cruzado de "Sucursal"
        elif "auditoría: rendición" in name:
            col_settings = viz_settings.setdefault("column_settings", {})
            col_key = json.dumps(["name", "Sucursal"], separators=(',', ':'))
            col_settings[col_key] = {
                "click_behavior": {
                    "type": "crossfilter",
                    "parameterMapping": {
                        id_sucursal: {
                            "id": id_sucursal,
                            "source": {"type": "column", "id": "Sucursal", "name": "Sucursal"},
                            "target": {"type": "parameter", "id": id_sucursal}
                        }
                    }
                }
            }
            print(f"  🟢 Inyectado Click Behavior (Sucursal) en Card #{card_id} '{card.get('name')}'")
            cambios_aplicados += 1

        # TARGET 4: DESVIACION MENSUAL (#248) -> Filtro cruzado de "Sucursal" y "Rubro"
        elif "desviación mensual" in name:
            col_settings = viz_settings.setdefault("column_settings", {})
            
            # Sucursal
            col_key_suc = json.dumps(["name", "Sucursal"], separators=(',', ':'))
            col_settings[col_key_suc] = {
                "click_behavior": {
                    "type": "crossfilter",
                    "parameterMapping": {
                        id_sucursal: {
                            "id": id_sucursal,
                            "source": {"type": "column", "id": "Sucursal", "name": "Sucursal"},
                            "target": {"type": "parameter", "id": id_sucursal}
                        }
                    }
                }
            }
            
            # Rubro
            if id_rubro:
                col_key_rub = json.dumps(["name", "Rubro"], separators=(',', ':'))
                col_settings[col_key_rub] = {
                    "click_behavior": {
                        "type": "crossfilter",
                        "parameterMapping": {
                            id_rubro: {
                                "id": id_rubro,
                                "source": {"type": "column", "id": "Rubro", "name": "Rubro"},
                                "target": {"type": "parameter", "id": id_rubro}
                            }
                        }
                    }
                }
            print(f"  🟢 Inyectado Click Behavior (Sucursal & Rubro) en Card #{card_id} '{card.get('name')}'")
            cambios_aplicados += 1

        # TARGET 5: COMPARATIVO CATEGORIA (#296) -> Filtro cruzado de "Sucursal"
        elif "comparativo categoria" in name:
            col_settings = viz_settings.setdefault("column_settings", {})
            col_key = json.dumps(["name", "Sucursal"], separators=(',', ':'))
            col_settings[col_key] = {
                "click_behavior": {
                    "type": "crossfilter",
                    "parameterMapping": {
                        id_sucursal: {
                            "id": id_sucursal,
                            "source": {"type": "column", "id": "Sucursal", "name": "Sucursal"},
                            "target": {"type": "parameter", "id": id_sucursal}
                        }
                    }
                }
            }
            print(f"  🟢 Inyectado Click Behavior (Sucursal) en Card #{card_id} '{card.get('name')}'")
            cambios_aplicados += 1

    if cambios_aplicados == 0:
        print("  ⚠️ No se encontró ninguna tarjeta objetivo para inyectar configuraciones de Click Behavior.")
        sys.exit(0)

    # 4. Guardar Dashboard mediante PUT
    sep("PASO 4 — Guardando cambios en el Dashboard de Metabase")
    put_res = requests.put(
        f"{METABASE_URL}/api/dashboard/{DASHBOARD_ID}",
        headers=headers,
        json={
            "dashcards":    dashcards,
            "parameters":   params,
            "tabs":         dash.get("tabs", []),
            "ordered_tabs": dash.get("ordered_tabs", [])
        },
        timeout=30
    )

    if put_res.status_code == 200:
        print("  ✅ ¡Dashboard actualizado y guardado exitosamente!")
        print("  🚀 Los filtros cruzados interactivos ya están listos en Metabase.")
    else:
        log_error("Error al guardar el dashboard", put_res)

    print("\n" + "=" * 60)
    print("  🎉 PROCESO CONCLUIDO")
    print("=" * 60)

if __name__ == "__main__":
    inyectar_click_behavior()
