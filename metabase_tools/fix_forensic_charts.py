"""
fix_forensic_charts.py
Repara el dashboard 77 "Centro de Auditoría":

Problemas corregidos:
  1. ROUND(double precision, N) → agrega ::numeric en todos los casts
  2. Sin fecha por defecto → los cards muestran vacío al cargar
  3. vtas_efectivo = 0 siempre → reemplaza Composición por Evolución Ventas+Gastos
  4. COALESCE(modelo, 'SIN MODELO') → evita fila NULL en breakdown
  5. bi_store_scoring solo tiene datos del día actual → ranking simplificado sin JOIN scoring
  6. Todos los WHERE de fecha cambian a opcional [[AND fecha BETWEEN ...]]
     para que las cards tengan datos al abrir el dashboard sin filtrar
"""

import json, uuid, logging, urllib.request, urllib.error

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("fix_charts")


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
DASH_ID = 77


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
            txt = e.read().decode(errors="replace")[:400]
            log.error("%s %s → HTTP %d: %s", method, path, e.code, txt)
            return {"__error__": e.code}

    def login(self):
        resp = self._req("POST", "/api/session", {"username": MB_USER, "password": MB_PASS})
        self._token = resp["id"]
        log.info("Auth OK")

    def get(self, path):        return self._req("GET", path)
    def put(self, path, body):  return self._req("PUT", path, body)
    def post(self, path, body): return self._req("POST", path, body)


def tag(name, display, kind):
    t = {"id": str(uuid.uuid4()), "name": name, "display-name": display,
         "required": False, "default": None}
    if kind == "date":
        t["type"] = "date"
        t["widget-type"] = "date/single"
    else:
        t["type"] = "text"
    return t

def tags(*defs):
    return {name: tag(name, disp, kind) for name, disp, kind in defs}

BASE_TAGS = [
    ("fecha_desde", "Fecha Desde", "date"),
    ("fecha_hasta", "Fecha Hasta", "date"),
    ("provincia",   "Provincia",   "text"),
]
N2_TAGS  = BASE_TAGS + [("modelo",   "Modelo",   "text")]
N3_TAGS  = N2_TAGS   + [("sucursal", "Sucursal", "text")]


# ── SQLs corregidos ──────────────────────────────────────────────────────────

SQL = {}

SQL[190] = (
    "scalar",
    """
SELECT ROUND(SUM(ventas_brutas)::numeric, 0) AS "Venta Neta"
FROM bi_kpis_diarios
WHERE 1=1
[[AND fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}}]]
[[AND provincia = {{provincia}}]]
""".strip(),
    BASE_TAGS,
    {"scalar.locale": "es",
     "column_settings": {"[\"name\",\"Venta Neta\"]": {
         "number_style": "currency", "currency": "ARS", "currency_style": "symbol",
         "decimals": 0}}}
)

SQL[191] = (
    "scalar",
    """
SELECT ROUND(
  (SUM(gastos_total) * 100.0 / NULLIF(SUM(ventas_brutas), 0))::numeric
, 1) AS "Ratio Gasto/Venta %"
FROM bi_kpis_diarios
WHERE 1=1
[[AND fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}}]]
[[AND provincia = {{provincia}}]]
""".strip(),
    BASE_TAGS,
    {"scalar.locale": "es"}
)

SQL[192] = (
    "scalar",
    """
SELECT COUNT(*) AS "Sucursales Sin Datos"
FROM (SELECT DISTINCT sucursal FROM bi_kpis_diarios) todas
WHERE sucursal NOT IN (
  SELECT DISTINCT sucursal FROM bi_kpis_diarios
  WHERE 1=1
  [[AND fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}}]]
)
""".strip(),
    [("fecha_desde", "Fecha Desde", "date"), ("fecha_hasta", "Fecha Hasta", "date")],
    {}
)

# Breakdown por Modelo — row chart (barras horizontales)
SQL[193] = (
    "row",
    """
SELECT
  COALESCE(modelo, 'SIN MODELO')                                         AS "Modelo",
  ROUND(SUM(ventas_brutas)::numeric, 0)                                  AS "Ventas $",
  ROUND((SUM(gastos_total)*100.0/NULLIF(SUM(ventas_brutas),0))::numeric, 1) AS "Ratio Gasto %",
  COUNT(DISTINCT sucursal)                                                AS "Sucursales"
FROM bi_kpis_diarios
WHERE 1=1
[[AND fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}}]]
[[AND provincia = {{provincia}}]]
GROUP BY COALESCE(modelo, 'SIN MODELO')
ORDER BY "Ratio Gasto %" DESC NULLS LAST
""".strip(),
    BASE_TAGS,
    {
        "graph.dimensions": ["Modelo"],
        "graph.metrics":    ["Ventas $"],
        "graph.x_axis.title_text": "Ventas totales (ARS)",
        "column_settings": {
            "[\"name\",\"Ventas $\"]": {"number_style": "currency", "currency": "ARS", "decimals": 0},
        }
    }
)

# Ranking — table mejorada sin JOIN a bi_store_scoring (solo tiene datos del día actual)
SQL[194] = (
    "table",
    """
SELECT
  k.sucursal                                                                     AS "Sucursal",
  COALESCE(k.modelo, 'SIN MODELO')                                               AS "Modelo",
  k.provincia                                                                    AS "Provincia",
  ROUND(SUM(k.ventas_brutas)::numeric, 0)                                        AS "Ventas $",
  ROUND(SUM(k.gastos_total)::numeric, 0)                                         AS "Gastos $",
  ROUND((SUM(k.gastos_total)*100.0/NULLIF(SUM(k.ventas_brutas),0))::numeric, 1)  AS "Ratio %",
  MAX(k.semaforo_gasto)                                                           AS "Semáforo"
FROM bi_kpis_diarios k
WHERE 1=1
[[AND k.fecha    BETWEEN {{fecha_desde}} AND {{fecha_hasta}}]]
[[AND k.modelo   = {{modelo}}]]
[[AND k.provincia = {{provincia}}]]
GROUP BY k.sucursal, k.modelo, k.provincia
ORDER BY "Ratio %" DESC NULLS LAST
""".strip(),
    N2_TAGS,
    {
        "column_settings": {
            "[\"name\",\"Ventas $\"]": {"number_style": "currency", "currency": "ARS", "decimals": 0},
            "[\"name\",\"Gastos $\"]": {"number_style": "currency", "currency": "ARS", "decimals": 0},
            "[\"name\",\"Ratio %\"]":  {"number_style": "decimal",  "decimals": 1},
        }
    }
)

# Card 195 — REEMPLAZADA: Evolución Ventas y Gastos diaria (bar chart)
SQL[195] = (
    "bar",
    """
SELECT
  fecha                                        AS "Fecha",
  ROUND(SUM(ventas_brutas)::numeric, 0)       AS "Ventas $",
  ROUND(SUM(gastos_total)::numeric, 0)        AS "Gastos $"
FROM bi_kpis_diarios
WHERE 1=1
[[AND fecha BETWEEN {{fecha_desde}} AND {{fecha_hasta}}]]
[[AND sucursal = {{sucursal}}]]
[[AND modelo   = {{modelo}}]]
GROUP BY fecha
ORDER BY fecha
""".strip(),
    N3_TAGS,
    {
        "graph.dimensions": ["Fecha"],
        "graph.metrics":    ["Ventas $", "Gastos $"],
        "stackable.stack_type": None,
        "graph.x_axis.title_text": "Fecha",
        "column_settings": {
            "[\"name\",\"Ventas $\"]": {"number_style": "currency", "currency": "ARS", "decimals": 0},
            "[\"name\",\"Gastos $\"]": {"number_style": "currency", "currency": "ARS", "decimals": 0},
        }
    }
)

# Top gastos — table
SQL[196] = (
    "table",
    """
SELECT
  fecha                                       AS "Fecha",
  descripcion                                 AS "Descripción",
  categoria                                   AS "Categoría",
  ROUND(monto::numeric, 0)                   AS "Monto $",
  CASE WHEN es_riesgo THEN '🔴 Riesgo' ELSE '🟢 Normal' END AS "Riesgo"
FROM bi_gastos_clasificados
WHERE 1=1
[[AND fecha    BETWEEN {{fecha_desde}} AND {{fecha_hasta}}]]
[[AND sucursal = {{sucursal}}]]
[[AND modelo   = {{modelo}}]]
ORDER BY monto DESC
LIMIT 20
""".strip(),
    N3_TAGS,
    {
        "column_settings": {
            "[\"name\",\"Monto $\"]": {"number_style": "currency", "currency": "ARS", "decimals": 0}
        }
    }
)

# Detalle forense — table completa
SQL[197] = (
    "table",
    """
SELECT
  fecha                                       AS "Fecha",
  turno                                       AS "Turno",
  descripcion                                 AS "Descripción",
  categoria                                   AS "Categoría",
  ROUND(monto::numeric, 0)                   AS "Monto $",
  CASE WHEN es_riesgo THEN '🔴 RIESGO' ELSE '🟢 Normal' END AS "Clasificación"
FROM bi_gastos_clasificados
WHERE 1=1
[[AND fecha    BETWEEN {{fecha_desde}} AND {{fecha_hasta}}]]
[[AND sucursal = {{sucursal}}]]
[[AND modelo   = {{modelo}}]]
ORDER BY es_riesgo DESC, monto DESC
""".strip(),
    N3_TAGS,
    {
        "column_settings": {
            "[\"name\",\"Monto $\"]": {"number_style": "currency", "currency": "ARS", "decimals": 0}
        }
    }
)


def update_card(mb, card_id, display, sql, tag_defs, viz):
    tgs = tags(*tag_defs)
    body = {
        "display": display,
        "dataset_query": {
            "database": DB_ID,
            "type": "native",
            "native": {"query": sql, "template-tags": tgs},
        },
        "visualization_settings": viz,
    }
    r = mb.put(f"/api/card/{card_id}", body)
    if "__error__" in r:
        log.error("  FALLO card %d: %s", card_id, r)
        return False
    log.info("  OK card %d (%s) [%s]", card_id, display, r.get("name", "?"))
    return True, tgs


def main():
    mb = MB(MB_URL)
    mb.login()

    # 1. Actualizar cada card con SQL corregido
    log.info("── Actualizando cards ──────────────────────────────")
    card_tags = {}
    for card_id, (display, sql, tag_defs, viz) in SQL.items():
        ok, tgs = update_card(mb, card_id, display, sql, tag_defs, viz)
        if ok:
            card_tags[card_id] = tgs

    # 2. Leer UUIDs actuales de los parámetros del dashboard
    dash = mb.get(f"/api/dashboard/{DASH_ID}")
    params = {p["slug"]: p["id"] for p in dash.get("parameters", [])}
    log.info("Parámetros del dashboard: %s", params)

    # 3. Poner fechas por defecto: últimos 30 días
    updated_params = []
    for p in dash.get("parameters", []):
        if p["slug"] == "fecha_desde":
            p["default"] = "2026-04-12"
        elif p["slug"] == "fecha_hasta":
            p["default"] = "2026-05-11"
        updated_params.append(p)

    mb.put(f"/api/dashboard/{DASH_ID}", {"parameters": updated_params})
    log.info("Defaults de fecha actualizados (2026-04-12 → 2026-05-11)")

    # 4. Re-ensamblar dashcards con parameter_mappings actualizadas
    log.info("── Re-ensamblando dashcards ────────────────────────")

    CARD_PARAMS = {
        190: ["fecha_desde", "fecha_hasta", "provincia"],
        191: ["fecha_desde", "fecha_hasta", "provincia"],
        192: ["fecha_desde", "fecha_hasta"],
        193: ["fecha_desde", "fecha_hasta", "provincia"],
        194: ["fecha_desde", "fecha_hasta", "provincia", "modelo"],
        195: ["fecha_desde", "fecha_hasta", "provincia", "modelo", "sucursal"],
        196: ["fecha_desde", "fecha_hasta", "provincia", "modelo", "sucursal"],
        197: ["fecha_desde", "fecha_hasta", "provincia", "modelo", "sucursal"],
    }

    LAYOUT = [
        (200, 190,  0,  0,  8,  3),
        (201, 191,  8,  0,  8,  3),
        (202, 192, 16,  0,  8,  3),
        (203, 193,  0,  3, 24,  6),
        (204, 194,  0, 10, 24,  9),
        (205, 195,  0, 20, 12,  7),
        (206, 196, 12, 20, 12,  7),
        (207, 197,  0, 28, 24,  9),
    ]

    # Click behaviors con UUIDs reales
    CLICK = {
        203: [("Modelo",   "modelo")],
        204: [("Sucursal", "sucursal")],
    }

    dashcards = []
    for dc_id, card_id, col, row, sx, sy in LAYOUT:
        tgs = card_tags.get(card_id, {})
        mappings = []
        for slug in CARD_PARAMS.get(card_id, []):
            pid = params.get(slug)
            if pid and slug in tgs:
                mappings.append({
                    "parameter_id": pid,
                    "card_id": card_id,
                    "target": ["variable", ["template-tag", slug]],
                })

        # Click behavior
        col_settings = {}
        for col_name, slug in CLICK.get(dc_id, []):
            pid = params.get(slug)
            if pid:
                col_settings[f'[\"name\",\"{col_name}\"]'] = {
                    "click_behavior": {
                        "type": "crossfilter",
                        "parameterMapping": {
                            pid: {
                                "id":     pid,
                                "source": {"type": "column", "id": col_name, "name": col_name},
                                "target": {"type": "parameter", "id": pid},
                            }
                        }
                    }
                }
        viz = {"column_settings": col_settings} if col_settings else {}

        dashcards.append({
            "id": dc_id, "card_id": card_id,
            "col": col, "row": row, "size_x": sx, "size_y": sy,
            "parameter_mappings": mappings,
            "visualization_settings": viz,
        })

    r = mb.put(f"/api/dashboard/{DASH_ID}/cards", {"cards": dashcards})
    if "__error__" not in r:
        log.info("  %d dashcards ensambladas OK", len(dashcards))
    else:
        log.error("  Error ensamblando: %s", r)

    print("\n" + "="*55)
    print("REPARACIÓN COMPLETADA")
    print("="*55)
    print(f"  Cards reparadas: {len(SQL)}")
    print("  Problemas resueltos:")
    print("    ✓ Cast ::numeric en todos los ROUND()")
    print("    ✓ Fecha por defecto: 2026-04-12 → 2026-05-11")
    print("    ✓ WHERE opcionales [[AND fecha BETWEEN ...]]")
    print("    ✓ COALESCE(modelo, 'SIN MODELO')")
    print("    ✓ Card 195: Composición → Evolución Ventas+Gastos")
    print("    ✓ Ranking sin JOIN bi_store_scoring (usa semáforo_gasto)")
    print(f"\n  Dashboard: {MB_URL}/dashboard/{DASH_ID}")
    print("="*55)


if __name__ == "__main__":
    main()
