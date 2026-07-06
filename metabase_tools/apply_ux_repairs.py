import os
import sys
import json
import uuid
import requests
from dotenv import load_dotenv

# Load env variables
load_dotenv()

METABASE_URL = os.getenv("METABASE_URL", "http://localhost:3000").rstrip("/")
USERNAME     = os.getenv("METABASE_USER", "david@datalive.com")
PASSWORD     = os.getenv("METABASE_PASS", "DatalivePassword2026!")
DASHBOARD_ID = 78

# Ensure backup directory exists
BACKUP_DIR = "metabase_tools/backup_dash78"
os.makedirs(BACKUP_DIR, exist_ok=True)

def log_error(label: str, res: requests.Response) -> None:
    print(f"  🔴 {label}  [HTTP {res.status_code}]")
    try:
        print(f"     {json.dumps(res.json(), indent=6, ensure_ascii=False)}")
    except Exception:
        print(f"     {res.text[:600]}")

def main():
    print("=" * 60)
    print("  🚀 REPARADOR UX METABASE — DASHBOARD 78")
    print(f"  Metabase URL: {METABASE_URL}")
    print("=" * 60)

    # 1. Auth
    print("\n--- PASO 1: Autenticación en la API de Metabase ---")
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
    print("  ✅ Sesión iniciada con éxito.")

    # 2. Descargar y respaldar Dashboard y Cards
    print("\n--- PASO 2: Respaldando estado actual (Seguridad) ---")
    
    # Backup Dashboard
    dash_res = requests.get(f"{METABASE_URL}/api/dashboard/{DASHBOARD_ID}", headers=headers, timeout=15)
    if dash_res.status_code != 200:
        log_error(f"No se pudo descargar el Dashboard #{DASHBOARD_ID}", dash_res)
        sys.exit(1)
    dash = dash_res.json()
    
    with open(f"{BACKUP_DIR}/dashboard_{DASHBOARD_ID}_orig.json", "w", encoding="utf-8") as f:
        json.dump(dash, f, indent=2, ensure_ascii=False)
    print(f"  ✅ Dashboard #{DASHBOARD_ID} respaldado en '{BACKUP_DIR}/dashboard_{DASHBOARD_ID}_orig.json'")

    # Backup Cards 237, 239, 245, 246
    card_ids = [237, 239, 245, 246]
    original_cards = {}
    for cid in card_ids:
        c_res = requests.get(f"{METABASE_URL}/api/card/{cid}", headers=headers, timeout=15)
        if c_res.status_code != 200:
            log_error(f"No se pudo descargar la Card #{cid}", c_res)
            sys.exit(1)
        card_data = c_res.json()
        original_cards[cid] = card_data
        with open(f"{BACKUP_DIR}/card_{cid}_orig.json", "w", encoding="utf-8") as f:
            json.dump(card_data, f, indent=2, ensure_ascii=False)
        print(f"  ✅ Card #{cid} ({card_data.get('name')}) respaldada.")

    # 3. Actualizar Card 237: VENTAS EFECTIVO VS ONLINE — POR SEMANA
    print("\n--- PASO 3: Reparando Gráfico Efectivo vs Online (Card #237) ---")
    card_237 = original_cards[237]
    
    # Query SQL consultando bi_ventas_enriquecidas agrupado por Semana y tipo_canal
    sql_237 = """SELECT
    DATE_TRUNC('week', fecha)                AS "Semana",
    tipo_canal                               AS "Tipo de Canal",
    SUM(total_vtas)                          AS "Ventas"
FROM bi_ventas_enriquecidas
WHERE 1=1
  [[AND fecha >= {{fecha_desde}}]]
  [[AND fecha <= {{fecha_hasta}}]]
  [[AND modelo = {{modelo}}]]
  [[AND sucursal = {{sucursal}}]]
GROUP BY DATE_TRUNC('week', fecha), tipo_canal
ORDER BY 1, 2;"""

    # Mantener los mismos template-tags para no romper filtros
    template_tags_237 = card_237["dataset_query"]["stages"][0]["template-tags"]
    
    # Configuración de visualización para gráfico de barras apiladas estándar
    viz_settings_237 = {
        "graph.show_trendline": False,
        "graph.show_values": True,
        "graph.label_value_formatting": "compact",
        "graph.x_axis.scale": "timeseries",
        "graph.dimensions": [
            "Semana",
            "Tipo de Canal"
        ],
        "graph.metrics": [
            "Ventas"
        ],
        "stackable.stack_type": "stacked",  # 'stacked' para barras apiladas estándar, 'normalized' para 100%
        "graph.split_panels": False
    }

    payload_237 = {
        "dataset_query": {
            "database": card_237["dataset_query"]["database"],
            "type": "native",
            "stages": [
                {
                    "lib/type": "mbql.stage/native",
                    "native": sql_237,
                    "template-tags": template_tags_237
                }
            ]
        },
        "visualization_settings": viz_settings_237
    }

    put_res = requests.put(f"{METABASE_URL}/api/card/237", headers=headers, json=payload_237, timeout=15)
    if put_res.status_code == 200:
        print("  ✅ Card #237 actualizada correctamente.")
    else:
        log_error("Error al actualizar Card #237", put_res)
        sys.exit(1)

    # 4. Modificar Card 246 y Card 239 para incluir filtro de Mes
    print("\n--- PASO 4: Inyectando variable {{mes}} en Cards #246 y #239 ---")
    
    # 4.1 Card 246 (Auditoría: Rendición de Cuentas por Sucursal)
    card_246 = original_cards[246]
    sql_246 = """SELECT
    TO_CHAR(DATE_TRUNC('month', g.fecha), 'TMMon YYYY') AS "Mes",
    g.sucursal                                          AS "Sucursal",
    g.modelo                                            AS "Modelo",
    COUNT(*)                                            AS "Cantidad de Tickets",
    SUM(g.monto)                                        AS "Monto Sin Clasificar (ARS)"
FROM bi_gastos_clasificados g
WHERE 1=1
  [[AND g.fecha >= {{fecha_desde}}]]
  [[AND g.fecha <= {{fecha_hasta}}]]
  [[AND g.modelo = {{modelo}}]]
  [[AND g.sucursal = {{sucursal}}]]
  [[AND DATE_TRUNC('month', g.fecha) = {{mes}}::date]]
  -- Capturamos el Agujero Negro
  AND (
      g.categoria IS NULL 
      OR TRIM(g.categoria) = ''
      OR LOWER(TRIM(g.categoria)) IN ('nan', 'nan\\n', 'sin clasificar')
      OR g.categoria ILIKE '%sin clasificar%'
  )
GROUP BY DATE_TRUNC('month', g.fecha), g.sucursal, g.modelo
ORDER BY DATE_TRUNC('month', g.fecha) DESC, "Monto Sin Clasificar (ARS)" DESC;"""

    tags_246 = card_246["dataset_query"]["stages"][0]["template-tags"].copy()
    mes_uuid_246 = str(uuid.uuid4())
    tags_246["mes"] = {
        "id": mes_uuid_246,
        "name": "mes",
        "display-name": "Mes",
        "type": "date",
        "widget-type": "date/single"
    }

    payload_246 = {
        "dataset_query": {
            "database": card_246["dataset_query"]["database"],
            "type": "native",
            "stages": [
                {
                    "lib/type": "mbql.stage/native",
                    "native": sql_246,
                    "template-tags": tags_246
                }
            ]
        }
    }
    put_res = requests.put(f"{METABASE_URL}/api/card/246", headers=headers, json=payload_246, timeout=15)
    if put_res.status_code == 200:
        print("  ✅ Card #246 (Auditoría) actualizada con la variable {{mes}}.")
    else:
        log_error("Error al actualizar Card #246", put_res)
        sys.exit(1)

    # 4.2 Card 239 (DETALLE FORENSE — TICKET A TICKET)
    card_239 = original_cards[239]
    sql_239 = """SELECT
    TO_CHAR(fecha, 'DD Mon YYYY')            AS "Fecha",
    sucursal                                 AS "Sucursal",
    COALESCE(modelo, 'SIN MODELO')           AS "Modelo",
    descripcion                              AS "Descripción",
    COALESCE(categoria_niif_1, '—')          AS "Categoría NIIF",
    COALESCE(categoria_niif_2, '—')          AS "Tipo",
    monto                                    AS "Monto $ (ARS)",
    CASE
        WHEN PERCENT_RANK() OVER (PARTITION BY sucursal ORDER BY monto) >= 0.80 THEN '🔴 Riesgo'
        WHEN PERCENT_RANK() OVER (PARTITION BY sucursal ORDER BY monto) >= 0.60 THEN '🟡 Atención'
        ELSE '🟢 OK'
    END                                      AS "Clasificación"
FROM v_gastos_niif
WHERE 1=1
  [[AND fecha >= {{fecha_desde}}]]
  [[AND fecha <= {{fecha_hasta}}]]
  [[AND modelo = {{modelo}}]]
  [[AND sucursal = {{sucursal}}]]
  [[AND DATE_TRUNC('month', fecha) = {{mes}}::date]]
ORDER BY monto DESC
LIMIT 2000;"""

    tags_239 = card_239["dataset_query"]["stages"][0]["template-tags"].copy()
    mes_uuid_239 = str(uuid.uuid4())
    tags_239["mes"] = {
        "id": mes_uuid_239,
        "name": "mes",
        "display-name": "Mes",
        "type": "date",
        "widget-type": "date/single"
    }

    payload_239 = {
        "dataset_query": {
            "database": card_239["dataset_query"]["database"],
            "type": "native",
            "stages": [
                {
                    "lib/type": "mbql.stage/native",
                    "native": sql_239,
                    "template-tags": tags_239
                }
            ]
        }
    }
    put_res = requests.put(f"{METABASE_URL}/api/card/239", headers=headers, json=payload_239, timeout=15)
    if put_res.status_code == 200:
        print("  ✅ Card #239 (Detalle Forense) actualizada con la variable {{mes}}.")
    else:
        log_error("Error al actualizar Card #239", put_res)
        sys.exit(1)

    # 5. Crear el filtro global de "Mes" en el Dashboard si no existe
    print("\n--- PASO 5: Configurando Filtro Global 'Mes' en el Dashboard ---")
    params = dash.get("parameters", [])
    mes_param = None
    for p in params:
        if p["slug"] == "mes":
            mes_param = p
            break
            
    if not mes_param:
        mes_param = {
            "id": uuid.uuid4().hex[:8],
            "name": "Mes",
            "slug": "mes",
            "type": "date/month-year"
        }
        params.append(mes_param)
        print(f"  ➕ Creado parámetro global 'Mes' con ID: {mes_param['id']}")
    else:
        print(f"  ✨ Parámetro global 'Mes' ya existe con ID: {mes_param['id']}")
    
    mes_param_id = mes_param["id"]

    # Mapear sucursal (ID: 521c8398) y modelo (ID: 14de3ae3)
    id_sucursal = "521c8398"
    
    # 6. Reconfigurar dashcards (Mappings y Click Behavior)
    print("\n--- PASO 6: Configurando Parameter Mappings y Click Behaviors ---")
    dashcards = dash.get("dashcards", [])
    
    for dc in dashcards:
        card = dc.get("card", {})
        card_id = dc.get("card_id")
        if not card_id:
            continue

        # Inyectar Mappings de "mes" a Cards #246 y #239
        if card_id in [239, 246]:
            mappings = dc.setdefault("parameter_mappings", [])
            # Evitar duplicados
            if not any(m.get("parameter_id") == mes_param_id for m in mappings):
                mappings.append({
                    "parameter_id": mes_param_id,
                    "card_id": card_id,
                    "target": ["variable", ["template-tag", "mes"]]
                })
                print(f"  🔗 Enlazado filtro global 'Mes' a la Card #{card_id} ({card.get('name')})")

        # Configurar click behavior en Card 245 (Agujero Negro)
        if card_id == 245:
            # Gráfico de barras: Click Behavior en la barra (crossfilter)
            dc["visualization_settings"]["click_behavior"] = {
                "type": "crossfilter",
                "parameterMapping": {
                    mes_param_id: {
                        "id": mes_param_id,
                        "source": {
                            "type": "column",
                            "id": "fecha_orden",
                            "name": "fecha_orden"
                        },
                        "target": {
                            "type": "parameter",
                            "id": mes_param_id
                        }
                    }
                }
            }
            print("  🎯 Click Behavior configurado en 'Agujero Negro' (#245) -> Pasa 'fecha_orden' a filtro global 'Mes'")

        # Configurar click behavior en Card 246 (Auditoría: Rendición de Cuentas por Sucursal)
        if card_id == 246:
            # Tabla: Click Behavior en la celda/columna "Sucursal"
            col_settings = dc["visualization_settings"].setdefault("column_settings", {})
            # Formato de la llave de columna para Metabase
            col_key = json.dumps(["name", "Sucursal"], separators=(',', ':'))
            
            col_settings[col_key] = {
                "click_behavior": {
                    "type": "crossfilter",
                    "parameterMapping": {
                        id_sucursal: {
                            "id": id_sucursal,
                            "source": {
                                "type": "column",
                                "id": "Sucursal",
                                "name": "Sucursal"
                            },
                            "target": {
                                "type": "parameter",
                                "id": id_sucursal
                            }
                        }
                    }
                }
            }
            print("  🎯 Click Behavior configurado en la columna 'Sucursal' de 'Auditoría' (#246) -> Pasa 'Sucursal' a filtro global 'Sucursal'")

    # 7. Guardar los cambios en el Dashboard
    print("\n--- PASO 7: Guardando Cambios en el Dashboard ---")
    put_dash_res = requests.put(
        f"{METABASE_URL}/api/dashboard/{DASHBOARD_ID}",
        headers=headers,
        json={
            "dashcards":    dashcards,
            "parameters":   params,
            "ordered_tabs": dash.get("ordered_tabs", [])
        },
        timeout=30
    )

    if put_dash_res.status_code == 200:
        print("  ✅ ¡Dashboard #78 guardado y actualizado exitosamente!")
    else:
        log_error("Error al guardar el dashboard", put_dash_res)
        sys.exit(1)

    print("\n" + "=" * 60)
    print("  🎉 ¡REPARACIONES FINALIZADAS EXITOSAMENTE!")
    print(f"  URL del Dashboard: {METABASE_URL}/dashboard/{DASHBOARD_ID}")
    print("=" * 60)

if __name__ == "__main__":
    main()
