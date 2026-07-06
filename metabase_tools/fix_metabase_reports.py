"""
fix_metabase_reports.py  — v2
Repara cards y dashboards de Metabase tras migración SQLite → PostgreSQL con tipos DATE.

Operaciones:
  A. SQL — ROUND::numeric, printf→LPAD, JOIN dim_fechas con fecha_iso (DATE)
  B. Template-tags — tipo date, filtros excluir_categoria y sucursal
  C. Dashboards — archiva dash 1, limpia parámetro en dash 37, renombra card 100
  D. Field metadata — semantic_type + effective_type para columnas fecha
  E. Rescan de la base de datos 2
"""

import json
import os
import re
import uuid
import logging
import urllib.request
import urllib.error

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger("fix_metabase")


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

def _load_env(path: str = ".env") -> dict:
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

DASHBOARDS_A_REPARAR = [3, 4, 36, 37]
DB_ID = 2


# ---------------------------------------------------------------------------
# HTTP client
# ---------------------------------------------------------------------------

class MB:
    def __init__(self, base: str):
        self.base = base.rstrip("/")
        self._token = ""

    def _req(self, method: str, path: str, body=None) -> dict:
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

    def login(self) -> None:
        resp = self._req("POST", "/api/session",
                         {"username": MB_USER, "password": MB_PASS})
        self._token = resp["id"]
        log.info("Auth OK (token: %s…)", self._token[:8])

    def get(self, path: str) -> dict:
        return self._req("GET", path)

    def put(self, path: str, body: dict) -> dict:
        return self._req("PUT", path, body)

    def post(self, path: str, body=None) -> dict:
        return self._req("POST", path, body)


# ---------------------------------------------------------------------------
# A. Transformaciones SQL
# ---------------------------------------------------------------------------

def fix_round_casts(sql: str) -> str:
    """Agrega ::numeric al primer arg de ROUND(expr, N) donde falte."""
    result: list[str] = []
    i = 0
    n = len(sql)
    while i < n:
        if sql[i:i+6].upper() == "ROUND(":
            result.append(sql[i:i+6])
            i += 6
            depth, arg_start, found = 1, i, False
            while i < n:
                ch = sql[i]
                if ch == "(":     depth += 1
                elif ch == ")":
                    depth -= 1
                    if depth == 0: break
                elif ch == "," and depth == 1:
                    found = True; break
                i += 1
            if found:
                arg1 = sql[arg_start:i]
                if "::numeric" not in arg1 and "AS NUMERIC" not in arg1.upper():
                    result.append(arg1.rstrip() + "::numeric")
                else:
                    result.append(arg1)
            else:
                result.append(sql[arg_start:i])
        else:
            result.append(sql[i]); i += 1
    return "".join(result)


def fix_printf(sql: str) -> str:
    return re.sub(
        r"printf\('%02d',\s*([A-Za-z_][A-Za-z0-9_.]*)\)",
        r"LPAD(\1::text, 2, '0')",
        sql, flags=re.IGNORECASE,
    )


# Ahora que fecha es DATE en todas las tablas, los JOINs deben usar fecha_iso
# Patrón 1: JOIN dim_fechas df ON df.fecha_ddmmyyyy = <alias>.fecha
#         → JOIN dim_fechas df ON df.fecha_iso = <alias>.fecha
# Patrón 2: JOIN dim_fechas df ON df.fecha_iso = substr(vp.fecha,1,4)||'-'||...
#         → JOIN dim_fechas df ON df.fecha_iso = vp.fecha
_JOIN_DDMMYYYY = re.compile(
    r'\bdf\.fecha_ddmmyyyy\s*=\s*([a-z_]+\.[a-z_]+)',
    re.IGNORECASE,
)
_JOIN_SUBSTR = re.compile(
    r"df\.fecha_iso\s*=\s*substr\([a-z_.]+,\s*1,\s*4\)"
    r"\s*\|\|\s*'-'\s*\|\|\s*substr\([a-z_.]+,\s*5,\s*2\)"
    r"\s*\|\|\s*'-'\s*\|\|\s*substr\(([a-z_.]+),\s*7,\s*2\)",
    re.IGNORECASE,
)
# Quitar LPAD residual en SELECT (ya no necesario con fecha DATE)
_LPAD_MES = re.compile(
    r"LPAD\(([a-z_.]+)::text,\s*2,\s*'0'\)",
    re.IGNORECASE,
)

def fix_join_dim_fechas(sql: str) -> str:
    # Patrón 1: df.fecha_ddmmyyyy = alias.fecha → df.fecha_iso = alias.fecha
    sql = _JOIN_DDMMYYYY.sub(r'df.fecha_iso = \1', sql)
    # Patrón 2: substr concatenation → alias.fecha directo
    sql = _JOIN_SUBSTR.sub(r'df.fecha_iso = \1', sql)
    return sql


def fix_lpad_select(sql: str) -> str:
    """Reemplaza LPAD(df.mes::text, 2, '0') de vuelta a TO_CHAR(df.fecha_iso, 'MM')."""
    return _LPAD_MES.sub(r"TO_CHAR(\1, 'MM')", sql)


# ---------------------------------------------------------------------------
# B. Template-tags
# ---------------------------------------------------------------------------

def tag_text(name: str, display: str) -> dict:
    return {"id": str(uuid.uuid4()), "type": "text", "name": name, "display-name": display}

def tag_date(name: str, display: str, existing_id: str = "") -> dict:
    return {"id": existing_id or str(uuid.uuid4()), "type": "date",
            "name": name, "display-name": display}

EXCLUIR_CAT_CLAUSE = (
    "[[AND COALESCE(NULLIF(TRIM(g.tipo_gasto),''), 'SIN TIPO') != {{excluir_categoria}}]]"
)
SUCURSAL_VP_CLAUSE = "[[AND vp.sucursal = {{sucursal}}]]"

def _inject_before(sql: str, clause: str, keyword: str) -> str:
    pat = re.compile(r"(\n[ \t]*" + re.escape(keyword) + r"\b)", re.IGNORECASE)
    if pat.search(sql):
        return pat.sub(r"\n  " + clause + r"\1", sql, count=1)
    pat2 = re.compile(r"(" + re.escape(keyword) + r"\b)", re.IGNORECASE)
    return pat2.sub(clause + "\n" + r"\1", sql, count=1)


# ---------------------------------------------------------------------------
# Lógica por card
# ---------------------------------------------------------------------------

def extract_native(card: dict) -> tuple:
    stages = card.get("dataset_query", {}).get("stages", [])
    if not stages: return "", {}
    s = stages[0]
    return s.get("native", ""), s.get("template-tags", {})


def apply_all_fixes(card_id: int, sql: str, tags: dict) -> tuple:
    orig_sql  = sql
    orig_tags = json.dumps(tags, sort_keys=True)

    # A. SQL genérico
    sql = fix_round_casts(sql)
    sql = fix_printf(sql)
    sql = fix_join_dim_fechas(sql)
    sql = fix_lpad_select(sql)

    # B. Específico por card
    if card_id == 47:
        for campo, display in [("fecha_desde", "Fecha Desde"), ("fecha_hasta", "Fecha Hasta")]:
            if campo in tags and tags[campo].get("type") != "date":
                tags[campo] = tag_date(campo, display, tags[campo].get("id", ""))
                log.info("  Card 47: '%s' → type=date", campo)

    if card_id in (48, 51, 84):
        if "excluir_categoria" not in tags:
            kw = "GROUP BY" if re.search(r'\bGROUP\s+BY\b', sql, re.IGNORECASE) else "ORDER BY"
            sql = _inject_before(sql, EXCLUIR_CAT_CLAUSE, kw)
            tags["excluir_categoria"] = tag_text("excluir_categoria", "Excluir Categoría")
            log.info("  Card %d: excluir_categoria inyectado", card_id)

    if card_id == 96:
        if "sucursal" not in tags:
            sql = _inject_before(sql, SUCURSAL_VP_CLAUSE, "GROUP BY")
            tags["sucursal"] = tag_text("sucursal", "Sucursal")
            log.info("  Card 96: filtro sucursal inyectado")

    changed = sql != orig_sql or json.dumps(tags, sort_keys=True) != orig_tags
    return sql, tags, changed


def procesar_card(mb: MB, card_id: int) -> None:
    card = mb.get(f"/api/card/{card_id}")
    if "__error__" in card:
        log.warning("Card %d: no disponible (%s)", card_id, card["__error__"])
        return

    sql, tags = extract_native(card)
    if not sql:
        log.info("Card %d (%s): sin SQL nativo, omitida", card_id, card.get("name","?"))
        return

    sql, tags, changed = apply_all_fixes(card_id, sql, tags)
    if not changed:
        log.info("Card %d (%s): sin cambios", card_id, card.get("name","?"))
        return

    dq = card["dataset_query"]
    dq["stages"][0]["native"] = sql
    dq["stages"][0]["template-tags"] = tags

    resp = mb.put(f"/api/card/{card_id}", {
        "dataset_query": dq,
        "name": card.get("name",""),
        "display": card.get("display","table"),
        "visualization_settings": card.get("visualization_settings", {}),
        "description": card.get("description"),
    })
    if "__error__" in resp:
        log.error("Card %d: error al actualizar", card_id)
    else:
        log.info("Card %d (%s): actualizada OK", card_id, card.get("name","?"))


# ---------------------------------------------------------------------------
# C. Operaciones de dashboard
# ---------------------------------------------------------------------------

def archivar_dashboard(mb: MB, dash_id: int) -> None:
    resp = mb.put(f"/api/dashboard/{dash_id}", {"archived": True})
    if "__error__" in resp:
        log.error("Dashboard %d: error al archivar", dash_id)
    else:
        log.info("Dashboard %d archivado OK", dash_id)


def limpiar_dashboard_37(mb: MB) -> None:
    dash = mb.get("/api/dashboard/37")
    if "__error__" in dash: return
    params = dash.get("parameters", [])
    changed = False
    for p in params:
        if p.get("slug") == "sucursaltextosucursal":
            p["slug"], p["name"] = "sucursal", "Sucursal"
            changed = True
    if not changed:
        log.info("Dashboard 37: parámetro ya correcto")
        return
    resp = mb.put("/api/dashboard/37", {
        "parameters": params, "dashcards": dash.get("dashcards", [])
    })
    if "__error__" not in resp:
        log.info("Dashboard 37 actualizado OK")


def renombrar_card_100(mb: MB) -> None:
    card = mb.get("/api/card/100")
    if "__error__" in card: return
    if card.get("name") == "Gastos (Crudo)":
        log.info("Card 100: nombre ya correcto"); return
    dq = card["dataset_query"]
    resp = mb.put("/api/card/100", {
        "dataset_query": dq, "name": "Gastos (Crudo)",
        "display": card.get("display","table"),
        "visualization_settings": card.get("visualization_settings", {}),
        "description": card.get("description"),
    })
    if "__error__" not in resp:
        log.info("Card 100 renombrada OK")


# ---------------------------------------------------------------------------
# D. Field metadata: semantic_type + effective_type para columnas fecha
# ---------------------------------------------------------------------------

TABLES_TO_FIX_FIELDS = ["ventas", "gastos"]
FIELD_UPDATES = {
    "fecha": {
        "semantic_type": "type/CreationDate",
        "effective_type": "type/Date",
    }
}

def fix_field_metadata(mb: MB) -> None:
    log.info("--- D. Field metadata ---")

    # Obtener tablas de la DB 2
    db_meta = mb.get(f"/api/database/{DB_ID}/metadata")
    if "__error__" in db_meta:
        log.error("No se pudo obtener metadata de la DB %d", DB_ID); return

    tables = db_meta.get("tables", [])
    for tbl in tables:
        if tbl.get("name") not in TABLES_TO_FIX_FIELDS:
            continue

        tbl_id   = tbl["id"]
        tbl_name = tbl["name"]

        # Metadata de la tabla
        meta = mb.get(f"/api/table/{tbl_id}/query_metadata")
        if "__error__" in meta:
            log.warning("Tabla %s: no se pudo obtener metadata", tbl_name); continue

        for field in meta.get("fields", []):
            fname = field.get("name", "")
            if fname not in FIELD_UPDATES:
                continue

            fid     = field["id"]
            updates = FIELD_UPDATES[fname]
            payload = dict(updates)
            # Preservar otros campos requeridos
            payload["display_name"] = field.get("display_name", fname)

            resp = mb.put(f"/api/field/{fid}", payload)
            if "__error__" in resp:
                log.error("Field %s.%s (id=%d): error al actualizar", tbl_name, fname, fid)
            else:
                log.info("Field %s.%s (id=%d): → semantic=%s effective=%s",
                         tbl_name, fname, fid,
                         updates["semantic_type"], updates["effective_type"])


# ---------------------------------------------------------------------------
# E. Rescan de base de datos
# ---------------------------------------------------------------------------

def rescan_db(mb: MB) -> None:
    log.info("--- E. Rescan DB %d ---", DB_ID)
    resp = mb.post(f"/api/database/{DB_ID}/rescan_values")
    if "__error__" in resp:
        log.error("Rescan: error %s", resp.get("__error__"))
    else:
        log.info("Rescan disparado OK")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    log.info("=== fix_metabase_reports.py v2 ===")
    mb = MB(MB_URL)
    mb.login()

    # Recopilar cards
    card_ids: set[int] = set()
    for dash_id in DASHBOARDS_A_REPARAR:
        dash = mb.get(f"/api/dashboard/{dash_id}")
        if "__error__" in dash:
            log.warning("Dashboard %d: no disponible", dash_id); continue
        ids = [dc["card_id"] for dc in dash.get("dashcards",[]) if dc.get("card_id")]
        log.info("Dashboard %d (%s): %d cards", dash_id, dash.get("name","?"), len(ids))
        card_ids.update(ids)

    log.info("Total cards: %d → %s", len(card_ids), sorted(card_ids))

    # A + B
    log.info("--- A+B. SQL y template-tags ---")
    for cid in sorted(card_ids):
        procesar_card(mb, cid)

    # C
    log.info("--- C. Dashboards ---")
    archivar_dashboard(mb, 1)
    limpiar_dashboard_37(mb)
    renombrar_card_100(mb)

    # D
    fix_field_metadata(mb)

    # E
    rescan_db(mb)

    log.info("=== Proceso completado ===")


if __name__ == "__main__":
    main()
