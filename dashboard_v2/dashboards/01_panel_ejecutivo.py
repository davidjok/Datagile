import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import MB, MB_URL, MB_USER, MB_PASS, DB_ID, native_query, COMMON_TAGS, V2_COLLECTION_NAME, DASHBOARD_NAMES, log

def create_panel_ejecutivo(mb: MB, collection_id: int) -> int:
    log.info("Creating Panel Ejecutivo cards...")

    # Define all cards
    cards = {
        # Tab 1
        "ventas_totales": {
            "name": "Ventas Totales",
            "display": "scalar",
            "sql": "SELECT SUM(ventas_brutas) AS \"Ventas Totales\" FROM bi_kpis_diarios WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} [[AND modelo = {{modelo}}]] [[AND supervisor = {{supervisor}}]] [[AND provincia = {{provincia}}]]",
            "viz": {"scalar.prefix": "$", "scalar.locale": "es"}
        },
        "ticket_promedio": {
            "name": "Ticket Promedio",
            "display": "scalar",
            "sql": "SELECT ROUND(SUM(ventas_brutas) / NULLIF(SUM(comandas), 0), 0) AS \"Ticket Promedio\" FROM bi_kpis_diarios WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} [[AND modelo = {{modelo}}]] [[AND supervisor = {{supervisor}}]] [[AND provincia = {{provincia}}]]",
            "viz": {"scalar.prefix": "$"}
        },
        "comandas_totales": {
            "name": "Comandas Totales",
            "display": "scalar",
            "sql": "SELECT SUM(comandas) AS \"Comandas\" FROM bi_kpis_diarios WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} [[AND modelo = {{modelo}}]] [[AND supervisor = {{supervisor}}]] [[AND provincia = {{provincia}}]]",
            "viz": {}
        },
        "evo_ventas_ratio": {
            "name": "Evolución Ventas + Ratio",
            "display": "combo",
            "sql": "SELECT fecha AS \"Fecha\", SUM(ventas_brutas) AS \"Ventas $\", ROUND(SUM(gastos_total)*100.0/NULLIF(SUM(ventas_brutas),0), 1) AS \"Ratio %\" FROM bi_kpis_diarios WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} [[AND modelo = {{modelo}}]] [[AND supervisor = {{supervisor}}]] [[AND provincia = {{provincia}}]] GROUP BY fecha ORDER BY fecha",
            "viz": {"graph.dimensions": ["Fecha"], "graph.metrics": ["Ventas $", "Ratio %"]}
        },
        "distribucion_modelo": {
            "name": "Distribución por Modelo",
            "display": "pie",
            "sql": "SELECT modelo AS \"Modelo\", ROUND(SUM(ventas_brutas)::numeric, 0) AS \"Ventas\" FROM bi_kpis_diarios WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} [[AND supervisor = {{supervisor}}]] [[AND provincia = {{provincia}}]] GROUP BY modelo ORDER BY \"Ventas\" DESC",
            "viz": {"pie.inner_radius": 50}
        },
        "efectivo_digital": {
            "name": "Efectivo vs Digital",
            "display": "pie",
            "sql": "SELECT 'Efectivo' AS \"Canal\", SUM(vtas_efectivo) AS \"Monto\" FROM bi_kpis_diarios WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} [[AND modelo = {{modelo}}]] [[AND supervisor = {{supervisor}}]] [[AND provincia = {{provincia}}]] UNION ALL SELECT 'Digital', SUM(vtas_online) FROM bi_kpis_diarios WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} [[AND modelo = {{modelo}}]] [[AND supervisor = {{supervisor}}]] [[AND provincia = {{provincia}}]]",
            "viz": {"pie.inner_radius": 50}
        },

        # Tab 2
        "ratio_gasto_venta": {
            "name": "Ratio Gasto / Venta Global",
            "display": "gauge",
            "sql": "SELECT ROUND(SUM(gastos_total)*100.0/NULLIF(SUM(ventas_brutas),0), 1) AS \"Ratio %\" FROM bi_kpis_diarios WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} [[AND modelo = {{modelo}}]] [[AND supervisor = {{supervisor}}]] [[AND provincia = {{provincia}}]]",
            "viz": {"gauge.segments": [{"min":0, "max":25, "color":"#38A169"}, {"min":25, "max":35, "color":"#D69E2E"}, {"min":35, "max":100, "color":"#E53E3E"}]}
        },
        "margen_bruto": {
            "name": "Margen Bruto Estimado",
            "display": "scalar",
            "sql": "SELECT ROUND(SUM(ventas_brutas) - COALESCE(SUM(gastos_total), 0), 0) AS \"Margen Bruto $\" FROM bi_kpis_diarios WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} [[AND modelo = {{modelo}}]] [[AND supervisor = {{supervisor}}]] [[AND provincia = {{provincia}}]]",
            "viz": {"scalar.prefix": "$"}
        },
        "estado_red": {
            "name": "Estado de la Red",
            "display": "pie",
            "sql": "SELECT status AS \"Estado\", COUNT(*) AS \"Sucursales\" FROM bi_store_scoring WHERE fecha = (SELECT MAX(fecha) FROM bi_store_scoring) GROUP BY status ORDER BY CASE status WHEN 'VERDE' THEN 1 WHEN 'AMARILLO' THEN 2 WHEN 'ROJO' THEN 3 END",
            "viz": {"pie.inner_radius": 50}
        },
        "productividad_laboral": {
            "name": "Productividad Laboral",
            "display": "row",
            "sql": "SELECT sucursal AS \"Sucursal\", ratio_productividad AS \"Productividad\" FROM bi_productividad_laboral WHERE mes = DATE_TRUNC('month', CURRENT_DATE - INTERVAL '1 month')::date [[AND modelo = {{modelo}}]] ORDER BY ratio_productividad ASC LIMIT 15",
            "viz": {}
        },
        "coverage_gaps": {
            "name": "Sucursales Sin Reporte",
            "display": "scalar",
            "sql": "SELECT COUNT(*) AS \"Sin Reporte\" FROM bi_coverage_gaps WHERE dias_sin_reporte >= 3",
            "viz": {}
        },

        # Tab 3
        "criticas": {
            "name": "Sucursales Críticas (Ratio >60%)",
            "display": "scalar",
            "sql": "SELECT COUNT(DISTINCT sucursal) AS \"Críticas\" FROM bi_kpis_diarios WHERE ratio_gasto_venta > 60 AND fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}}",
            "viz": {}
        },
        "anomalias_activas": {
            "name": "Anomalías Activas",
            "display": "scalar",
            "sql": "SELECT COUNT(*) AS \"Anomalías\" FROM bi_anomalias_operativas WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}}",
            "viz": {}
        },
        "top_10_riesgo": {
            "name": "Top 10 Sucursales en Riesgo",
            "display": "table",
            "sql": "SELECT k.sucursal AS \"Sucursal\", k.modelo AS \"Modelo\", ROUND(AVG(k.ratio_gasto_venta)::numeric, 1) AS \"Ratio %\", ROUND(SUM(k.ventas_brutas)::numeric, 0) AS \"Ventas $\", ROUND(AVG(sc.health_score)::numeric, 0) AS \"Score\", MAX(sc.status) AS \"Estado\" FROM bi_kpis_diarios k LEFT JOIN bi_store_scoring sc ON sc.sucursal = k.sucursal AND sc.fecha = k.fecha WHERE k.fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} GROUP BY k.sucursal, k.modelo ORDER BY AVG(k.ratio_gasto_venta) DESC NULLS LAST LIMIT 10",
            "viz": {
                "column_settings": {
                    '["name","Ratio %"]': {"number_style": "decimal", "decimals": 1, "suffix": "%"},
                    '["name","Ventas $"]': {"number_style": "currency", "currency": "ARS", "decimals": 0}
                }
            }
        },
        "gastos_pendientes": {
            "name": "Gastos Pendientes de Clasificar",
            "display": "scalar",
            "sql": "SELECT ROUND(SUM(monto)::numeric, 0) AS \"Pendientes $\" FROM bi_gastos_clasificados WHERE (categoria IS NULL OR categoria = 'Sin Clasificar') AND fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}}",
            "viz": {"scalar.prefix": "$"}
        }
    }

    card_ids = {}
    for key, c in cards.items():
        payload = {
            "name": c["name"],
            "display": c["display"],
            "dataset_query": native_query(c["sql"], COMMON_TAGS),
            "visualization_settings": c["viz"],
            "collection_id": collection_id
        }
        resp = mb.post("/api/card", payload)
        if "__error__" in resp:
            log.error(f"Failed to create card {key}: {resp}")
        else:
            card_ids[key] = resp.get("id")

    log.info("Creating dashboard...")
    dash_payload = {
        "name": DASHBOARD_NAMES[1],
        "description": "Panel Ejecutivo - TDE V2",
        "collection_id": collection_id,
    }
    dash_resp = mb.post("/api/dashboard", dash_payload)
    if "__error__" in dash_resp:
        raise Exception(f"Failed to create dashboard: {dash_resp}")
    dash_id = dash_resp.get("id")

    log.info("Setting up tabs and dashcards...")
    
    # Layout definition
    layout = [
        # Tab 1 (-1)
        {"key": "ventas_totales", "tab": -1, "row": 0, "col": 0, "size_x": 8, "size_y": 4},
        {"key": "ticket_promedio", "tab": -1, "row": 0, "col": 8, "size_x": 8, "size_y": 4},
        {"key": "comandas_totales", "tab": -1, "row": 0, "col": 16, "size_x": 8, "size_y": 4},
        {"key": "evo_ventas_ratio", "tab": -1, "row": 4, "col": 0, "size_x": 14, "size_y": 8},
        {"key": "distribucion_modelo", "tab": -1, "row": 4, "col": 14, "size_x": 5, "size_y": 8},
        {"key": "efectivo_digital", "tab": -1, "row": 4, "col": 19, "size_x": 5, "size_y": 8},
        
        # Tab 2 (-2)
        {"key": "ratio_gasto_venta", "tab": -2, "row": 0, "col": 0, "size_x": 8, "size_y": 5},
        {"key": "margen_bruto", "tab": -2, "row": 0, "col": 8, "size_x": 8, "size_y": 5},
        {"key": "estado_red", "tab": -2, "row": 0, "col": 16, "size_x": 8, "size_y": 5},
        {"key": "productividad_laboral", "tab": -2, "row": 5, "col": 0, "size_x": 14, "size_y": 7},
        {"key": "coverage_gaps", "tab": -2, "row": 5, "col": 14, "size_x": 10, "size_y": 7},
        
        # Tab 3 (-3)
        {"key": "criticas", "tab": -3, "row": 0, "col": 0, "size_x": 8, "size_y": 4},
        {"key": "anomalias_activas", "tab": -3, "row": 0, "col": 8, "size_x": 8, "size_y": 4},
        {"key": "gastos_pendientes", "tab": -3, "row": 0, "col": 16, "size_x": 8, "size_y": 4},
        {"key": "top_10_riesgo", "tab": -3, "row": 4, "col": 0, "size_x": 24, "size_y": 10},
    ]

    dashcards = []
    for i, item in enumerate(layout):
        if item["key"] in card_ids:
            dashcards.append({
                "id": -(i+1),
                "card_id": card_ids[item["key"]],
                "row": item["row"],
                "col": item["col"],
                "size_x": item["size_x"],
                "size_y": item["size_y"],
                "dashboard_tab_id": item["tab"],
                "parameter_mappings": []
            })

    parameters = [
        {"id": "p1", "name": "Fecha desde", "slug": "fecha_desde", "type": "date/single"},
        {"id": "p2", "name": "Fecha hasta", "slug": "fecha_hasta", "type": "date/single"},
        {"id": "p3", "name": "Modelo", "slug": "modelo", "type": "string/="},
        {"id": "p4", "name": "Supervisor", "slug": "supervisor", "type": "string/="},
        {"id": "p5", "name": "Provincia", "slug": "provincia", "type": "string/="}
    ]

    for dc in dashcards:
        mappings = []
        for p in parameters:
            mappings.append({
                "parameter_id": p["id"],
                "card_id": dc["card_id"],
                "target": ["variable", ["template-tag", p["slug"]]]
            })
        dc["parameter_mappings"] = mappings

    mb.put(f"/api/dashboard/{dash_id}", {
        "parameters": parameters,
        "dashcards": dashcards,
        "tabs": [
            {"id": -1, "name": "Ventas"},
            {"id": -2, "name": "Eficiencia"},
            {"id": -3, "name": "Alertas"}
        ]
    })
    
    log.info(f"Dashboard 1 created: {dash_id}")
    return dash_id

if __name__ == "__main__":
    mb = MB(MB_URL)
    mb.login()
    # If run standalone, put it in root (None) or some collection
    create_panel_ejecutivo(mb, None)
