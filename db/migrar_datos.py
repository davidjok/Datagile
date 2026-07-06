import sqlite3
import psycopg2
from psycopg2 import extras
import os

# Configuración
SQLITE_DB = "datalive.db"
PG_CONFIG = {
    "dbname": "datalive",
    "user": "postgres",
    "password": "tu_password_seguro",
    "host": "localhost",
    "port": "5433"
}

def migrate():
    try:
        # 1. Conectar a ambas bases de datos
        print(f"--- Conectando a SQLite ({SQLITE_DB}) ---")
        sl_conn = sqlite3.connect(SQLITE_DB)
        sl_cur = sl_conn.cursor()

        print(f"--- Conectando a PostgreSQL ({PG_CONFIG['host']}) ---")
        pg_conn = psycopg2.connect(**PG_CONFIG)
        pg_cur = pg_conn.cursor()

        # 2. Obtener lista de tablas (excluyendo vistas y tablas internas)
        sl_cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';")
        tables = [row[0] for row in sl_cur.fetchall()]

        for table in tables:
            print(f"\nMigrando tabla: {table}")
            
            # Obtener datos de SQLite
            sl_cur.execute(f"SELECT * FROM {table}")
            rows = sl_cur.fetchall()
            
            if not rows:
                print(f"  - Sin datos para migrar.")
                continue

            # Obtener nombres de columnas
            columns = [description[0] for description in sl_cur.description]
            
            # Preparar la query de inserción para Postgres
            # Usamos %s como placeholder para psycopg2
            placeholders = ",".join(["%s"] * len(columns))
            col_names = ",".join(columns)
            
            # Manejar conflictos (ID o PRIMARY KEY) para que sea re-ejecutable
            # Si tiene ID, usamos eso, si no, depende de la tabla.
            # Para simplificar la migración inicial, vaciamos la tabla destino o usamos TRUNCATE si fuera necesario.
            # Pero como es la primera vez, un INSERT simple basta.
            
            insert_query = f"INSERT INTO {table} ({col_names}) VALUES ({placeholders})"
            
            # Ejecución masiva
            print(f"  - Insertando {len(rows)} registros...")
            extras.execute_batch(pg_cur, insert_query, rows)
            
            print(f"  - Tabla {table} migrada con éxito.")

        # 3. Confirmar cambios
        pg_conn.commit()
        print("\n--- MIGRACIÓN COMPLETADA CON ÉXITO ---")

    except Exception as e:
        print(f"\n❌ ERROR DURANTE LA MIGRACIÓN: {e}")
        if 'pg_conn' in locals():
            pg_conn.rollback()
    finally:
        if 'sl_conn' in locals(): sl_conn.close()
        if 'pg_conn' in locals(): pg_conn.close()

if __name__ == "__main__":
    migrate()
