import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import MB, MB_URL, MB_USER, MB_PASS, DB_ID, native_query, COMMON_TAGS, V2_COLLECTION_NAME, DASHBOARD_NAMES, log

def create_centro_forense(mb: MB, collection_id: int) -> int:
    log.info("Creating Centro Forense cards...")

    cards = {
        # Tab 1 - Auditoría
        "ventas_ratio_modelo": {
            "name": "Ventas y Ratio por Modelo",
            "display": "table",
            "sql": "SELECT modelo AS \"Modelo\", ROUND(SUM(ventas_brutas)::numeric, 0) AS \"Ventas $\", ROUND(SUM(gastos_total)::numeric, 0) AS \"Gastos $\", ROUND(SUM(gastos_total)*100.0/NULLIF(SUM(ventas_brutas),0), 1) AS \"Ratio %\", COUNT(DISTINCT sucursal) AS \"Sucursales\" FROM bi_kpis_diarios WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} [[AND provincia = {{provincia}}]] GROUP BY modelo ORDER BY \"Ratio %\" DESC NULLS LAST",
            "viz": {}
        },
        "ranking_riesgo": {
            "name": "Ranking de Sucursales por Riesgo",
            "display": "table",
            "sql": "SELECT k.sucursal AS \"Sucursal\", k.modelo AS \"Modelo\", k.provincia AS \"Provincia\", ROUND(SUM(k.ventas_brutas)::numeric, 0) AS \"Ventas $\", ROUND(SUM(k.gastos_total)::numeric, 0) AS \"Gastos $\", ROUND(SUM(k.gastos_total)*100.0/NULLIF(SUM(k.ventas_brutas),0), 1) AS \"Ratio %\", ROUND(AVG(sc.health_score)::numeric, 0) AS \"Score\", MAX(sc.status) AS \"Estado\" FROM bi_kpis_diarios k LEFT JOIN bi_store_scoring sc ON sc.sucursal = k.sucursal AND sc.fecha = k.fecha WHERE k.fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} [[AND k.modelo = {{modelo}}]] [[AND k.provincia = {{provincia}}]] GROUP BY k.sucursal, k.modelo, k.provincia ORDER BY \"Ratio %\" DESC NULLS LAST",
            "viz": {}
        },
        "composicion_ventas": {
            "name": "Composición de Ventas (Efectivo vs Digital)",
            "display": "bar",
            "sql": "SELECT fecha AS \"Fecha\", ROUND(SUM(vtas_efectivo)::numeric, 0) AS \"Efectivo $\", ROUND(SUM(vtas_online)::numeric, 0) AS \"Digital $\", ROUND(SUM(vtas_efectivo)*100.0/NULLIF(SUM(ventas_brutas),0), 1) AS \"% Efectivo\" FROM bi_kpis_diarios WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} [[AND sucursal = {{sucursal}}]] [[AND modelo = {{modelo}}]] GROUP BY fecha ORDER BY fecha",
            "viz": {"stackable.stack_type": "stacked"}
        },
        "top_15_gastos": {
            "name": "Top 15 Gastos del Período",
            "display": "table",
            "sql": "SELECT fecha AS \"Fecha\", sucursal AS \"Sucursal\", descripcion AS \"Descripción\", COALESCE(categoria, 'Sin Clasificar') AS \"Categoría\", ROUND(monto::numeric, 0) AS \"Monto $\", CASE WHEN es_riesgo THEN '🔴 Riesgo' ELSE '🟢 Normal' END AS \"Clasificación\" FROM bi_gastos_clasificados WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} [[AND sucursal = {{sucursal}}]] [[AND modelo = {{modelo}}]] ORDER BY monto DESC LIMIT 15",
            "viz": {}
        },
        "detalle_movimientos": {
            "name": "Detalle de Movimientos",
            "display": "table",
            "sql": "SELECT fecha AS \"Fecha\", turno AS \"Turno\", sucursal AS \"Sucursal\", descripcion AS \"Descripción\", COALESCE(categoria, 'Sin Clasificar') AS \"Categoría\", ROUND(monto::numeric, 0) AS \"Monto $\", CASE WHEN es_riesgo THEN '🔴 Alto Riesgo' ELSE CASE WHEN monto > (SELECT PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY monto) FROM bi_gastos_clasificados WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}}) THEN '🟡 Revisar' ELSE '🟢 Normal' END END AS \"Nivel de Riesgo\" FROM bi_gastos_clasificados WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} [[AND sucursal = {{sucursal}}]] [[AND modelo = {{modelo}}]] ORDER BY es_riesgo DESC, monto DESC",
            "viz": {}
        },

        # Tab 2 - CFO / EBITDA
        "ebitda_margin": {
            "name": "EBITDA Margin",
            "display": "gauge",
            "sql": "SELECT ROUND((SUM(ventas_brutas) - SUM(gastos_total)) * 100.0 / NULLIF(SUM(ventas_brutas), 0), 1) AS \"EBITDA Margin %\" FROM bi_kpis_diarios WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} [[AND modelo = {{modelo}}]] [[AND sucursal = {{sucursal}}]]",
            "viz": {"gauge.segments": [{"min":0, "max":5, "color":"#E53E3E"}, {"min":5, "max":15, "color":"#D69E2E"}, {"min":15, "max":100, "color":"#38A169"}]}
        },
        "ventas_vs_gastos": {
            "name": "Ventas vs Gastos Acumulados",
            "display": "combo",
            "sql": "SELECT DATE_TRUNC('month', fecha)::date AS \"Mes\", ROUND(SUM(ventas_brutas)::numeric, 0) AS \"Ventas $\", ROUND(SUM(gastos_total)::numeric, 0) AS \"Gastos $\", ROUND(SUM(gastos_total)*100.0/NULLIF(SUM(ventas_brutas),0), 1) AS \"COGS %\" FROM bi_kpis_diarios WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} [[AND modelo = {{modelo}}]] GROUP BY DATE_TRUNC('month', fecha) ORDER BY \"Mes\"",
            "viz": {"graph.dimensions": ["Mes"], "graph.metrics": ["Ventas $", "Gastos $", "COGS %"]}
        },
        "cash_skimming": {
            "name": "Cash Skimming Estimado",
            "display": "scalar",
            "sql": "-- TODO: Replace with v_reconciliacion_caja when available\nSELECT ROUND(SUM(CASE WHEN vtas_efectivo > 0 AND gastos_total = 0 THEN vtas_efectivo * 0.21 ELSE 0 END)::numeric, 0) AS \"Skimming Estimado $\" FROM bi_kpis_diarios WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} AND ratio_gasto_venta > 60",
            "viz": {"scalar.prefix": "$"}
        },
        "decomiso_vs_produccion": {
            "name": "Decomiso vs Producción",
            "display": "bar",
            "sql": "-- TODO: Replace with v_triangulacion_merma when available\nSELECT sucursal AS \"Sucursal\", ROUND(SUM(gastos_riesgo)::numeric, 0) AS \"Gastos Riesgo $\", ROUND(SUM(gastos_total - gastos_riesgo)::numeric, 0) AS \"Gastos Normales $\" FROM bi_kpis_diarios WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} [[AND modelo = {{modelo}}]] GROUP BY sucursal ORDER BY SUM(gastos_riesgo) DESC LIMIT 15",
            "viz": {"stackable.stack_type": "stacked"}
        },

        # Tab 3 - Detalle Profundo
        "scatter_venta_gasto": {
            "name": "Scatter Venta vs Gasto",
            "display": "scatter",
            "sql": "SELECT sucursal AS \"Sucursal\", ROUND(SUM(ventas_brutas)::numeric, 0) AS \"Ventas $\", ROUND(SUM(gastos_total)::numeric, 0) AS \"Gastos $\" FROM bi_kpis_diarios WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} [[AND modelo = {{modelo}}]] GROUP BY sucursal",
            "viz": {"graph.dimensions": ["Ventas $"], "graph.metrics": ["Gastos $"]}
        },
        "auditoria_nominas": {
            "name": "Auditoría de Nóminas",
            "display": "table",
            "sql": "SELECT sucursal AS \"Sucursal\", modelo AS \"Modelo\", ROUND(SUM(monto)::numeric, 0) AS \"Total Nómina $\", COUNT(*) AS \"Registros\" FROM bi_gastos_clasificados WHERE (categoria ILIKE '%sueldo%' OR categoria ILIKE '%jornal%' OR categoria_cfo = 'Nómina y Cargas Sociales') AND fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} [[AND sucursal = {{sucursal}}]] [[AND modelo = {{modelo}}]] GROUP BY sucursal, modelo ORDER BY \"Total Nómina $\" DESC",
            "viz": {}
        },
        "drift_proveedores": {
            "name": "Drift de Precios Proveedores",
            "display": "row",
            "sql": "-- TODO: Replace with v_auditoria_proveedores when available\nSELECT COALESCE(categoria, 'Sin Categoría') AS \"Categoría\", ROUND(AVG(monto)::numeric, 0) AS \"Gasto Promedio $\", COUNT(*) AS \"Transacciones\" FROM bi_gastos_clasificados WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} AND NOT es_riesgo [[AND modelo = {{modelo}}]] GROUP BY categoria ORDER BY \"Gasto Promedio $\" DESC LIMIT 10",
            "viz": {}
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
        if "__error__" not in resp:
            card_ids[key] = resp.get("id")
        else:
            log.error(f"Failed to create card {key}: {resp}")

    log.info("Creating dashboard 3...")
    dash_payload = {
        "name": DASHBOARD_NAMES[3],
        "description": "Centro Forense - TDE V2",
        "collection_id": collection_id,
    }
    dash_resp = mb.post("/api/dashboard", dash_payload)
    dash_id = dash_resp.get("id")

    layout = [
        # Tab 1 (-1)
        {"key": "ventas_ratio_modelo", "tab": -1, "row": 0, "col": 0, "size_x": 12, "size_y": 6},
        {"key": "composicion_ventas", "tab": -1, "row": 0, "col": 12, "size_x": 12, "size_y": 6},
        {"key": "ranking_riesgo", "tab": -1, "row": 6, "col": 0, "size_x": 24, "size_y": 8},
        {"key": "top_15_gastos", "tab": -1, "row": 14, "col": 0, "size_x": 12, "size_y": 8},
        {"key": "detalle_movimientos", "tab": -1, "row": 14, "col": 12, "size_x": 12, "size_y": 8},
        
        # Tab 2 (-2)
        {"key": "ebitda_margin", "tab": -2, "row": 0, "col": 0, "size_x": 8, "size_y": 5},
        {"key": "cash_skimming", "tab": -2, "row": 0, "col": 8, "size_x": 8, "size_y": 5},
        {"key": "ventas_vs_gastos", "tab": -2, "row": 5, "col": 0, "size_x": 14, "size_y": 8},
        {"key": "decomiso_vs_produccion", "tab": -2, "row": 5, "col": 14, "size_x": 10, "size_y": 8},
        
        # Tab 3 (-3)
        {"key": "scatter_venta_gasto", "tab": -3, "row": 0, "col": 0, "size_x": 12, "size_y": 8},
        {"key": "drift_proveedores", "tab": -3, "row": 0, "col": 12, "size_x": 12, "size_y": 8},
        {"key": "auditoria_nominas", "tab": -3, "row": 8, "col": 0, "size_x": 24, "size_y": 8},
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
        {"id": "p4", "name": "Sucursal", "slug": "sucursal", "type": "string/="},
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
            {"id": -1, "name": "Auditoría"},
            {"id": -2, "name": "CFO / EBITDA"},
            {"id": -3, "name": "Detalle Profundo"}
        ]
    })
    return dash_id

if __name__ == "__main__":
    mb = MB(MB_URL)
    mb.login()
    create_centro_forense(mb, None)
