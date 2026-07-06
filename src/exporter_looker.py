import os
import pandas as pd
from pathlib import Path
from database import get_pg_connection
import config

# Carpeta de salida separada por tenant
OUTPUT_DIR = os.path.join("looker_studio", config.TENANT_ID)

def export_to_looker():
    """
    Exporta las tablas y vistas principales de PostgreSQL a archivos CSV 
    preparados para ser consumidos por Looker Studio.
    """
    if not os.path.exists(OUTPUT_DIR):
        os.makedirs(OUTPUT_DIR)
        print(f"📁 Carpeta creada: {OUTPUT_DIR}")

    try:
        conn = get_pg_connection()
    except Exception as e:
        print(f"❌ Error conectando a PostgreSQL: {e}")
        return
    
    # Lista de tablas y vistas a exportar
    entities = [
        "v_ventas_tiendas",
        "tiendas",
        "ventas",
        "gastos",
        "comandas",
        "decomisos",
        "ingresos_mercaderia",
        "comprobantes_iva"
    ]

    print(f"🚀 Iniciando exportación para Looker Studio ({config.NOMBRE_FRANQUICIA})...")
    
    for entity in entities:
        try:
            print(f"📊 Exportando {entity}...", end=" ")
            df = pd.read_sql_query(f"SELECT * FROM {entity}", conn)
            
            if 'fecha' in df.columns:
                df['fecha'] = pd.to_datetime(df['fecha'], errors='coerce').dt.strftime('%Y-%m-%d')
            
            output_file = os.path.join(OUTPUT_DIR, f"{entity}.csv")
            df.to_csv(output_file, index=False, encoding='utf-8-sig')
            print(f"✅ {len(df)} filas guardadas en {output_file}")
            
        except Exception as e:
            print(f"❌ Error al exportar {entity}: {e}")

    conn.close()
    print("\n✨ Exportación finalizada.")
    print(f"📍 Los archivos están listos en la carpeta: {os.path.abspath(OUTPUT_DIR)}")
    print("\n💡 Próximos pasos para Looker Studio:")
    print("1. Sube estos archivos CSV a una carpeta en Google Drive.")
    print("2. En Looker Studio, crea una nueva fuente de datos usando el conector 'Google Drive' o 'Archivo subido'.")
    print("3. Conecta 'v_ventas_tiendas.csv' como tu tabla principal.")

if __name__ == "__main__":
    export_to_looker()
