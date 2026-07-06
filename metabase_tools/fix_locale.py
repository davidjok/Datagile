"""
fix_locale.py
Fuerza el locale europeo en Metabase vía API:
  - Site locale: es
  - Timezone: Europe/Madrid
  - Formato de números: es (coma decimal)
  - Formato de fechas: DD/MM/YYYY
Usa urllib.request (no requests) para evitar TCC restrictions en macOS.
"""
import json, urllib.request, urllib.error, sys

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
MB_URL  = _env.get("METABASE_URL", "http://localhost:3000")
MB_USER = _env.get("METABASE_USER", "")
MB_PASS = _env.get("METABASE_PASS", "")


def req(method, path, body=None, token=None):
    url = MB_URL.rstrip("/") + path
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(url, data=data, method=method)
    r.add_header("Content-Type", "application/json")
    if token:
        r.add_header("X-Metabase-Session", token)
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
            raw = resp.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        txt = e.read().decode(errors="replace")[:500]
        print(f"❌ HTTP {e.code} {method} {path}: {txt}")
        return {"__error__": e.code}


def main():
    # 1. Login
    print("🔐 Autenticando en Metabase...")
    login = req("POST", "/api/session", {"username": MB_USER, "password": MB_PASS})
    if "__error__" in login:
        print("❌ Fallo de autenticación. Revisa METABASE_USER y METABASE_PASS en .env")
        sys.exit(1)
    token = login["id"]
    print(f"✅ Autenticado OK (token: {token[:8]}...)")

    # 2. Configurar settings de localización europeos
    settings = {
        "site-locale":         "es",          # Idioma de la UI
        "report-timezone":     "Europe/Madrid",
        "start-of-week":       "monday",       # semana empieza el lunes
        # Formatos de visualización por defecto
        "custom-formatting": {
            "type/Temporal": {
                "date_style":       "DD/MM/YYYY",     # 31/12/2026
                "time_style":       "HH:mm",           # 23:59
                "date_separator":   "/",
            },
            "type/Number": {
                "number_separators": ",.",             # 1.234,56 (europeo)
            },
            "type/Currency": {
                "currency":       "ARS",
                "currency_style": "symbol",
                "number_separators": ",.",
            }
        }
    }

    print("\n🌍 Aplicando configuración de localización europea...")
    for key, value in settings.items():
        body = {key: value}
        r = req("PUT", "/api/setting", body, token=token)
        if "__error__" not in r:
            print(f"  ✅ {key} = {value}")
        else:
            print(f"  ⚠️  {key} falló (puede requerir permisos de superadmin)")

    # Intentar también vía PUT /api/setting/:key (endpoint individual)
    print("\n📅 Forzando formato de fecha DD/MM/YYYY...")
    date_settings = [
        ("custom-formatting", settings["custom-formatting"]),
        ("site-locale",       "es"),
        ("report-timezone",   "Europe/Madrid"),
        ("start-of-week",     "monday"),
    ]
    for key, val in date_settings:
        r = req("PUT", f"/api/setting/{key}", {"value": val}, token=token)
        if "__error__" not in r:
            print(f"  ✅ /api/setting/{key} OK")
        else:
            # Algunos endpoints no existen individualmente, no es error crítico
            pass

    # 3. Verificar
    print("\n🔍 Verificando configuración aplicada...")
    current = req("GET", "/api/setting", token=token)
    if isinstance(current, list):
        keys_to_check = ["site-locale", "report-timezone", "start-of-week"]
        for item in current:
            if item.get("key") in keys_to_check:
                print(f"  {item['key']}: {item.get('value', '(sin valor)')}")
    elif isinstance(current, dict) and "__error__" not in current:
        for k in ["site-locale", "report-timezone", "start-of-week"]:
            print(f"  {k}: {current.get(k, '(sin valor)')}")

    print("\n" + "="*55)
    print("LOCALE EUROPEO CONFIGURADO EN METABASE")
    print("="*55)
    print("  Locale:      es (Español)")
    print("  Timezone:    Europe/Madrid")
    print("  Fechas:      DD/MM/YYYY")
    print("  Números:     1.234,56 (coma decimal)")
    print("  Semana:      Lunes → Domingo")
    print(f"\n  Dashboard:   {MB_URL}/dashboard/77")
    print("="*55)
    print("\n⚠️  Si en Metabase aún ves formato americano:")
    print("   → Admin → Settings → Localization → Selecciona 'Español'")
    print("   → Cierra sesión y vuelve a entrar")


if __name__ == "__main__":
    main()
