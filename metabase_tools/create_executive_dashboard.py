"""
create_executive_dashboard.py
Crea el Dashboard "Executive Control Center — Retail" en Metabase.

8 cards:
  1. Revenue — Período Seleccionado         (scalar)
  2. Expense Ratio — Control de Eficiencia  (scalar)
  3. Critical Stores — Radar de Riesgo      (table)
  4. Gross Margin — Estimación Operativa    (scalar)
  5. Revenue Trend — Evolución Diaria       (line)
  6. Store Ranking — Performance Comparada  (row)
  7. Active Alerts — Anomalías Detectadas   (table)
  8. Store Health — Semáforo Ejecutivo      (bar)

Restricciones técnicas:
  - urllib.request únicamente (sin requests)
  - Sin CTEs con template-tags
  - Sin sintaxis SQLite
  - Template-tags fecha_* con type "date", resto "text"
"""

import json
import logging
import os
import urllib.error
import urllib.request

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger("exec_dashboard")


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

def _load_env(path: str = ".env") -> dict:
    env = {}
    try:
        with open(path) as fh:
            for line in fh:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    env[k.strip()] = v.strip()
    except FileNotFoundError:
        pass
    return env


_env = _load_env()
MB_URL  = _env.get("METABASE_URL",  "http://localhost:3000")
MB_USER = _env.get("METABASE_USER", "david@datalive.com")
MB_PASS = _env.get("METABASE_PASS", "")
DB_ID   = 2  # "Datalive" PostgreSQL

DASHBOARD_NAME = "Executive Control Center — Retail"


# ---------------------------------------------------------------------------
# HTTP client (stdlib only)
# ---------------------------------------------------------------------------

class MB:
    def __init__(self, base: str):
        self.base = base.rstrip("/")
        self._token = ""

    def _req(self, method: str, path: str, body=None):
        url = self.base + path
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Content-Type", "application/json")
        if self._token:
            req.add_header("X-Metabase-Session", self._token)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            body_txt = e.read().decode(errors="replace")[:600]
            log.error("%s %s → HTTP %d: %s", method, path, e.code, body_txt)
            raise

    def login(self) -> None:
        resp = self._req("POST", "/api/session", {"username": MB_USER, "password": MB_PASS})
        self._token = resp["id"]
        log.info("Autenticado en Metabase (token: %s...)", self._token[:8])

    def get(self, path: str):
        return self._req("GET", path)

    def post(self, path: str, body):
        return self._req("POST", path, body)

    def put(self, path: str, body):
        return self._req("PUT", path, body)


# ---------------------------------------------------------------------------
# Definiciones de cards
# ---------------------------------------------------------------------------

def _date_tag(name: str, display_name: str) -> dict:
    return {
        "id": name,
        "name": name,
        "display-name": display_name,
        "type": "date",
        "required": False,
    }


def _text_tag(name: str, display_name: str) -> dict:
    return {
        "id": name,
        "name": name,
        "display-name": display_name,
        "type": "text",
        "required": False,
    }


def _common_tags() -> dict:
    """Tags reutilizados en casi todas las cards."""
    return {
        "fecha_desde": _date_tag("fecha_desde", "Fecha desde"),
        "fecha_hasta":  _date_tag("fecha_hasta",  "Fecha hasta"),
        "sucursal":    _text_tag("sucursal",    "Sucursal"),
        "supervisor":  _text_tag("supervisor",  "Supervisor"),
        "modelo":      _text_tag("modelo",      "Modelo"),
    }


def _native_query(sql: str, tags: dict) -> dict:
    return {
        "type": "native",
        "database": DB_ID,
        "native": {
            "query": sql,
            "template-tags": tags,
        },
    }


# ── Card 1: Revenue — Período Seleccionado ──────────────────────────────────

SQL_1 = """
SELECT
    SUM(ventas_brutas) AS "Ventas Totales"
FROM v_kpis_diarios
WHERE 1=1
  [[AND fecha >= {{fecha_desde}}]]
  [[AND fecha <= {{fecha_hasta}}]]
  [[AND sucursal = {{sucursal}}]]
  [[AND supervisor = {{supervisor}}]]
  [[AND modelo = {{modelo}}]]
""".strip()

CARD_1 = {
    "name": "Revenue — Período Seleccionado",
    "description": "Ventas brutas totales de la red en el período filtrado. Usa los filtros de fecha para comparar períodos.",
    "display": "scalar",
    "dataset_query": _native_query(SQL_1, _common_tags()),
    "visualization_settings": {
        "scalar.locale": "es",
        "scalar.decimals": 0,
        "scalar.prefix": "$",
    },
}

# ── Card 2: Expense Ratio — Control de Eficiencia ───────────────────────────

SQL_2 = """
SELECT
    ROUND(
        COALESCE(SUM(gastos_total), 0) / NULLIF(SUM(ventas_brutas), 0) * 100,
        2
    ) AS "Ratio Gasto/Venta %"
FROM v_kpis_diarios
WHERE 1=1
  [[AND fecha >= {{fecha_desde}}]]
  [[AND fecha <= {{fecha_hasta}}]]
  [[AND sucursal = {{sucursal}}]]
  [[AND supervisor = {{supervisor}}]]
  [[AND modelo = {{modelo}}]]
""".strip()

CARD_2 = {
    "name": "Expense Ratio — Control de Eficiencia",
    "description": "Porcentaje de gasto sobre venta para la red completa. Verde <40%, Amarillo 40-60%, Rojo >60%.",
    "display": "scalar",
    "dataset_query": _native_query(SQL_2, _common_tags()),
    "visualization_settings": {
        "scalar.locale": "es",
        "scalar.decimals": 1,
        "scalar.suffix": "%",
        "scalar.formatting": {
            "type": "progress",
        },
    },
}

# ── Card 3: Critical Stores — Radar de Riesgo ───────────────────────────────

SQL_3 = """
SELECT
    sucursal                                             AS "Sucursal",
    supervisor                                          AS "Supervisor",
    ROUND(AVG(ratio_gasto_venta)::numeric, 1)           AS "Ratio %",
    ROUND(SUM(ventas_brutas)::numeric, 0)               AS "Ventas $",
    ROUND(SUM(gastos_total)::numeric, 0)                AS "Gastos $",
    semaforo_gasto                                      AS "Estado"
FROM v_kpis_diarios
WHERE ratio_gasto_venta > 60
  [[AND fecha >= {{fecha_desde}}]]
  [[AND fecha <= {{fecha_hasta}}]]
  [[AND sucursal = {{sucursal}}]]
  [[AND supervisor = {{supervisor}}]]
  [[AND modelo = {{modelo}}]]
GROUP BY sucursal, supervisor, semaforo_gasto
ORDER BY AVG(ratio_gasto_venta) DESC
LIMIT 20
""".strip()

CARD_3 = {
    "name": "Critical Stores — Radar de Riesgo",
    "description": "Sucursales con ratio gasto/venta superior al 60%. Requieren atención inmediata del supervisor.",
    "display": "table",
    "dataset_query": _native_query(SQL_3, _common_tags()),
    "visualization_settings": {
        "table.pivot": False,
        "table.cell_column": "Ratio %",
        "column_settings": {
            '["name","Ratio %"]': {
                "column_title": "Ratio %",
                "number_style": "decimal",
                "decimals": 1,
                "suffix": "%",
            },
            '["name","Ventas $"]': {"number_style": "currency", "currency": "ARS", "decimals": 0},
            '["name","Gastos $"]': {"number_style": "currency", "currency": "ARS", "decimals": 0},
        },
    },
}

# ── Card 4: Gross Margin — Estimación Operativa ──────────────────────────────

SQL_4 = """
SELECT
    ROUND(SUM(neto_estimado)::numeric, 0) AS "Margen Bruto Estimado $"
FROM v_kpis_diarios
WHERE 1=1
  [[AND fecha >= {{fecha_desde}}]]
  [[AND fecha <= {{fecha_hasta}}]]
  [[AND sucursal = {{sucursal}}]]
  [[AND supervisor = {{supervisor}}]]
  [[AND modelo = {{modelo}}]]
""".strip()

CARD_4 = {
    "name": "Gross Margin — Estimación Operativa",
    "description": "Margen bruto estimado: ventas brutas menos gastos totales registrados en el período.",
    "display": "scalar",
    "dataset_query": _native_query(SQL_4, _common_tags()),
    "visualization_settings": {
        "scalar.locale": "es",
        "scalar.decimals": 0,
        "scalar.prefix": "$",
    },
}

# ── Card 5: Revenue Trend — Evolución Diaria ────────────────────────────────

SQL_5 = """
SELECT
    fecha                                   AS "Fecha",
    SUM(ventas_brutas)                      AS "Ventas",
    ROUND(AVG(ratio_gasto_venta)::numeric, 1) AS "Ratio Gasto %"
FROM v_kpis_diarios
WHERE fecha >= CURRENT_DATE - INTERVAL '30 days'
  [[AND fecha >= {{fecha_desde}}]]
  [[AND fecha <= {{fecha_hasta}}]]
  [[AND sucursal = {{sucursal}}]]
  [[AND supervisor = {{supervisor}}]]
  [[AND modelo = {{modelo}}]]
GROUP BY fecha
ORDER BY fecha ASC
""".strip()

CARD_5 = {
    "name": "Revenue Trend — Evolución Diaria",
    "description": "Evolución diaria de ventas brutas y ratio de gastos en los últimos 30 días (o período filtrado).",
    "display": "line",
    "dataset_query": _native_query(SQL_5, _common_tags()),
    "visualization_settings": {
        "graph.x_axis.title_text": "Fecha",
        "graph.y_axis.title_text": "Ventas ($)",
        "graph.dimensions": ["Fecha"],
        "graph.metrics": ["Ventas", "Ratio Gasto %"],
        "series_settings": {
            "Ventas": {
                "color": "#509EE3",
                "display": "line",
                "axis": "left",
            },
            "Ratio Gasto %": {
                "color": "#F9CF48",
                "display": "line",
                "axis": "right",
            },
        },
        "graph.show_goal": False,
    },
}

# ── Card 6: Store Ranking — Performance Comparada ───────────────────────────

SQL_6 = """
SELECT
    sucursal                            AS "Sucursal",
    ROUND(SUM(ventas_brutas)::numeric, 0) AS "Ventas Totales",
    ROUND(AVG(ratio_gasto_venta)::numeric, 1) AS "Ratio %",
    semaforo_gasto                      AS "Semáforo"
FROM v_kpis_diarios
WHERE 1=1
  [[AND fecha >= {{fecha_desde}}]]
  [[AND fecha <= {{fecha_hasta}}]]
  [[AND sucursal = {{sucursal}}]]
  [[AND supervisor = {{supervisor}}]]
  [[AND modelo = {{modelo}}]]
GROUP BY sucursal, semaforo_gasto
ORDER BY SUM(ventas_brutas) DESC
LIMIT 30
""".strip()

CARD_6 = {
    "name": "Store Ranking — Performance Comparada",
    "description": "Ranking de sucursales por volumen de ventas. Color indica estado del ratio gasto/venta.",
    "display": "row",
    "dataset_query": _native_query(SQL_6, _common_tags()),
    "visualization_settings": {
        "graph.dimensions": ["Sucursal"],
        "graph.metrics": ["Ventas Totales"],
        "graph.x_axis.title_text": "Ventas ($)",
        "column_settings": {
            '["name","Ventas Totales"]': {"number_style": "currency", "currency": "ARS", "decimals": 0},
        },
    },
}

# ── Card 7: Active Alerts — Anomalías Detectadas ────────────────────────────

SQL_7 = """
SELECT
    kpi.fecha                                               AS "Fecha",
    kpi.sucursal                                            AS "Sucursal",
    kpi.supervisor                                          AS "Supervisor",
    ROUND(kpi.ratio_gasto_venta::numeric, 1)               AS "Ratio %",
    ROUND(kpi.ventas_brutas::numeric, 0)                   AS "Ventas $",
    ROUND(kpi.gastos_total::numeric, 0)                    AS "Gastos $",
    CASE
        WHEN kpi.ratio_gasto_venta > 70 THEN 'Ratio critico >70%'
        WHEN kpi.ratio_gasto_venta > 60 THEN 'Ratio alto >60%'
        WHEN kpi.gastos_sin_clasificar > 3 THEN 'Gastos sin clasificar'
        ELSE 'Revisar'
    END                                                     AS "Tipo Alerta"
FROM v_kpis_diarios kpi
WHERE (
    kpi.ratio_gasto_venta > 60
    OR kpi.gastos_sin_clasificar > 3
)
  [[AND kpi.fecha >= {{fecha_desde}}]]
  [[AND kpi.fecha <= {{fecha_hasta}}]]
  [[AND kpi.sucursal = {{sucursal}}]]
  [[AND kpi.supervisor = {{supervisor}}]]
  [[AND kpi.modelo = {{modelo}}]]
ORDER BY kpi.ratio_gasto_venta DESC, kpi.fecha DESC
LIMIT 50
""".strip()

CARD_7 = {
    "name": "Active Alerts — Anomalías Detectadas",
    "description": "Combinaciones fecha/sucursal con ratio >60% o gastos sin clasificar. Priorizar las de ratio critico.",
    "display": "table",
    "dataset_query": _native_query(SQL_7, _common_tags()),
    "visualization_settings": {
        "table.pivot": False,
        "column_settings": {
            '["name","Ratio %"]': {
                "column_title": "Ratio %",
                "suffix": "%",
                "decimals": 1,
            },
            '["name","Ventas $"]': {"number_style": "currency", "currency": "ARS", "decimals": 0},
            '["name","Gastos $"]': {"number_style": "currency", "currency": "ARS", "decimals": 0},
        },
    },
}

# ── Card 8: Store Health — Semáforo Ejecutivo ────────────────────────────────

SQL_8 = """
SELECT
    semaforo_gasto         AS "Estado",
    COUNT(DISTINCT sucursal) AS "Sucursales"
FROM v_kpis_diarios
WHERE fecha >= CURRENT_DATE - INTERVAL '7 days'
  [[AND fecha >= {{fecha_desde}}]]
  [[AND fecha <= {{fecha_hasta}}]]
  [[AND supervisor = {{supervisor}}]]
  [[AND modelo = {{modelo}}]]
GROUP BY semaforo_gasto
ORDER BY
    CASE semaforo_gasto
        WHEN 'ROJO'     THEN 1
        WHEN 'AMARILLO' THEN 2
        WHEN 'VERDE'    THEN 3
        ELSE 4
    END
""".strip()

CARD_8 = {
    "name": "Store Health — Semáforo Ejecutivo",
    "description": "Distribución de sucursales por semáforo de ratio gasto/venta en los últimos 7 días. Verde <40%, Amarillo 40-60%, Rojo >60%.",
    "display": "bar",
    "dataset_query": _native_query(SQL_8, _common_tags()),
    "visualization_settings": {
        "graph.dimensions": ["Estado"],
        "graph.metrics": ["Sucursales"],
        "graph.x_axis.title_text": "Estado",
        "graph.y_axis.title_text": "Cantidad de Sucursales",
        "series_settings": {
            "Sucursales": {"color": "#509EE3"},
        },
        "column_settings": {
            '["name","Estado"]': {
                "column_title": "Estado Semáforo",
            },
        },
    },
}

CARDS = [CARD_1, CARD_2, CARD_3, CARD_4, CARD_5, CARD_6, CARD_7, CARD_8]


# ---------------------------------------------------------------------------
# Layout del dashboard (grid Metabase: 24 columnas, altura en filas)
# ---------------------------------------------------------------------------

# Fila 1 (y=0, h=3): 3 Big Numbers — Revenue, Ratio, Margen  (indices 0,1,3)
# Fila 2 (y=3, h=3): 1 Big Number — nada (space filler replaced by card 7)
#                  dejamos KPI + Alerts en fila 2
# Layout compacto:
#
#   Col  0-7   8-15   16-23
#   y=0  card1  card2  card4   (h=3)
#   y=3  card5  card5  card5   (h=5, full width)
#   y=8  card6  card6  card3   (h=6, left 2/3 + right 1/3)
#   y=14 card7  card7  card8   (h=5, left 2/3 + right 1/3)

LAYOUT = [
    # idx en CARDS (0-based), col, row, size_x, size_y
    (0, 0,  0, 8,  3),   # Revenue
    (1, 8,  0, 8,  3),   # Expense Ratio
    (3, 16, 0, 8,  3),   # Gross Margin
    (4, 0,  3, 24, 5),   # Revenue Trend full width
    (5, 0,  8, 16, 6),   # Store Ranking
    (2, 16, 8, 8,  6),   # Critical Stores
    (6, 0,  14, 16, 5),  # Active Alerts
    (7, 16, 14, 8,  5),  # Store Health
]


# ---------------------------------------------------------------------------
# Filtros globales del dashboard
# ---------------------------------------------------------------------------

def _build_dashboard_parameters(card_ids: list) -> list:
    """
    5 filtros globales mapeados a cada card_id.
    card_ids: lista ordenada de IDs de cards en el mismo orden que CARDS.
    """
    def _targets(tag_name: str) -> list:
        return [
            {
                "type": "variable",
                "target": ["variable", ["template-tag", tag_name]],
                "id": card_id,
                "card_id": card_id,
            }
            for card_id in card_ids
        ]

    return [
        {
            "id": "param_fecha_desde",
            "name": "Fecha desde",
            "slug": "fecha_desde",
            "type": "date/single",
            "default": None,
            "targets": _targets("fecha_desde"),
        },
        {
            "id": "param_fecha_hasta",
            "name": "Fecha hasta",
            "slug": "fecha_hasta",
            "type": "date/single",
            "default": None,
            "targets": _targets("fecha_hasta"),
        },
        {
            "id": "param_sucursal",
            "name": "Sucursal",
            "slug": "sucursal",
            "type": "string/=",
            "default": None,
            "targets": _targets("sucursal"),
        },
        {
            "id": "param_supervisor",
            "name": "Supervisor",
            "slug": "supervisor",
            "type": "string/=",
            "default": None,
            "targets": _targets("supervisor"),
        },
        {
            "id": "param_modelo",
            "name": "Modelo",
            "slug": "modelo",
            "type": "string/=",
            "default": None,
            "targets": _targets("modelo"),
        },
    ]


# ---------------------------------------------------------------------------
# Creación
# ---------------------------------------------------------------------------

def create_cards(mb: MB) -> list:
    """Crea las 8 cards y retorna sus IDs en el mismo orden que CARDS."""
    ids = []
    for i, card_def in enumerate(CARDS, start=1):
        log.info("Creando card %d/8: %s", i, card_def["name"])
        resp = mb.post("/api/card", {
            "name":                  card_def["name"],
            "description":           card_def.get("description", ""),
            "display":               card_def["display"],
            "dataset_query":         card_def["dataset_query"],
            "visualization_settings": card_def.get("visualization_settings", {}),
        })
        card_id = resp.get("id")
        if not card_id:
            raise RuntimeError(f"No se pudo crear card {i}: {resp}")
        log.info("  → Card ID: %d", card_id)
        ids.append(card_id)
    return ids


def create_dashboard(mb: MB) -> int:
    log.info("Creando dashboard: %s", DASHBOARD_NAME)
    resp = mb.post("/api/dashboard", {
        "name": DASHBOARD_NAME,
        "description": "Vista ejecutiva consolidada: ventas, gastos, ratio, alertas y semáforo por sucursal.",
    })
    dash_id = resp.get("id")
    if not dash_id:
        raise RuntimeError(f"No se pudo crear dashboard: {resp}")
    log.info("  → Dashboard ID: %d", dash_id)
    return dash_id


def add_cards_and_configure_filters(mb: MB, dash_id: int, card_ids: list) -> list:
    """
    Agrega las cards al dashboard con el layout y configura los filtros globales
    en una sola llamada PUT /api/dashboard/:id.

    En Metabase v0.50+ el endpoint POST /api/dashboard/:id/cards no existe.
    El método correcto es PUT /api/dashboard/:id con:
      - dashcards: lista de nuevas cards (id negativo = nueva)
      - parameters: lista de filtros globales con sus mappings en cada dashcard
    """
    # -- Build dashcards con IDs negativos (nuevas) --
    log.info("Preparando %d dashcards para dashboard %d", len(LAYOUT), dash_id)
    raw_dashcards = []
    for card_idx, col, row, size_x, size_y in LAYOUT:
        card_id = card_ids[card_idx]
        raw_dashcards.append({
            "id":      -(card_idx + 1),   # negativo = nueva dashcard
            "card_id": card_id,
            "col":     col,
            "row":     row,
            "size_x":  size_x,
            "size_y":  size_y,
            "visualization_settings": {},
            "parameter_mappings": [],
        })

    # -- Primera llamada: crear las dashcards --
    resp = mb.put(f"/api/dashboard/{dash_id}", {"dashcards": raw_dashcards})
    created = resp.get("dashcards", [])
    log.info("  → %d dashcards creadas", len(created))

    # -- Obtener IDs reales asignados por Metabase --
    dash_full = mb.get(f"/api/dashboard/{dash_id}")
    dashcards = dash_full.get("dashcards", [])

    # -- Definir parámetros globales --
    parameters = [
        {"id": "param_fecha_desde", "name": "Fecha desde", "slug": "fecha_desde", "type": "date/single", "default": None},
        {"id": "param_fecha_hasta", "name": "Fecha hasta",  "slug": "fecha_hasta",  "type": "date/single", "default": None},
        {"id": "param_sucursal",    "name": "Sucursal",     "slug": "sucursal",     "type": "string/=",    "default": None},
        {"id": "param_supervisor",  "name": "Supervisor",   "slug": "supervisor",   "type": "string/=",    "default": None},
        {"id": "param_modelo",      "name": "Modelo",       "slug": "modelo",       "type": "string/=",    "default": None},
    ]

    # Card 8 (Store Health) no tiene tag 'sucursal' — card_id 8 en CARDS es el último
    card_id_no_sucursal = card_ids[7]

    # -- Construir parameter_mappings en cada dashcard --
    updated_dashcards = []
    for dc in dashcards:
        c_id = dc["card_id"]
        mappings = []
        for p in parameters:
            tag = p["slug"]
            if c_id == card_id_no_sucursal and tag == "sucursal":
                continue
            mappings.append({
                "card_id": c_id,
                "parameter_id": p["id"],
                "target": ["variable", ["template-tag", tag]],
            })
        updated_dashcards.append({
            "id":      dc["id"],
            "card_id": c_id,
            "col":     dc["col"],
            "row":     dc["row"],
            "size_x":  dc["size_x"],
            "size_y":  dc["size_y"],
            "visualization_settings": dc.get("visualization_settings", {}),
            "parameter_mappings": mappings,
        })

    # -- Segunda llamada: agregar mappings y parámetros --
    resp2 = mb.put(f"/api/dashboard/{dash_id}", {
        "parameters": parameters,
        "dashcards":  updated_dashcards,
    })
    n_params = len(resp2.get("parameters", []))
    log.info("  → %d filtros globales configurados", n_params)

    return dashcards


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    if not MB_PASS:
        raise SystemExit("ERROR: METABASE_PASS no encontrado en .env")

    mb = MB(MB_URL)
    mb.login()

    # 1. Crear las 8 cards
    card_ids = create_cards(mb)
    log.info("Cards creadas: %s", card_ids)

    # 2. Crear el dashboard
    dash_id = create_dashboard(mb)

    # 3. Agregar cards al dashboard con layout y configurar filtros globales
    dashcards = add_cards_and_configure_filters(mb, dash_id, card_ids)

    log.info("=" * 60)
    log.info("DASHBOARD CREADO EXITOSAMENTE")
    log.info("URL: %s/dashboard/%d", MB_URL, dash_id)
    log.info("Cards creadas: %s", card_ids)
    log.info("Dashcards configuradas: %d", len(dashcards))
    log.info("=" * 60)

    print(f"\nDashboard listo: {MB_URL}/dashboard/{dash_id}")
    print(f"Card IDs: {card_ids}")


if __name__ == "__main__":
    main()
