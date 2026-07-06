"""
Limpia archivos_procesados de archivos de gastos vacíos (Mayo 9+).

Ejecutar DESPUÉS de que el endpoint de Datalive vuelva a funcionar,
para permitir que el consolidador reimporte los datos.

Uso:
    source venv/bin/activate
    python scripts/limpiar_gastos_procesados.py          # modo dry-run
    python scripts/limpiar_gastos_procesados.py --ejecutar  # borra de verdad
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from database import get_pg_connection

def main():
    conn = get_pg_connection()
    cur = conn.cursor()

    # Archivos de anti_fraude marcados como procesados (potencialmente vacíos)
    cur.execute("""
        SELECT archivo FROM archivos_procesados
        WHERE archivo ~ '^\d{8}_Gastos_por_periodo_.+\.xls$'
           OR archivo ~ '^\d{8}_Reporte_decomisos_.+\.xls$'
           OR archivo ~ '^\d{8}_Ingresos_de_mercaderia_.+\.xls$'
        ORDER BY archivo
    """)
    rows = cur.fetchall()
    total = len(rows)

    if total == 0:
        print("✅ No hay archivos de anti_fraude en archivos_procesados.")
        return

    # Filtrar solo desde Mayo 9 en adelante (20260509)
    target = [r[0] for r in rows
              if r[0].startswith("20260509") or r[0] >= "20260509"]

    ejecutar = "--ejecutar" in sys.argv

    print(f"📋 Archivos anti_fraude en archivos_procesados: {total}")
    print(f"🎯 A eliminar (Mayo 9+): {len(target)}")
    for a in sorted(target):
        print(f"   {'🗑️' if ejecutar else '  '} {a}")

    if ejecutar:
        confirm = input(f"\n⚠️  Borrar {len(target)} registros? (si/no): ")
        if confirm.lower() != "si":
            print("Cancelado.")
            return

        cur.execute("""
            DELETE FROM archivos_procesados
            WHERE archivo ~ '^\d{8}_Gastos_por_periodo_.+\.xls$'
               OR archivo ~ '^\d{8}_Reporte_decomisos_.+\.xls$'
               OR archivo ~ '^\d{8}_Ingresos_de_mercaderia_.+\.xls$'
        """)
        conn.commit()
        print(f"✅ {cur.rowcount} registros eliminados.")
    else:
        print("\n💡 Modo dry-run. Agregá --ejecutar para borrar.")

    conn.close()

if __name__ == "__main__":
    main()
