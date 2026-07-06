#!/usr/bin/env python3
"""
smoke_test.py — Smoke test para verificar salud de base de datos y carga de hoy.
=============================================================================
Se ejecuta al final del pipeline para verificar:
1. Conectividad a la Base de Datos (SELECT 1).
2. Que existan registros de ventas cargados hoy o correspondientes a la fecha procesada.
"""

import os
import sys
import datetime
from database import get_pg_connection
from alerts import send_alert

def main():
    print("🔍 Iniciando Smoke Test del Pipeline...")
    conn = None
    try:
        # 1. Verificar conexión a base de datos (SELECT 1)
        conn = get_pg_connection()
        with conn.cursor() as cur:
            cur.execute("SELECT 1;")
            res = cur.fetchone()
            if not res or res[0] != 1:
                raise Exception("SELECT 1 no retornó 1.")
        print("✅ SELECT 1 exitoso. Base de datos respondiendo.")
    except Exception as e:
        error_msg = "Fallo crítico de conexión a la Base de Datos en Smoke Test."
        print(f"❌ {error_msg}: {e}")
        send_alert(error_msg, e)
        sys.exit(1)

    try:
        # 2. Verificar inserción de al menos un registro en la tabla de ventas
        today_str = datetime.date.today().isoformat()
        target_date = os.getenv("FECHA_OBJETIVO")
        
        # Buscamos registros en la tabla 'ventas' que:
        # - Hayan sido cargados hoy (fecha_carga empiece con YYYY-MM-DD de hoy)
        # - O su fecha de ventas coincida con la fecha objetivo (o hoy)
        with conn.cursor() as cur:
            query = """
                SELECT COUNT(*) 
                FROM ventas 
                WHERE fecha_carga LIKE %s 
                   OR fecha = %s 
                   OR (%s IS NOT NULL AND fecha = %s);
            """
            cur.execute(query, (f"{today_str}%", today_str, target_date, target_date))
            count = cur.fetchone()[0]
            
            if count == 0:
                raise Exception(
                    f"No se encontraron registros de ventas ingresados hoy ({today_str}) "
                    f"o con fecha de venta igual a hoy/objetivo ({target_date or today_str})."
                )
            
        print(f"✅ Smoke Test exitoso: Se encontraron {count} registros de ventas válidos.")
        conn.close()
        print("🎉 Todos los checks del Smoke Test pasaron exitosamente.")
        sys.exit(0)
        
    except Exception as e:
        error_msg = "Fallo de validación de datos en Smoke Test (cero registros de venta cargados)."
        print(f"❌ {error_msg}: {e}")
        send_alert(error_msg, e)
        if conn:
            try:
                conn.close()
            except Exception:
                pass
        sys.exit(1)

if __name__ == "__main__":
    main()
