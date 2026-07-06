"""
Clasificador automático de gastos por reglas de keywords.

Uso:
    python clasificador.py --preview      # Muestra cobertura sin modificar nada
    python clasificador.py --todos        # Aplica clasificación a gastos sin tipo_gasto_auto
    python clasificador.py --stats        # Resumen de distribución actual
    python clasificador.py --reset        # Borra tipo_gasto_auto y reclasifica todo
"""

from __future__ import annotations

import argparse
from typing import Optional
from database import get_pg_connection
import psycopg2
from psycopg2 import extras

def get_reglas(conn: psycopg2.extensions.connection) -> list[tuple[str, str, int, str, str]]:
    """Returns [(keyword, categoria, prioridad, niif_1, niif_2)] ordered by priority ASC (lower = higher priority)."""
    c = conn.cursor()
    c.execute("""
        SELECT keyword, categoria, prioridad, categoria_niif_1, categoria_niif_2
        FROM reglas_clasificacion
        WHERE activa = 1
        ORDER BY prioridad ASC, length(keyword) DESC
    """)
    return c.fetchall()

def clasificar_descripcion(desc: str, reglas: list[tuple]) -> tuple[str | None, str | None, str | None]:
    """Returns (categoria, niif_1, niif_2) for the first matching keyword rule, or (None, None, None)."""
    if not desc:
        return None, None, None
    desc_lower = desc.lower()
    for keyword, categoria, _, niif_1, niif_2 in reglas:
        if keyword.lower() in desc_lower:
            return categoria, niif_1, niif_2
    return None, None, None

def cmd_stats(conn: psycopg2.extensions.connection) -> None:
    c = conn.cursor()
    print("\n=== DISTRIBUCIÓN ACTUAL (tipo_gasto_auto) ===")
    c.execute("""
        SELECT
            COALESCE(tipo_gasto_auto, tipo_gasto, 'SIN CLASIFICAR') as categoria,
            COUNT(*) as registros,
            ROUND(SUM(monto)::numeric, 0) as monto_total,
            ROUND((100.0 * COUNT(*) / SUM(COUNT(*)) OVER ())::numeric, 1) as pct
        FROM gastos
        GROUP BY 1
        ORDER BY SUM(monto) DESC
    """)
    rows = c.fetchall()
    total_regs = sum(r[1] for r in rows)
    total_monto = sum(r[2] for r in rows if r[2] is not None)
    print(f"  {'CATEGORÍA':<30} {'REGISTROS':>10} {'MONTO':>16} {'%REG':>6}")
    print("  " + "-" * 66)
    for r in rows:
        print(f"  {str(r[0]):<30} {r[1]:>10,} {r[2]:>16,.0f} {r[3]:>6.1f}%")
    print("  " + "-" * 66)
    print(f"  {'TOTAL':<30} {total_regs:>10,} {total_monto:>16,.0f}")

    print("\n=== COBERTURA tipo_gasto_auto ===")
    c.execute("""
        SELECT
            CASE WHEN tipo_gasto_auto IS NOT NULL THEN 'Clasificados (auto)'
                 WHEN tipo_gasto IS NOT NULL AND tipo_gasto NOT IN ('Varios','') THEN 'Clasificados (original)'
                 ELSE 'Sin clasificar'
            END as estado,
            COUNT(*) as registros,
            ROUND((100.0 * COUNT(*) / SUM(COUNT(*)) OVER ())::numeric, 1) as pct
        FROM gastos
        GROUP BY 1
    """)
    for r in c.fetchall():
        print(f"  {r[0]:<30} {r[1]:>10,}  ({r[2]}%)")

def cmd_preview(conn: psycopg2.extensions.connection) -> None:
    reglas = get_reglas(conn)
    c = conn.cursor()

    c.execute("""
        SELECT id, descripcion, tipo_gasto, monto
        FROM gastos
        WHERE tipo_gasto IS NULL
           OR TRIM(tipo_gasto) = ''
           OR tipo_gasto = 'Varios'
    """)
    rows = c.fetchall()

    categorias: dict[str, list] = {}
    sin_match = []
    for row_id, desc, tipo_orig, monto in rows:
        cat, niif1, niif2 = clasificar_descripcion(desc, reglas)
        if cat:
            categorias.setdefault(cat, []).append((row_id, desc, tipo_orig, monto))
        else:
            sin_match.append((row_id, desc, tipo_orig, monto))

    total = len(rows)
    clasificados = sum(len(v) for v in categorias.values())

    print(f"\n=== PREVIEW — {total} registros candidatos ===")
    print(f"  Clasificables: {clasificados} ({100*clasificados/max(total,1):.1f}%)")
    print(f"  Sin match:     {len(sin_match)} ({100*len(sin_match)/max(total,1):.1f}%)")
    print()
    for cat in sorted(categorias, key=lambda k: -len(categorias[k])):
        regs = categorias[cat]
        monto_total = sum(r[3] or 0 for r in regs)
        print(f"  {cat:<25} → {len(regs):>5} registros   ${monto_total:>12,.0f}")

    print("\n  TOP 20 SIN MATCH:")
    from collections import Counter
    conteo = Counter(r[1] or "(sin desc)" for r in sin_match)
    for desc, cnt in conteo.most_common(20):
        print(f"    ({cnt}x) {str(desc)[:70]}")

def cmd_todos(conn: psycopg2.extensions.connection, reset: bool = False) -> None:
    reglas = get_reglas(conn)
    c = conn.cursor()

    if reset:
        c.execute("UPDATE gastos SET tipo_gasto_auto = NULL, categoria_niif_1 = NULL, categoria_niif_2 = NULL")
        conn.commit()
        print("🔄 tipo_gasto_auto reseteado — reclasificando todo...")

    c.execute("""
        SELECT id, descripcion, tipo_gasto
        FROM gastos
        WHERE tipo_gasto_auto IS NULL
    """)
    rows = c.fetchall()

    updates = []
    for row_id, desc, tipo_orig in rows:
        cat, niif1, niif2 = clasificar_descripcion(desc, reglas)
        if cat:
            updates.append((cat, niif1, niif2, row_id))

    if updates:
        query = """
            UPDATE gastos 
            SET tipo_gasto_auto = %s, categoria_niif_1 = %s, categoria_niif_2 = %s
            WHERE id = %s
        """
        extras.execute_batch(c, query, updates)
        conn.commit()
        print(f"✅ {len(updates)} registros clasificados automáticamente en PostgreSQL")
    else:
        print("ℹ️  No hay registros nuevos para clasificar")

    c.execute("""
        SELECT tipo_gasto_auto, COUNT(*), ROUND(SUM(monto)::numeric, 0)
        FROM gastos
        WHERE tipo_gasto_auto IS NOT NULL
        GROUP BY tipo_gasto_auto
        ORDER BY COUNT(*) DESC
    """)
    rows = c.fetchall()
    print(f"\n  {'CATEGORÍA AUTO':<25} {'REGISTROS':>10} {'MONTO':>14}")
    print("  " + "-" * 52)
    for r in rows:
        print(f"  {str(r[0]):<25} {r[1]:>10,} {r[2]:>14,.0f}")

def clasificar_nuevos(conn: psycopg2.extensions.connection = None) -> int:
    """Classify rows with tipo_gasto_auto IS NULL directly in PostgreSQL."""
    close_conn = False
    if conn is None:
        conn = get_pg_connection()
        close_conn = True
        
    try:
        reglas = get_reglas(conn)
        c = conn.cursor()
        c.execute("SELECT id, descripcion FROM gastos WHERE tipo_gasto_auto IS NULL")
        rows = c.fetchall()
        
        updates = []
        for row_id, desc in rows:
            cat, niif1, niif2 = clasificar_descripcion(desc, reglas)
            if cat:
                updates.append((cat, niif1, niif2, row_id))
                
        if updates:
            query = """
                UPDATE gastos 
                SET tipo_gasto_auto = %s, categoria_niif_1 = %s, categoria_niif_2 = %s 
                WHERE id = %s
            """
            extras.execute_batch(c, query, updates)
            conn.commit()
            
        return len(updates)
    finally:
        if close_conn and conn:
            conn.close()

def main() -> None:
    parser = argparse.ArgumentParser(description="Clasificador automático de gastos")
    parser.add_argument("--preview", action="store_true", help="Muestra cobertura sin modificar")
    parser.add_argument("--todos",   action="store_true", help="Aplica clasificación")
    parser.add_argument("--stats",   action="store_true", help="Resumen de distribución")
    parser.add_argument("--reset",   action="store_true", help="Reclasifica todo desde cero")
    args = parser.parse_args()

    if not any([args.preview, args.todos, args.stats, args.reset]):
        parser.print_help()
        return

    conn = get_pg_connection()
    if not conn:
        print("❌ Error: No se pudo conectar a PostgreSQL.")
        return

    try:
        if args.stats:
            cmd_stats(conn)
        if args.preview:
            cmd_preview(conn)
        if args.todos or args.reset:
            cmd_todos(conn, reset=args.reset)
    finally:
        conn.close()

if __name__ == "__main__":
    main()
