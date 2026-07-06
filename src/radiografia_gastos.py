import csv
from database import get_pg_connection

def run_radiography():
    output_csv = 'radiografia_gastos.csv'

    query = """
    SELECT 
        COALESCE(t.nombre_datalive, g.sucursal) AS sucursal,
        COALESCE(t.modelo, 'Sin Clasificar') AS modelo,
        g.tipo_gasto AS categoria_actual,
        g.descripcion AS descripcion_cruda,
        COUNT(*) AS cantidad_veces_usado,
        ROUND(SUM(g.monto), 2) AS dinero_total_implicado
    FROM gastos g
    LEFT JOIN tiendas t ON LOWER(TRIM(g.sucursal)) = LOWER(TRIM(t.nombre_datalive))
    WHERE g.fecha >= CURRENT_DATE - INTERVAL '3 months'
    GROUP BY 
        1, 2, 3, 4
    ORDER BY 
        cantidad_veces_usado DESC, 
        dinero_total_implicado DESC;
    """

    conn = None
    try:
        conn = get_pg_connection()
        cursor = conn.cursor()
        cursor.execute(query)
        rows = cursor.fetchall()
        colnames = [desc[0] for desc in cursor.description]

        with open(output_csv, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(colnames)
            writer.writerows(rows)

        print(f"Éxito: Se han exportado {len(rows)} filas a {output_csv}")
        
        # Print sample for the user
        print("\n--- Muestra de los resultados (Primeras 10 filas) ---")
        for row in rows[:10]:
            print(row)

    except Exception as e:
        print(f"Error al ejecutar la consulta: {e}")
    finally:
        if conn:
            conn.close()

if __name__ == "__main__":
    run_radiography()
