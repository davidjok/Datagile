"""
metabase_db_manager.py
Audita, limpia y corrige conexiones de base de datos en Metabase vía API REST.
No se conecta a motores SQL directamente — solo HTTP.
"""

import os
import sys
import logging
import requests
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("metabase_db_manager")

MB_URL  = os.getenv("METABASE_URL",  "http://localhost:3000")
MB_USER = os.getenv("METABASE_USER", "david@datalive.com")
MB_PASS = os.getenv("METABASE_PASS", "DatalivePassword2026!")

# Motores considerados "basura" o de prueba
JUNK_ENGINES = {"h2"}
# Nombres de DBs que se eliminan siempre, independiente del engine
JUNK_NAMES   = {"sample database", "sample_database"}
# Nombre de la DB de producción que debe conservarse
PROD_NAME    = "Datalive"


# ─── Auth ────────────────────────────────────────────────────────────────────

def get_session_token() -> str:
    log.info("Autenticando en %s ...", MB_URL)
    resp = requests.post(
        f"{MB_URL}/api/session",
        json={"username": MB_USER, "password": MB_PASS},
        timeout=15,
    )
    if not resp.ok:
        log.error("Login fallido: %s — %s", resp.status_code, resp.text)
        sys.exit(1)
    token = resp.json()["id"]
    log.info("Login exitoso. Token obtenido.")
    return token


# ─── API helpers ─────────────────────────────────────────────────────────────

def headers(token: str) -> dict:
    return {"X-Metabase-Session": token, "Content-Type": "application/json"}


def list_databases(token: str) -> list[dict]:
    resp = requests.get(f"{MB_URL}/api/database", headers=headers(token), timeout=15)
    if not resp.ok:
        log.error("GET /api/database falló: %s — %s", resp.status_code, resp.text)
        sys.exit(1)
    data = resp.json()
    return data["data"] if isinstance(data, dict) and "data" in data else data


def delete_database(token: str, db_id: int, name: str) -> bool:
    log.info("Eliminando DB id=%s (%s) ...", db_id, name)
    resp = requests.delete(
        f"{MB_URL}/api/database/{db_id}",
        headers=headers(token),
        timeout=15,
    )
    if resp.ok:
        log.info("✅  DB id=%s eliminada.", db_id)
        return True
    log.error("❌  No se pudo eliminar id=%s: %s — %s", db_id, resp.status_code, resp.text)
    return False


def update_database(token: str, db_id: int, payload: dict) -> bool:
    log.info("Actualizando DB id=%s ...", db_id)
    resp = requests.put(
        f"{MB_URL}/api/database/{db_id}",
        headers=headers(token),
        json=payload,
        timeout=15,
    )
    if resp.ok:
        log.info("✅  DB id=%s actualizada.", db_id)
        return True
    log.error("❌  No se pudo actualizar id=%s: %s — %s", db_id, resp.status_code, resp.text)
    return False


def sync_database(token: str, db_id: int):
    """Dispara un resync de esquema para que Metabase refresque los metadatos."""
    requests.post(
        f"{MB_URL}/api/database/{db_id}/sync_schema",
        headers=headers(token),
        timeout=15,
    )


# ─── Análisis ────────────────────────────────────────────────────────────────

def classify(db: dict) -> str:
    name   = db.get("name", "").strip()
    engine = db.get("engine", "").lower()
    if name.lower() in JUNK_NAMES or engine in JUNK_ENGINES:
        return "ELIMINAR"
    if name == PROD_NAME:
        return "MANTENER"
    # Cualquier otra DB desconocida se marca para revisión manual
    return "REVISAR"


def print_audit_table(databases: list[dict], actions: list[str]):
    col_w = [6, 32, 14, 10]
    sep   = "+" + "+".join("-" * (w + 2) for w in col_w) + "+"
    def row(*vals):
        return "| " + " | ".join(str(v).ljust(w) for v, w in zip(vals, col_w)) + " |"

    print()
    print(sep)
    print(row("ID", "Nombre", "Engine", "Acción"))
    print(sep)
    for db, action in zip(databases, actions):
        marker = ""
        if action == "ELIMINAR":
            marker = " 🗑"
        elif action == "MANTENER":
            marker = " ✅"
        elif action == "REVISAR":
            marker = " ⚠️"
        print(row(db["id"], db["name"][:30], db.get("engine", "?")[:12], action + marker))
    print(sep)
    print()


# ─── Main ────────────────────────────────────────────────────────────────────

def main():
    token     = get_session_token()
    databases = list_databases(token)
    actions   = [classify(db) for db in databases]

    log.info("Se encontraron %d conexiones de base de datos.", len(databases))
    print_audit_table(databases, actions)

    to_delete = [db for db, a in zip(databases, actions) if a == "ELIMINAR"]
    to_review = [db for db, a in zip(databases, actions) if a == "REVISAR"]

    if to_review:
        print("⚠️  Las siguientes DBs requieren revisión manual (no se tocarán):")
        for db in to_review:
            print(f"   id={db['id']} | {db['name']} | engine={db.get('engine','?')}")
        print()

    if not to_delete:
        print("✅  No hay bases de datos para eliminar. Nada que hacer.")
        return

    print(f"Se eliminarán {len(to_delete)} base(s) de datos:")
    for db in to_delete:
        print(f"   id={db['id']} | {db['name']} | engine={db.get('engine','?')}")
    print()

    confirmar = input("¿Confirmas la eliminación? Escribe 'SI' para continuar: ").strip()
    if confirmar.upper() != "SI":
        print("Operación cancelada. No se realizó ningún cambio.")
        return

    # ── Fase DELETE ──────────────────────────────────────────────────────────
    ok = 0
    for db in to_delete:
        if delete_database(token, db["id"], db["name"]):
            ok += 1

    print(f"\n✅  {ok}/{len(to_delete)} bases de datos eliminadas correctamente.")

    # ── Fase PUT (corrección de Datalive si el usuario la solicita) ──────────
    prod_db = next((db for db in databases if db["name"] == PROD_NAME), None)
    if not prod_db:
        log.warning("No se encontró la DB '%s'. Nada que actualizar.", PROD_NAME)
        return

    print(f"\n🔧  ¿Deseas actualizar la conexión de '{PROD_NAME}' (id={prod_db['id']})? [s/N] ", end="")
    if input().strip().lower() != "s":
        print("Sin cambios en la DB de producción.")
        return

    print("\nIngresa los nuevos detalles de conexión (Enter para mantener el valor actual):")

    current = prod_db.get("details", {})

    def ask(label: str, key: str, default=None) -> str:
        cur = current.get(key, default or "")
        val = input(f"  {label} [{cur}]: ").strip()
        return val if val else str(cur)

    engine = input(f"  Engine [sqlite/postgres] [{prod_db.get('engine','sqlite')}]: ").strip() or prod_db.get("engine", "sqlite")

    if engine == "sqlite":
        db_path = ask("Ruta del archivo SQLite", "db")
        new_details = {"db": db_path}
    else:
        new_details = {
            "host":     ask("Host",     "host",     "localhost"),
            "port":     int(ask("Port", "port",     "5432")),
            "dbname":   ask("DB name",  "dbname",   "datalive"),
            "user":     ask("User",     "user",     "postgres"),
            "password": ask("Password", "password", ""),
            "ssl":      False,
        }

    payload = {
        "name":            PROD_NAME,
        "engine":          engine,
        "details":         new_details,
        "auto_run_queries": True,
        "is_full_sync":    True,
    }

    if update_database(token, prod_db["id"], payload):
        sync_database(token, prod_db["id"])
        log.info("Resync de esquema disparado para id=%s.", prod_db["id"])


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nInterrumpido por el usuario.")
