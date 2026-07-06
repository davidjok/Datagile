import psycopg2
from datetime import date, timedelta

DB_CONFIG = {
    "host": "localhost",
    "port": 5433,
    "dbname": "datalive",
    "user": "postgres",
}

START = date(2025, 1, 1)
END = date(2027, 12, 31)

def main():
    conn = None
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        cur = conn.cursor()

        rows = []
        d = START
        while d <= END:
            rows.append((
                d.isoformat(),               # fecha_iso (DATE)
                d.strftime("%d%m%Y"),         # fecha_ddmmyyyy (TEXT PK)
                d.year,                       # anio
                d.month,                      # mes
                d.day,                        # dia
            ))
            d += timedelta(days=1)

        sql = """
            INSERT INTO dim_fechas (fecha_iso, fecha_ddmmyyyy, anio, mes, dia)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (fecha_ddmmyyyy) DO NOTHING
        """
        cur.executemany(sql, rows)
        conn.commit()

        total = (END - START).days + 1
        print(f"dim_fechas poblada: {total} días procesados (2025–2027).")

        cur.close()
    except Exception as e:
        if conn:
            conn.rollback()
        print(f"Error: {e}")
        raise
    finally:
        if conn:
            conn.close()

if __name__ == "__main__":
    main()
