import psycopg2
import os
import pandas as pd
from dotenv import load_dotenv
import datetime
from pathlib import Path

load_dotenv()

def generate_risk_excel():
    conn = psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "15433"),
        dbname=os.getenv("DB_NAME", "postgres_datalive"),
        user=os.getenv("DB_USER", "app_user"),
        password=os.environ["DB_PASSWORD"]  # obligatorio en .env — nunca hardcodear
    )

    query = """
    WITH RankedAlerts AS (
        SELECT 
            t.supervisor, 
            t.modelo AS tipo_tienda, 
            a.sucursal, 
            CASE 
                WHEN a.severidad = 'CRITICO' THEN 'Rojo' 
                WHEN a.severidad = 'ADVERTENCIA' THEN 'Amarillo' 
                ELSE 'Amarillo' 
            END AS gravedad,
            a.tipo_alerta, 
            a.detalle AS metrica_tecnica,
            ROW_NUMBER() OVER(PARTITION BY a.sucursal ORDER BY a.fecha DESC, a.severidad DESC) as rn
        FROM v_alertas_auditoria a
        JOIN tiendas t ON a.sucursal = t.nombre_datalive
        WHERE a.fecha::date >= CURRENT_DATE - INTERVAL '30 days'
    )
    SELECT * FROM RankedAlerts WHERE rn <= 3
    ORDER BY supervisor, sucursal, gravedad DESC;
    """
    
    # Suprimir warning de pandas SQLAlchemy en scripts simples
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', UserWarning)
        df = pd.read_sql(query, conn)
        
    conn.close()

    if df.empty:
        print("No hay alertas en los ultimos 7 dias.")
        df = pd.DataFrame(columns=['supervisor', 'tipo_tienda', 'sucursal', 'gravedad', 'tipo_alerta', 'metrica_tecnica'])

    def derive_action(row):
        detalle = str(row['metrica_tecnica']).lower()
        if 'gasto inusual' in detalle or 'monto mayor' in detalle:
            return 'Pide el ticket fisico de la compra'
        elif 'ventas' in detalle or 'merma' in detalle:
            return 'Revisa con el equipo a que se debe la variacion de mermas/ventas'
        else:
            return 'Revisa con el equipo a que se debe la variacion de gastos'

    df['accion_supervisor'] = df.apply(derive_action, axis=1)
    df['estado_resolucion'] = ''
    df['derivado_a'] = ''
    df['notas_central'] = ''

    if 'rn' in df.columns:
        df = df.drop(columns=['rn'])

    # Rename columns to match exact user request headers
    df = df.rename(columns={
        'metrica_tecnica': 'metrica_tecnica',
        'accion_supervisor': 'accion_supervisor',
        'estado_resolucion': 'estado_resolucion',
        'notas_central': 'notas_central'
    })

    output_path = Path("artifacts/Alertas_Loss_Prevention_Email.xlsx")
    output_path.parent.mkdir(exist_ok=True)
    df.to_excel(output_path, index=False)
    print(f"Archivo Excel generado en: {output_path}")
    return str(output_path)

if __name__ == "__main__":
    generate_risk_excel()
