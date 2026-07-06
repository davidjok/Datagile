"""
upload_precios.py — Ingestor maestro de Precios y Costos
=========================================================
Lee un CSV local (precios_costos.csv) y realiza un UPSERT en
public.productos_precios_costos en PostgreSQL.

Columnas esperadas en el CSV:
    cod_producto, descripcion, precio_venta, costo_produccion
    [opcionales: fecha_vigencia (YYYY-MM-DD), activo (True/False)]

Uso:
    python src/upload_precios.py                          # CSV por defecto
    python src/upload_precios.py --csv /ruta/custom.csv   # CSV alternativo
    python src/upload_precios.py --dry-run                # Simular sin escribir
    python src/upload_precios.py --deactivate-missing     # Marca como inactivos
                                                          # los productos no presentes en el CSV

Salida:
    EXIT 0 → OK
    EXIT 1 → Error crítico (ver logs)
"""

import os
import sys
import argparse
import logging
from datetime import date, datetime
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, Table, MetaData, text, inspect
from sqlalchemy.dialects.postgresql import insert as pg_insert

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger("upload_precios")

# ── Paths ─────────────────────────────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CSV  = PROJECT_ROOT / "precios_costos.csv"

# ── Columnas requeridas y opcionales ─────────────────────────────────────────
REQUIRED_COLS = {"cod_producto", "descripcion", "precio_venta", "costo_produccion"}
TABLE_NAME    = "productos_precios_costos"
SCHEMA        = "public"

# ═════════════════════════════════════════════════════════════════════════════
# HELPERS
# ═════════════════════════════════════════════════════════════════════════════

def build_engine():
    """Construye el engine de SQLAlchemy desde variables de entorno."""
    load_dotenv(dotenv_path=PROJECT_ROOT / ".env")
    host = os.getenv("DB_HOST", "localhost")
    port = os.getenv("DB_PORT", "5433")
    name = os.getenv("DB_NAME", "postgres_datalive")
    user = os.getenv("DB_USER", "auditflow_admin")
    pwd  = os.getenv("DB_PASS") or os.getenv("DB_PASSWORD")

    if not pwd:
        log.error("DB_PASS / DB_PASSWORD no definida en el entorno.")
        sys.exit(1)

    url = f"postgresql+psycopg2://{user}:{pwd}@{host}:{port}/{name}"
    log.info("Conectando a %s:%s/%s como %s", host, port, name, user)
    try:
        engine = create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 10})
        # Probar conexión inmediatamente
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        log.info("Conexión OK ✓")
        return engine
    except Exception as exc:
        log.error("No se pudo conectar a la base de datos: %s", exc)
        log.info("Tip: activa el túnel SSH si estás en local → expect scratch/tunnel_vps.exp")
        sys.exit(1)


def ensure_table_exists(engine) -> bool:
    """Verifica que public.productos_precios_costos exista. Retorna True si OK."""
    inspector = inspect(engine)
    tables = inspector.get_table_names(schema=SCHEMA)
    if TABLE_NAME not in tables:
        log.error(
            "Tabla %s.%s no existe. Ejecútala primero en el VPS:\n"
            "  docker exec -i postgres_cluster psql -U <user> -d <db> < sql/ddl_precios.sql",
            SCHEMA, TABLE_NAME
        )
        return False
    log.info("Tabla %s.%s verificada ✓", SCHEMA, TABLE_NAME)
    return True


def load_and_validate_csv(csv_path: Path) -> pd.DataFrame:
    """Carga el CSV, valida columnas, limpia y normaliza tipos."""
    log.info("Leyendo CSV: %s", csv_path)
    if not csv_path.exists():
        log.error("Archivo no encontrado: %s", csv_path)
        sys.exit(1)

    try:
        df = pd.read_csv(csv_path, dtype=str)
    except Exception as exc:
        log.error("Error leyendo CSV: %s", exc)
        sys.exit(1)

    # Normalizar nombres de columna
    df.columns = [c.strip().lower() for c in df.columns]
    log.info("CSV leído: %d filas, columnas: %s", len(df), list(df.columns))

    # Verificar columnas requeridas
    missing = REQUIRED_COLS - set(df.columns)
    if missing:
        log.error("Columnas faltantes en el CSV: %s", missing)
        log.error("Columnas requeridas: %s", REQUIRED_COLS)
        sys.exit(1)

    # ── Limpiar y convertir tipos ────────────────────────────────────────────
    df["cod_producto"]     = df["cod_producto"].str.strip().str.upper()
    df["descripcion"]      = df["descripcion"].str.strip()
    df["precio_venta"]     = pd.to_numeric(df["precio_venta"],    errors="coerce")
    df["costo_produccion"] = pd.to_numeric(df["costo_produccion"], errors="coerce")

    # Columnas opcionales con defaults
    if "fecha_vigencia" in df.columns:
        df["fecha_vigencia"] = pd.to_datetime(df["fecha_vigencia"], errors="coerce").dt.date
        df["fecha_vigencia"] = df["fecha_vigencia"].fillna(date.today())
    else:
        df["fecha_vigencia"] = date.today()

    if "activo" in df.columns:
        df["activo"] = df["activo"].str.strip().str.lower().isin(["true", "1", "yes", "si", "sí"])
    else:
        df["activo"] = True

    # ── Validaciones de negocio ───────────────────────────────────────────────
    invalids = df[df["precio_venta"].isna() | df["costo_produccion"].isna()]
    if not invalids.empty:
        log.warning("%d filas con precio/costo inválido serán ignoradas:", len(invalids))
        for _, row in invalids.iterrows():
            log.warning("  → %s | %s", row["cod_producto"], row["descripcion"])
        df = df.dropna(subset=["precio_venta", "costo_produccion"])

    if df.empty:
        log.error("No quedaron registros válidos para insertar.")
        sys.exit(1)

    negativos = df[(df["precio_venta"] < 0) | (df["costo_produccion"] < 0)]
    if not negativos.empty:
        log.warning("%d filas con valores negativos detectados (se mantienen):", len(negativos))
        for _, row in negativos.iterrows():
            log.warning("  → %s PV=%.2f CP=%.2f", row["cod_producto"],
                        row["precio_venta"], row["costo_produccion"])

    duplicados = df[df.duplicated(subset=["cod_producto"], keep=False)]
    if not duplicados.empty:
        log.warning("Duplicados en cod_producto: %s", duplicados["cod_producto"].tolist())
        df = df.drop_duplicates(subset=["cod_producto"], keep="last")
        log.info("Duplicados eliminados. Registros finales: %d", len(df))

    log.info("Validación OK → %d registros listos para UPSERT", len(df))
    return df


# ═════════════════════════════════════════════════════════════════════════════
# UPSERT PRINCIPAL
# ═════════════════════════════════════════════════════════════════════════════

def upsert_precios(engine, df: pd.DataFrame, dry_run: bool = False) -> dict:
    """
    Realiza UPSERT en lote usando INSERT ... ON CONFLICT DO UPDATE.
    Actualiza updated_at automáticamente en cada upsert.
    Retorna dict con estadísticas: inserted, updated, total.
    """
    metadata = MetaData()
    table = Table(TABLE_NAME, metadata, schema=SCHEMA, autoload_with=engine)

    records = df.to_dict(orient="records")
    # Agregar timestamp de actualización
    now = datetime.now()
    for r in records:
        r["updated_at"] = now

    if dry_run:
        log.info("[DRY-RUN] Se habrían procesado %d registros (sin escritura)", len(records))
        for r in records:
            log.info("  → %s | %s | PV=%.2f | CP=%.2f | M=%.1f%%",
                     r["cod_producto"], r["descripcion"],
                     r["precio_venta"], r["costo_produccion"],
                     ((r["precio_venta"] - r["costo_produccion"]) / r["precio_venta"] * 100)
                     if r["precio_venta"] > 0 else 0)
        return {"inserted": 0, "total": len(records), "dry_run": True}

    log.info("Iniciando UPSERT de %d registros...", len(records))
    try:
        with engine.begin() as conn:
            stmt = pg_insert(table).values(records)
            update_cols = {
                "descripcion":      stmt.excluded.descripcion,
                "precio_venta":     stmt.excluded.precio_venta,
                "costo_produccion": stmt.excluded.costo_produccion,
                "fecha_vigencia":   stmt.excluded.fecha_vigencia,
                "activo":           stmt.excluded.activo,
                "updated_at":       stmt.excluded.updated_at,
            }
            stmt = stmt.on_conflict_do_update(
                index_elements=["cod_producto"],
                set_=update_cols,
            )
            result = conn.execute(stmt)
            log.info("UPSERT completado ✓  rowcount=%s", result.rowcount)

        # Verificación post-carga
        with engine.connect() as conn:
            total_db = conn.execute(
                text(f"SELECT COUNT(*) FROM {SCHEMA}.{TABLE_NAME}")
            ).scalar()
            activos  = conn.execute(
                text(f"SELECT COUNT(*) FROM {SCHEMA}.{TABLE_NAME} WHERE activo = TRUE")
            ).scalar()

        log.info("Estado actual de la tabla:")
        log.info("  Total filas en DB : %d", total_db)
        log.info("  Productos activos : %d", activos)
        return {"upserted": len(records), "total_db": total_db, "activos": activos}

    except Exception as exc:
        log.error("Error durante el UPSERT: %s", exc)
        sys.exit(1)


def deactivate_missing(engine, df: pd.DataFrame):
    """
    Marca como activo=FALSE los productos que ya no aparecen en el CSV.
    Solo se ejecuta con --deactivate-missing.
    """
    codes_in_csv = tuple(df["cod_producto"].tolist())
    log.info("Desactivando productos no presentes en el CSV...")
    with engine.begin() as conn:
        result = conn.execute(
            text(
                f"UPDATE {SCHEMA}.{TABLE_NAME} "
                f"SET activo = FALSE, updated_at = NOW() "
                f"WHERE cod_producto NOT IN :codes AND activo = TRUE"
            ),
            {"codes": codes_in_csv},
        )
        log.info("Productos desactivados: %d", result.rowcount)


# ═════════════════════════════════════════════════════════════════════════════
# ENTRYPOINT
# ═════════════════════════════════════════════════════════════════════════════

def parse_args():
    parser = argparse.ArgumentParser(
        description="Ingestor de precios y costos → public.productos_precios_costos"
    )
    parser.add_argument(
        "--csv", type=Path, default=DEFAULT_CSV,
        help=f"Ruta al CSV de precios (default: {DEFAULT_CSV})"
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Simular sin escribir en la base de datos"
    )
    parser.add_argument(
        "--deactivate-missing", action="store_true",
        help="Marcar como inactivos los productos no presentes en el CSV"
    )
    return parser.parse_args()


def main():
    args = parse_args()

    log.info("=" * 60)
    log.info("  upload_precios.py — Ingestor CFO Pricing Table")
    log.info("  CSV     : %s", args.csv)
    log.info("  Dry-run : %s", args.dry_run)
    log.info("=" * 60)

    # 1. Conexión
    engine = build_engine()

    # 2. Verificar tabla
    if not ensure_table_exists(engine):
        sys.exit(1)

    # 3. Cargar y validar CSV
    df = load_and_validate_csv(args.csv)

    # 4. Upsert
    stats = upsert_precios(engine, df, dry_run=args.dry_run)

    # 5. Desactivar ausentes (opcional)
    if args.deactivate_missing and not args.dry_run:
        deactivate_missing(engine, df)

    # 6. Resumen final
    log.info("=" * 60)
    if args.dry_run:
        log.info("  [DRY-RUN] %d registros procesados (sin escritura)", stats["total"])
    else:
        log.info("  UPSERT completado: %d registros", stats.get("upserted", 0))
        log.info("  Total en tabla   : %d filas", stats.get("total_db", 0))
        log.info("  Productos activos: %d", stats.get("activos", 0))
    log.info("=" * 60)


if __name__ == "__main__":
    main()
