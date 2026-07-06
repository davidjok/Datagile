"""
archive_all.py
Archiva (no borra) todos los dashboards y cards activos de Metabase.
Todo queda recuperable desde Metabase > Admin > Archivados.
"""

import json
import logging
import urllib.request
import urllib.error

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("archive_all")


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
            body_txt = e.read().decode(errors="replace")[:300]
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


def archive_dashboards(mb: MB) -> int:
    data = mb.get("/api/dashboard?f=all")
    # La API puede devolver lista directa o dict con 'data'
    items = data if isinstance(data, list) else data.get("data", [])
    count = 0
    for d in items:
        if d.get("archived"):
            continue
        did  = d["id"]
        name = d.get("name", f"id={did}")
        result = mb.put(f"/api/dashboard/{did}", {"archived": True})
        if "__error__" not in result:
            log.info("  ARCHIVADO [DASHBOARD] %s (id=%d)", name, did)
            count += 1
        else:
            log.warning("  ERROR archivando dashboard %s (id=%d)", name, did)
    return count


def archive_cards(mb: MB) -> int:
    data = mb.get("/api/card?f=all")
    items = data if isinstance(data, list) else data.get("data", [])
    count = 0
    for c in items:
        if c.get("archived"):
            continue
        cid  = c["id"]
        name = c.get("name", f"id={cid}")
        result = mb.put(f"/api/card/{cid}", {"archived": True})
        if "__error__" not in result:
            log.info("  ARCHIVADO [CARD] %s (id=%d)", name, cid)
            count += 1
        else:
            log.warning("  ERROR archivando card %s (id=%d)", name, cid)
    return count


def main():
    mb = MB(MB_URL)
    mb.login()

    print("\nArchivando dashboards…")
    n_dash = archive_dashboards(mb)

    print("\nArchivando cards…")
    n_cards = archive_cards(mb)

    print("\n" + "="*55)
    print("LIMPIEZA NUCLEAR COMPLETADA")
    print("="*55)
    print(f"  Dashboards archivados: {n_dash}")
    print(f"  Cards archivados:      {n_cards}")
    print("="*55)
    print("Nada fue borrado. Para recuperar cualquier item:")
    print("  Metabase → ... (menú) → Archivados")


if __name__ == "__main__":
    main()
