"""
clean_data_model.py
Limpia el Data Model de Metabase: oculta basura de sistema/orquestador y tablas crudas,
deja visibles y renombra solo las vistas Bi_ (El Oro).

Acciones:
  1. Ocultar: tablas de sistema Metabase, orquestador Workspace*, V Task*, logs, auth, etc.
  2. Ocultar: tablas crudas del scraper (Ventas, Ventas Producto, Archivos Procesados, etc.)
  3. Ocultar: vistas intermedias V_ (V Ventas Enriquecidas, V Ventas Tiendas, etc.)
  4. Visible + Renombrar: vistas Bi_ con nombres amigables para management
  5. Forzar sync de la base de datos
"""

import json
import logging
import urllib.request
import urllib.error
import os

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("clean_data_model")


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
DB_ID   = 2


# ---------------------------------------------------------------------------
# Reglas de clasificación (sobre el nombre en minúsculas sin espacios extra)
# ---------------------------------------------------------------------------

# Tablas/vistas de sistema y orquestador → OCULTAR
SISTEMA_KEYWORDS = [
    "action", "ai usage log", "analysis finding", "analysis finding error",
    "api key", "application permissions revision", "audit log", "auth identity",
    "bookmark ordering", "cache config", "card bookmark", "card label",
    "channel", "channel template", "collection", "collection permission",
    "dashboard bookmark", "dashboard favorite", "dashboard tab",
    "data permissions revision", "dependency", "dimension", "field",
    "field values", "login history", "metric", "metric important field",
    "moderation review", "permissions", "permissions group",
    "permissions group membership", "permissions revision",
    "pulse", "pulse card", "pulse channel", "pulse channel recipient",
    "query", "query cache", "query execution", "recent views",
    "report card", "report dashboard", "report dashboard card",
    "revision", "segment", "send pulse", "session", "setting",
    "table", "timeline", "timeline event", "user", "view log",
    # Orquestador (CrewAI / LangChain / etc.)
    "workspace", "v task runs", "v tasks", "v users", "v view log",
    # Quartz scheduler (interno de Metabase)
    "qrtz",
    # Metabot / IA interna de Metabase
    "metabot",
    # Tablas internas de Metabase detectadas en segunda pasada
    "cloud migration", "comment", "connection impersonations",
    "content translation", "core session", "core user",
    "dashboardcard series", "data edit undo chain", "data permissions",
    "db router", "document", "glossary",
    "http action", "implicit action", "label", "measure",
    "metabase cluster lock", "metabase database", "metabase field",
    "metabase fieldvalues", "metabase table", "metabase field user settings",
    "model index", "native query snippet",
    "notification", "oauth", "parameter card", "persisted info",
    "python library", "remote sync", "sandboxes", "search index",
    "secret", "security advisory", "semantic search token tracking",
    "source replacement run", "support access grant log",
    "task history", "task run", "tenant",
    # Transform pipeline (orquestador interno)
    "transform",
    # Application permissions
    "application permissions",
]

# Tablas crudas del scraper → OCULTAR
CRUDAS = [
    "ventas", "ventas producto", "archivos procesados",
    "gastos", "comandas", "decomisos", "ingresos mercaderia",
    "ingresos_mercaderia", "ventas_producto",
    "dim fechas", "dim_fechas", "tiendas",
    "reglas clasificacion", "reglas_clasificacion",
    "productos beta",  # anti-fraude cruda
]

# Vistas intermedias V_ → OCULTAR (el usuario final solo ve Bi_)
VISTAS_INTERMEDIAS_PREFIJOS = ["v_", "v ventas", "v gastos", "v kpis"]

# Renombres para vistas Bi_ → nombres amigables para management
BI_RENAMES = {
    "bi anomalias operativas":  "Alertas de Anomalías Operativas",
    "bi gastos clasificados":   "Gastos por Categoría",
    "bi kpis diarios":          "KPIs Diarios por Sucursal",
    "bi store scoring":         "Ranking de Sucursales",
    "bi ventas enriquecidas":   "Ventas con Detalle Completo",
    # Variantes con guión bajo (por si aparecen así)
    "bi_anomalias_operativas":  "Alertas de Anomalías Operativas",
    "bi_gastos_clasificados":   "Gastos por Categoría",
    "bi_kpis_diarios":          "KPIs Diarios por Sucursal",
    "bi_store_scoring":         "Ranking de Sucursales",
    "bi_ventas_enriquecidas":   "Ventas con Detalle Completo",
}


# ---------------------------------------------------------------------------
# HTTP client (urllib only — requests hangs en macOS por TCC)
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
            body_txt = e.read().decode(errors="replace")[:400]
            log.error("%s %s → HTTP %d: %s", method, path, e.code, body_txt)
            return {"__error__": e.code}

    def login(self):
        resp = self._req("POST", "/api/session", {"username": MB_USER, "password": MB_PASS})
        self._token = resp["id"]
        log.info("Auth OK (token: %s…)", self._token[:8])

    def get(self, path: str):
        return self._req("GET", path)

    def put(self, path: str, body: dict):
        return self._req("PUT", path, body)

    def post(self, path: str, body=None):
        return self._req("POST", path, body)


# ---------------------------------------------------------------------------
# Lógica de clasificación
# ---------------------------------------------------------------------------

def clasificar(nombre: str) -> str:
    """
    Devuelve: 'sistema', 'cruda', 'bi_oro', 'vista_intermedia', 'desconocida'
    """
    n = nombre.lower().strip()
    n_sin_guion = n.replace("_", " ")

    # BI_ → oro
    if n.startswith("bi_") or n.startswith("bi "):
        return "bi_oro"

    # Vistas intermedias V_
    for prefijo in VISTAS_INTERMEDIAS_PREFIJOS:
        if n.startswith(prefijo) or n_sin_guion.startswith(prefijo):
            return "vista_intermedia"

    # Sistema / orquestador
    for kw in SISTEMA_KEYWORDS:
        if n == kw or n_sin_guion == kw or n.startswith(kw) or n_sin_guion.startswith(kw):
            return "sistema"

    # Crudas
    for kw in CRUDAS:
        if n == kw or n_sin_guion == kw:
            return "cruda"

    return "desconocida"


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    mb = MB(MB_URL)
    mb.login()

    # 1. Obtener todas las tablas de la base de datos
    log.info("Obteniendo tablas de DB id=%d…", DB_ID)
    meta = mb.get(f"/api/database/{DB_ID}/metadata")
    tables = meta.get("tables", [])
    log.info("Total tablas encontradas: %d", len(tables))

    stats = {"sistema": 0, "cruda": 0, "bi_oro": 0, "vista_intermedia": 0, "desconocida": 0}

    for tbl in tables:
        tid  = tbl["id"]
        name = tbl.get("display_name") or tbl.get("name", "")
        original_name = tbl.get("name", "")  # nombre real en DB
        cat  = clasificar(original_name)
        stats[cat] += 1

        if cat in ("sistema", "cruda", "vista_intermedia"):
            result = mb.put(f"/api/table/{tid}", {"visibility_type": "hidden"})
            if "__error__" not in result:
                log.info("  OCULTO  [%s] %s (id=%d)", cat.upper(), name, tid)
            else:
                log.warning("  ERROR ocultando %s (id=%d)", name, tid)

        elif cat == "bi_oro":
            key = original_name.lower().strip()
            key_sin_guion = key.replace("_", " ")
            nuevo_nombre = BI_RENAMES.get(key) or BI_RENAMES.get(key_sin_guion)

            payload: dict = {"visibility_type": None}  # None = visible
            if nuevo_nombre:
                payload["display_name"] = nuevo_nombre

            result = mb.put(f"/api/table/{tid}", payload)
            if "__error__" not in result:
                label = f"→ '{nuevo_nombre}'" if nuevo_nombre else "(sin renombrar)"
                log.info("  VISIBLE [BI_ORO] %s %s (id=%d)", name, label, tid)
            else:
                log.warning("  ERROR configurando %s (id=%d)", name, tid)

        else:
            log.info("  SKIP    [DESCONOCIDA] %s (id=%d) — revisar manualmente", name, tid)

    # 2. Forzar sync del schema
    log.info("Forzando sincronización del schema DB id=%d…", DB_ID)
    sync = mb.post(f"/api/database/{DB_ID}/sync_schema")
    log.info("Sync iniciado: %s", sync)

    # 3. Resumen
    print("\n" + "="*60)
    print("RESUMEN DE LIMPIEZA")
    print("="*60)
    print(f"  Ocultadas (sistema):           {stats['sistema']}")
    print(f"  Ocultadas (crudas):            {stats['cruda']}")
    print(f"  Ocultadas (vistas V_):         {stats['vista_intermedia']}")
    print(f"  Visibles y renombradas (Bi_):  {stats['bi_oro']}")
    print(f"  Sin clasificar (revisar):      {stats['desconocida']}")
    print("="*60)
    print("Sync de schema solicitado. Refresca Metabase en ~30s.")


if __name__ == "__main__":
    main()
