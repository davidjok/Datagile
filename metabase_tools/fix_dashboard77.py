"""
fix_dashboard77.py  — Reparación quirúrgica de 3 fallos en Dashboard 77

Tareas:
  1. Card 191 [N1] Ratio Gasto/Venta  → apuntar a mv_kpis_diarios (bi_kpis_diarios
     tiene gastos_total=0 para fechas recientes por snapshot desactualizado)
  2. Cards 230 y 231                  → corregir template-tags fecha_desde/fecha_hasta
     de type:"text" a type:"date" para que el filtro global funcione
  3. Cards 194, 230 y 231             → inyectar filtro forense anti-fraude:
     excluir Sueldos, Alquiler, Pago Remito, Motos del análisis de gastos

Solo usa urllib.request (sin requests — restricción macOS TCC).
"""

import json
import uuid
import logging
import urllib.request
import urllib.error

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("fix_dash77")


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
            body_txt = e.read().decode(errors="replace")[:400]
            log.error("%s %s → HTTP %d: %s", method, path, e.code, body_txt)
            return {"__error__": e.code, "__body__": body_txt}

    def login(self):
        resp = self._req("POST", "/api/session", {"username": MB_USER, "password": MB_PASS})
        self._token = resp["id"]
        log.info("Auth OK (token: %s…)", self._token[:8])

    def get(self, path):  return self._req("GET", path)
    def put(self, path, body):  return self._req("PUT", path, body)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def extract_native(card):
    stages = card.get("dataset_query", {}).get("stages", [])
    if not stages:
        return "", {}
    s = stages[0]
    return s.get("native", ""), s.get("template-tags", {})


def put_card(mb, card, new_sql, new_tags):
    dq = card["dataset_query"]
    dq["stages"][0]["native"] = new_sql
    dq["stages"][0]["template-tags"] = new_tags
    resp = mb.put(f"/api/card/{card['id']}", {
        "dataset_query": dq,
        "name": card.get("name", ""),
        "display": card.get("display", "table"),
        "visualization_settings": card.get("visualization_settings", {}),
        "description": card.get("description"),
    })
    if "__error__" in resp:
        log.error("Card %d: error al actualizar → %s", card["id"], resp.get("__body__", ""))
        return False
    log.info("Card %d (%s): actualizada OK", card["id"], card.get("name", "?"))
    return True


def make_date_tag(name, display, existing_id=""):
    return {
        "id": existing_id or str(uuid.uuid4()),
        "name": name,
        "display-name": display,
        "type": "date",
        "widget-type": "date/single",
        "required": False,
        "default": None,
    }


# ---------------------------------------------------------------------------
# Tarea 1 — Card 191: mv_kpis_diarios en lugar de bi_kpis_diarios
# ---------------------------------------------------------------------------

SQL_191 = """\
SELECT
    fecha                                                                          AS "Fecha",
    ROUND((SUM(gastos_total) * 100.0 / NULLIF(SUM(ventas_brutas), 0))::numeric, 1) AS "Ratio Gasto/Venta %"
FROM mv_kpis_diarios
WHERE 1=1
[[AND fecha    BETWEEN {{fecha_desde}} AND {{fecha_hasta}}]]
[[AND provincia = {{provincia}}]]
GROUP BY fecha
ORDER BY fecha ASC"""


def fix_card_191(mb):
    log.info("--- Tarea 1: Card 191 [N1] Ratio Gasto/Venta ---")
    card = mb.get("/api/card/191")
    if "__error__" in card:
        log.error("Card 191 no disponible"); return

    _, tags = extract_native(card)

    # Tags ya son type:date — solo validamos
    for campo, display in [("fecha_desde", "Fecha Desde"), ("fecha_hasta", "Fecha Hasta")]:
        if campo not in tags or tags[campo].get("type") != "date":
            tags[campo] = make_date_tag(campo, display, tags.get(campo, {}).get("id", ""))
            log.info("  Tag '%s' corregido a type:date", campo)

    put_card(mb, card, SQL_191, tags)


# ---------------------------------------------------------------------------
# Tarea 2+3 — Card 231: fix date tags + filtro anti-fraude
# ---------------------------------------------------------------------------

SQL_231 = """\
SELECT
    DATE_TRUNC('month', v.fecha)::date                AS "Mes",
    COALESCE(v.modelo, 'SIN MODELO')                  AS "Modelo",
    v.sucursal                                         AS "Sucursal",
    v.categoria_niif_1                                 AS "Categoría NIIF",
    v.descripcion                                      AS "Descripción Original",
    ROUND((SUM(v.monto) / 1000.0)::numeric, 0)        AS "Monto $"
FROM v_gastos_niif v
LEFT JOIN (
    SELECT DISTINCT sucursal, provincia
    FROM bi_kpis_diarios
) k ON v.sucursal = k.sucursal
WHERE 1=1
[[AND v.fecha         BETWEEN {{fecha_desde}} AND {{fecha_hasta}}]]
[[AND v.sucursal      = {{sucursal}}]]
[[AND v.modelo        = {{modelo}}]]
[[AND k.provincia     = {{provincia}}]]
[[AND v.categoria_niif_1 = {{categoria_niif}}]]
AND COALESCE(v.tipo_gasto_original, '') NOT IN ('Sueldos', 'Alquiler', 'Pago Remito', 'Motos')
GROUP BY DATE_TRUNC('month', v.fecha), v.modelo, v.sucursal, v.categoria_niif_1, v.descripcion
ORDER BY "Mes" ASC, "Monto $" DESC"""


def fix_card_231(mb):
    log.info("--- Tarea 2+3: Card 231 [N1] Gastos segregados ---")
    card = mb.get("/api/card/231")
    if "__error__" in card:
        log.error("Card 231 no disponible"); return

    _, tags = extract_native(card)

    # Corregir fecha tags: text → date
    for campo, display in [("fecha_desde", "Fecha Desde"), ("fecha_hasta", "Fecha Hasta")]:
        existing_id = tags.get(campo, {}).get("id", "")
        old_type = tags.get(campo, {}).get("type", "?")
        tags[campo] = make_date_tag(campo, display, existing_id)
        log.info("  Tag '%s': %s → date", campo, old_type)

    put_card(mb, card, SQL_231, tags)


# ---------------------------------------------------------------------------
# Tarea 2+3 — Card 230: fix date tags + filtro anti-fraude
# ---------------------------------------------------------------------------

SQL_230 = """\
SELECT
    DATE_TRUNC('month', v.fecha)::date                              AS "Mes",
    v.fecha                                                         AS "Fecha",
    v.sucursal                                                      AS "Sucursal",
    COALESCE(v.modelo, 'SIN MODELO')                               AS "Modelo",
    v.descripcion                                                   AS "Descripción",
    v.categoria_niif_1                                              AS "Categoría NIIF (N1)",
    v.categoria_niif_2                                              AS "Sub-categoría NIIF (N2)",
    ROUND(v.monto::numeric, 0)                                      AS "Monto $",
    CASE
        WHEN v.categoria_niif_1 = 'Sin Clasificar'         THEN 'Riesgo / Sin Clasificar'
        WHEN v.categoria_niif_1 = 'Otros Gastos Operativos' THEN 'Alerta / Otros'
        ELSE 'Normal'
    END                                                             AS "Clasificación"
FROM v_gastos_niif v
LEFT JOIN (
    SELECT DISTINCT sucursal, provincia
    FROM bi_kpis_diarios
) k ON v.sucursal = k.sucursal
WHERE 1=1
[[AND v.fecha         BETWEEN {{fecha_desde}} AND {{fecha_hasta}}]]
[[AND v.sucursal      = {{sucursal}}]]
[[AND v.modelo        = {{modelo}}]]
[[AND k.provincia     = {{provincia}}]]
[[AND v.categoria_niif_1 = {{categoria_niif}}]]
AND COALESCE(v.tipo_gasto_original, '') NOT IN ('Sueldos', 'Alquiler', 'Pago Remito', 'Motos')
ORDER BY
    CASE
        WHEN v.categoria_niif_1 = 'Sin Clasificar'          THEN 1
        WHEN v.categoria_niif_1 = 'Otros Gastos Operativos' THEN 2
        ELSE 3
    END ASC,
    v.monto DESC"""


def fix_card_230(mb):
    log.info("--- Tarea 2+3: Card 230 [N1] Composición de Gastos 100%% ---")
    card = mb.get("/api/card/230")
    if "__error__" in card:
        log.error("Card 230 no disponible"); return

    _, tags = extract_native(card)

    for campo, display in [("fecha_desde", "Fecha Desde"), ("fecha_hasta", "Fecha Hasta")]:
        existing_id = tags.get(campo, {}).get("id", "")
        old_type = tags.get(campo, {}).get("type", "?")
        tags[campo] = make_date_tag(campo, display, existing_id)
        log.info("  Tag '%s': %s → date", campo, old_type)

    put_card(mb, card, SQL_230, tags)


# ---------------------------------------------------------------------------
# Tarea 3 — Card 194: ranking usando bi_gastos_clasificados con filtro anti-fraude
# Nota: el subquery sin CTE permite template-tags en Metabase v0.60
# ---------------------------------------------------------------------------

SQL_194 = """\
SELECT
    g.sucursal                                                                      AS "Sucursal",
    COALESCE(MAX(g.modelo), 'SIN MODELO')                                          AS "Modelo",
    MAX(g.provincia)                                                                AS "Provincia",
    ROUND(MAX(k.ventas_agg)::numeric, 0)                                            AS "Ventas $",
    ROUND(SUM(g.monto)::numeric, 0)                                                 AS "Gastos Riesgo $",
    ROUND((SUM(g.monto) * 100.0 / NULLIF(MAX(k.ventas_agg), 0))::numeric, 1)       AS "Ratio %",
    MAX(k.semaforo)                                                                 AS "Semáforo"
FROM bi_gastos_clasificados g
JOIN (
    SELECT
        sucursal,
        SUM(ventas_brutas)   AS ventas_agg,
        MAX(semaforo_gasto)  AS semaforo
    FROM bi_kpis_diarios
    WHERE 1=1
    [[AND fecha   BETWEEN {{fecha_desde}} AND {{fecha_hasta}}]]
    [[AND modelo  = {{modelo}}]]
    GROUP BY sucursal
) k ON lower(trim(g.sucursal)) = lower(trim(k.sucursal))
WHERE 1=1
[[AND g.fecha    BETWEEN {{fecha_desde}} AND {{fecha_hasta}}]]
[[AND g.modelo   = {{modelo}}]]
[[AND g.provincia = {{provincia}}]]
AND COALESCE(g.tipo_gasto, '') NOT IN ('Sueldos', 'Alquiler', 'Pago Remito', 'Motos')
GROUP BY g.sucursal
ORDER BY "Ratio %" DESC NULLS LAST"""


def fix_card_194(mb):
    log.info("--- Tarea 3: Card 194 [N2] Ranking de Sucursales por Riesgo ---")
    card = mb.get("/api/card/194")
    if "__error__" in card:
        log.error("Card 194 no disponible"); return

    _, tags = extract_native(card)

    # Tags ya son correctos (date para fechas, text para texto)
    for campo, display in [("fecha_desde", "Fecha Desde"), ("fecha_hasta", "Fecha Hasta")]:
        if tags.get(campo, {}).get("type") != "date":
            tags[campo] = make_date_tag(campo, display, tags.get(campo, {}).get("id", ""))
            log.info("  Tag '%s' corregido a type:date", campo)

    put_card(mb, card, SQL_194, tags)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    log.info("=== fix_dashboard77.py — Reparación Dashboard 77 ===")
    mb = MB(MB_URL)
    mb.login()

    fix_card_191(mb)
    fix_card_231(mb)
    fix_card_230(mb)
    fix_card_194(mb)

    log.info("=== Completado. Verificar Dashboard 77 en %s/dashboard/77 ===", MB_URL)


if __name__ == "__main__":
    main()
