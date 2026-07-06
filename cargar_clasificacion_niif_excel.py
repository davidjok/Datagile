"""
cargar_clasificacion_niif_excel.py
===================================
Carga las clasificaciones NIIF desde el archivo Excel 'Gastos_Clasificados_NIIF.xlsx'
a la tabla `gastos` de PostgreSQL y enriquece las `reglas_clasificacion`.

Uso:
    python cargar_clasificacion_niif_excel.py --preview    # Ver matches sin modificar
    python cargar_clasificacion_niif_excel.py --aplicar    # Aplicar clasificaciones
    python cargar_clasificacion_niif_excel.py --reglas     # Generar reglas desde descripciones
    python cargar_clasificacion_niif_excel.py --todo       # Aplicar + generar reglas
    python cargar_clasificacion_niif_excel.py --vista      # Crear/reemplazar vista v_gastos_niif
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import defaultdict
from datetime import datetime, date
from pathlib import Path

import openpyxl
import psycopg2
from psycopg2 import extras

EXCEL_PATH = Path(__file__).parent / "Gastos_Clasificados_NIIF.xlsx"
SHEET_NAME = "Gastos Clasificados NIIF"

# ──────────────────────────────────────────────
# Conexión
# ──────────────────────────────────────────────

def get_conn():
    import os
    from dotenv import load_dotenv
    load_dotenv()
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5433"),
        database=os.getenv("DB_NAME", "datalive"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASS", "tu_password_seguro"),
    )

# ──────────────────────────────────────────────
# Lectura del Excel
# ──────────────────────────────────────────────

def _parse_fecha(raw) -> date | None:
    """Convierte '31032026' → date(2026, 3, 31)  o acepta objetos datetime/date."""
    if raw is None:
        return None
    if isinstance(raw, (datetime, date)):
        return raw if isinstance(raw, date) else raw.date()
    s = str(raw).strip()
    if len(s) == 8 and s.isdigit():
        try:
            return date(int(s[4:]), int(s[2:4]), int(s[:2]))
        except ValueError:
            pass
    # Intentar parseo ISO
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def cargar_excel() -> list[dict]:
    wb = openpyxl.load_workbook(EXCEL_PATH, read_only=True, data_only=True)
    ws = wb[SHEET_NAME]
    registros = []
    for i, row in enumerate(ws.iter_rows(min_row=2, values_only=True)):
        if not row or all(v is None for v in row):
            continue
        fecha_raw, sucursal, desc, monto, tipo_ant, niif1, niif2 = row
        fecha = _parse_fecha(fecha_raw)
        if not fecha or not desc:
            continue
        registros.append({
            "fecha": fecha,
            "sucursal": str(sucursal).strip() if sucursal else None,
            "descripcion": str(desc).strip(),
            "monto": float(monto) if monto is not None else None,
            "tipo_anterior": str(tipo_ant).strip() if tipo_ant else None,
            "niif1": str(niif1).strip() if niif1 else None,
            "niif2": str(niif2).strip() if niif2 else None,
        })
    wb.close()
    return registros

# ──────────────────────────────────────────────
# APLICAR clasificaciones al registro exacto
# ──────────────────────────────────────────────

def cmd_aplicar(conn, preview: bool = False):
    """Actualiza categoria_niif_1/2 en gastos haciendo match exacto (fecha, sucursal, descripcion, monto)."""
    registros = cargar_excel()
    print(f"📄 Registros en Excel: {len(registros)}")

    c = conn.cursor()
    c.execute("SELECT id, fecha, sucursal, descripcion, monto FROM gastos")
    db_rows = c.fetchall()

    # Índice DB: (fecha_iso, sucursal_lower, desc_lower, monto_round) → id
    db_index: dict[tuple, int] = {}
    for db_id, db_fecha, db_suc, db_desc, db_monto in db_rows:
        fecha_key = db_fecha.isoformat() if hasattr(db_fecha, 'isoformat') else str(db_fecha)
        key = (
            fecha_key,
            (db_suc or "").lower().strip(),
            (db_desc or "").lower().strip(),
            round(float(db_monto or 0), 2),
        )
        db_index[key] = db_id

    matched = []
    not_matched = []

    for r in registros:
        fecha_key = r["fecha"].isoformat()
        key = (
            fecha_key,
            (r["sucursal"] or "").lower().strip(),
            r["descripcion"].lower().strip(),
            round(r["monto"] or 0, 2),
        )
        db_id = db_index.get(key)
        if db_id:
            matched.append((r["niif1"], r["niif2"], r["tipo_anterior"], db_id))
        else:
            not_matched.append(r)

    pct = 100 * len(matched) / max(len(registros), 1)
    print(f"\n✅ Coincidencias exactas: {len(matched)} / {len(registros)} ({pct:.1f}%)")
    print(f"⚠️  Sin match en DB:       {len(not_matched)}")

    if not_matched:
        print("\n  Primeros 10 sin match:")
        for r in not_matched[:10]:
            print(f"    [{r['fecha']}] {r['sucursal']:15} | {r['descripcion'][:50]:50} | {r['monto']:>10,.0f}")

    if preview:
        print("\n🔍 Modo PREVIEW — no se realizaron cambios.")
        return

    if not matched:
        print("ℹ️  Nada que actualizar.")
        return

    # Hacer UPDATE masivo
    query = """
        UPDATE gastos
        SET categoria_niif_1 = %s,
            categoria_niif_2 = %s,
            tipo_gasto_auto  = COALESCE(tipo_gasto_auto, %s)
        WHERE id = %s
    """
    extras.execute_batch(c, query, matched, page_size=500)
    conn.commit()
    print(f"\n🚀 Actualizados {len(matched)} registros en PostgreSQL con clasificación NIIF del Excel.")

    # Resumen final
    c.execute("""
        SELECT categoria_niif_1, COUNT(*), ROUND(SUM(monto)::numeric,0)
        FROM gastos
        GROUP BY 1
        ORDER BY SUM(monto) DESC
    """)
    rows = c.fetchall()
    print(f"\n{'CATEGORÍA NIIF (N1)':<40} {'REGISTROS':>10} {'MONTO TOTAL':>16}")
    print("─" * 68)
    for r in rows:
        cat = r[0] or "NULL"
        print(f"  {cat:<38} {r[1]:>10,} {(r[2] or 0):>16,.0f}")

# ──────────────────────────────────────────────
# GENERAR REGLAS desde Excel (keyword mining)
# ──────────────────────────────────────────────

def _extraer_keywords(descripcion: str) -> list[str]:
    """Extrae palabras significativas de una descripción para usar como keyword."""
    desc = descripcion.lower().strip()
    # Quitar caracteres especiales, dejar letras, números y espacios
    desc = re.sub(r"[^a-záéíóúüñ\s\d]", " ", desc, flags=re.IGNORECASE)
    palabras = desc.split()
    # Filtrar stopwords y palabras muy cortas
    stopwords = {
        "de", "la", "el", "los", "las", "del", "en", "y", "a", "al", "por",
        "con", "un", "una", "su", "se", "es", "para", "que", "pago", "compra",
        "mes", "dia", "semana", "n", "s", "sr", "sra", "x"
    }
    keywords = [p for p in palabras if len(p) >= 4 and p not in stopwords]
    return keywords[:3]  # Máximo 3 palabras clave por descripción


def cmd_reglas(conn, dry_run: bool = False):
    """
    Genera reglas de clasificación nuevas basándose en descripciones del Excel
    que actualmente no están cubiertas por reglas existentes.
    """
    registros = cargar_excel()

    c = conn.cursor()
    c.execute("SELECT keyword FROM reglas_clasificacion WHERE activa = 1")
    existing_kws = {r[0].lower() for r in c.fetchall()}

    # Agrupar descripciones por (niif1, niif2) y contar frecuencia
    keyword_votes: dict[tuple, dict[str, int]] = defaultdict(lambda: defaultdict(int))

    for r in registros:
        if not r["niif1"] or not r["descripcion"]:
            continue
        kws = _extraer_keywords(r["descripcion"])
        clase_key = (r["niif1"], r["niif2"])
        for kw in kws:
            if kw not in existing_kws:
                keyword_votes[clase_key][kw] += 1

    # Filtrar: solo keywords que aparecen ≥3 veces en la misma categoría
    nuevas_reglas = []
    seen_kw = set()
    for (niif1, niif2), kw_counts in keyword_votes.items():
        for kw, cnt in sorted(kw_counts.items(), key=lambda x: -x[1]):
            if cnt >= 3 and kw not in seen_kw:
                seen_kw.add(kw)
                nuevas_reglas.append({
                    "keyword": kw,
                    "categoria": niif1,
                    "niif1": niif1,
                    "niif2": niif2,
                    "prioridad": 20,
                    "notas": f"Auto-generada desde Excel NIIF (frecuencia={cnt})",
                })

    print(f"\n📊 Nuevas reglas candidatas (freq≥3, no existentes): {len(nuevas_reglas)}")
    print(f"\n{'KEYWORD':<30} {'NIIF N1':<35} {'N2':<35}")
    print("─" * 100)
    for r in sorted(nuevas_reglas, key=lambda x: x["niif1"]):
        print(f"  {r['keyword']:<28} {r['niif1']:<33} {r['niif2']:<33}")

    if dry_run:
        print("\n🔍 Modo DRY-RUN — no se insertaron reglas.")
        return

    if not nuevas_reglas:
        print("ℹ️  No hay nuevas reglas para insertar.")
        return

    insert_q = """
        INSERT INTO reglas_clasificacion (keyword, categoria, prioridad, activa, notas, categoria_niif_1, categoria_niif_2)
        VALUES (%s, %s, %s, 1, %s, %s, %s)
        ON CONFLICT DO NOTHING
    """
    data = [
        (r["keyword"], r["categoria"], r["prioridad"], r["notas"], r["niif1"], r["niif2"])
        for r in nuevas_reglas
    ]
    extras.execute_batch(c, insert_q, data)
    conn.commit()
    print(f"\n✅ Insertadas {len(nuevas_reglas)} nuevas reglas de clasificación.")

# ──────────────────────────────────────────────
# CREAR VISTA v_gastos_niif para Metabase
# ──────────────────────────────────────────────

CREATE_VIEW_SQL = """
DROP VIEW IF EXISTS v_gastos_niif CASCADE;

CREATE VIEW v_gastos_niif AS
SELECT
    g.id,

    -- fecha ya es de tipo DATE en Postgres
    g.fecha::date                                           AS fecha,

    g.sucursal,
    t.id_tienda,
    t.modelo,
    t.supervisor,
    t.barrio,
    t.provincia,
    g.descripcion,
    g.monto,
    g.turno,
    g.tipo_gasto                                            AS tipo_gasto_original,
    g.tipo_gasto_auto                                       AS tipo_gasto_automatico,

    -- Clasificación NIIF Nivel 1
    COALESCE(
        g.categoria_niif_1,
        CASE
            WHEN g.tipo_gasto_auto IS NOT NULL               THEN g.tipo_gasto_auto
            WHEN g.tipo_gasto ILIKE 'ESTRUCTURAL'            THEN 'Gastos de Personal'
            WHEN g.tipo_gasto ILIKE 'VARIABLE'               THEN 'Costo de Ventas'
            WHEN g.tipo_gasto ILIKE 'OPERATIVO'              THEN 'Otros Gastos Operativos'
            ELSE 'Sin Clasificar'
        END
    )                                                       AS categoria_niif_1,

    -- Clasificación NIIF Nivel 2
    COALESCE(
        g.categoria_niif_2,
        'Revisar Manualmente'
    )                                                       AS categoria_niif_2,

    -- Semáforo de clasificación
    CASE
        WHEN g.categoria_niif_1 IS NOT NULL
             AND g.categoria_niif_1 != 'Sin Clasificar'     THEN 'Clasificado (NIIF)'
        WHEN g.tipo_gasto_auto IS NOT NULL                  THEN 'Clasificado (Auto)'
        WHEN g.tipo_gasto IS NOT NULL
             AND g.tipo_gasto NOT IN ('Varios','')          THEN 'Clasificado (Original)'
        ELSE 'Sin Clasificar'
    END                                                     AS estado_clasificacion,

    g.archivo_origen,
    g.fecha_carga

FROM gastos g
LEFT JOIN tiendas t
    ON normalize_store_name(g.sucursal) = normalize_store_name(t.nombre_datalive);
"""

RESUMEN_VIEW_SQL = """
DROP VIEW IF EXISTS v_gastos_niif_resumen CASCADE;

CREATE VIEW v_gastos_niif_resumen AS
SELECT
    fecha,
    sucursal,
    supervisor,
    modelo,
    provincia,
    categoria_niif_1,
    categoria_niif_2,
    COUNT(*)           AS cantidad_registros,
    SUM(monto)         AS monto_total,
    estado_clasificacion
FROM v_gastos_niif
WHERE fecha IS NOT NULL
GROUP BY
    fecha, sucursal, supervisor, modelo, provincia,
    categoria_niif_1, categoria_niif_2, estado_clasificacion;
"""


def cmd_vista(conn):
    """Crea (o reemplaza) las vistas v_gastos_niif y v_gastos_niif_resumen."""
    c = conn.cursor()
    print("🔨 Creando vista v_gastos_niif...")
    c.execute(CREATE_VIEW_SQL)
    print("🔨 Creando vista v_gastos_niif_resumen...")
    c.execute(RESUMEN_VIEW_SQL)
    conn.commit()
    print("✅ Vistas creadas/actualizadas en PostgreSQL.")

    # Validación rápida
    c.execute("SELECT COUNT(*), SUM(monto) FROM v_gastos_niif")
    total, suma = c.fetchone()
    print(f"\n   v_gastos_niif:          {total:,} registros   ${suma or 0:,.0f} total")

    c.execute("""
        SELECT categoria_niif_1, COUNT(*), ROUND(SUM(monto_total)::numeric,0)
        FROM v_gastos_niif_resumen
        GROUP BY 1
        ORDER BY SUM(monto_total) DESC
    """)
    rows = c.fetchall()
    print(f"\n{'CATEGORÍA NIIF':<40} {'DÍAS':>6} {'MONTO TOTAL':>16}")
    print("─" * 64)
    for r in rows:
        print(f"  {(r[0] or 'NULL'):<38} {r[1]:>6,} {(r[2] or 0):>16,.0f}")


# ──────────────────────────────────────────────
# CLI
# ──────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Carga clasificación NIIF desde Excel a PostgreSQL"
    )
    parser.add_argument("--preview",  action="store_true", help="Ver matches sin modificar BD")
    parser.add_argument("--aplicar",  action="store_true", help="Aplicar clasificaciones Excel → gastos")
    parser.add_argument("--reglas",   action="store_true", help="Generar nuevas reglas desde Excel")
    parser.add_argument("--vista",    action="store_true", help="Crear/actualizar vistas NIIF")
    parser.add_argument("--todo",     action="store_true", help="Ejecutar: aplicar + reglas + vista")
    args = parser.parse_args()

    if not any([args.preview, args.aplicar, args.reglas, args.vista, args.todo]):
        parser.print_help()
        sys.exit(0)

    conn = get_conn()
    try:
        if args.preview:
            print("=" * 70)
            print("PREVIEW — clasificaciones que se aplicarían")
            print("=" * 70)
            cmd_aplicar(conn, preview=True)

        if args.aplicar or args.todo:
            print("=" * 70)
            print("APLICANDO clasificaciones NIIF desde Excel...")
            print("=" * 70)
            cmd_aplicar(conn, preview=False)

        if args.reglas or args.todo:
            print("\n" + "=" * 70)
            print("GENERANDO nuevas reglas de clasificación...")
            print("=" * 70)
            cmd_reglas(conn, dry_run=False)

        if args.vista or args.todo:
            print("\n" + "=" * 70)
            print("CREANDO vistas para Metabase...")
            print("=" * 70)
            cmd_vista(conn)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
