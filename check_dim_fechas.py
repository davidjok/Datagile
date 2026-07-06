from database import get_pg_connection
conn = get_pg_connection()
cur = conn.cursor()
cur.execute("SELECT column_name, data_type FROM information_schema.columns WHERE table_name = 'dim_fechas'")
for row in cur.fetchall(): print(row)
