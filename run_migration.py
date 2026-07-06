import sys
from pathlib import Path
from database import get_pg_connection

def run_migration():
    migration_file = Path("sql/migrations/20260701_migracion_supervisores_metabase.sql")
    if not migration_file.exists():
        print(f"File not found: {migration_file}")
        sys.exit(1)
        
    sql = migration_file.read_text(encoding="utf-8")
    print(f"Ejecutando migración: {migration_file.name}...")
    
    conn = get_pg_connection()
    try:
        cur = conn.cursor()
        cur.execute(sql)
        conn.commit()
        print("✅ Migración ejecutada con éxito.")
    except Exception as e:
        conn.rollback()
        print(f"❌ Error al ejecutar la migración: {e}")
        sys.exit(1)
    finally:
        conn.close()

if __name__ == '__main__':
    run_migration()
