import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import MB, MB_URL, MB_USER, MB_PASS, DB_ID, native_query, COMMON_TAGS, V2_COLLECTION_NAME, DASHBOARD_NAMES, log

def create_store_360(mb: MB, collection_id: int) -> int:
    log.info("Creating Store 360 cards...")

    cards = {
        # Tab 1 - Salud
        "health_score": {
            "name": "Health Score",
            "display": "gauge",
            "sql": "SELECT ROUND(health_score::numeric, 0) AS \"Score\" FROM bi_store_scoring WHERE sucursal = {{sucursal}} AND fecha = (SELECT MAX(fecha) FROM bi_store_scoring WHERE sucursal = {{sucursal}})",
            "viz": {"gauge.segments": [{"min":0, "max":40, "color":"#E53E3E"}, {"min":40, "max":70, "color":"#D69E2E"}, {"min":70, "max":100, "color":"#38A169"}]}
        },
        "delta_semanal": {
            "name": "Delta Semanal (Δ Score)",
            "display": "scalar",
            "sql": "SELECT s1.health_score - s2.health_score AS \"Δ Score\" FROM bi_store_scoring s1 JOIN bi_store_scoring s2 ON s1.sucursal = s2.sucursal AND s2.fecha = s1.fecha - 7 WHERE s1.sucursal = {{sucursal}} AND s1.fecha = (SELECT MAX(fecha) FROM bi_store_scoring WHERE sucursal = {{sucursal}})",
            "viz": {}
        },
        "explicabilidad_riesgo": {
            "name": "Explicabilidad de Riesgo",
            "display": "table",
            "sql": "SELECT tipo_anomalia AS \"Alerta\", COUNT(*) AS \"Ocurrencias\", MAX(motivo) AS \"Ejemplo\" FROM bi_anomalias_operativas WHERE sucursal = {{sucursal}} [[AND fecha >= {{fecha_desde}}]] [[AND fecha <= {{fecha_hasta}}]] GROUP BY tipo_anomalia ORDER BY \"Ocurrencias\" DESC",
            "viz": {}
        },
        "productividad_laboral": {
            "name": "Productividad Laboral",
            "display": "scalar",
            "sql": "SELECT ratio_productividad AS \"Productividad\", semaforo_productividad AS \"Estado\" FROM bi_productividad_laboral WHERE sucursal = {{sucursal}} AND mes = DATE_TRUNC('month', CURRENT_DATE - INTERVAL '1 month')::date",
            "viz": {}
        },

        # Tab 2 - Benchmark
        "ratio_vs_modelo": {
            "name": "Ratio vs Promedio del Modelo",
            "display": "line",
            "sql": "SELECT k.fecha AS \"Fecha\", ROUND(k.ratio_gasto_venta::numeric, 1) AS \"Ratio Sucursal %\", ROUND(AVG(k2.ratio_gasto_venta)::numeric, 1) AS \"Promedio Modelo %\" FROM bi_kpis_diarios k JOIN bi_kpis_diarios k2 ON k2.modelo = k.modelo AND k2.fecha = k.fecha WHERE k.sucursal = {{sucursal}} [[AND k.fecha >= {{fecha_desde}}]] [[AND k.fecha <= {{fecha_hasta}}]] GROUP BY k.fecha, k.ratio_gasto_venta ORDER BY k.fecha",
            "viz": {}
        },
        "posicion_ranking": {
            "name": "Posición en Ranking",
            "display": "scalar",
            "sql": "WITH ranked AS (SELECT sucursal, ROW_NUMBER() OVER (ORDER BY SUM(ventas_brutas) DESC) AS pos, COUNT(*) OVER () AS total FROM bi_kpis_diarios WHERE fecha >= CURRENT_DATE - 30 GROUP BY sucursal) SELECT pos || ' de ' || total AS \"Posición\" FROM ranked WHERE sucursal = {{sucursal}}",
            "viz": {}
        },
        "estacionalidad": {
            "name": "Estacionalidad",
            "display": "line",
            "sql": "SELECT fecha AS \"Fecha\", indice_estacionalidad AS \"Índice %\", 100 AS \"Normal\", 70 AS \"Umbral Bajo\" FROM bi_indice_estacionalidad WHERE sucursal = {{sucursal}} [[AND fecha >= {{fecha_desde}}]] [[AND fecha <= {{fecha_hasta}}]] ORDER BY fecha",
            "viz": {}
        },

        # Tab 3 - Timeline
        "evo_ventas": {
            "name": "Evolución de Ventas",
            "display": "line",
            "sql": "SELECT fecha AS \"Fecha\", ROUND(ventas_brutas::numeric, 0) AS \"Ventas $\" FROM bi_kpis_diarios WHERE sucursal = {{sucursal}} [[AND fecha >= {{fecha_desde}}]] [[AND fecha <= {{fecha_hasta}}]] ORDER BY fecha",
            "viz": {}
        },
        "gastos_categoria": {
            "name": "Gastos por Categoría",
            "display": "bar",
            "sql": "SELECT fecha AS \"Fecha\", COALESCE(categoria, 'Sin Clasificar') AS \"Categoría\", ROUND(SUM(monto)::numeric, 0) AS \"Monto $\" FROM bi_gastos_clasificados WHERE sucursal = {{sucursal}} [[AND fecha >= {{fecha_desde}}]] [[AND fecha <= {{fecha_hasta}}]] GROUP BY fecha, categoria ORDER BY fecha",
            "viz": {"stackable.stack_type": "stacked"}
        },
        "anomalias_detectadas": {
            "name": "Anomalías Detectadas",
            "display": "table",
            "sql": "SELECT fecha AS \"Fecha\", tipo_anomalia AS \"Tipo\", severidad AS \"Severidad\", motivo AS \"Motivo\" FROM bi_anomalias_operativas WHERE sucursal = {{sucursal}} [[AND fecha >= {{fecha_desde}}]] [[AND fecha <= {{fecha_hasta}}]] ORDER BY fecha DESC LIMIT 50",
            "viz": {}
        },
        "dias_sin_reporte": {
            "name": "Días Sin Reporte",
            "display": "scalar",
            "sql": "SELECT dias_sin_reporte AS \"Días\", pct_gap AS \"% Gap\" FROM bi_coverage_gaps WHERE sucursal = {{sucursal}}",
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

    log.info("Creating dashboard 4...")
    dash_payload = {
        "name": DASHBOARD_NAMES[4],
        "description": "Store 360 - TDE V2",
        "collection_id": collection_id,
    }
    dash_resp = mb.post("/api/dashboard", dash_payload)
    dash_id = dash_resp.get("id")

    layout = [
        # Tab 1 (-1)
        {"key": "health_score", "tab": -1, "row": 0, "col": 0, "size_x": 8, "size_y": 5},
        {"key": "delta_semanal", "tab": -1, "row": 0, "col": 8, "size_x": 6, "size_y": 5},
        {"key": "productividad_laboral", "tab": -1, "row": 0, "col": 14, "size_x": 10, "size_y": 5},
        {"key": "explicabilidad_riesgo", "tab": -1, "row": 5, "col": 0, "size_x": 24, "size_y": 7},
        
        # Tab 2 (-2)
        {"key": "posicion_ranking", "tab": -2, "row": 0, "col": 0, "size_x": 8, "size_y": 4},
        {"key": "ratio_vs_modelo", "tab": -2, "row": 4, "col": 0, "size_x": 12, "size_y": 8},
        {"key": "estacionalidad", "tab": -2, "row": 4, "col": 12, "size_x": 12, "size_y": 8},
        
        # Tab 3 (-3)
        {"key": "evo_ventas", "tab": -3, "row": 0, "col": 0, "size_x": 12, "size_y": 8},
        {"key": "gastos_categoria", "tab": -3, "row": 0, "col": 12, "size_x": 12, "size_y": 8},
        {"key": "dias_sin_reporte", "tab": -3, "row": 8, "col": 0, "size_x": 6, "size_y": 4},
        {"key": "anomalias_detectadas", "tab": -3, "row": 8, "col": 6, "size_x": 18, "size_y": 8},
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
        {"id": "p1", "name": "Sucursal", "slug": "sucursal", "type": "string/="},
        {"id": "p2", "name": "Fecha desde", "slug": "fecha_desde", "type": "date/single"},
        {"id": "p3", "name": "Fecha hasta", "slug": "fecha_hasta", "type": "date/single"}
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
            {"id": -1, "name": "Salud"},
            {"id": -2, "name": "Benchmark"},
            {"id": -3, "name": "Timeline"}
        ]
    })
    return dash_id

if __name__ == "__main__":
    mb = MB(MB_URL)
    mb.login()
    create_store_360(mb, None)
