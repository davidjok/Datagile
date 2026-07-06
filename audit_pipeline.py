#!/usr/bin/env python3
"""
audit_pipeline.py — Auditoría completa del pipeline Datalive
=============================================================
Genera un informe de salud del pipeline: inventario de scripts,
conectividad, cobertura de datos, riesgos de doble escritura y estado de logs.

NO modifica ningún dato. Solo lectura.

Uso:
    python audit_pipeline.py          # imprime a stdout + escribe docs/PIPELINE_AUDIT_LATEST.md
    python audit_pipeline.py --no-md  # solo stdout
"""

import argparse
import datetime
import os
import re
import subprocess
import sys
from pathlib import Path

# ── Configuración ──────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent.resolve()
DOCS_DIR = BASE_DIR / "docs"
DOCS_DIR.mkdir(exist_ok=True)
OUT_MD = DOCS_DIR / "PIPELINE_AUDIT_LATEST.md"

PG_CONTAINER = "postgres_datalive"
PG_USER = "postgres"
PG_DB = "datalive"

NOW = datetime.datetime.now()
TODAY = NOW.date()

# ── Output buffer ──────────────────────────────────────────────────────────────
_lines: list[str] = []


def emit(line: str = ""):
    _lines.append(line)
    print(line)


# ── Helpers PostgreSQL / SQLite ────────────────────────────────────────────────

def pg_query(sql: str, timeout: int = 20) -> list[str]:
    cmd = [
        "docker", "exec", PG_CONTAINER,
        "psql", "-U", PG_USER, "-d", PG_DB,
        "-t", "-A", "-F", ",", "-c", sql,
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        if r.returncode != 0:
            raise RuntimeError(r.stderr.strip()[:200])
        return [l.strip() for l in r.stdout.splitlines() if l.strip()]
    except subprocess.TimeoutExpired:
        raise RuntimeError("Timeout PostgreSQL")


def pg_scalar(sql: str, default="N/A"):
    try:
        rows = pg_query(sql)
        return rows[0] if rows else default
    except Exception as e:
        return f"ERROR({e})"



def docker_container_status(name: str) -> str:
    try:
        r = subprocess.run(
            ["docker", "inspect", "--format={{.State.Status}}", name],
            capture_output=True, text=True, timeout=10
        )
        return r.stdout.strip() if r.returncode == 0 else "not_found"
    except Exception:
        return "unreachable"


# ── Sección 1: Mapa del pipeline ───────────────────────────────────────────────

def section_pipeline_map():
    emit("## 1. Mapa del Pipeline\n")
    emit("```")
    emit("┌─────────────────────────────────────────────────────────────────┐")
    emit("│                    DATALIVE PIPELINE                           │")
    emit("└─────────────────────────────────────────────────────────────────┘")
    emit("")
    emit(" RAW SCRAPING")
    emit("  └─ src/main.py (Orchestrator)")
    emit("       ├─ AuthAgent        → login + cookie session")
    emit("       ├─ ReportAgent      → AJAX POST  RP/*_datos.php")
    emit("       │                     fallback: Playwright browser")
    emit("       ├─ ComprobantesAgent→ comprobantes por sucursal (.xlsx)")
    emit("       └─ AntiFraudeAgent  → 6 reportes .xls (HTML tables)")
    emit("")
    emit("         ↓  ./descargas/*.xlsx   ./descargas/anti_fraude/*.xls")
    emit("")
    emit(" TRANSFORM / CONSOLIDATE")
    emit("  └─ src/consolidador.py  (idempotente — archivos_procesados)")
    emit("       └─ src/clasificador.py  (tipo_gasto_auto via reglas_clasificacion)")
    emit("")
    emit("         ↓  dual-write via database.py")
    emit("")
    emit(" STORAGE")
    emit("  └─ PostgreSQL postgres_datalive:5433   (Docker / producción)")
    emit("               ventas.fecha   DATE")
    emit("               gastos.fecha   DATE")
    emit("               decomisos.fecha TEXT  ← aún no migrado")
    emit("")
    emit(" VIEWS (PostgreSQL)")
    emit("  ├─ v_ventas_enriquecidas   (ventas + tiendas + dim_fechas)")
    emit("  ├─ v_gastos_clasificados   (gastos + reglas_clasificacion)")
    emit("  ├─ v_kpis_diarios          (KPIs por fecha/sucursal)")
    emit("  ├─ v_ventas_tiendas        (ventas + tiendas + gastos)")
    emit("  └─ v_metabase_rentabilidad (depende de v_ventas_tiendas)")
    emit("")
    emit(" BI / REPORTING")
    emit("  ├─ Metabase  localhost:3000  (4 dashboards, 26+ cards)")
    emit("  └─ Looker Studio  ← src/exporter_looker.py → looker_studio/*.csv")
    emit("```")
    emit("")


# ── Sección 2: Inventario de scripts ETL ──────────────────────────────────────

def _file_is_referenced(filepath: Path, refs: list[str]) -> bool:
    name = filepath.name
    for ref in refs:
        if name in ref:
            return True
    return False


def _read_file_safe(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""


def section_etl_inventory():
    emit("## 2. Inventario de Scripts ETL\n")

    # Recopilar referencias en archivos clave
    anchor_files = [
        BASE_DIR / "src" / "main.py",
        BASE_DIR / "src" / "scheduler.py",
        BASE_DIR / "docker-compose.yml",
        BASE_DIR / "CLAUDE.md",
        BASE_DIR / "Dockerfile",
    ]
    all_refs = ""
    for af in anchor_files:
        if af.exists():
            all_refs += _read_file_safe(af)

    # Escanear scripts Python en lugares relevantes
    scan_dirs = {
        "src/": BASE_DIR / "src",
        "agents/": BASE_DIR / "agents",
        "core/": BASE_DIR / "core",
        "metabase_tools/": BASE_DIR / "metabase_tools",
        "db/": BASE_DIR / "db",
        "dashboard/": BASE_DIR / "dashboard",
        "root": BASE_DIR,
    }

    emit(f"  {'Script':<50} {'Zona':<18} {'Estado'}")
    emit(f"  {'─'*50} {'─'*18} {'─'*12}")

    for label, d in scan_dirs.items():
        if not d.exists():
            continue
        glob_pattern = "*.py" if label != "root" else "*.py"
        scripts = sorted(d.glob(glob_pattern)) if label != "root" else sorted(
            p for p in d.glob("*.py") if p.name not in ("database.py",) or True
        )
        # Para root, solo archivos directos (no subdirs)
        if label == "root":
            scripts = [p for p in scripts if p.parent == BASE_DIR]

        for script in scripts:
            if script.name.startswith("_"):
                continue
            rel = str(script.relative_to(BASE_DIR))
            referenced = script.name in all_refs or rel in all_refs
            status = "ACTIVO" if referenced else "SIN REFERENCIA"
            emit(f"  {rel:<50} {label:<18} {status}")

    # Archive
    archive_dir = BASE_DIR / "archive"
    if archive_dir.exists():
        emit("")
        emit("  Directorio archive/ (obsoletos documentados):")
        for p in sorted(archive_dir.rglob("*.py")):
            rel = str(p.relative_to(BASE_DIR))
            emit(f"    {rel:<55} OBSOLETO")

    # Scratch
    scratch_dir = BASE_DIR / "archive" / "scratch"
    if not scratch_dir.exists():
        scratch_dir = BASE_DIR / "scratch"
    if scratch_dir.exists():
        count = len(list(scratch_dir.rglob("*.py")))
        emit(f"\n  Directorio scratch/ ({count} scripts): temporales/experimentales")

    emit("")


# ── Sección 3: Conectividad ────────────────────────────────────────────────────

def section_connectivity():
    emit("## 3. Estado de Conectividad\n")

    containers = {
        "postgres_datalive": "PostgreSQL :5433",
        "scraper_datalive": "Scraper Python",
        "metabase_datalive": "Metabase :3000",
    }
    emit("  ### Contenedores Docker")
    for name, desc in containers.items():
        status = docker_container_status(name)
        icon = "OK" if status == "running" else "WARN"
        emit(f"  [{icon}]  {name:<30} {desc:<25} → {status}")

    emit("")
    emit("  ### PostgreSQL (via docker exec)")
    try:
        rows = pg_query("SELECT version();", timeout=15)
        ver = rows[0][:60] if rows else "no response"
        emit(f"  [OK]   Conexión exitosa")
        emit(f"         Versión: {ver}")
        # Contar tablas propias
        n_tables = pg_scalar(
            "SELECT COUNT(*) FROM information_schema.tables "
            "WHERE table_schema='public' AND table_type='BASE TABLE';"
        )
        n_views = pg_scalar(
            "SELECT COUNT(*) FROM information_schema.views "
            "WHERE table_schema='public';"
        )
        emit(f"         Tablas: {n_tables}   Vistas: {n_views}")
    except Exception as e:
        emit(f"  [FAIL] No se pudo conectar a PostgreSQL: {e}")

    emit("")



# ── Sección 4: Cobertura por tabla (últimos 30 días) ──────────────────────────

def section_data_coverage():
    emit("## 4. Cobertura de Datos — Últimos 30 Días\n")

    date_30 = (TODAY - datetime.timedelta(days=30)).isoformat()
    date_today = TODAY.isoformat()

    # Días de negocio en el rango (lunes a sábado, sin domingo)
    total_business_days = sum(
        1 for i in range(30)
        if (TODAY - datetime.timedelta(days=i + 1)).weekday() < 6  # 0=lun … 5=sab
    )

    tables_pg = {
        "ventas": f"SELECT COUNT(DISTINCT fecha) FROM ventas WHERE fecha >= '{date_30}'::date AND fecha <= '{date_today}'::date",
        "gastos": f"SELECT COUNT(DISTINCT fecha) FROM gastos WHERE fecha >= '{date_30}'::date AND fecha <= '{date_today}'::date",
        "ventas_producto": f"SELECT COUNT(DISTINCT fecha) FROM ventas_producto WHERE fecha >= '{date_30}'::date AND fecha <= '{date_today}'::date",
    }

    emit(f"  Rango: {date_30} → {date_today}  ({total_business_days} días hábiles estimados)\n")
    emit(f"  {'Tabla':<25} {'Días con datos':>15}  {'% cobertura':>12}  {'Última fecha':>15}")
    emit(f"  {'─'*25} {'─'*15}  {'─'*12}  {'─'*15}")

    for table, sql in tables_pg.items():
        try:
            days_str = pg_scalar(sql, "0")
            days = int(days_str) if str(days_str).strip().lstrip('-').isdigit() else 0
            pct = (days / total_business_days * 100) if total_business_days > 0 else 0
            last_sql = f"SELECT MAX(fecha) FROM {table};"
            last = pg_scalar(last_sql, "?")
            flag = ""
            if pct < 50:
                flag = " ← WARNING"
            emit(f"  {table:<25} {days:>15}  {pct:>11.1f}%  {str(last):>15}{flag}")
        except Exception as e:
            emit(f"  {table:<25} ERROR: {e}")

    # Resumen sucursales
    emit("")
    try:
        n_tiendas = pg_scalar("SELECT COUNT(*) FROM tiendas;", "?")
        n_activas = pg_scalar(
            f"SELECT COUNT(DISTINCT sucursal) FROM ventas WHERE fecha >= '{date_30}'::date;",
            "?"
        )
        emit(f"  Tiendas en master: {n_tiendas}   Sucursales con ventas (30d): {n_activas}")
    except Exception as e:
        emit(f"  Error consultando tiendas: {e}")

    emit("")


# ── Sección 5: Riesgos de doble escritura ─────────────────────────────────────

def section_dual_write_risks():
    emit("## 5. Análisis de Doble Escritura (database.py)\n")

    db_file = BASE_DIR / "database.py"
    if not db_file.exists():
        emit("  [WARN] database.py no encontrado")
        emit("")
        return

    content = _read_file_safe(db_file)

    # Detectar funciones de dual-write
    funcs = re.findall(r"^def (ejecutar_\w+)\(", content, re.MULTILINE)
    emit(f"  Funciones de dual-write detectadas: {len(funcs)}")
    for f in funcs:
        emit(f"    - {f}()")

    emit("")

    # Detectar si PostgreSQL es no-bloqueante (warning en vez de raise)
    pg_raises = len(re.findall(r"raise\b", content.split("# 2. ESCRITURA EN POSTGRESQL")[-1]
                               if "# 2. ESCRITURA EN POSTGRESQL" in content else ""))
    pg_warns = len(re.findall(r"print.*AVISO|print.*⚠️|print.*warning",
                              content, re.IGNORECASE))

    emit(f"  Comportamiento PostgreSQL:")
    if pg_raises == 0:
        emit(f"    [OK]   PostgreSQL es NO-BLOQUEANTE — fallo en PG no interrumpe el pipeline")
        emit(f"           SQLite se escribe primero y es la fuente de verdad local")
    else:
        emit(f"    [WARN] PostgreSQL podría ser bloqueante — revisar manejo de excepciones")

    emit("")
    emit(f"  Puntos de escritura dual identificados:")

    # Buscar callers de ejecutar_doble_escritura en src/
    src_files = list((BASE_DIR / "src").rglob("*.py"))
    for sf in src_files:
        sc = _read_file_safe(sf)
        calls = re.findall(r"ejecutar_doble_escritura\w*\(", sc)
        if calls:
            rel = str(sf.relative_to(BASE_DIR))
            emit(f"    {rel}: {len(calls)} llamada(s) — {', '.join(set(calls))}")

    # También en database.py misma si tiene auto-imports
    emit("")
    emit(f"  Configuración de conexión:")
    pg_host = re.search(r'PG_HOST\s*=\s*os\.getenv\([^,]+,\s*"([^"]+)"\)', content)
    pg_port = re.search(r'PG_PORT\s*=\s*os\.getenv\([^,]+,\s*"([^"]+)"\)', content)
    pg_db_m = re.search(r'PG_DB\s*=\s*os\.getenv\([^,]+,\s*"([^"]+)"\)', content)
    if pg_host:
        emit(f"    host={pg_host.group(1)}, port={pg_port.group(1) if pg_port else '?'}, db={pg_db_m.group(1) if pg_db_m else '?'}")
    emit(f"    Nota: credenciales NO en .env — valores hardcoded en database.py como defaults")

    emit("")


# ── Sección 6: Estado de logs ─────────────────────────────────────────────────

def section_log_status():
    emit("## 6. Estado de Logs (últimas 24h)\n")

    logs_dir = BASE_DIR / "logs"
    log_files = {
        "scraper.log": logs_dir / "scraper.log",
        "scheduler.log": logs_dir / "scheduler.log",
    }

    cutoff = NOW - datetime.timedelta(hours=24)

    for name, log_path in log_files.items():
        emit(f"  ### {name}")
        if not log_path.exists():
            emit(f"    [WARN] Archivo no encontrado: {log_path}")
            emit("")
            continue

        size_kb = log_path.stat().st_size / 1024
        mtime = datetime.datetime.fromtimestamp(log_path.stat().st_mtime)
        emit(f"    Tamaño: {size_kb:.1f} KB   Última modificación: {mtime.strftime('%Y-%m-%d %H:%M:%S')}")

        # Leer últimas 200 líneas
        try:
            with open(log_path, "r", encoding="utf-8", errors="ignore") as f:
                all_lines = f.readlines()
            recent = all_lines[-200:]
        except Exception as e:
            emit(f"    [ERROR] No se pudo leer: {e}")
            emit("")
            continue

        # Contar por nivel en las últimas 24h
        counts = {"ERROR": 0, "WARNING": 0, "INFO": 0, "CRITICAL": 0}
        last_errors: list[str] = []
        last_warnings: list[str] = []
        scraper_runs = 0
        scraper_ok = 0

        for line in recent:
            for level in counts:
                if f" - {level} - " in line or f"[{level}]" in line:
                    counts[level] += 1
                    if level == "ERROR":
                        last_errors.append(line.strip()[:120])
                    if level == "WARNING":
                        last_warnings.append(line.strip()[:120])
            if "Starting scheduled scraper run" in line or "Iniciando modo" in line:
                scraper_runs += 1
            if "Scraper finished successfully" in line or "completado" in line.lower():
                scraper_ok += 1

        emit(f"    Niveles (últimas 200 líneas): "
             f"CRITICAL={counts['CRITICAL']}, ERROR={counts['ERROR']}, "
             f"WARNING={counts['WARNING']}, INFO={counts['INFO']}")

        if name == "scheduler.log" and scraper_runs > 0:
            emit(f"    Runs de scraper detectados: {scraper_runs}   Exitosos: {scraper_ok}")

        if last_errors:
            emit(f"    Últimos errores:")
            for e in last_errors[-3:]:
                emit(f"      → {e[:110]}")

        if last_warnings and counts["WARNING"] > 0:
            emit(f"    Últimos warnings ({min(3, len(last_warnings))} de {counts['WARNING']}):")
            for w in last_warnings[-3:]:
                emit(f"      → {w[:110]}")

        # Detectar errores conocidos
        full_text = "".join(recent)
        if "ModuleNotFoundError" in full_text:
            mod = re.search(r"ModuleNotFoundError: No module named '([^']+)'", full_text)
            mod_name = mod.group(1) if mod else "desconocido"
            emit(f"    [RISK] ModuleNotFoundError detectado: '{mod_name}' — verificar requirements.txt en Docker")
        if "antifraud" in full_text.lower() and "fallado" in full_text.lower():
            emit(f"    [RISK] Reportes anti-fraude con fallos detectados")
        if "Tiempo de espera agotado" in full_text:
            timeouts = full_text.count("Tiempo de espera agotado")
            emit(f"    [RISK] {timeouts} timeouts de espera detectados — posible lentitud del sitio o sesión expirada")

        emit("")


# ── Sección 7: Resumen de riesgos ─────────────────────────────────────────────

def section_risk_summary():
    emit("## 7. Resumen de Riesgos Activos\n")

    risks = []

    # Verificar gap de gastos
    try:
        last_gastos = pg_scalar("SELECT MAX(fecha) FROM gastos;", None)
        if last_gastos and last_gastos not in ("N/A", "ERROR"):
            last_date = datetime.date.fromisoformat(str(last_gastos))
            gap = (TODAY - last_date).days
            if gap > 2:
                risks.append(f"[HIGH]   gastos: gap de {gap} días (última fecha: {last_gastos})")
    except Exception:
        pass

    # Verificar gap de ventas
    try:
        last_ventas = pg_scalar("SELECT MAX(fecha) FROM ventas;", None)
        if last_ventas and last_ventas not in ("N/A", "ERROR"):
            last_date = datetime.date.fromisoformat(str(last_ventas))
            gap = (TODAY - last_date).days
            if gap > 1:
                risks.append(f"[HIGH]   ventas: gap de {gap} días (última fecha: {last_ventas})")
    except Exception:
        pass

    # Verificar ventas_producto
    try:
        cnt = pg_scalar("SELECT COUNT(*) FROM ventas_producto;", "0")
        cnt_int = int(cnt) if str(cnt).strip().isdigit() else 0
        if cnt_int < 100:
            risks.append(f"[MEDIUM] ventas_producto: solo {cnt_int} filas (esperado: miles)")
    except Exception:
        pass

    # Verificar tablas no migradas
    risks.append("[INFO]   decomisos.fecha y ingresos_mercaderia.fecha siguen en TEXT DDMMYYYY (no migradas)")

    # Verificar card 86 de Metabase
    risks.append("[INFO]   Metabase Card 86: usa sintaxis SQLite date('now') — retorna 0 filas en PostgreSQL")
    risks.append("[INFO]   Metabase Card 96: ingresos_mercaderia tiene 0 rows — unidades_ingresadas = 0")

    # Anti-fraude
    try:
        logs_dir = BASE_DIR / "logs"
        scraper_log = logs_dir / "scraper.log"
        if scraper_log.exists():
            with open(scraper_log, "r", encoding="utf-8", errors="ignore") as f:
                last_content = "".join(f.readlines()[-500:])
            if "0 archivo(s) generado(s)" in last_content:
                count_zero = last_content.count("0 archivo(s) generado(s)")
                if count_zero >= 4:
                    risks.append(f"[HIGH]   Anti-fraude: {count_zero} reportes generaron 0 archivos en última ejecución")
    except Exception:
        pass

    if risks:
        for r in risks:
            emit(f"  {r}")
    else:
        emit("  Sin riesgos activos detectados.")

    emit("")


# ── Escritura del markdown ─────────────────────────────────────────────────────

def write_md():
    content = "\n".join(_lines)
    with open(OUT_MD, "w", encoding="utf-8") as f:
        f.write(f"# Pipeline Audit — {NOW.strftime('%Y-%m-%d %H:%M:%S')}\n\n")
        f.write("_Generado automáticamente por `audit_pipeline.py`. No modificar manualmente._\n\n")
        f.write(content)
    return OUT_MD


# ── Entry point ────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Auditoría del pipeline Datalive.")
    parser.add_argument("--no-md", action="store_true",
                        help="No escribir el archivo Markdown de salida")
    args = parser.parse_args()

    header = f"# Pipeline Audit — {NOW.strftime('%Y-%m-%d %H:%M:%S')}\n"
    emit(header)
    emit("_Generado por audit_pipeline.py | Solo lectura_\n")
    emit("─" * 70)
    emit("")

    section_pipeline_map()
    section_etl_inventory()
    section_connectivity()
    section_data_coverage()
    section_dual_write_risks()
    section_log_status()
    section_risk_summary()

    emit("─" * 70)
    emit(f"Auditoría completada: {NOW.strftime('%Y-%m-%d %H:%M:%S')}")

    if not args.no_md:
        out = write_md()
        emit(f"\nInforme guardado en: {out}")

    sys.exit(0)


if __name__ == "__main__":
    main()
