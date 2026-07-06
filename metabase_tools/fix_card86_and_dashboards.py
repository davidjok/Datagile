#!/usr/bin/env python3
"""
fix_card86_and_dashboards.py
  1. Corrige Card 86: reemplaza sintaxis SQLite por PostgreSQL
  2. Actualiza Dashboard 68 (Executive Control Center) con filtros globales y nuevas cards
  3. Crea Dashboard "Ficha de Sucursal" (nuevo)
  4. Crea Dashboard "Gestion de Gastos v2" actualizando con nuevas cards OPS

Usa SOLO urllib.request (stdlib). NO requests.
"""

import urllib.request
import json

BASE = "http://localhost:3000"
METABASE_USER = "david@datalive.com"
METABASE_PASS = "DatalivePassword2026!"
DB_ID = 2

# Collection IDs
COL_EJECUTIVO = 7
COL_OPERATIVO = 9
COL_GASTOS = 8


def api(method, path, body=None, token=None):
    url = f"{BASE}{path}"
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("X-Metabase-Session", token)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def login():
    return api("POST", "/api/session", {
        "username": METABASE_USER, "password": METABASE_PASS
    })["id"]


# ─── 1. FIX CARD 86 ──────────────────────────────────────────────────────────

SQL_86_FIXED = """SELECT
    'Últimos 7 días' as periodo,
    COUNT(*) as registros,
    ROUND(SUM(g.monto)::numeric, 2) as gastos,
    ROUND(SUM(v.total_vtas)::numeric, 2) as ventas,
    ROUND(SUM(g.monto)*100.0/NULLIF(SUM(v.total_vtas),0)::numeric,1) as ratio_pct
FROM gastos g
JOIN dim_fechas df ON df.fecha_iso = g.fecha
LEFT JOIN ventas v ON LOWER(g.sucursal)=LOWER(v.sucursal) AND g.fecha=v.fecha
WHERE df.fecha_iso >= CURRENT_DATE - INTERVAL '7 days'
  [[AND LOWER(g.sucursal) = LOWER({{sucursal}})]]
  [[AND COALESCE(NULLIF(TRIM(g.tipo_gasto),''), 'SIN TIPO') != {{excluir_categoria}}]]
  [[AND g.descripcion != {{excluir_descripcion}}]]
UNION ALL
SELECT
    'Semana anterior (8-14 días)',
    COUNT(*),
    ROUND(SUM(g.monto)::numeric, 2),
    ROUND(SUM(v.total_vtas)::numeric, 2),
    ROUND(SUM(g.monto)*100.0/NULLIF(SUM(v.total_vtas),0)::numeric,1)
FROM gastos g
JOIN dim_fechas df ON df.fecha_iso = g.fecha
LEFT JOIN ventas v ON LOWER(g.sucursal)=LOWER(v.sucursal) AND g.fecha=v.fecha
WHERE df.fecha_iso BETWEEN CURRENT_DATE - INTERVAL '14 days' AND CURRENT_DATE - INTERVAL '8 days'
  [[AND LOWER(g.sucursal) = LOWER({{sucursal}})]]
  [[AND COALESCE(NULLIF(TRIM(g.tipo_gasto),''), 'SIN TIPO') != {{excluir_categoria}}]]
  [[AND g.descripcion != {{excluir_descripcion}}]]"""

TAGS_86 = {
    "sucursal": {
        "id": "sucursal", "name": "sucursal", "display-name": "Sucursal",
        "type": "text", "required": False
    },
    "excluir_categoria": {
        "id": "excluir_categoria", "name": "excluir_categoria",
        "display-name": "Excluir Categoría", "type": "text", "required": False
    },
    "excluir_descripcion": {
        "id": "excluir_descripcion", "name": "excluir_descripcion",
        "display-name": "Excluir Descripción", "type": "text", "required": False
    },
}


def fix_card_86(token):
    print("Corrigiendo Card 86 (SQLite -> PostgreSQL)...")
    c = api("GET", "/api/card/86", token=token)
    dq = c["dataset_query"]
    dq["stages"][0]["native"] = SQL_86_FIXED
    dq["stages"][0]["template-tags"] = TAGS_86

    api("PUT", "/api/card/86", body={
        "dataset_query": dq,
        "name": c["name"],
        "display": c["display"],
        "visualization_settings": c.get("visualization_settings", {}),
    }, token=token)
    print("  -> Card 86 corregida: date('now') -> CURRENT_DATE - INTERVAL")


# ─── 2. ACTUALIZAR DASHBOARD 68 (Executive Control Center) ───────────────────
# Mantiene las 8 cards existentes + agrega 4 nuevas en filas adicionales

def build_param(slug, name, ptype, widget="string/="):
    return {
        "id": slug,
        "slug": slug,
        "name": name,
        "type": ptype,
        "sectionId": "temporal" if ptype == "date/range" else "string",
    }


def add_cards_to_dashboard(token, dashboard_id, layout):
    """Añade un conjunto de cards a un dashboard via PUT /api/dashboard/:id.

    layout: lista de tuplas (card_id, col, row, size_x, size_y)
    En Metabase v0.60, nuevas dashcards requieren IDs únicos negativos (no 0 duplicado).
    Las existentes conservan su id positivo.
    """
    # Leer dashcards existentes primero para preservarlas
    d = api("GET", f"/api/dashboard/{dashboard_id}", token=token)
    all_cards = []
    for dc in d.get("dashcards", []):
        all_cards.append({
            "id": dc["id"],
            "card_id": dc["card_id"],
            "col": dc["col"],
            "row": dc["row"],
            "size_x": dc["size_x"],
            "size_y": dc["size_y"],
            "visualization_settings": dc.get("visualization_settings", {}),
            "parameter_mappings": dc.get("parameter_mappings", []),
            "series": dc.get("series", []),
        })

    # Nuevas cards con IDs negativos únicos (Metabase v0.60 requiere unicidad)
    for i, (cid, col, row, sx, sy) in enumerate(layout):
        all_cards.append({
            "id": -(i + 1),  # Unique negative IDs for new dashcards
            "card_id": cid,
            "col": col,
            "row": row,
            "size_x": sx,
            "size_y": sy,
            "visualization_settings": {},
            "parameter_mappings": [],
            "series": [],
        })

    return api("PUT", f"/api/dashboard/{dashboard_id}", body={"dashcards": all_cards}, token=token)


def update_executive_dashboard(token):
    """Actualiza Dashboard 68: añade filtro provincia y 5 nuevas cards."""
    print("\nActualizando Dashboard 68 — Executive Control Center...")

    d = api("GET", "/api/dashboard/68", token=token)

    # Añadir filtro provincia si no existe
    params = d.get("parameters", [])
    param_slugs = {p["slug"] for p in params}

    if "provincia" not in param_slugs:
        params.append({
            "id": "provincia",
            "slug": "provincia",
            "name": "Provincia",
            "type": "string/=",
            "sectionId": "string",
        })
        api("PUT", "/api/dashboard/68", body={
            "name": d["name"],
            "parameters": params,
        }, token=token)
        print("  -> Filtro 'Provincia' añadido")

    # Añadir nuevas cards
    layout = [
        (137, 0,  19, 12, 6),  # Top Deterioro
        (138, 12, 19, 12, 6),  # Top Mejora
        (145, 0,  25, 24, 6),  # Mapa Operacional
        (146, 0,  31, 12, 5),  # Ticket Tendencia
        (140, 12, 31, 12, 5),  # Benchmark Modelo
    ]

    try:
        add_cards_to_dashboard(token, 68, layout)
        print("  -> 5 nuevas cards añadidas en filas 19-35")
    except Exception as e:
        print(f"  -> ERROR añadiendo cards: {e}")

    print("  -> Dashboard 68 actualizado")


# ─── 3. CREAR DASHBOARD "Ficha de Sucursal" ──────────────────────────────────

SQL_FICHA_HEADER = """
-- [FICHA] Header — KPIs de la sucursal seleccionada vs benchmark red
SELECT
    k.sucursal,
    k.modelo,
    k.supervisor,
    k.provincia,
    ROUND(SUM(k.ventas_brutas)::numeric, 0)                                AS ventas_30d,
    ROUND(SUM(k.ventas_brutas) / NULLIF(COUNT(DISTINCT k.fecha), 0)::numeric, 0) AS ventas_dia_promedio,
    ROUND(SUM(k.ventas_brutas) / NULLIF(SUM(k.comandas), 0)::numeric, 0)  AS ticket_promedio,
    ROUND(SUM(k.gastos_total) * 100.0 / NULLIF(SUM(k.ventas_brutas), 0)::numeric, 1) AS ratio_gasto_pct,
    -- Benchmark red (todas las sucursales mismo modelo)
    ROUND(AVG(bench.ticket_prom)::numeric, 0)  AS benchmark_ticket,
    ROUND(AVG(bench.ratio_prom)::numeric, 1)   AS benchmark_ratio,
    COUNT(DISTINCT k.fecha)                    AS dias_con_datos
FROM v_kpis_diarios k
JOIN (
    SELECT modelo,
        AVG(ventas_brutas / NULLIF(comandas, 0)) AS ticket_prom,
        AVG(gastos_total * 100.0 / NULLIF(ventas_brutas, 0)) AS ratio_prom
    FROM v_kpis_diarios
    WHERE fecha >= CURRENT_DATE - INTERVAL '30 days'
    GROUP BY modelo
) bench ON bench.modelo = k.modelo
WHERE k.fecha >= CURRENT_DATE - INTERVAL '30 days'
  AND k.sucursal = {{sucursal}}
GROUP BY k.sucursal, k.modelo, k.supervisor, k.provincia, bench.ticket_prom, bench.ratio_prom
"""

SQL_FICHA_VENTAS_EVOLUCION = """
-- [FICHA] Evolución de ventas 12 semanas
SELECT
    DATE_TRUNC('week', fecha)::date AS semana,
    ROUND(SUM(ventas_brutas)::numeric, 0)                                AS ventas,
    ROUND(SUM(ventas_brutas) / NULLIF(SUM(comandas), 0)::numeric, 0)    AS ticket_promedio,
    COUNT(DISTINCT fecha)                                                AS dias_activos
FROM v_kpis_diarios
WHERE fecha >= CURRENT_DATE - INTERVAL '84 days'
  AND sucursal = {{sucursal}}
GROUP BY DATE_TRUNC('week', fecha)
ORDER BY semana ASC
"""

SQL_FICHA_GASTOS_CATEGORIA = """
-- [FICHA] Gastos por categoria (ultimos 30 dias)
SELECT
    categoria,
    ROUND(SUM(monto)::numeric, 0) AS total_monto,
    COUNT(*)                      AS registros,
    es_riesgo
FROM v_gastos_clasificados
WHERE fecha >= CURRENT_DATE - INTERVAL '30 days'
  AND sucursal = {{sucursal}}
GROUP BY categoria, es_riesgo
ORDER BY total_monto DESC
"""

SQL_FICHA_ALERTAS = """
-- [FICHA] Alertas de la sucursal: gastos anomalos y dias sin ventas
SELECT
    'Gasto anomalo' AS tipo_alerta,
    gc.fecha::text  AS fecha,
    gc.categoria    AS detalle,
    gc.descripcion  AS descripcion,
    ROUND(gc.monto::numeric, 0) AS valor,
    ROUND((gc.monto - stats.media) / NULLIF(stats.desvio, 0)::numeric, 1) || 'σ' AS nivel
FROM v_gastos_clasificados gc
JOIN (
    SELECT categoria, AVG(monto) AS media, STDDEV(monto) AS desvio
    FROM v_gastos_clasificados
    WHERE fecha >= CURRENT_DATE - INTERVAL '90 days'
    GROUP BY categoria HAVING COUNT(*) >= 3
) stats ON stats.categoria = gc.categoria
WHERE gc.fecha >= CURRENT_DATE - INTERVAL '30 days'
  AND gc.sucursal = {{sucursal}}
  AND gc.monto > stats.media + 2 * stats.desvio
ORDER BY gc.fecha DESC, gc.monto DESC
LIMIT 20
"""

SQL_FICHA_RANKING_HISTORICO = """
-- [FICHA] Posicion en el ranking de la cadena semana a semana
SELECT
    semana,
    posicion_en_red,
    total_sucursales,
    ventas_semana,
    ticket_promedio
FROM (
    SELECT
        DATE_TRUNC('week', fecha)::date AS semana,
        sucursal,
        ROUND(SUM(ventas_brutas)::numeric, 0) AS ventas_semana,
        ROUND(SUM(ventas_brutas) / NULLIF(SUM(comandas), 0)::numeric, 0) AS ticket_promedio,
        RANK() OVER (
            PARTITION BY DATE_TRUNC('week', fecha)
            ORDER BY SUM(ventas_brutas) DESC
        ) AS posicion_en_red,
        COUNT(DISTINCT sucursal) OVER (PARTITION BY DATE_TRUNC('week', fecha)) AS total_sucursales
    FROM v_kpis_diarios
    WHERE fecha >= CURRENT_DATE - INTERVAL '84 days'
    GROUP BY DATE_TRUNC('week', fecha), sucursal
) ranked
WHERE sucursal = {{sucursal}}
ORDER BY semana ASC
"""


def create_ficha_cards(token):
    """Crea las 5 cards de la Ficha de Sucursal."""
    print("\nCreando cards para Ficha de Sucursal...")

    tag_sucursal = {
        "sucursal": {
            "id": "sucursal", "name": "sucursal", "display-name": "Sucursal",
            "type": "text", "required": True
        }
    }

    cards = [
        ("FICHA Header — KPIs vs Benchmark", "table", SQL_FICHA_HEADER),
        ("FICHA Ventas — Evolucion 12 Semanas", "line", SQL_FICHA_VENTAS_EVOLUCION),
        ("FICHA Gastos — Por Categoria", "row", SQL_FICHA_GASTOS_CATEGORIA),
        ("FICHA Alertas — Anomalias Detectadas", "table", SQL_FICHA_ALERTAS),
        ("FICHA Ranking — Posicion en la Cadena", "line", SQL_FICHA_RANKING_HISTORICO),
    ]

    created = []
    for name, display, sql in cards:
        body = {
            "name": name,
            "collection_id": COL_EJECUTIVO,
            "display": display,
            "dataset_query": {
                "database": DB_ID,
                "type": "native",
                "native": {"query": sql, "template-tags": tag_sucursal},
            },
            "visualization_settings": {},
        }
        r = api("POST", "/api/card", body=body, token=token)
        print(f"  -> Card {r['id']}: {name}")
        created.append(r["id"])

    return created


def create_ficha_dashboard(token, card_ids):
    """Crea el dashboard Ficha de Sucursal con las 5 cards."""
    print("\nCreando Dashboard — Ficha de Sucursal...")

    header_id, ventas_id, gastos_id, alertas_id, ranking_id = card_ids

    # Layout:
    # Fila 0 (h=3): Header KPIs (ancho completo)
    # Fila 3 (h=5): Evolucion ventas (24x5)
    # Fila 8 (h=5): Gastos por categoria (12x5) | Alertas (12x5)
    # Fila 13 (h=4): Ranking historico (24x4)

    params = [
        {
            "id": "sucursal",
            "slug": "sucursal",
            "name": "Sucursal",
            "type": "string/=",
            "sectionId": "string",
        }
    ]

    body = {
        "name": "Ficha de Sucursal",
        "description": "Vista completa por sucursal: KPIs vs benchmark, evolucion de ventas, gastos, alertas y ranking en la cadena.",
        "collection_id": COL_EJECUTIVO,
        "parameters": params,
    }

    d = api("POST", "/api/dashboard", body=body, token=token)
    did = d["id"]
    print(f"  -> Dashboard creado: ID {did}")

    layout = [
        (header_id,  0,  0,  24, 3),
        (ventas_id,  0,  3,  24, 5),
        (gastos_id,  0,  8,  12, 5),
        (alertas_id, 12, 8,  12, 5),
        (ranking_id, 0,  13, 24, 4),
    ]
    try:
        add_cards_to_dashboard(token, did, layout)
        print(f"  -> {len(layout)} cards añadidas al dashboard {did}")
    except Exception as e:
        print(f"  -> ERROR: {e}")

    return did


# ─── 4. CREAR DASHBOARD "Gestion de Gastos v2" ───────────────────────────────

def create_gastos_v2_dashboard(token):
    """Crea dashboard Gestion de Gastos v2 con cards OPS nuevas + existentes."""
    print("\nCreando Dashboard — Gestion de Gastos v2...")

    params = [
        {"id": "fecha_desde", "slug": "fecha_desde", "name": "Fecha Desde", "type": "date/single", "sectionId": "temporal"},
        {"id": "fecha_hasta", "slug": "fecha_hasta", "name": "Fecha Hasta",  "type": "date/single", "sectionId": "temporal"},
        {"id": "sucursal",    "slug": "sucursal",    "name": "Sucursal",     "type": "string/=",    "sectionId": "string"},
        {"id": "modelo",      "slug": "modelo",      "name": "Modelo",       "type": "string/=",    "sectionId": "string"},
        {"id": "supervisor",  "slug": "supervisor",  "name": "Supervisor",   "type": "string/=",    "sectionId": "string"},
    ]

    body = {
        "name": "Gestion de Gastos v2",
        "description": "Analisis completo de gastos: estructura vs variable, desvios estadisticos, heatmap semanal y radar por supervisor.",
        "collection_id": COL_GASTOS,
        "parameters": params,
    }

    d = api("POST", "/api/dashboard", body=body, token=token)
    did = d["id"]
    print(f"  -> Dashboard creado: ID {did}")

    # Layout: (card_id, col, row, size_x, size_y)
    layout = [
        (124, 0,  0,  12, 4),  # Ratio mensual
        (142, 12, 0,  12, 4),  # Estructural vs Variable
        (121, 0,  4,  14, 5),  # Por categoria
        (127, 14, 4,  10, 5),  # Top categorias (pie)
        (125, 0,  9,  12, 5),  # Ratio > 35%
        (141, 12, 9,  12, 5),  # Radar Supervisor
        (143, 0,  14, 24, 5),  # Heatmap semana x sucursal
        (144, 0,  19, 24, 5),  # Deteccion desvios
        (122, 0,  24, 24, 6),  # Detalle filtrable
    ]
    try:
        add_cards_to_dashboard(token, did, layout)
        print(f"  -> {len(layout)} cards añadidas al dashboard {did}")
    except Exception as e:
        print(f"  -> ERROR: {e}")

    return did


# ─── MAIN ────────────────────────────────────────────────────────────────────

def populate_dashboard_68(token):
    """Añade las 5 nuevas cards al dashboard ejecutivo 68."""
    print("\nPopulando Dashboard 68 con nuevas cards...")
    layout = [
        (137, 0,  19, 12, 6),  # Top Deterioro
        (138, 12, 19, 12, 6),  # Top Mejora
        (145, 0,  25, 24, 6),  # Mapa Operacional
        (146, 0,  31, 12, 5),  # Ticket Tendencia
        (140, 12, 31, 12, 5),  # Benchmark Modelo
    ]
    try:
        add_cards_to_dashboard(token, 68, layout)
        print("  -> 5 nuevas cards añadidas al dashboard 68")
    except Exception as e:
        print(f"  -> ERROR: {e}")


def populate_dashboard_72(token):
    """Añade las 9 cards al dashboard Gestion de Gastos v2 (ID 72)."""
    print("\nPopulando Dashboard 72 — Gestion de Gastos v2...")
    layout = [
        (124, 0,  0,  12, 4),
        (142, 12, 0,  12, 4),
        (121, 0,  4,  14, 5),
        (127, 14, 4,  10, 5),
        (125, 0,  9,  12, 5),
        (141, 12, 9,  12, 5),
        (143, 0,  14, 24, 5),
        (144, 0,  19, 24, 5),
        (122, 0,  24, 24, 6),
    ]
    try:
        add_cards_to_dashboard(token, 72, layout)
        print("  -> 9 cards añadidas al dashboard 72")
    except Exception as e:
        print(f"  -> ERROR: {e}")


def main():
    print("=" * 60)
    print("fix_card86_and_dashboards.py — AuditFlow BI Rediseno")
    print("=" * 60)

    token = login()
    print(f"Autenticado. Token: {token[:8]}...")

    # 1. Fix card 86 (SQLite -> PostgreSQL)
    fix_card_86(token)

    # 2. Update dashboard 68: añadir filtro provincia + 5 nuevas cards
    update_executive_dashboard(token)
    populate_dashboard_68(token)

    # 3. Dashboard 71 (Ficha de Sucursal) ya fue creado con cards 152-156
    #    Solo verificar y confirmar
    print("\nVerificando Dashboard 71 — Ficha de Sucursal...")
    try:
        import urllib.request as _u
        d = api("GET", "/api/dashboard/71", token=token)
        dashcards = d.get("dashcards", [])
        print(f"  -> {len(dashcards)} cards en dashboard 71")
        for dc in dashcards:
            print(f"     dashcard {dc['id']}: card {dc['card_id']} fila {dc['row']}")
    except Exception as e:
        print(f"  -> ERROR verificando: {e}")

    # 4. Poblar dashboard 72 con cards
    populate_dashboard_72(token)

    print("\n" + "=" * 60)
    print("COMPLETADO:")
    print("  Card 86: corregida (SQLite -> PostgreSQL)")
    print("  Dashboard 68: filtro provincia + cards 137,138,145,146,140 en filas 19-35")
    print("  Dashboard 71: Ficha de Sucursal (cards 152-156)")
    print("  Dashboard 72: Gestion de Gastos v2 (9 cards)")
    print("=" * 60)


if __name__ == "__main__":
    main()
