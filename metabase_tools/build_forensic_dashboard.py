"""
build_forensic_dashboard.py
Construye el dashboard forense "Centro de Auditoría — AuditFlow" desde cero.

Estructura:
  Nivel 1 — Foto Ejecutiva   : KPIs globales + breakdown por Modelo
  Nivel 2 — Foco de Infección: Ranking de Sucursales con drill-down
  Nivel 3 — Evidencia Forense: Composición ventas + Top gastos + Detalle

Click behavior:
  - Clic en fila de Modelo  → actualiza filtro `modelo` del dashboard
  - Clic en fila de Sucursal → actualiza filtro `sucursal` del dashboard

Filtros globales: fecha_desde, fecha_hasta, provincia, modelo, sucursal
"""

import json
import uuid
import logging
import urllib.request
import urllib.error

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("forensic_dash")


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

def _load_env(path=".env"):
    env = {}
    try:
        with open(path) as f:
            for line in f:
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
MB_PASS = _env.get("METABASE_PASS", "DatalivePassword2026!")
DB_ID   = 2
COL_ID  = 6   # "Datalive BI"


# ---------------------------------------------------------------------------
# HTTP client
# ---------------------------------------------------------------------------

class MB:
    def __init__(self, base):
        self.base = base.rstrip("/")
        self._token = ""

    def _req(self, method, path, body=None):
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
            txt = e.read().decode(errors="replace")[:500]
            log.error("%s %s → HTTP %d: %s", method, path, e.code, txt)
            return {"__error__": e.code, "__body__": txt}

    def login(self):
        resp = self._req("POST", "/api/session", {"username": MB_USER, "password": MB_PASS})
        self._token = resp["id"]
        log.info("Auth OK")

    def get(self, path):           return self._req("GET", path)
    def post(self, path, body):    return self._req("POST", path, body)
    def put(self, path, body):     return self._req("PUT", path, body)
    def delete(self, path):        return self._req("DELETE", path)


# ---------------------------------------------------------------------------
# Helpers para template-tags
# ---------------------------------------------------------------------------

def date_tag(name, display):
    return {
        "id": str(uuid.uuid4()),
        "name": name,
        "display-name": display,
        "type": "date",
        "widget-type": "date/single",
        "required": False,
        "default": None,
    }

def text_tag(name, display):
    return {
        "id": str(uuid.uuid4()),
        "name": name,
        "display-name": display,
        "type": "text",
        "required": False,
        "default": None,
    }

def tags(*pairs):
    """pairs = [("fecha_desde","Fecha Desde","date"), ...]"""
    result = {}
    for name, display, kind in pairs:
        result[name] = date_tag(name, display) if kind == "date" else text_tag(name, display)
    return result


# ---------------------------------------------------------------------------
# SQL — Nivel 1: Foto Ejecutiva
# ---------------------------------------------------------------------------

SQL_VENTA_TOTAL = """
SELECT ROUND(SUM(ventas_brutas)::numeric, 0) AS "Venta Neta"
FROM bi_kpis_diarios
WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}}
[[AND provincia = {{provincia}}]]
"""

SQL_RATIO_GLOBAL = """
SELECT ROUND(
  SUM(gastos_total) * 100.0 / NULLIF(SUM(ventas_brutas), 0)
, 1) AS "Ratio Gasto/Venta %"
FROM bi_kpis_diarios
WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}}
[[AND provincia = {{provincia}}]]
"""

SQL_SUCURSALES_SIN_DATOS = """
SELECT COUNT(*) AS "Sucursales Sin Datos"
FROM (SELECT DISTINCT sucursal FROM bi_kpis_diarios) todas
WHERE sucursal NOT IN (
  SELECT DISTINCT sucursal FROM bi_kpis_diarios
  WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}}
)
"""

SQL_BREAKDOWN_MODELO = """
SELECT
  modelo                                                               AS "Modelo",
  ROUND(SUM(ventas_brutas)::numeric, 0)                               AS "Ventas",
  ROUND(SUM(gastos_total)::numeric, 0)                                AS "Gastos",
  ROUND(SUM(gastos_total)*100.0 / NULLIF(SUM(ventas_brutas),0), 1)  AS "Ratio %",
  COUNT(DISTINCT sucursal)                                             AS "Sucursales"
FROM bi_kpis_diarios
WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}}
[[AND provincia = {{provincia}}]]
GROUP BY modelo
ORDER BY "Ratio %" DESC NULLS LAST
"""


# ---------------------------------------------------------------------------
# SQL — Nivel 2: Ranking de Sucursales
# ---------------------------------------------------------------------------

SQL_RANKING_SUCURSALES = """
SELECT
  k.sucursal                                                           AS "Sucursal",
  k.modelo                                                             AS "Modelo",
  k.provincia                                                          AS "Provincia",
  ROUND(SUM(k.ventas_brutas)::numeric, 0)                             AS "Ventas",
  ROUND(SUM(k.gastos_total)::numeric, 0)                              AS "Gastos",
  ROUND(SUM(k.gastos_total)*100.0/NULLIF(SUM(k.ventas_brutas),0),1)  AS "Ratio %",
  ROUND(AVG(sc.health_score)::numeric, 0)                             AS "Score",
  MAX(sc.status)                                                       AS "Estado"
FROM bi_kpis_diarios k
LEFT JOIN bi_store_scoring sc
  ON sc.sucursal = k.sucursal AND sc.fecha = k.fecha
WHERE k.fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}}
[[AND k.modelo    = {{modelo}}]]
[[AND k.provincia = {{provincia}}]]
GROUP BY k.sucursal, k.modelo, k.provincia
ORDER BY "Ratio %" DESC NULLS LAST
"""


# ---------------------------------------------------------------------------
# SQL — Nivel 3: Evidencia Forense
# ---------------------------------------------------------------------------

SQL_COMPOSICION_VENTAS = """
SELECT
  fecha                                        AS "Fecha",
  ROUND(SUM(vtas_efectivo)::numeric, 0)       AS "Efectivo",
  ROUND(SUM(vtas_online)::numeric, 0)         AS "Online / Digital",
  ROUND(SUM(pct_efectivo)::numeric, 1)        AS "% Efectivo"
FROM bi_kpis_diarios
WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}}
[[AND sucursal = {{sucursal}}]]
GROUP BY fecha
ORDER BY fecha
"""

SQL_TOP_GASTOS = """
SELECT
  fecha                                        AS "Fecha",
  descripcion                                  AS "Descripción",
  categoria                                    AS "Categoría",
  ROUND(monto::numeric, 0)                    AS "Monto",
  CASE WHEN es_riesgo THEN 'RIESGO' ELSE 'Normal' END AS "Clasificación"
FROM bi_gastos_clasificados
WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}}
[[AND sucursal = {{sucursal}}]]
ORDER BY monto DESC
LIMIT 15
"""

SQL_DETALLE_FORENSE = """
SELECT
  fecha                                        AS "Fecha",
  turno                                        AS "Turno",
  descripcion                                  AS "Descripción",
  categoria                                    AS "Categoría",
  ROUND(monto::numeric, 0)                    AS "Monto $",
  CASE WHEN es_riesgo THEN '🔴 RIESGO' ELSE '🟢 Normal' END AS "Riesgo"
FROM bi_gastos_clasificados
WHERE fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}}
[[AND sucursal  = {{sucursal}}]]
[[AND modelo    = {{modelo}}]]
ORDER BY es_riesgo DESC, monto DESC
"""


# ---------------------------------------------------------------------------
# Definición de cards
# ---------------------------------------------------------------------------

TAGS_FECHA_PROV = [
    ("fecha_desde", "Fecha Desde", "date"),
    ("fecha_hasta", "Fecha Hasta", "date"),
    ("provincia",   "Provincia",   "text"),
]
TAGS_NIVEL2 = TAGS_FECHA_PROV + [("modelo", "Modelo", "text")]
TAGS_NIVEL3 = TAGS_NIVEL2    + [("sucursal", "Sucursal", "text")]

CARDS = [
    # ── Nivel 1 ──────────────────────────────────────────────────────────────
    {
        "key": "kpi_venta",
        "name": "[N1] Venta Neta Total",
        "display": "scalar",
        "sql": SQL_VENTA_TOTAL,
        "tag_defs": TAGS_FECHA_PROV,
        "viz": {"scalar.locale": "es", "column_settings": {"[\"name\",\"Venta Neta\"]": {"number_style": "currency", "currency": "ARS", "currency_style": "symbol"}}},
    },
    {
        "key": "kpi_ratio",
        "name": "[N1] Ratio Gasto / Venta",
        "display": "scalar",
        "sql": SQL_RATIO_GLOBAL,
        "tag_defs": TAGS_FECHA_PROV,
        "viz": {},
    },
    {
        "key": "kpi_sin_datos",
        "name": "[N1] Sucursales Sin Datos",
        "display": "scalar",
        "sql": SQL_SUCURSALES_SIN_DATOS,
        "tag_defs": [("fecha_desde","Fecha Desde","date"),("fecha_hasta","Fecha Hasta","date")],
        "viz": {},
    },
    {
        "key": "breakdown_modelo",
        "name": "[N1] Ventas y Ratio por Modelo",
        "display": "table",
        "sql": SQL_BREAKDOWN_MODELO,
        "tag_defs": TAGS_FECHA_PROV,
        "viz": {
            "table.pivot_column": "Modelo",
            "column_settings": {
                "[\"name\",\"Ratio %\"]":  {"number_style": "decimal", "decimals": 1},
                "[\"name\",\"Ventas\"]":   {"number_style": "currency", "currency": "ARS"},
            },
        },
    },
    # ── Nivel 2 ──────────────────────────────────────────────────────────────
    {
        "key": "ranking",
        "name": "[N2] Ranking de Sucursales por Riesgo",
        "display": "table",
        "sql": SQL_RANKING_SUCURSALES,
        "tag_defs": TAGS_NIVEL2,
        "viz": {
            "column_settings": {
                "[\"name\",\"Ratio %\"]": {"number_style": "decimal", "decimals": 1},
                "[\"name\",\"Ventas\"]":  {"number_style": "currency", "currency": "ARS"},
                "[\"name\",\"Gastos\"]":  {"number_style": "currency", "currency": "ARS"},
            },
        },
    },
    # ── Nivel 3 ──────────────────────────────────────────────────────────────
    {
        "key": "composicion",
        "name": "[N3] Composición de Ventas — Efectivo vs Digital",
        "display": "bar",
        "sql": SQL_COMPOSICION_VENTAS,
        "tag_defs": TAGS_NIVEL3,
        "viz": {
            "stackable.stack_type": "stacked",
            "graph.dimensions": ["Fecha"],
            "graph.metrics": ["Efectivo", "Online / Digital"],
        },
    },
    {
        "key": "top_gastos",
        "name": "[N3] Top 15 Gastos del Período",
        "display": "table",
        "sql": SQL_TOP_GASTOS,
        "tag_defs": TAGS_NIVEL3,
        "viz": {
            "column_settings": {
                "[\"name\",\"Monto\"]": {"number_style": "currency", "currency": "ARS"},
            },
        },
    },
    {
        "key": "detalle_forense",
        "name": "[N3] Detalle Forense — Ticket a Ticket",
        "display": "table",
        "sql": SQL_DETALLE_FORENSE,
        "tag_defs": TAGS_NIVEL3,
        "viz": {
            "column_settings": {
                "[\"name\",\"Monto $\"]": {"number_style": "currency", "currency": "ARS"},
            },
        },
    },
]


# ---------------------------------------------------------------------------
# Dashboard layout (col/row en grid de 24 columnas)
# ---------------------------------------------------------------------------
# Cada dashcard: (card_key, col, row, size_x, size_y)
LAYOUT = [
    # ── encabezados de sección ──────────────────────────────────────────────
    # Nivel 1
    ("kpi_venta",        0,  0,  8,  3),
    ("kpi_ratio",        8,  0,  8,  3),
    ("kpi_sin_datos",   16,  0,  8,  3),
    ("breakdown_modelo", 0,  3, 24,  6),
    # Nivel 2
    ("ranking",          0, 10, 24,  8),
    # Nivel 3
    ("composicion",      0, 19, 12,  6),
    ("top_gastos",      12, 19, 12,  6),
    ("detalle_forense",  0, 26, 24,  8),
]


# ---------------------------------------------------------------------------
# Parámetros del dashboard (filtros globales)
# ---------------------------------------------------------------------------

PARAM_FECHA_DESDE = {
    "id": "p-fecha-desde",
    "type": "date/single",
    "name": "Fecha Desde",
    "slug": "fecha_desde",
    "sectionId": "date",
    "default": None,
}
PARAM_FECHA_HASTA = {
    "id": "p-fecha-hasta",
    "type": "date/single",
    "name": "Fecha Hasta",
    "slug": "fecha_hasta",
    "sectionId": "date",
    "default": None,
}
PARAM_PROVINCIA = {
    "id": "p-provincia",
    "type": "string/=",
    "name": "Provincia",
    "slug": "provincia",
    "sectionId": "string",
    "default": None,
}
PARAM_MODELO = {
    "id": "p-modelo",
    "type": "string/=",
    "name": "Modelo",
    "slug": "modelo",
    "sectionId": "string",
    "default": None,
}
PARAM_SUCURSAL = {
    "id": "p-sucursal",
    "type": "string/=",
    "name": "Sucursal",
    "slug": "sucursal",
    "sectionId": "string",
    "default": None,
}

ALL_PARAMS = [PARAM_FECHA_DESDE, PARAM_FECHA_HASTA, PARAM_PROVINCIA, PARAM_MODELO, PARAM_SUCURSAL]

# Qué parámetros aplican a cada card (por key)
CARD_PARAMS = {
    "kpi_venta":       ["p-fecha-desde", "p-fecha-hasta", "p-provincia"],
    "kpi_ratio":       ["p-fecha-desde", "p-fecha-hasta", "p-provincia"],
    "kpi_sin_datos":   ["p-fecha-desde", "p-fecha-hasta"],
    "breakdown_modelo":["p-fecha-desde", "p-fecha-hasta", "p-provincia"],
    "ranking":         ["p-fecha-desde", "p-fecha-hasta", "p-provincia", "p-modelo"],
    "composicion":     ["p-fecha-desde", "p-fecha-hasta", "p-provincia", "p-modelo", "p-sucursal"],
    "top_gastos":      ["p-fecha-desde", "p-fecha-hasta", "p-provincia", "p-modelo", "p-sucursal"],
    "detalle_forense": ["p-fecha-desde", "p-fecha-hasta", "p-provincia", "p-modelo", "p-sucursal"],
}

PARAM_TO_TAG = {
    "p-fecha-desde": "fecha_desde",
    "p-fecha-hasta": "fecha_hasta",
    "p-provincia":   "provincia",
    "p-modelo":      "modelo",
    "p-sucursal":    "sucursal",
}

# Click behavior: clic en columna de la card → setea parámetro del dashboard
# formato: {card_key: [(column_name, param_id), ...]}
CLICK_BEHAVIORS = {
    "breakdown_modelo": [("Modelo", "p-modelo")],
    "ranking":          [("Sucursal", "p-sucursal")],
}


# ---------------------------------------------------------------------------
# Construcción
# ---------------------------------------------------------------------------

def build_tags(tag_defs):
    result = {}
    for name, display, kind in tag_defs:
        result[name] = date_tag(name, display) if kind == "date" else text_tag(name, display)
    return result


def create_card(mb, card_def):
    tgs = build_tags(card_def["tag_defs"])
    body = {
        "name":           card_def["name"],
        "collection_id":  COL_ID,
        "display":        card_def["display"],
        "dataset_query": {
            "database": DB_ID,
            "type":     "native",
            "native": {
                "query":         card_def["sql"].strip(),
                "template-tags": tgs,
            },
        },
        "visualization_settings": card_def.get("viz", {}),
    }
    resp = mb.post("/api/card", body)
    if "__error__" in resp:
        raise RuntimeError(f"Error creando card '{card_def['name']}': {resp}")
    cid = resp["id"]
    log.info("  Card creada: [%d] %s", cid, card_def["name"])
    return cid, tgs


def build_parameter_mappings(card_key, card_id, tgs, param_ids):
    mappings = []
    for pid in param_ids:
        tag_name = PARAM_TO_TAG[pid]
        if tag_name in tgs:
            mappings.append({
                "parameter_id": pid,
                "card_id":      card_id,
                "target":       ["variable", ["template-tag", tag_name]],
            })
    return mappings


def build_click_behavior(card_key):
    behaviors = CLICK_BEHAVIORS.get(card_key)
    if not behaviors:
        return {}
    column_settings = {}
    for col_name, param_id in behaviors:
        column_settings[f'[\"name\",\"{col_name}\"]'] = {
            "click_behavior": {
                "type": "crossfilter",
                "parameterMapping": {
                    param_id: {
                        "id":     param_id,
                        "source": {"type": "column", "id": col_name, "name": col_name},
                        "target": {"type": "parameter", "id": param_id},
                    }
                }
            }
        }
    return {"column_settings": column_settings}


def main():
    mb = MB(MB_URL)
    mb.login()

    # 1. Crear todas las cards
    log.info("── Creando cards ──────────────────────────────────")
    card_ids = {}   # key → (id, tags)
    for c in CARDS:
        cid, tgs = create_card(mb, c)
        card_ids[c["key"]] = (cid, tgs)

    # 2. Crear el dashboard
    log.info("── Creando dashboard ──────────────────────────────")
    dash = mb.post("/api/dashboard", {
        "name":          "Centro de Auditoría — AuditFlow",
        "description":   "Macro → Modelo → Sucursal → Evidencia forense",
        "collection_id": COL_ID,
        "parameters":    ALL_PARAMS,
    })
    if "__error__" in dash:
        raise RuntimeError(f"Error creando dashboard: {dash}")
    dash_id = dash["id"]
    log.info("  Dashboard creado: id=%d", dash_id)

    # 3. Armar dashcards con layout, parameter_mappings y click behavior
    log.info("── Ensamblando dashcards ──────────────────────────")
    dashcards = []
    for idx, (card_key, col, row, sx, sy) in enumerate(LAYOUT):
        cid, tgs = card_ids[card_key]
        param_ids = CARD_PARAMS.get(card_key, [])
        mappings  = build_parameter_mappings(card_key, cid, tgs, param_ids)
        click_viz = build_click_behavior(card_key)

        dashcards.append({
            "id":                   -(idx + 1),   # id negativo = nuevo
            "card_id":              cid,
            "col":                  col,
            "row":                  row,
            "size_x":               sx,
            "size_y":               sy,
            "parameter_mappings":   mappings,
            "visualization_settings": click_viz,
        })

    resp = mb.put(f"/api/dashboard/{dash_id}/cards", {"cards": dashcards})
    if "__error__" in resp:
        log.error("Error ensamblando dashcards: %s", resp)
    else:
        log.info("  %d dashcards ensambladas OK", len(dashcards))

    # 4. Resumen
    print("\n" + "="*60)
    print("DASHBOARD FORENSE CREADO")
    print("="*60)
    print(f"  URL: {MB_URL}/dashboard/{dash_id}")
    print(f"  Cards creadas: {len(CARDS)}")
    print(f"  Filtros globales: fecha_desde, fecha_hasta, provincia, modelo, sucursal")
    print("  Click behavior:")
    print("    → Clic en 'Modelo' (tabla N1) → filtra ranking por modelo")
    print("    → Clic en 'Sucursal' (ranking N2) → filtra evidencia por sucursal")
    print("="*60)

    return dash_id


if __name__ == "__main__":
    main()
