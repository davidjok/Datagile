#!/usr/bin/env python3
"""
create_new_cards.py — Implementa las 10 nuevas cards del rediseño BI AuditFlow.

Cards objetivo:
  1. [EXEC] Top Deterioro 7 Dias
  2. [EXEC] Top Mejora 7 Dias
  3. [EXEC] Indice de Salud de Sucursal
  4. [EXEC] Benchmark Franquicia vs Propia
  5. [OPS]  Radar Supervisor
  6. [OPS]  Costo Estructural vs Variable
  7. [OPS]  Heatmap Gastos-Ventas por Semana
  8. [OPS]  Deteccion Temprana Desvios
  9. [EXEC] Mapa Operacional Red
  10.[EXEC] Ticket Promedio Tendencia por Modelo

Usa SOLO urllib.request (stdlib). NO requests.
"""

import urllib.request
import json
import sys

BASE = "http://localhost:3000"
METABASE_USER = "david@datalive.com"
METABASE_PASS = "DatalivePassword2026!"
DB_ID = 2  # "Datalive" PostgreSQL

# Collection IDs
COL_EJECUTIVO = 7
COL_OPERATIVO = 9   # Disciplina Operativa
COL_GASTOS = 8      # Gestion Gastos


def api(method, path, body=None, token=None):
    url = f"{BASE}{path}"
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("X-Metabase-Session", token)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def create_card(token, name, collection_id, display, sql, template_tags=None, viz_settings=None):
    """Crea una card SQL nativa en Metabase."""
    tags = template_tags or {}
    body = {
        "name": name,
        "collection_id": collection_id,
        "display": display,
        "dataset_query": {
            "database": DB_ID,
            "type": "native",
            "native": {
                "query": sql,
                "template-tags": tags,
            },
        },
        "visualization_settings": viz_settings or {},
    }
    result = api("POST", "/api/card", body=body, token=token)
    return result["id"]


# ─── QUERIES SQL ─────────────────────────────────────────────────────────────

SQL_TOP_DETERIORO = """
-- [EXEC] Top Deterioro 7 Dias
-- Sucursales con mayor caida % de ventas vs semana anterior
SELECT
    k_actual.sucursal,
    k_actual.modelo,
    k_actual.supervisor,
    ROUND(SUM(k_actual.ventas_brutas)::numeric, 0) AS ventas_esta_semana,
    ROUND(SUM(k_ant.ventas_brutas)::numeric, 0)    AS ventas_semana_anterior,
    ROUND(
        (SUM(k_actual.ventas_brutas) - SUM(k_ant.ventas_brutas))
        * 100.0 / NULLIF(SUM(k_ant.ventas_brutas), 0)
    ::numeric, 1) AS variacion_pct
FROM v_kpis_diarios k_actual
LEFT JOIN v_kpis_diarios k_ant
    ON k_ant.sucursal = k_actual.sucursal
    AND k_ant.fecha = k_actual.fecha - INTERVAL '7 days'
WHERE k_actual.fecha BETWEEN CURRENT_DATE - INTERVAL '6 days' AND CURRENT_DATE
  [[AND k_actual.modelo = {{modelo}}]]
  [[AND k_actual.supervisor = {{supervisor}}]]
GROUP BY k_actual.sucursal, k_actual.modelo, k_actual.supervisor
HAVING SUM(k_ant.ventas_brutas) > 0
ORDER BY variacion_pct ASC
LIMIT 10
"""

SQL_TOP_MEJORA = """
-- [EXEC] Top Mejora 7 Dias
-- Sucursales con mayor crecimiento % de ventas vs semana anterior
SELECT
    k_actual.sucursal,
    k_actual.modelo,
    k_actual.supervisor,
    ROUND(SUM(k_actual.ventas_brutas)::numeric, 0) AS ventas_esta_semana,
    ROUND(SUM(k_ant.ventas_brutas)::numeric, 0)    AS ventas_semana_anterior,
    ROUND(
        (SUM(k_actual.ventas_brutas) - SUM(k_ant.ventas_brutas))
        * 100.0 / NULLIF(SUM(k_ant.ventas_brutas), 0)
    ::numeric, 1) AS variacion_pct
FROM v_kpis_diarios k_actual
LEFT JOIN v_kpis_diarios k_ant
    ON k_ant.sucursal = k_actual.sucursal
    AND k_ant.fecha = k_actual.fecha - INTERVAL '7 days'
WHERE k_actual.fecha BETWEEN CURRENT_DATE - INTERVAL '6 days' AND CURRENT_DATE
  [[AND k_actual.modelo = {{modelo}}]]
  [[AND k_actual.supervisor = {{supervisor}}]]
GROUP BY k_actual.sucursal, k_actual.modelo, k_actual.supervisor
HAVING SUM(k_ant.ventas_brutas) > 0
ORDER BY variacion_pct DESC
LIMIT 10
"""

SQL_INDICE_SALUD = """
-- [EXEC] Indice de Salud de Sucursal
-- Score compuesto: tendencia ventas + ratio gasto + regularidad operativa
-- Escala 0-100: >70 verde, 40-70 amarillo, <40 rojo
SELECT
    sucursal,
    modelo,
    supervisor,
    provincia,
    ROUND(ventas_semana::numeric, 0)    AS ventas_semana,
    ROUND(ratio_gasto_pct::numeric, 1)  AS ratio_gasto_pct,
    dias_activos,
    ROUND(score_ventas::numeric, 0)     AS score_ventas,
    ROUND(score_ratio::numeric, 0)      AS score_ratio,
    ROUND(score_regularidad::numeric, 0) AS score_regularidad,
    ROUND((score_ventas + score_ratio + score_regularidad) / 3::numeric, 0) AS score_total,
    CASE
        WHEN (score_ventas + score_ratio + score_regularidad) / 3 >= 70 THEN 'VERDE'
        WHEN (score_ventas + score_ratio + score_regularidad) / 3 >= 40 THEN 'AMARILLO'
        ELSE 'ROJO'
    END AS semaforo
FROM (
    SELECT
        sucursal,
        modelo,
        supervisor,
        provincia,
        SUM(ventas_brutas)  AS ventas_semana,
        CASE
            WHEN SUM(ventas_brutas) > 0
            THEN SUM(gastos_total) * 100.0 / SUM(ventas_brutas)
            ELSE 999
        END AS ratio_gasto_pct,
        COUNT(DISTINCT fecha) AS dias_activos,
        -- score_ventas: 100 si venta > promedio red, decrece linealmente
        LEAST(100, GREATEST(0,
            50 + (SUM(ventas_brutas) - 500000) / 10000.0
        )) AS score_ventas,
        -- score_ratio: 100 si ratio < 20%, 0 si ratio > 60%
        LEAST(100, GREATEST(0,
            100 - CASE
                WHEN SUM(ventas_brutas) > 0
                THEN (SUM(gastos_total) * 100.0 / SUM(ventas_brutas) - 20) * 2.5
                ELSE 100
            END
        )) AS score_ratio,
        -- score_regularidad: 100/7 * dias_activos
        LEAST(100, COUNT(DISTINCT fecha) * 100.0 / 7) AS score_regularidad
    FROM v_kpis_diarios
    WHERE fecha BETWEEN CURRENT_DATE - INTERVAL '6 days' AND CURRENT_DATE
      [[AND modelo = {{modelo}}]]
      [[AND supervisor = {{supervisor}}]]
    GROUP BY sucursal, modelo, supervisor, provincia
) sub
ORDER BY score_total DESC
"""

SQL_BENCHMARK_MODELO = """
-- [EXEC] Benchmark Franquicia vs Propia — Ticket Promedio Semanal
-- Line chart: una linea por modelo, ultimas 8 semanas
SELECT
    DATE_TRUNC('week', fecha)::date AS semana,
    modelo,
    ROUND(SUM(ventas_brutas) / NULLIF(SUM(comandas), 0)::numeric, 0) AS ticket_promedio,
    COUNT(DISTINCT sucursal)                                           AS sucursales_activas,
    ROUND(SUM(ventas_brutas)::numeric, 0)                              AS ventas_totales
FROM v_kpis_diarios
WHERE fecha >= CURRENT_DATE - INTERVAL '56 days'
  AND modelo IN ('FRANQUICIA', 'PROPIA', 'COFO', 'WAREHOUSE')
  [[AND modelo = {{modelo}}]]
  [[AND supervisor = {{supervisor}}]]
GROUP BY DATE_TRUNC('week', fecha), modelo
ORDER BY semana ASC, modelo
"""

SQL_RADAR_SUPERVISOR = """
-- [OPS] Radar Supervisor — Tabla pivot supervisor x KPI
-- Muestra ticket promedio, ratio gasto, sucursales activas, tendencia
SELECT
    supervisor,
    COUNT(DISTINCT sucursal)                                               AS sucursales_activas,
    ROUND(SUM(ventas_brutas)::numeric, 0)                                  AS ventas_totales,
    ROUND(SUM(ventas_brutas) / NULLIF(COUNT(DISTINCT sucursal), 0)::numeric, 0) AS ventas_por_sucursal,
    ROUND(SUM(ventas_brutas) / NULLIF(SUM(comandas), 0)::numeric, 0)       AS ticket_promedio,
    ROUND(SUM(gastos_total) * 100.0 / NULLIF(SUM(ventas_brutas), 0)::numeric, 1) AS ratio_gasto_pct,
    COUNT(DISTINCT CASE WHEN semaforo_gasto = 'ROJO'    THEN sucursal END) AS sucursales_rojo,
    COUNT(DISTINCT CASE WHEN semaforo_gasto = 'AMARILLO' THEN sucursal END) AS sucursales_amarillo,
    COUNT(DISTINCT CASE WHEN semaforo_gasto = 'VERDE'   THEN sucursal END) AS sucursales_verde
FROM v_kpis_diarios
WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}}
  AND supervisor IS NOT NULL
  AND supervisor != ''
  [[AND modelo = {{modelo}}]]
GROUP BY supervisor
ORDER BY ventas_totales DESC
"""

SQL_COSTO_ESTRUCTURAL = """
-- [OPS] Costo Estructural vs Variable — Stacked bar mensual por sucursal
-- Categorias estructurales: ESTRUCTURAL, Sueldos, Alquiler
-- Variables: todo lo demas
SELECT
    DATE_TRUNC('month', gc.fecha)::date AS mes,
    gc.sucursal,
    gc.modelo,
    ROUND(SUM(CASE
        WHEN gc.categoria IN ('ESTRUCTURAL', 'Sueldos', 'Alquiler')
        THEN gc.monto ELSE 0
    END)::numeric, 0) AS gasto_estructural,
    ROUND(SUM(CASE
        WHEN gc.categoria NOT IN ('ESTRUCTURAL', 'Sueldos', 'Alquiler')
        THEN gc.monto ELSE 0
    END)::numeric, 0) AS gasto_variable,
    ROUND(SUM(gc.monto)::numeric, 0) AS gasto_total
FROM v_gastos_clasificados gc
WHERE gc.fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}}
  [[AND gc.sucursal = {{sucursal}}]]
  [[AND gc.modelo = {{modelo}}]]
GROUP BY DATE_TRUNC('month', gc.fecha), gc.sucursal, gc.modelo
ORDER BY mes ASC, gasto_total DESC
"""

SQL_HEATMAP_GASTOS = """
-- [OPS] Heatmap Gastos/Ventas — Pivot sucursal x semana con ratio
-- Retorna un registro por (sucursal, semana) con ratio colorizable
SELECT
    sucursal,
    modelo,
    DATE_TRUNC('week', fecha)::date              AS semana,
    ROUND(SUM(gastos_total)::numeric, 0)          AS gastos,
    ROUND(SUM(ventas_brutas)::numeric, 0)         AS ventas,
    ROUND(SUM(gastos_total) * 100.0 / NULLIF(SUM(ventas_brutas), 0)::numeric, 1) AS ratio_pct,
    MAX(semaforo_gasto)                           AS semaforo
FROM v_kpis_diarios
WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}}
  [[AND modelo = {{modelo}}]]
  [[AND supervisor = {{supervisor}}]]
GROUP BY sucursal, modelo, DATE_TRUNC('week', fecha)
ORDER BY semana DESC, ratio_pct DESC
LIMIT 500
"""

SQL_DETECCION_DESVIOS = """
-- [OPS] Deteccion Temprana Desvios — gastos que superan media + 2 desviaciones
-- Identifica gastos anomalos por tipo de categoria
SELECT
    gc.fecha,
    gc.sucursal,
    gc.modelo,
    gc.supervisor,
    gc.categoria,
    gc.descripcion,
    ROUND(gc.monto::numeric, 0)      AS monto,
    ROUND(stats.media::numeric, 0)   AS media_categoria,
    ROUND(stats.desvio::numeric, 0)  AS desvio_estandar,
    ROUND((gc.monto - stats.media) / NULLIF(stats.desvio, 0)::numeric, 1) AS sigma,
    CASE
        WHEN gc.monto > stats.media + 3 * stats.desvio THEN 'CRITICO (>3σ)'
        WHEN gc.monto > stats.media + 2 * stats.desvio THEN 'ALERTA (>2σ)'
        ELSE 'NORMAL'
    END AS nivel_alerta
FROM v_gastos_clasificados gc
JOIN (
    SELECT
        categoria,
        AVG(monto)    AS media,
        STDDEV(monto) AS desvio
    FROM v_gastos_clasificados
    WHERE fecha >= CURRENT_DATE - INTERVAL '90 days'
    GROUP BY categoria
    HAVING COUNT(*) >= 3
) stats ON stats.categoria = gc.categoria
WHERE gc.fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}}
  AND gc.monto > stats.media + 2 * stats.desvio
  [[AND gc.sucursal = {{sucursal}}]]
  [[AND gc.modelo = {{modelo}}]]
ORDER BY sigma DESC
LIMIT 50
"""

SQL_MAPA_OPERACIONAL = """
-- [EXEC] Mapa Operacional Red — tabla con estado de cada sucursal
SELECT
    k.sucursal,
    k.modelo,
    k.supervisor,
    k.provincia,
    ROUND(SUM(k.ventas_brutas)::numeric, 0)                AS ventas_semana,
    ROUND(SUM(k.ventas_brutas) / NULLIF(SUM(k.comandas), 0)::numeric, 0) AS ticket_promedio,
    ROUND(SUM(k.gastos_total) * 100.0 / NULLIF(SUM(k.ventas_brutas), 0)::numeric, 1) AS ratio_gasto_pct,
    COUNT(DISTINCT k.fecha)                                AS dias_activos,
    -- Tendencia: comparar primera mitad vs segunda mitad de la semana
    ROUND(
        (SUM(CASE WHEN k.fecha >= CURRENT_DATE - INTERVAL '3 days' THEN k.ventas_brutas ELSE 0 END)
         - SUM(CASE WHEN k.fecha < CURRENT_DATE - INTERVAL '3 days'  THEN k.ventas_brutas ELSE 0 END))
        * 100.0 / NULLIF(
            SUM(CASE WHEN k.fecha < CURRENT_DATE - INTERVAL '3 days' THEN k.ventas_brutas ELSE 0 END), 0)
    ::numeric, 1) AS tendencia_pct,
    CASE
        WHEN SUM(k.gastos_total) * 100.0 / NULLIF(SUM(k.ventas_brutas), 0) > 40 THEN 'ROJO'
        WHEN SUM(k.gastos_total) * 100.0 / NULLIF(SUM(k.ventas_brutas), 0) > 25 THEN 'AMARILLO'
        ELSE 'VERDE'
    END AS semaforo,
    CASE
        WHEN COUNT(DISTINCT k.fecha) < 5                                             THEN 'REVISAR OPERACION'
        WHEN SUM(k.gastos_total) * 100.0 / NULLIF(SUM(k.ventas_brutas), 0) > 40     THEN 'AUDITAR GASTOS'
        WHEN SUM(k.gastos_total) * 100.0 / NULLIF(SUM(k.ventas_brutas), 0) > 25     THEN 'MONITOREAR'
        ELSE 'OK'
    END AS accion_requerida
FROM v_kpis_diarios k
WHERE k.fecha BETWEEN CURRENT_DATE - INTERVAL '6 days' AND CURRENT_DATE
  [[AND k.modelo = {{modelo}}]]
  [[AND k.supervisor = {{supervisor}}]]
  [[AND k.provincia = {{provincia}}]]
GROUP BY k.sucursal, k.modelo, k.supervisor, k.provincia
ORDER BY ratio_gasto_pct DESC NULLS LAST
"""

SQL_TICKET_TENDENCIA = """
-- [EXEC] Ticket Promedio Tendencia por Modelo — ultimas 8 semanas
-- Line chart doble con benchmark de la red
SELECT
    DATE_TRUNC('week', fecha)::date AS semana,
    COALESCE(modelo, 'SIN MODELO')  AS modelo,
    ROUND(SUM(ventas_brutas) / NULLIF(SUM(comandas), 0)::numeric, 0) AS ticket_promedio,
    COUNT(DISTINCT sucursal)                                           AS sucursales,
    ROUND(SUM(ventas_brutas)::numeric, 0)                              AS ventas_totales
FROM v_kpis_diarios
WHERE fecha >= CURRENT_DATE - INTERVAL '56 days'
  AND comandas > 0
  [[AND modelo = {{modelo}}]]
  [[AND supervisor = {{supervisor}}]]
GROUP BY DATE_TRUNC('week', fecha), COALESCE(modelo, 'SIN MODELO')
ORDER BY semana ASC, modelo
"""

# ─── TEMPLATE-TAGS REUSABLES ─────────────────────────────────────────────────

def tags_modelo_supervisor():
    return {
        "modelo": {
            "id": "modelo", "name": "modelo", "display-name": "Modelo",
            "type": "text", "required": False
        },
        "supervisor": {
            "id": "supervisor", "name": "supervisor", "display-name": "Supervisor",
            "type": "text", "required": False
        },
    }


def tags_fecha_modelo_supervisor():
    t = tags_modelo_supervisor()
    t["fecha_desde"] = {
        "id": "fecha_desde", "name": "fecha_desde", "display-name": "Fecha Desde",
        "type": "date", "required": False
    }
    t["fecha_hasta"] = {
        "id": "fecha_hasta", "name": "fecha_hasta", "display-name": "Fecha Hasta",
        "type": "date", "required": False
    }
    return t


def tags_completos():
    t = tags_fecha_modelo_supervisor()
    t["sucursal"] = {
        "id": "sucursal", "name": "sucursal", "display-name": "Sucursal",
        "type": "text", "required": False
    }
    t["provincia"] = {
        "id": "provincia", "name": "provincia", "display-name": "Provincia",
        "type": "text", "required": False
    }
    return t


# ─── VIZ SETTINGS ────────────────────────────────────────────────────────────

VIZ_TABLE = {}

VIZ_LINE_MODELO = {
    "graph.dimensions": ["semana", "modelo"],
    "graph.metrics": ["ticket_promedio"],
    "graph.x_axis.title_text": "Semana",
    "graph.y_axis.title_text": "Ticket Promedio ($)",
}

VIZ_ROW_RANKING = {
    "graph.dimensions": ["sucursal"],
    "graph.metrics": ["ventas_esta_semana"],
    "graph.x_axis.title_text": "Ventas ($)",
}

VIZ_BAR_STACKED = {
    "graph.dimensions": ["mes", "sucursal"],
    "graph.metrics": ["gasto_estructural", "gasto_variable"],
    "stackable.stack_type": "stacked",
}

VIZ_TABLE_HEATMAP = {}  # tabla plana — Metabase no tiene heatmap nativo, usar tabla


# ─── MAIN ────────────────────────────────────────────────────────────────────

def main():
    print("Autenticando en Metabase...")
    token = api("POST", "/api/session", {
        "username": METABASE_USER, "password": METABASE_PASS
    })["id"]
    print(f"Token: {token[:8]}...")

    created = []

    cards_spec = [
        {
            "name": "[EXEC] Top Deterioro 7 Dias",
            "collection": COL_EJECUTIVO,
            "display": "row",
            "sql": SQL_TOP_DETERIORO,
            "tags": tags_modelo_supervisor(),
            "viz": VIZ_ROW_RANKING,
        },
        {
            "name": "[EXEC] Top Mejora 7 Dias",
            "collection": COL_EJECUTIVO,
            "display": "row",
            "sql": SQL_TOP_MEJORA,
            "tags": tags_modelo_supervisor(),
            "viz": VIZ_ROW_RANKING,
        },
        {
            "name": "[EXEC] Indice de Salud de Sucursal",
            "collection": COL_EJECUTIVO,
            "display": "table",
            "sql": SQL_INDICE_SALUD,
            "tags": tags_modelo_supervisor(),
            "viz": VIZ_TABLE,
        },
        {
            "name": "[EXEC] Benchmark Franquicia vs Propia",
            "collection": COL_EJECUTIVO,
            "display": "line",
            "sql": SQL_BENCHMARK_MODELO,
            "tags": tags_modelo_supervisor(),
            "viz": VIZ_LINE_MODELO,
        },
        {
            "name": "[OPS] Radar Supervisor",
            "collection": COL_OPERATIVO,
            "display": "table",
            "sql": SQL_RADAR_SUPERVISOR,
            "tags": {
                "fecha_desde": {"id": "fecha_desde", "name": "fecha_desde", "display-name": "Fecha Desde", "type": "date", "required": False},
                "fecha_hasta": {"id": "fecha_hasta", "name": "fecha_hasta", "display-name": "Fecha Hasta", "type": "date", "required": False},
                "modelo": {"id": "modelo", "name": "modelo", "display-name": "Modelo", "type": "text", "required": False},
            },
            "viz": VIZ_TABLE,
        },
        {
            "name": "[OPS] Costo Estructural vs Variable",
            "collection": COL_GASTOS,
            "display": "bar",
            "sql": SQL_COSTO_ESTRUCTURAL,
            "tags": {
                "fecha_desde": {"id": "fecha_desde", "name": "fecha_desde", "display-name": "Fecha Desde", "type": "date", "required": False},
                "fecha_hasta": {"id": "fecha_hasta", "name": "fecha_hasta", "display-name": "Fecha Hasta", "type": "date", "required": False},
                "sucursal": {"id": "sucursal", "name": "sucursal", "display-name": "Sucursal", "type": "text", "required": False},
                "modelo": {"id": "modelo", "name": "modelo", "display-name": "Modelo", "type": "text", "required": False},
            },
            "viz": VIZ_BAR_STACKED,
        },
        {
            "name": "[OPS] Heatmap Gastos-Ventas por Semana",
            "collection": COL_OPERATIVO,
            "display": "table",
            "sql": SQL_HEATMAP_GASTOS,
            "tags": tags_fecha_modelo_supervisor(),
            "viz": VIZ_TABLE,
        },
        {
            "name": "[OPS] Deteccion Temprana Desvios",
            "collection": COL_OPERATIVO,
            "display": "table",
            "sql": SQL_DETECCION_DESVIOS,
            "tags": {
                "fecha_desde": {"id": "fecha_desde", "name": "fecha_desde", "display-name": "Fecha Desde", "type": "date", "required": False},
                "fecha_hasta": {"id": "fecha_hasta", "name": "fecha_hasta", "display-name": "Fecha Hasta", "type": "date", "required": False},
                "sucursal": {"id": "sucursal", "name": "sucursal", "display-name": "Sucursal", "type": "text", "required": False},
                "modelo": {"id": "modelo", "name": "modelo", "display-name": "Modelo", "type": "text", "required": False},
            },
            "viz": VIZ_TABLE,
        },
        {
            "name": "[EXEC] Mapa Operacional Red",
            "collection": COL_EJECUTIVO,
            "display": "table",
            "sql": SQL_MAPA_OPERACIONAL,
            "tags": tags_completos(),
            "viz": VIZ_TABLE,
        },
        {
            "name": "[EXEC] Ticket Promedio Tendencia por Modelo",
            "collection": COL_EJECUTIVO,
            "display": "line",
            "sql": SQL_TICKET_TENDENCIA,
            "tags": tags_modelo_supervisor(),
            "viz": VIZ_LINE_MODELO,
        },
    ]

    for spec in cards_spec:
        print(f"\nCreando card: {spec['name']}...")
        try:
            card_id = create_card(
                token=token,
                name=spec["name"],
                collection_id=spec["collection"],
                display=spec["display"],
                sql=spec["sql"],
                template_tags=spec["tags"],
                viz_settings=spec["viz"],
            )
            print(f"  -> Card ID: {card_id}")
            created.append({"id": card_id, "name": spec["name"]})
        except Exception as e:
            print(f"  -> ERROR: {e}")

    print(f"\n\nResumen: {len(created)} cards creadas")
    for c in created:
        print(f"  Card {c['id']}: {c['name']}")

    return created


if __name__ == "__main__":
    main()
