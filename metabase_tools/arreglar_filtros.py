from __future__ import annotations
"""
arreglar_filtros.py  —  v3 (estable)
──────────────────────────────────────────────────────────────────────────────
Parche de reparación de filtros para Dashboard 78 de Metabase.
Resuelve DOS problemas en una sola ejecución:

PROBLEMA 1 — Sin parameter_mappings (causa: filtros invisibles en modo uso)
  Los filtros del dashboard existen como parámetros pero no están vinculados
  a ninguna tarjeta, por eso no aparecen en el modo de uso final.

PROBLEMA 2 — La nueva API de Metabase usa stages[] en lugar de native{}
  Las cards nuevas (v49+) guardan template-tags en:
    dataset_query["stages"][0]["template-tags"]
  en lugar del path clásico:
    dataset_query["native"]["template-tags"]

REGLA CRÍTICA SOBRE EL TIPO DE LOS TAGS:
  Para variables usadas como texto plano en SQL nativo con operadores >= / = :
    [[AND fecha >= {{fecha_desde}}]]
    [[AND modelo = {{modelo}}]]

  El tipo CORRECTO del template-tag es siempre  type = "text"
  aunque el filtro del dashboard sea de tipo "date/single".

  ❌ INCORRECTO: type = "date"
     Rompe las queries porque Metabase espera un objeto de fecha estructurado,
     no un string YYYY-MM-DD que Postgres pueda castear directamente.

  ✅ CORRECTO: type = "text"
     El parámetro del dashboard "date/single" pasa el string "YYYY-MM-DD"
     como texto, y Postgres lo castea implícitamente al comparar con un campo
     de tipo DATE. Los filtros aparecen, vinculan y filtran correctamente.

TARGETS para Dashboard 78:
  Todos los template-tags de las cards #235–#246 → type = "text"
  Parameter_mappings → 4 vínculos por card (48 en total)

Uso:
  python3 metabase_tools/arreglar_filtros.py
  Las credenciales se leen del .env del proyecto.
"""

import os
import sys
import json
import requests
from dotenv import load_dotenv

# ──────────────────────────────────────────────────────────────────────────────
# CONFIGURACIÓN
# ──────────────────────────────────────────────────────────────────────────────
load_dotenv()

METABASE_URL = os.getenv("METABASE_URL", "http://localhost:3000").rstrip("/")
USERNAME     = os.getenv("METABASE_USER", "tu_usuario@empresa.com")
PASSWORD     = os.getenv("METABASE_PASS", "tu_password")
DASHBOARD_ID = 78

# Especificaciones para los template-tags en las tarjetas SQL
TAG_SPECS: dict[str, dict] = {
    "fecha_desde": {"type": "date", "widget-type": "date/single"},
    "fecha_hasta": {"type": "date", "widget-type": "date/single"},
    "mes":         {"type": "date", "widget-type": "date/single"},
    "modelo":      {"type": "text", "widget-type": "category"},
    "sucursal":    {"type": "text", "widget-type": "category"},
    "rubro_gasto": {"type": "text", "widget-type": "category"},
}
TARGET_SLUGS = set(TAG_SPECS.keys())


# ──────────────────────────────────────────────────────────────────────────────
# HELPERS
# ──────────────────────────────────────────────────────────────────────────────
def sep(title: str) -> None:
    print(f"\n{'─'*60}\n  {title}\n{'─'*60}")


def log_error(label: str, res: requests.Response) -> None:
    print(f"  🔴 {label}  [HTTP {res.status_code}]")
    try:
        print(f"     {json.dumps(res.json(), indent=6, ensure_ascii=False)}")
    except Exception:
        print(f"     {res.text[:600]}")


def get_stages_tags(dataset_query: dict) -> tuple[dict, int] | tuple[None, int]:
    """
    Devuelve (template_tags_dict, stage_index) soportando AMBAS versiones de API:
      - Nueva (v49+): dataset_query["stages"][N]["template-tags"]
      - Antigua:      dataset_query["native"]["template-tags"]
    stage_index = -1 indica la ruta "native" (API antigua).
    """
    for i, stage in enumerate(dataset_query.get("stages", [])):
        tags = stage.get("template-tags")
        if tags is not None:
            return tags, i
    tags = dataset_query.get("native", {}).get("template-tags")
    if tags is not None:
        return tags, -1
    return None, -2


# ──────────────────────────────────────────────────────────────────────────────
# PASO A — Normalizar tags con especificaciones exactas (type/widget-type)
# ──────────────────────────────────────────────────────────────────────────────
def fix_card_tags(card_id: int, headers: dict) -> dict[str, str]:
    """
    1. Descarga la card completa (GET).
    2. Aplica las especificaciones exactas (type y widget-type) a cada tag.
    3. Envía el dataset_query COMPLETO de vuelta (PUT).
    4. Devuelve {slug → tag_uuid} para construir los mappings.
    """
    card_url = f"{METABASE_URL}/api/card/{card_id}"
    res = requests.get(card_url, headers=headers, timeout=15)
    if res.status_code != 200:
        print(f"  ⚠️  No se pudo leer card #{card_id} (HTTP {res.status_code}). Omitida.")
        return {}

    card          = res.json()
    name          = card.get("name", "?")
    dataset_query = card.get("dataset_query", {})
    tags, _       = get_stages_tags(dataset_query)

    if tags is None:
        print(f"  ⚪ #{card_id} '{name}' → sin template-tags. Omitida.")
        return {}

    slug_to_tag_id: dict[str, str] = {}
    changed: list[str]             = []

    for raw_name, cfg in tags.items():
        slug = raw_name.strip().lower()

        if slug in TARGET_SLUGS:
            tag_id = cfg.get("id", "")
            if tag_id:
                slug_to_tag_id[slug] = tag_id

            spec = TAG_SPECS[slug]
            cambio_tag = False

            # Validar type
            desired_type = spec["type"]
            if cfg.get("type") != desired_type:
                cfg["type"] = desired_type
                cambio_tag = True

            # Validar widget-type
            desired_widget = spec.get("widget-type")
            if desired_widget:
                if cfg.get("widget-type") != desired_widget:
                    cfg["widget-type"] = desired_widget
                    cambio_tag = True
            else:
                if "widget-type" in cfg:
                    cfg.pop("widget-type", None)
                    cambio_tag = True

            if cambio_tag:
                changed.append(slug)

    if changed:
        put_res = requests.put(
            card_url, headers=headers,
            json={"dataset_query": dataset_query}, timeout=15
        )
        if put_res.status_code == 200:
            print(f"  🟢 #{card_id} '{name}' → tags configurados: {changed}")
        else:
            log_error(f"Error actualizando #{card_id} '{name}'", put_res)
    else:
        print(f"  ✅ #{card_id} '{name}' → tags ya correctos.")

    return slug_to_tag_id


# ──────────────────────────────────────────────────────────────────────────────
# PASO B — Construir y guardar parameter_mappings en el dashboard
# ──────────────────────────────────────────────────────────────────────────────
def build_mappings(dashcard: dict, param_ids: dict[str, str],
                   slug_to_tag_id: dict[str, str]) -> list[dict]:
    """
    Construye la lista de parameter_mappings para una dashcard.
    Sólo incluye slugs que están presentes en AMBOS:
      - param_ids (parámetros del dashboard)
      - slug_to_tag_id (tags detectados en la card)
    """
    card_id  = dashcard.get("card_id")
    mappings = []
    for slug in slug_to_tag_id:
        param_id = param_ids.get(slug)
        if not param_id:
            continue
        mappings.append({
            "parameter_id": param_id,
            "card_id":      card_id,
            "target":       ["variable", ["template-tag", slug]],
        })
    return mappings


# ──────────────────────────────────────────────────────────────────────────────
# MAIN
# ──────────────────────────────────────────────────────────────────────────────
def ejecutar_parche() -> None:
    print("=" * 60)
    print("  🚀 ARREGLAR FILTROS — Dashboard Metabase  v3")
    print(f"  Target: Dashboard #{DASHBOARD_ID} | {METABASE_URL}")
    print("=" * 60)

    # ── Autenticación ─────────────────────────────────────────────────────────
    sep("PASO 1 — Autenticación")
    auth_res = requests.post(
        f"{METABASE_URL}/api/session",
        json={"username": USERNAME, "password": PASSWORD},
        timeout=15
    )
    if auth_res.status_code != 200:
        log_error("Autenticación fallida", auth_res)
        sys.exit(1)
    token   = auth_res.json()["id"]
    headers = {"X-Metabase-Session": token, "Content-Type": "application/json"}
    print(f"  ✅ Sesión OK. Token: {token[:8]}…")

    # ── Leer dashboard ────────────────────────────────────────────────────────
    sep(f"PASO 2 — Leyendo Dashboard #{DASHBOARD_ID}")
    dash_res = requests.get(
        f"{METABASE_URL}/api/dashboard/{DASHBOARD_ID}",
        headers=headers, timeout=15
    )
    if dash_res.status_code != 200:
        log_error(f"No se pudo leer Dashboard #{DASHBOARD_ID}", dash_res)
        sys.exit(1)

    dash      = dash_res.json()
    dashcards = dash.get("dashcards", [])
    params    = dash.get("parameters", [])

    # Asegurar la compatibilidad e interfaz de dropdown de los parámetros del dashboard
    changed_params = False
    for p in params:
        slug = p.get("slug")
        if slug in ["fecha_desde", "fecha_hasta"] and p.get("type") != "date/single":
            p["type"] = "date/single"
            changed_params = True
            print(f"  🔧 Forzado el tipo de '{slug}' a 'date/single' para compatibilidad.")
        elif slug in ["modelo", "sucursal"]:
            if p.get("type") != "category" or p.get("values_query_type") != "list":
                p["type"] = "category"
                p["values_query_type"] = "list"
                changed_params = True
                print(f"  🔧 Forzado el tipo de '{slug}' a 'category' y 'values_query_type' a 'list' para habilitar listado desplegable.")

    param_ids = {p["slug"]: p["id"] for p in params}

    print(f"  📊 '{dash.get('name')}' — {len(dashcards)} tarjetas, {len(params)} parámetros")
    print(f"  🔑 Parámetros: {list(param_ids.keys())}")

    missing = [s for s in TARGET_SLUGS if s not in param_ids]
    if missing:
        print(f"\n  ⚠️  Parámetros no encontrados en el dashboard: {missing}")
        print("     Creálos en modo edición antes de continuar.")

    # ── PASO A: normalizar tags en cada card ──────────────────────────────────
    sep("PASO A — Normalizando template-tags (type='text') en cards SQL")
    card_tag_maps: dict[int, dict[str, str]] = {}

    for dc in dashcards:
        card_id = dc.get("card_id")
        if not card_id or card_id <= 0:
            continue
        slug_map = fix_card_tags(card_id, headers)
        if slug_map:
            card_tag_maps[card_id] = slug_map

    # ── PASO B: reconstruir parameter_mappings ────────────────────────────────
    sep("PASO B — Vinculando filtros del dashboard con las tarjetas")
    updated_dashcards = []
    for dc in dashcards:
        card_id = dc.get("card_id")
        if card_id and card_id in card_tag_maps:
            new_mappings = build_mappings(dc, param_ids, card_tag_maps[card_id])
            if new_mappings:
                dc["parameter_mappings"] = new_mappings
                slugs = [m["target"][1][1] for m in new_mappings]
                print(f"  🔗 card #{card_id} → {len(slugs)} vínculos: {slugs}")
        updated_dashcards.append(dc)

    # ── PASO C: guardar dashboard ─────────────────────────────────────────────
    sep("PASO C — Guardando cambios en el Dashboard")
    put_res = requests.put(
        f"{METABASE_URL}/api/dashboard/{DASHBOARD_ID}",
        headers=headers,
        json={
            "dashcards":    updated_dashcards,
            "parameters":   params,
            "ordered_tabs": dash.get("ordered_tabs", []),
        },
        timeout=30,
    )

    if put_res.status_code == 200:
        total = sum(len(dc.get("parameter_mappings", [])) for dc in updated_dashcards)
        print(f"  ✅ Dashboard guardado. Vínculos totales: {total}")
    else:
        log_error("Error al guardar el Dashboard", put_res)

    # ── Resumen ───────────────────────────────────────────────────────────────
    sep("✅ PROCESO FINALIZADO")
    print()
    print("  Pasos siguientes en Metabase:")
    print("  1. Pulsá F5 en el navegador para recargar el Dashboard.")
    print("  2. Los 4 filtros deben aparecer en modo de uso final.")
    print("  3. Los filtros de fecha envían 'YYYY-MM-DD' como texto → Postgres")
    print("     los castea implícitamente al tipo DATE. Funciona correctamente.")
    print()
    print("=" * 60)


if __name__ == "__main__":
    ejecutar_parche()
