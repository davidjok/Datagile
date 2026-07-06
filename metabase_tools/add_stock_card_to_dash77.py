"""
add_stock_card_to_dash77.py

Appends a new native SQL card to Dashboard 77 ("1 - TDE — AuditFlow")
and maps the global dashboard filters (fecha_desde, fecha_hasta, sucursal)
to the card's template tags.

Usage:
    python3 metabase_tools/add_stock_card_to_dash77.py

Constraints:
    - Uses ONLY urllib.request (stdlib) — no `requests` (hangs on macOS TCC).
    - Preserves the `tabs` key from GET when doing PUT (avoids Metabase v0.60 bug
      where omitting `tabs` silently deletes all tabs → HTTP 500).
    - Idempotent: will add a duplicate if re-run, but card will just stack at bottom.
      Set a higher NEW_CARD_ID after creating the actual card.
"""

import json
import uuid
import logging
import urllib.request
import urllib.error

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("add_stock_card")


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

NEW_CARD_ID = 999  # ← Placeholder: replace with the real card ID after creation

DASHBOARD_ID = 77
SIZE_X = 12
SIZE_Y = 8


def _load_env(path=".env") -> dict:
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
# Minimal HTTP client (stdlib only — no requests)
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
        resp = self._req("POST", "/api/session", {"username": MB_USER, "password": MB_PASS})
        self._token = resp["id"]
        log.info("Auth OK (token: %s…)", self._token[:8])

    def get(self, path: str) -> dict:
        return self._req("GET", path)

    def put(self, path: str, body: dict) -> dict:
        return self._req("PUT", path, body)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def extract_template_tags(card: dict) -> dict:
    """Return the template-tags dict from a native SQL card (stages format)."""
    stages = card.get("dataset_query", {}).get("stages", [])
    if not stages:
        return {}
    return stages[0].get("template-tags", {})


def compute_max_row(dashcards: list[dict]) -> int:
    """Return the maximum `row + size_y` across all existing dashcards."""
    bottom = 0
    for dc in dashcards:
        r = dc.get("row", 0)
        sy = dc.get("size_y", 0)
        bottom = max(bottom, r + sy)
    return bottom


# Mapping from dashboard parameter slug → card template-tag name.
# The actual parameter *id*s come from the dashboard GET response.
PARAM_SLUG_TO_TAG = {
    "fecha_desde": "fecha_desde",
    "fecha_hasta": "fecha_hasta",
    "sucursal":    "sucursal",
}


def build_parameter_mappings(
    dash_params: list[dict],
    card_id: int,
    card_tags: dict,
) -> list[dict]:
    """Build parameter_mappings for the new dashcard.

    Matches dashboard parameters (by slug) to the card's template-tag names.
    Only produces mappings where the tag actually exists in the card.
    """
    param_by_slug = {p["slug"]: p["id"] for p in dash_params if p.get("slug") and p.get("id")}

    mappings = []
    for slug, tag_name in PARAM_SLUG_TO_TAG.items():
        if tag_name not in card_tags:
            log.warning("  Card %d has no template-tag '%s' — skipping mapping", card_id, tag_name)
            continue
        pid = param_by_slug.get(slug)
        if not pid:
            log.warning("  Dashboard has no parameter with slug '%s' — skipping", slug)
            continue
        mappings.append({
            "parameter_id": pid,
            "card_id":      card_id,
            "target":       ["variable", ["template-tag", tag_name]],
        })

    return mappings


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    log.info("=== add_stock_card_to_dash77.py ===")
    mb = MB(MB_URL)
    mb.login()

    card_id = NEW_CARD_ID

    # 1. Fetch the card to validate it exists and extract template tags
    log.info("Fetching card %d...", card_id)
    card = mb.get(f"/api/card/{card_id}")
    if "__error__" in card:
        log.error("Card %d not found (HTTP %s). Update NEW_CARD_ID.", card_id, card.get("__error__"))
        return

    card_name = card.get("name", f"Card {card_id}")
    card_tags = extract_template_tags(card)
    log.info("  Card [%d] %s — template tags: %s", card_id, card_name, sorted(card_tags.keys()))

    # 2. Fetch dashboard 77 (preserves tabs, params, dashcards)
    log.info("Fetching dashboard %d...", DASHBOARD_ID)
    dash = mb.get(f"/api/dashboard/{DASHBOARD_ID}")
    if "__error__" in dash:
        log.error("Dashboard %d not found", DASHBOARD_ID)
        return

    dash_name = dash.get("name", f"Dashboard {DASHBOARD_ID}")
    dash_params   = dash.get("parameters", [])
    dash_tabs     = dash.get("tabs")
    dashcards_raw = dash.get("dashcards", [])

    log.info("  Dashboard [%d] %s — %d params, %d tabs, %d dashcards",
             DASHBOARD_ID, dash_name, len(dash_params),
             len(dash_tabs) if dash_tabs else 0, len(dashcards_raw))

    # 3. Build the new dashcard
    bottom = compute_max_row(dashcards_raw)
    log.info("  Current bottom row: %d — placing new card at row %d", bottom, bottom)

    mappings = build_parameter_mappings(dash_params, card_id, card_tags)

    # Use a fresh negative ID to signal "new dashcard" to Metabase
    new_dashcard_id = -(abs(hash(f"stock-{card_id}-{uuid.uuid4()}")) % 10_000_000 + 1)

    new_dashcard = {
        "id":                   new_dashcard_id,
        "card_id":              card_id,
        "col":                  0,
        "row":                  bottom,
        "size_x":               SIZE_X,
        "size_y":               SIZE_Y,
        "parameter_mappings":   mappings,
        "visualization_settings": {},
    }

    log.info("  New dashcard id=%d, pos=(0,%d), size=(%d,%d), %d mappings",
             new_dashcard_id, bottom, SIZE_X, SIZE_Y, len(mappings))
    for m in mappings:
        log.info("    param %s → tag %s", m["parameter_id"], m["target"][1][1])

    # 4. Build the PUT payload — preserve EVERYTHING from original GET
    payload = {
        "name":        dash.get("name"),
        "description": dash.get("description"),
        "collection_id": dash.get("collection_id"),
        "parameters":  dash_params,
        "dashcards":   dashcards_raw + [new_dashcard],
    }
    if dash_tabs is not None:
        payload["tabs"] = dash_tabs

    # Optional safety: preserve archived status
    if dash.get("archived") is True:
        payload["archived"] = True

    log.info("Updating dashboard %d via PUT...", DASHBOARD_ID)
    resp = mb.put(f"/api/dashboard/{DASHBOARD_ID}", payload)
    if "__error__" in resp:
        log.error("  FAILED — HTTP %s: %s", resp["__error__"], resp.get("__body__", ""))
        return

    log.info("  Dashboard %d updated successfully!", DASHBOARD_ID)
    print(f"\n✅ Card [%d] «{card_name}» added to Dashboard {DASHBOARD_ID} «{dash_name}»" % card_id)
    print(f"   Position: row={bottom}, size=({SIZE_X}×{SIZE_Y})")
    print(f"   Parameter mappings: {[m['parameter_id'] for m in mappings]}")
    print(f"   URL: {MB_URL}/dashboard/{DASHBOARD_ID}")


if __name__ == "__main__":
    main()
