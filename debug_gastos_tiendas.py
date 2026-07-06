"""
debug_gastos_tiendas.py
═══════════════════════════════════════════════════════════════
Diagnóstico: ¿Por qué hay tiendas con gastos en blanco en Datalive?

Busca 4 causas raíz:
  1. Tiendas con ventas pero SIN filas en tabla `gastos`
  2. Gastos huérfanos: sucursal en gastos NO matchea ninguna tienda (naming mismatch)
  3. Gastos sin clasificar que rompen la vista bi_gastos_clasificados
  4. Gastos sin entrada en dim_fechas (JOIN falla → gastos desaparecen de la vista)

Ejecutar: python debug_gastos_tiendas.py
═══════════════════════════════════════════════════════════════
"""

import os
import sys
import psycopg2
import psycopg2.extras
from dotenv import load_dotenv

load_dotenv()

DB_CONFIG = dict(
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", "15433")),
    database=os.getenv("DB_NAME", "postgres_datalive"),
    user=os.getenv("DB_USER", "auditflow_admin"),
    password=os.getenv("DB_PASS", ""),
)

SEP = "═" * 70

def con():
    try:
        return psycopg2.connect(**DB_CONFIG, cursor_factory=psycopg2.extras.RealDictCursor)
    except Exception as e:
        print(f"\n❌ No se pudo conectar: {e}")
        print(f"   Config usada: {DB_CONFIG['host']}:{DB_CONFIG['port']}  db={DB_CONFIG['database']}")
        sys.exit(1)


def run():
    print(SEP)
    print("  DIAGNÓSTICO — GASTOS EN BLANCO POR TIENDA")
    print(SEP)

    conn = con()
    cur = conn.cursor()

    # ── SECCIÓN 0: Salud general ─────────────────────────────────────────────
    print("\n[0] SALUD GENERAL")
    print("-" * 60)
    cur.execute("""
        SELECT
            (SELECT COUNT(DISTINCT sucursal) FROM ventas)                             AS sucursales_en_ventas,
            (SELECT COUNT(DISTINCT sucursal) FROM gastos)                             AS sucursales_en_gastos,
            (SELECT COUNT(*) FROM gastos)                                             AS total_filas_gastos,
            (SELECT COUNT(*) FROM gastos WHERE monto IS NULL OR monto = 0)           AS gastos_monto_cero,
            (SELECT COUNT(*) FROM dim_fechas)                                         AS dias_en_dim_fechas,
            (SELECT MAX(fecha) FROM gastos)                                           AS ultimo_gasto,
            (SELECT MAX(fecha) FROM ventas)                                           AS ultima_venta
    """)
    row = dict(cur.fetchone())
    for k, v in row.items():
        print(f"   {k:<35}: {v}")


    # ── SECCIÓN 1: Tiendas con ventas pero SIN gastos ────────────────────────
    print(f"\n{SEP}")
    print("[1] TIENDAS CON VENTAS PERO SIN NINGÚN GASTO REGISTRADO")
    print("    → Archivos Gastos_por_periodo no fueron descargados/procesados")
    print("-" * 60)
    cur.execute("""
        SELECT
            v.sucursal,
            COUNT(DISTINCT v.fecha)             AS dias_con_ventas,
            SUM(v.total_vtas)                   AS ventas_total,
            COUNT(g.id)                         AS filas_gastos
        FROM ventas v
        LEFT JOIN gastos g ON lower(trim(g.sucursal)) = lower(trim(v.sucursal))
        GROUP BY v.sucursal
        HAVING COUNT(g.id) = 0
        ORDER BY ventas_total DESC NULLS LAST
    """)
    rows = cur.fetchall()
    if not rows:
        print("   ✅ Todas las tiendas con ventas tienen al menos 1 gasto.")
    else:
        print(f"   ⚠️  {len(rows)} tiendas sin ningún gasto:\n")
        for r in rows:
            print(f"   📍 {r['sucursal']:<30}  días={r['dias_con_ventas']:>3}  ventas=${r['ventas_total']:>12,.0f}")


    # ── SECCIÓN 2: Naming mismatch (gastos huérfanos) ───────────────────────
    print(f"\n{SEP}")
    print("[2] SUCURSALES EN GASTOS QUE NO MATCHEAN NINGUNA TIENDA")
    print("    → El LEFT JOIN de v_gastos_clasificados devuelve NULL → en blanco en BI")
    print("-" * 60)
    cur.execute("""
        SELECT
            g.sucursal                          AS sucursal_en_gastos,
            COUNT(*)                            AS filas,
            SUM(g.monto)                        AS monto_total,
            MIN(g.fecha)::text                  AS desde,
            MAX(g.fecha)::text                  AS hasta,
            -- Tienda candidata: la que comparte más caracteres del nombre normalizado
            (
                SELECT t.nombre_datalive
                FROM tiendas t
                WHERE t.nombre_datalive IS NOT NULL
                ORDER BY
                    -- Coincidencia exacta primero, luego por longitud del prefijo compartido
                    CASE WHEN lower(t.nombre_datalive) ILIKE '%' || split_part(lower(g.sucursal),' ',1) || '%'
                         THEN 0 ELSE 1 END,
                    abs(length(t.nombre_datalive) - length(g.sucursal))
                LIMIT 1
            ) AS tienda_mas_cercana
        FROM gastos g
        WHERE NOT EXISTS (
            SELECT 1 FROM tiendas t
            WHERE normalize_store_name(t.nombre_datalive) = normalize_store_name(g.sucursal)
        )
        GROUP BY g.sucursal
        ORDER BY monto_total DESC NULLS LAST
    """)
    rows = cur.fetchall()
    if not rows:
        print("   ✅ Todos los gastos tienen match en tabla tiendas.")
    else:
        total_huerfano = sum(r['monto_total'] or 0 for r in rows)
        print(f"   ⚠️  {len(rows)} sucursales huérfanas  (${total_huerfano:,.0f} en gastos perdidos)\n")
        for r in rows:
            print(f"   ❌ '{r['sucursal_en_gastos']}'")
            print(f"      filas={r['filas']:>4}  monto=${r['monto_total']:>10,.0f}  período: {r['desde']} → {r['hasta']}")
            print(f"      💡 ¿Quisiste decir? → '{r['tienda_mas_cercana']}'")
            print()


    # ── SECCIÓN 3: Gastos sin entrada en dim_fechas ──────────────────────────
    print(f"\n{SEP}")
    print("[3] GASTOS CON FECHA SIN ENTRADA EN dim_fechas")
    print("    → El INNER JOIN de v_gastos_clasificados los excluye silenciosamente")
    print("-" * 60)
    cur.execute("""
        SELECT
            g.fecha::text       AS fecha_gasto,
            g.sucursal,
            COUNT(*)            AS filas_afectadas,
            SUM(g.monto)        AS monto_perdido
        FROM gastos g
        WHERE NOT EXISTS (
            SELECT 1 FROM dim_fechas df WHERE df.fecha_iso = g.fecha
        )
        GROUP BY g.fecha, g.sucursal
        ORDER BY g.fecha DESC
        LIMIT 30
    """)
    rows = cur.fetchall()
    if not rows:
        print("   ✅ Todas las fechas de gastos están en dim_fechas.")
    else:
        total = sum(r['monto_perdido'] or 0 for r in rows)
        print(f"   ⚠️  Fechas sin cobertura en dim_fechas (${total:,.0f} excluidos de vistas):\n")
        for r in rows:
            print(f"   📅 {r['fecha_gasto']}  {r['sucursal']:<28}  filas={r['filas_afectadas']:>3}  monto=${r['monto_perdido']:>10,.0f}")
        print(f"\n   🔧 FIX: ejecutar  python src/consolidador.py  (actualizar_dim_fechas)")


    # ── SECCIÓN 4: Tiendas con gastos parciales (algunos meses vacíos) ───────
    print(f"\n{SEP}")
    print("[4] TIENDAS CON GASTOS EN ALGUNOS MESES PERO EN BLANCO EN OTROS")
    print("    (últimos 6 meses, meses con ventas pero gastos_total = 0)")
    print("-" * 60)
    cur.execute("""
        WITH meses AS (
            SELECT DISTINCT
                DATE_TRUNC('month', fecha::date)::date AS mes,
                sucursal
            FROM ventas
            WHERE fecha::date >= NOW() - INTERVAL '6 months'
        ),
        gastos_mes AS (
            SELECT
                DATE_TRUNC('month', fecha::date)::date AS mes,
                sucursal,
                SUM(monto) AS total_gastos
            FROM gastos
            WHERE fecha::date >= NOW() - INTERVAL '6 months'
            GROUP BY 1, 2
        )
        SELECT
            m.sucursal,
            m.mes::text,
            COALESCE(gm.total_gastos, 0) AS gastos_ese_mes
        FROM meses m
        LEFT JOIN gastos_mes gm
            ON gm.mes = m.mes
            AND lower(trim(gm.sucursal)) = lower(trim(m.sucursal))
        WHERE COALESCE(gm.total_gastos, 0) = 0
        ORDER BY m.sucursal, m.mes
    """)
    rows = cur.fetchall()
    if not rows:
        print("   ✅ No hay meses con ventas y gastos = 0 en los últimos 6 meses.")
    else:
        # Agrupar por tienda para output más limpio
        por_tienda = {}
        for r in rows:
            por_tienda.setdefault(r['sucursal'], []).append(r['mes'])
        print(f"   ⚠️  {len(por_tienda)} tiendas con meses sin gastos:\n")
        for suc, meses in sorted(por_tienda.items()):
            print(f"   📍 {suc:<30}  meses vacíos: {', '.join(meses)}")


    # ── SECCIÓN 5: Vista bi_gastos_clasificados — cobertura real ─────────────
    print(f"\n{SEP}")
    print("[5] COBERTURA EN bi_gastos_clasificados (la vista que usa Metabase/BI)")
    print("-" * 60)
    # Intentar con la vista/tabla real
    for obj in ("bi_gastos_clasificados", "v_gastos_clasificados"):
        try:
            cur.execute(f"""
                SELECT
                    sucursal,
                    COUNT(*)        AS filas,
                    SUM(monto)      AS monto_total,
                    MIN(fecha)::text AS desde,
                    MAX(fecha)::text AS hasta
                FROM {obj}
                GROUP BY sucursal
                ORDER BY monto_total DESC NULLS LAST
                LIMIT 30
            """)
            rows = cur.fetchall()
            print(f"   Fuente: {obj}  ({len(rows)} sucursales con datos)\n")
            for r in rows:
                print(f"   {r['sucursal']:<30}  filas={r['filas']:>5}  monto=${r['monto_total']:>12,.0f}  {r['desde']} → {r['hasta']}")
            break
        except psycopg2.Error as e:
            print(f"   ⚠️  {obj} no existe o error: {e}")
            conn.rollback()

    # ── SECCIÓN 6: Archivos procesados vs archivos descargados ───────────────
    print(f"\n{SEP}")
    print("[6] ARCHIVOS DE GASTOS DESCARGADOS VS PROCESADOS EN DB")
    print("-" * 60)
    cur.execute("""
        SELECT archivo
        FROM archivos_procesados
        WHERE lower(archivo) LIKE '%gasto%'
        ORDER BY fecha_proceso DESC
        LIMIT 20
    """)
    rows = cur.fetchall()
    print(f"   Últimos 20 archivos de gastos procesados en DB:")
    if not rows:
        print("   ⚠️  No hay archivos de gastos en archivos_procesados")
    for r in rows:
        print(f"   ✅ {r['archivo']}")

    # Comparar con lo que hay en disco
    import glob, pathlib
    carpeta = pathlib.Path(__file__).parent / "descargas"
    xls_gastos = sorted(carpeta.rglob("*[Gg]asto*"))
    cur.execute("SELECT archivo FROM archivos_procesados WHERE lower(archivo) LIKE '%gasto%'")
    procesados_set = {r['archivo'] for r in cur.fetchall()}
    sin_procesar = [f for f in xls_gastos if f.name not in procesados_set]

    print(f"\n   Archivos de gastos en disco       : {len(xls_gastos)}")
    print(f"   Ya procesados en DB               : {len(procesados_set)}")
    print(f"   ⚠️  Sin procesar todavía           : {len(sin_procesar)}")
    if sin_procesar:
        print()
        for f in sin_procesar[:20]:
            print(f"   🔴 {f.name}")

    print(f"\n{SEP}")
    print("  FIN DEL DIAGNÓSTICO")
    print(SEP)

    conn.close()


if __name__ == "__main__":
    run()
