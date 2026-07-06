import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import MB, MB_URL, MB_USER, MB_PASS, DB_ID, native_query, COMMON_TAGS, V2_COLLECTION_NAME, DASHBOARD_NAMES, log

def create_control_operaciones(mb: MB, collection_id: int) -> int:
    log.info("Creating Control Operaciones cards...")

    cards = {
        # Tab 1 - Ranking
        "ranking_completo": {
            "name": "Ranking Completo de Sucursales",
            "display": "table",
            "sql": "SELECT k.sucursal AS \"Sucursal\", k.modelo AS \"Modelo\", k.supervisor AS \"Supervisor\", ROUND(SUM(k.ventas_brutas)::numeric, 0) AS \"Ventas $\", ROUND(SUM(k.gastos_total)::numeric, 0) AS \"Gastos $\", ROUND(SUM(k.gastos_total)*100.0/NULLIF(SUM(k.ventas_brutas),0), 1) AS \"Ratio %\", ROUND(AVG(sc.health_score)::numeric, 0) AS \"Score\", MAX(sc.status) AS \"Estado\" FROM bi_kpis_diarios k LEFT JOIN bi_store_scoring sc ON sc.sucursal = k.sucursal AND sc.fecha = k.fecha WHERE k.fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} [[AND k.modelo = {{modelo}}]] [[AND k.supervisor = {{supervisor}}]] [[AND k.provincia = {{provincia}}]] [[AND k.sucursal = {{sucursal}}]] GROUP BY k.sucursal, k.modelo, k.supervisor ORDER BY \"Ratio %\" DESC NULLS LAST",
            "viz": {}
        },
        "mapa_calor": {
            "name": "Mapa de Calor Semanal",
            "display": "pivot",
            "sql": "SELECT sucursal AS \"Sucursal\", dia_semana AS \"Día\", ROUND(AVG(ventas_brutas)::numeric, 0) AS \"Venta Promedio\" FROM bi_kpis_diarios WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} [[AND modelo = {{modelo}}]] [[AND supervisor = {{supervisor}}]] [[AND sucursal = {{sucursal}}]] GROUP BY sucursal, dia_semana ORDER BY sucursal, CASE dia_semana WHEN 'Lunes' THEN 1 WHEN 'Martes' THEN 2 WHEN 'Miércoles' THEN 3 WHEN 'Jueves' THEN 4 WHEN 'Viernes' THEN 5 WHEN 'Sábado' THEN 6 WHEN 'Domingo' THEN 7 END",
            "viz": {}
        },
        "top_5_mejoras": {
            "name": "Top 5 Mejoras (Δ Score +)",
            "display": "table",
            "sql": "SELECT s1.sucursal AS \"Sucursal\", s1.health_score AS \"Score Actual\", s2.health_score AS \"Score Anterior\", ROUND((s1.health_score - s2.health_score)::numeric, 0) AS \"Δ Score\" FROM bi_store_scoring s1 JOIN bi_store_scoring s2 ON s1.sucursal = s2.sucursal AND s2.fecha = s1.fecha - 7 WHERE s1.fecha = (SELECT MAX(fecha) FROM bi_store_scoring) AND s1.health_score > s2.health_score ORDER BY (s1.health_score - s2.health_score) DESC LIMIT 5",
            "viz": {}
        },
        "top_5_caidas": {
            "name": "Top 5 Caídas (Δ Score -)",
            "display": "table",
            "sql": "SELECT s1.sucursal AS \"Sucursal\", s1.health_score AS \"Score Actual\", s2.health_score AS \"Score Anterior\", ROUND((s1.health_score - s2.health_score)::numeric, 0) AS \"Δ Score\" FROM bi_store_scoring s1 JOIN bi_store_scoring s2 ON s1.sucursal = s2.sucursal AND s2.fecha = s1.fecha - 7 WHERE s1.fecha = (SELECT MAX(fecha) FROM bi_store_scoring) AND s1.health_score < s2.health_score ORDER BY (s1.health_score - s2.health_score) ASC LIMIT 5",
            "viz": {}
        },

        # Tab 2 - Gastos
        "gasto_categoria": {
            "name": "Gasto Total por Categoría",
            "display": "row",
            "sql": "SELECT COALESCE(categoria, 'Sin Clasificar') AS \"Categoría\", ROUND(SUM(monto)::numeric, 0) AS \"Total $\" FROM bi_gastos_clasificados WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} [[AND sucursal = {{sucursal}}]] [[AND modelo = {{modelo}}]] GROUP BY categoria ORDER BY \"Total $\" DESC LIMIT 15",
            "viz": {}
        },
        "evo_gastos_diarios": {
            "name": "Evolución Gastos Diarios",
            "display": "area",
            "sql": "SELECT fecha AS \"Fecha\", COALESCE(categoria, 'Sin Clasificar') AS \"Categoría\", ROUND(SUM(monto)::numeric, 0) AS \"Monto $\" FROM bi_gastos_clasificados WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} [[AND sucursal = {{sucursal}}]] [[AND modelo = {{modelo}}]] GROUP BY fecha, categoria ORDER BY fecha",
            "viz": {"stackable.stack_type": "stacked"}
        },
        "top_20_gastos": {
            "name": "Top 20 Gastos del Período",
            "display": "table",
            "sql": "SELECT fecha AS \"Fecha\", sucursal AS \"Sucursal\", descripcion AS \"Descripción\", COALESCE(categoria, 'Sin Clasificar') AS \"Categoría\", ROUND(monto::numeric, 0) AS \"Monto $\", CASE WHEN es_riesgo THEN '🔴 Riesgo' ELSE '🟢 Normal' END AS \"Clasificación\" FROM bi_gastos_clasificados WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} [[AND sucursal = {{sucursal}}]] [[AND modelo = {{modelo}}]] ORDER BY monto DESC LIMIT 20",
            "viz": {}
        },
        "ratio_sucursal": {
            "name": "Ratio por Sucursal",
            "display": "row",
            "sql": "SELECT sucursal AS \"Sucursal\", ROUND(SUM(gastos_total)*100.0/NULLIF(SUM(ventas_brutas),0), 1) AS \"Ratio %\" FROM bi_kpis_diarios WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} [[AND modelo = {{modelo}}]] [[AND supervisor = {{supervisor}}]] GROUP BY sucursal ORDER BY \"Ratio %\" DESC",
            "viz": {}
        },
        "gastos_pendientes": {
            "name": "Gastos Pendientes de Clasificar",
            "display": "scalar",
            "sql": "SELECT ROUND(SUM(monto)::numeric, 0) AS \"Pendientes $\" FROM bi_gastos_clasificados WHERE (categoria IS NULL OR categoria = 'Sin Clasificar') AND fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} [[AND sucursal = {{sucursal}}]]",
            "viz": {"scalar.prefix": "$"}
        },

        # Tab 3 - Anomalías
        "anomalias_tipo": {
            "name": "Anomalías por Tipo",
            "display": "pie",
            "sql": "SELECT tipo_anomalia AS \"Tipo\", COUNT(*) AS \"Cantidad\" FROM bi_anomalias_operativas WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} [[AND sucursal = {{sucursal}}]] [[AND modelo = {{modelo}}]] GROUP BY tipo_anomalia ORDER BY \"Cantidad\" DESC",
            "viz": {"pie.inner_radius": 50}
        },
        "timeline_anomalias": {
            "name": "Timeline de Anomalías",
            "display": "line",
            "sql": "SELECT fecha AS \"Fecha\", COUNT(*) AS \"Anomalías\" FROM bi_anomalias_operativas WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} [[AND sucursal = {{sucursal}}]] [[AND modelo = {{modelo}}]] GROUP BY fecha ORDER BY fecha",
            "viz": {}
        },
        "anomalias_recientes": {
            "name": "Anomalías Recientes",
            "display": "table",
            "sql": "SELECT fecha AS \"Fecha\", sucursal AS \"Sucursal\", tipo_anomalia AS \"Tipo\", severidad AS \"Severidad\", motivo AS \"Motivo\" FROM bi_anomalias_operativas WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} [[AND sucursal = {{sucursal}}]] [[AND modelo = {{modelo}}]] ORDER BY fecha DESC, severidad DESC LIMIT 30",
            "viz": {}
        },
        "indice_estacionalidad": {
            "name": "Índice de Estacionalidad",
            "display": "line",
            "sql": "SELECT fecha AS \"Fecha\", sucursal AS \"Sucursal\", indice_estacionalidad AS \"Índice %\", CASE WHEN alerta_venta_baja_ajustada THEN 'ALERTA' ELSE 'Normal' END AS \"Estado\" FROM bi_indice_estacionalidad WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}} [[AND sucursal = {{sucursal}}]] ORDER BY fecha",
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
            log.error(f"Failed to create card {key}")

    log.info("Creating dashboard 2...")
    dash_payload = {
        "name": DASHBOARD_NAMES[2],
        "description": "Control Operativo - TDE V2",
        "collection_id": collection_id,
    }
    dash_resp = mb.post("/api/dashboard", dash_payload)
    dash_id = dash_resp.get("id")

    layout = [
        # Tab 1 (-1)
        {"key": "ranking_completo", "tab": -1, "row": 0, "col": 0, "size_x": 24, "size_y": 12},
        {"key": "mapa_calor", "tab": -1, "row": 12, "col": 0, "size_x": 12, "size_y": 6},
        {"key": "top_5_mejoras", "tab": -1, "row": 12, "col": 12, "size_x": 6, "size_y": 6},
        {"key": "top_5_caidas", "tab": -1, "row": 12, "col": 18, "size_x": 6, "size_y": 6},
        
        # Tab 2 (-2)
        {"key": "gasto_categoria", "tab": -2, "row": 0, "col": 0, "size_x": 12, "size_y": 8},
        {"key": "evo_gastos_diarios", "tab": -2, "row": 0, "col": 12, "size_x": 12, "size_y": 8},
        {"key": "ratio_sucursal", "tab": -2, "row": 8, "col": 0, "size_x": 16, "size_y": 4},
        {"key": "gastos_pendientes", "tab": -2, "row": 8, "col": 16, "size_x": 8, "size_y": 4},
        {"key": "top_20_gastos", "tab": -2, "row": 12, "col": 0, "size_x": 24, "size_y": 8},
        
        # Tab 3 (-3)
        {"key": "anomalias_tipo", "tab": -3, "row": 0, "col": 0, "size_x": 8, "size_y": 6},
        {"key": "timeline_anomalias", "tab": -3, "row": 0, "col": 8, "size_x": 16, "size_y": 6},
        {"key": "indice_estacionalidad", "tab": -3, "row": 6, "col": 0, "size_x": 24, "size_y": 6},
        {"key": "anomalias_recientes", "tab": -3, "row": 12, "col": 0, "size_x": 24, "size_y": 8},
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
        {"id": "p5", "name": "Provincia", "slug": "provincia", "type": "string/="},
        {"id": "p6", "name": "Sucursal", "slug": "sucursal", "type": "string/="}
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
            {"id": -1, "name": "Ranking"},
            {"id": -2, "name": "Gastos"},
            {"id": -3, "name": "Anomalías"}
        ]
    })
    return dash_id

if __name__ == "__main__":
    mb = MB(MB_URL)
    mb.login()
    create_control_operaciones(mb, None)
