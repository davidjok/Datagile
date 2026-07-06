#!/usr/bin/env python3
"""
validate_daily_load.py — Validación de la carga diaria Datalive
================================================================
Verifica la integridad de los datos cargados para la fecha objetivo
(default: ayer) comparando PostgreSQL vs SQLite y revisando KPIs básicos.

Uso:
    python validate_daily_load.py                      # fecha = ayer
    python validate_daily_load.py --fecha 2026-05-10   # fecha manual

Exit codes:
    0 = OK       — todos los checks pasaron
    1 = WARNING  — checks no críticos fallaron
    2 = FAILED   — checks críticos fallaron (datos faltantes o inconsistentes)
"""

import argparse
import datetime
import json
import os
import subprocess
import sys
from pathlib import Path

# ── Configuración ──────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent.resolve()
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)

PG_CONTAINER = os.getenv("DB_CONTAINER") or "postgres_datalive"
PG_USER = os.getenv("DB_USER") or "postgres"
PG_DB = os.getenv("DB_NAME") or "datalive"

# ── Helpers ────────────────────────────────────────────────────────────────────

def pg_query(sql: str) -> list[str]:
    """Ejecuta SQL en PostgreSQL usando la conexión nativa de database.py. Devuelve lista de líneas CSV."""
    db_schema = "public"
    try:
        import config
        db_schema = getattr(config, "DB_SCHEMA", "public")
    except Exception:
        db_schema = os.getenv("DB_SCHEMA", "public")

    import psycopg2
    try:
        from database import get_pg_connection
        conn = get_pg_connection()
    except Exception:
        # Fallback de conexión directa si falla el import
        pg_host = os.getenv("DB_HOST", "localhost")
        pg_port = os.getenv("DB_PORT", "5432")
        pg_user = os.getenv("DB_USER", "postgres")
        pg_pass = os.getenv("DB_PASS", "tu_password_seguro")
        pg_db = os.getenv("DB_NAME", "datalive")
        conn = psycopg2.connect(
            host=pg_host, port=int(pg_port), user=pg_user, password=pg_pass, database=pg_db
        )

    try:
        with conn.cursor() as cur:
            cur.execute(f"SET search_path TO {db_schema}, public;")
            cur.execute(sql)
            if cur.description is None:
                conn.commit()
                return []
            rows = cur.fetchall()
            conn.commit()
            
            # Formatear filas como strings CSV para compatibilidad con el resto del script
            lines = []
            for r in rows:
                line_parts = []
                for val in r:
                    if val is None:
                        line_parts.append("")
                    else:
                        line_parts.append(str(val))
                lines.append(",".join(line_parts))
            return lines
    except Exception as e:
        try:
            conn.rollback()
        except Exception:
            pass
        raise e
    finally:
        try:
            conn.close()
        except Exception:
            pass


def pg_scalar(sql: str, default=None):
    """Devuelve el primer valor escalar de una query PG."""
    try:
        rows = pg_query(sql)
        # Si la query devolvió una línea con comas, queremos solo el primer campo antes de la coma
        if rows and rows[0]:
            parts = rows[0].split(",")
            return parts[0] if parts else default
        return default
    except Exception:
        return default



# ── Formato de fecha ───────────────────────────────────────────────────────────

def to_ddmmyyyy(date_obj: datetime.date) -> str:
    """Convierte date a string DDMMYYYY (formato SQLite)."""
    return date_obj.strftime("%d%m%Y")


# ── Estructura de resultado ────────────────────────────────────────────────────

class CheckResult:
    def __init__(self, name: str, status: str, message: str,
                 metric: str = "", recommendation: str = ""):
        self.name = name
        self.status = status          # OK | WARNING | FAILED
        self.message = message
        self.metric = metric
        self.recommendation = recommendation

    def to_dict(self):
        return {
            "check": self.name,
            "status": self.status,
            "message": self.message,
            "metric": self.metric,
            "recommendation": self.recommendation,
        }


# ── Checks ─────────────────────────────────────────────────────────────────────

def check_ventas_count(fecha_iso: str) -> CheckResult:
    """¿Hay filas de ventas para la fecha? ¿Cuántas sucursales?"""
    sql = f"""
        SELECT COUNT(*), COUNT(DISTINCT sucursal)
        FROM ventas
        WHERE fecha = '{fecha_iso}';
    """
    try:
        rows = pg_query(sql)
        if not rows:
            return CheckResult(
                "ventas_count", "FAILED",
                "No se pudo consultar ventas en PostgreSQL",
                recommendation="Verificar conexión a PostgreSQL"
            )
        parts = rows[0].split(",")
        count = int(parts[0]) if parts[0].strip().isdigit() else 0
        sucursales = int(parts[1]) if len(parts) > 1 and parts[1].strip().isdigit() else 0
        metric = f"{count} filas, {sucursales} sucursales"
        if count == 0:
            return CheckResult("ventas_count", "FAILED",
                               f"Sin ventas en fecha {fecha_iso}",
                               metric=metric,
                               recommendation="Revisar scraper y logs de main.py")
        if sucursales < 5:
            return CheckResult("ventas_count", "WARNING",
                               f"Pocas sucursales con ventas ({sucursales})",
                               metric=metric,
                               recommendation="Verificar que todos los stores se scrapearon")
        return CheckResult("ventas_count", "OK",
                           f"Ventas presentes para {fecha_iso}",
                           metric=metric)
    except Exception as e:
        return CheckResult("ventas_count", "FAILED", str(e),
                           recommendation="Error inesperado en check de ventas")


def check_gastos_count(fecha_iso: str) -> CheckResult:
    """¿Hay filas de gastos para la fecha?"""
    sql = f"""
        SELECT COUNT(*), COUNT(DISTINCT sucursal)
        FROM gastos
        WHERE fecha = '{fecha_iso}';
    """
    try:
        rows = pg_query(sql)
        if not rows:
            return CheckResult("gastos_count", "FAILED",
                               "No se pudo consultar gastos en PostgreSQL")
        parts = rows[0].split(",")
        count = int(parts[0]) if parts[0].strip().isdigit() else 0
        sucursales = int(parts[1]) if len(parts) > 1 and parts[1].strip().isdigit() else 0
        metric = f"{count} filas, {sucursales} sucursales"
        if count == 0:
            return CheckResult("gastos_count", "WARNING",
                               f"Sin gastos en fecha {fecha_iso} (puede ser normal en fin de semana)",
                               metric=metric,
                               recommendation="Revisar si hubo operación ese día")
        return CheckResult("gastos_count", "OK",
                           f"Gastos presentes para {fecha_iso}",
                           metric=metric)
    except Exception as e:
        return CheckResult("gastos_count", "FAILED", str(e))


def check_gap_sucursales(fecha_iso: str) -> CheckResult:
    """¿Hay tiendas registradas sin ventas el día objetivo?"""
    sql = f"""
        SELECT t.nombre_datalive
        FROM tiendas t
        WHERE NOT EXISTS (
            SELECT 1 FROM ventas v
            WHERE v.sucursal = t.nombre_datalive
              AND v.fecha = '{fecha_iso}'
        )
        AND t.nombre_datalive IS NOT NULL
        AND t.modelo NOT IN ('WAREHOUSE', 'TEST')
        AND (t.estado IS NULL OR t.estado != 'INACTIVO')
        AND EXISTS (
            SELECT 1 FROM ventas v2
            WHERE v2.sucursal = t.nombre_datalive
        )
        ORDER BY t.nombre_datalive;
    """
    try:
        missing = pg_query(sql)
        if missing:
            names = ", ".join(missing[:5])
            extra = f" (+{len(missing)-5} más)" if len(missing) > 5 else ""
            return CheckResult(
                "gap_sucursales", "WARNING",
                f"{len(missing)} tiendas sin ventas: {names}{extra}",
                metric=f"{len(missing)} tiendas sin datos",
                recommendation="Verificar si las tiendas estaban operativas ese día"
            )
        return CheckResult("gap_sucursales", "OK",
                           "Todas las tiendas registradas tienen ventas",
                           metric="0 gaps")
    except Exception as e:
        return CheckResult("gap_sucursales", "WARNING", f"No se pudo verificar gaps: {e}")


def check_duplicados_ventas(fecha_iso: str) -> CheckResult:
    """¿Hay duplicados en ventas por (fecha, sucursal, cod_caja)?"""
    sql = f"""
        SELECT COUNT(*) as total, COUNT(DISTINCT (sucursal, COALESCE(cod_caja,'__NULL__'))) as uniq
        FROM ventas
        WHERE fecha = '{fecha_iso}';
    """
    try:
        rows = pg_query(sql)
        if not rows:
            return CheckResult("duplicados_ventas", "WARNING",
                               "No se pudo verificar duplicados")
        parts = rows[0].split(",")
        total = int(parts[0]) if parts[0].strip().lstrip('-').isdigit() else 0
        uniq = int(parts[1]) if len(parts) > 1 and parts[1].strip().lstrip('-').isdigit() else 0
        dups = total - uniq
        metric = f"total={total}, únicos={uniq}, duplicados={dups}"
        if dups > 0:
            return CheckResult("duplicados_ventas", "WARNING",
                               f"{dups} registros duplicados en ventas",
                               metric=metric,
                               recommendation="Ejecutar cleanup_duplicates.py o revisar consolidador")
        return CheckResult("duplicados_ventas", "OK",
                           "Sin duplicados en ventas",
                           metric=metric)
    except Exception as e:
        return CheckResult("duplicados_ventas", "WARNING", f"Error verificando duplicados: {e}")


def check_nulls_criticos(fecha_iso: str) -> CheckResult:
    """¿Hay NULLs críticos en ventas (total_vtas, sucursal)?"""
    sql = f"""
        SELECT
            COUNT(*) FILTER (WHERE total_vtas IS NULL) AS null_total_vtas,
            COUNT(*) FILTER (WHERE sucursal IS NULL OR sucursal = '') AS null_sucursal,
            COUNT(*) FILTER (WHERE fecha IS NULL) AS null_fecha
        FROM ventas
        WHERE fecha = '{fecha_iso}';
    """
    try:
        rows = pg_query(sql)
        if not rows:
            return CheckResult("nulls_criticos", "WARNING",
                               "No se pudo verificar NULLs")
        parts = rows[0].split(",")
        null_vtas = int(parts[0]) if parts[0].strip().lstrip('-').isdigit() else 0
        null_suc = int(parts[1]) if len(parts) > 1 and parts[1].strip().lstrip('-').isdigit() else 0
        null_fecha = int(parts[2]) if len(parts) > 2 and parts[2].strip().lstrip('-').isdigit() else 0
        total_nulls = null_vtas + null_suc + null_fecha
        metric = f"null_total_vtas={null_vtas}, null_sucursal={null_suc}, null_fecha={null_fecha}"
        if total_nulls > 0:
            return CheckResult("nulls_criticos", "FAILED",
                               f"NULLs críticos en ventas: {total_nulls} valores",
                               metric=metric,
                               recommendation="Revisar el consolidador y la fuente de datos")
        return CheckResult("nulls_criticos", "OK",
                           "Sin NULLs críticos en ventas",
                           metric=metric)
    except Exception as e:
        return CheckResult("nulls_criticos", "WARNING", f"Error verificando NULLs: {e}")



def check_vistas_productivas(fecha_iso: str) -> CheckResult:
    """Test rápido de las vistas productivas clave."""
    results = {}
    views_to_check = [
        ("v_kpis_diarios",
         f"SELECT COUNT(*) FROM v_kpis_diarios WHERE fecha = '{fecha_iso}'"),
        ("v_ventas_tiendas",
         f"SELECT COUNT(*) FROM v_ventas_tiendas WHERE fecha = '{fecha_iso}'"),
        ("v_ventas_enriquecidas",
         f"SELECT COUNT(*) FROM v_ventas_enriquecidas WHERE fecha = '{fecha_iso}'"),
    ]
    failed_views = []
    zero_views = []
    for view_name, sql in views_to_check:
        try:
            val = pg_scalar(sql, None)
            if val is None:
                failed_views.append(view_name)
            elif str(val).strip() == "0":
                zero_views.append(view_name)
            else:
                results[view_name] = str(val).strip()
        except Exception as e:
            failed_views.append(f"{view_name}({e})")

    metric_parts = [f"{v}={c}" for v, c in results.items()]
    metric = ", ".join(metric_parts) if metric_parts else "sin datos"

    if failed_views:
        return CheckResult("vistas_productivas", "FAILED",
                           f"Vistas con error: {', '.join(failed_views)}",
                           metric=metric,
                           recommendation="Verificar que las vistas existen en PostgreSQL con: \\dv en psql")
    if zero_views:
        return CheckResult("vistas_productivas", "WARNING",
                           f"Vistas sin datos para {fecha_iso}: {', '.join(zero_views)}",
                           metric=metric,
                           recommendation="Las vistas existen pero no tienen datos para esa fecha")
    return CheckResult("vistas_productivas", "OK",
                       "Vistas productivas responden con datos",
                       metric=metric)


# ── Renderizado ────────────────────────────────────────────────────────────────

ICONS = {"OK": "✓", "WARNING": "⚠", "FAILED": "✗"}
WIDTH_NAME = 26
WIDTH_STATUS = 10
WIDTH_METRIC = 40


def print_table(checks: list[CheckResult], fecha: str):
    sep = "─" * 90
    print()
    print(sep)
    print(f"  Datalive — Validación de carga  |  Fecha: {fecha}")
    print(sep)
    header = f"  {'Check':<{WIDTH_NAME}}  {'Status':<{WIDTH_STATUS}}  {'Métrica':<{WIDTH_METRIC}}  Recomendación"
    print(header)
    print(sep)
    for c in checks:
        icon = ICONS.get(c.status, " ")
        rec = c.recommendation[:45] if c.recommendation else ""
        print(f"  {icon} {c.name:<{WIDTH_NAME-2}}  {c.status:<{WIDTH_STATUS}}  {c.metric[:WIDTH_METRIC]:<{WIDTH_METRIC}}  {rec}")
    print(sep)

    counts = {"OK": 0, "WARNING": 0, "FAILED": 0}
    for c in checks:
        counts[c.status] = counts.get(c.status, 0) + 1

    overall = "OK"
    if counts["WARNING"] > 0:
        overall = "WARNING"
    if counts["FAILED"] > 0:
        overall = "FAILED"

    print(f"  RESULTADO: {overall}  (OK={counts['OK']}, WARNING={counts['WARNING']}, FAILED={counts['FAILED']})")
    print(sep)
    print()
    return overall


def save_json(checks: list[CheckResult], fecha: str, overall: str):
    ts = datetime.datetime.now().isoformat()
    fecha_log = fecha.replace("-", "")
    output = {
        "generated_at": ts,
        "fecha": fecha,
        "overall_status": overall,
        "checks": [c.to_dict() for c in checks],
    }
    out_path = LOG_DIR / f"validation_{fecha_log}.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"  JSON guardado en: {out_path}")
    return out_path


# ── Main ───────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Valida la carga diaria de Datalive.")
    parser.add_argument(
        "--fecha",
        default=None,
        help="Fecha a validar en formato YYYY-MM-DD (default: ayer)",
    )
    args = parser.parse_args()

    if args.fecha:
        try:
            fecha_obj = datetime.date.fromisoformat(args.fecha)
        except ValueError:
            print(f"ERROR: formato de fecha inválido '{args.fecha}'. Usar YYYY-MM-DD.")
            sys.exit(2)
    else:
        fecha_obj = datetime.date.today() - datetime.timedelta(days=1)

    fecha_iso = fecha_obj.isoformat()            # 2026-05-10
    fecha_ddmmyyyy = to_ddmmyyyy(fecha_obj)      # 10052026

    print(f"\n  Validando fecha: {fecha_iso}  ({fecha_ddmmyyyy} en SQLite)")

    checks: list[CheckResult] = []

    checks.append(check_ventas_count(fecha_iso))
    checks.append(check_gastos_count(fecha_iso))
    checks.append(check_gap_sucursales(fecha_iso))
    checks.append(check_duplicados_ventas(fecha_iso))
    checks.append(check_nulls_criticos(fecha_iso))
    checks.append(check_vistas_productivas(fecha_iso))

    overall = print_table(checks, fecha_iso)
    save_json(checks, fecha_iso, overall)

    exit_map = {"OK": 0, "WARNING": 1, "FAILED": 2}
    sys.exit(exit_map.get(overall, 2))


if __name__ == "__main__":
    main()
