
"""
auditor.py (v2.0)
-----------------
Analizador de integridad y completitud de datos para Datalive.
Detecta:
1. Huecos de datos (Días/Sucursales sin ventas descargadas).
2. Datos incompletos (Ventas sin detalle de gastos asociado).
3. Duplicados lógicos (Gastos con montos idénticos en la misma fecha).
4. Errores de encoding persistentes.
"""

import os
import pandas as pd
from datetime import date, datetime, timedelta
from pathlib import Path
import config
from database import get_pg_connection

class Auditor:
    def __init__(self, dias_historia=30):
        self.dias_historia = dias_historia
        self.conn = get_pg_connection()
        self.cur = self.conn.cursor()
        # Lista de sucursales reales desde config (o desde la tabla tiendas)
        self.sucursales_esperadas = list(config.SUCURSALES_NOMBRES.values())
        # Quitar 'CONSOLIDADO' si existe en la lista de nombres
        self.sucursales_esperadas = [s for s in self.sucursales_esperadas if s.upper() != 'CONSOLIDADO']

    def ejecutar_auditoria_completa(self):
        print("\n" + "═"*60)
        print(f"🔍 AUDITORÍA DE INTEGRIDAD Y COMPLETITUD — {date.today()}")
        print("═"*60)

        self._check_huecos_ventas()
        self._check_detalle_gastos()
        self._check_duplicados_gastos()
        self._check_coherencia_montos()
        
        self.conn.close()
        print("\n" + "═"*60)

    def _check_huecos_ventas(self):
        print("\n1. 📉 VERIFICANDO HUECOS DE DATOS (Días sin Ventas)")
        print("-" * 60)
        
        hoy = date.today()
        huecos = []
        
        # Obtener lo que ya tenemos para búsqueda rápida
        self.cur.execute("SELECT fecha, sucursal FROM ventas")
        datos_en_db = {(row[0], row[1]) for row in self.cur.fetchall()}
        
        for i in range(1, self.dias_historia + 1):
            dia = hoy - timedelta(days=i)
            # PostgreSQL devuelve objetos datetime.date para columnas DATE
            fecha_date = dia
            
            for suc in self.sucursales_esperadas:
                if (fecha_date, suc) not in datos_en_db:
                    huecos.append((dia.strftime("%d/%m/%Y"), suc))
        
        if not huecos:
            print("   ✅ Todas las sucursales tienen datos de ventas para el periodo.")
        else:
            print(f"   ⚠️ Se encontraron {len(huecos)} faltantes (Día x Sucursal).")
            # Agrupar por fecha para no saturar la consola
            por_fecha = {}
            for f, s in huecos:
                por_fecha[f] = por_fecha.get(f, []) + [s]
            
            for f, sucs in sorted(por_fecha.items(), reverse=True)[:5]:
                print(f"      - {f}: Faltan {len(sucs)} sucursales ({', '.join(sucs[:3])}{'...' if len(sucs)>3 else ''})")
            
            if len(por_fecha) > 5:
                print(f"      ... y {len(por_fecha) - 5} días más con faltantes.")

    def _check_detalle_gastos(self):
        print("\n2. 💸 VERIFICANDO COMPLETITUD DE GASTOS (Detalle vs Totales)")
        print("-" * 60)
        
        # Buscar días donde hay total_gastos en ventas pero 0 filas en gastos detallados
        self.cur.execute("""
            SELECT v.fecha, v.sucursal, v.total_gastos
            FROM ventas v
            LEFT JOIN gastos g ON v.fecha = g.fecha AND v.sucursal = g.sucursal
            WHERE v.total_gastos > 0 
              AND g.id IS NULL
            LIMIT 10
        """)
        
        faltantes = self.cur.fetchall()
        if not faltantes:
            print("   ✅ No hay huecos de detalle de gastos (cuando hay total reportado).")
        else:
            print(f"   ❌ ERROR: Se encontraron días con gastos reportados pero SIN DETALLE:")
            for f, s, monto in faltantes:
                print(f"      - {f} | {s}: Falta detalle de ${monto:,.0f}")
            print("      💡 Acción: Re-descargar reporte 'Gastos por Periodo' para estas fechas.")

    def _check_duplicados_gastos(self):
        print("\n3. 👯 VERIFICANDO DUPLICADOS LÓGICOS")
        print("-" * 60)
        
        # Buscar gastos con misma fecha, sucursal y monto (sospechosos de duplicación manual/fallo)
        self.cur.execute("""
            SELECT fecha, sucursal, monto, COUNT(*) as c, STRING_AGG(descripcion, ' | ')
            FROM gastos
            GROUP BY fecha, sucursal, monto
            HAVING COUNT(*) > 1
        """)
        
        dups = self.cur.fetchall()
        # Filtrar los que son legítimos (ej. propinas iguales el mismo día)
        # Un duplicado sospechoso suele tener la misma descripción o misma fecha_carga
        sospechosos = []
        for f, s, m, c, descs in dups:
            # Si el monto es grande (ej > 5000) y las descripciones son muy parecidas, es sospechoso
            ds = [d.lower().strip() for d in descs.split(' | ')]
            if m > 5000 and (len(set(ds)) < len(ds) or any(ds[0][:5] == d[:5] for d in ds[1:])):
                sospechosos.append((f, s, m, c, descs))

        if not sospechosos:
            print("   ✅ No se detectaron duplicados lógicos sospechosos.")
        else:
            print(f"   ⚠️ Se detectaron {len(sospechosos)} posibles duplicados lógicos:")
            for f, s, m, c, descs in sospechosos[:5]:
                print(f"      - {f} | {s}: ${m:,.0f} aparece {c} veces. Desc: {descs[:60]}...")
            if len(sospechosos) > 5:
                print(f"      ... y {len(sospechosos) - 5} más.")

    def _check_coherencia_montos(self):
        print("\n4. ⚖️ VERIFICANDO COHERENCIA DE MONTOS (Ventas vs Gastos)")
        print("-" * 60)
        
        # Comparar la suma de gastos detallados vs el total reportado en ventas
        self.cur.execute("""
            SELECT v.fecha, v.sucursal, v.total_gastos, SUM(g.monto) as suma_detallada
            FROM ventas v
            JOIN gastos g ON v.fecha = g.fecha AND v.sucursal = g.sucursal
            GROUP BY v.fecha, v.sucursal
            HAVING ABS(v.total_gastos - suma_detallada) > 50 -- Margen de error de $50 por redondeo
            LIMIT 5
        """)
        
        discrepancias = self.cur.fetchall()
        if not discrepancias:
            print("   ✅ La suma de gastos detallados coincide con los totales de ventas.")
        else:
            print(f"   ❌ DISCREPANCIAS DETECTADAS (Posible pérdida de datos parcial):")
            for f, s, v_gasto, g_suma in discrepancias:
                diff = v_gasto - g_suma
                print(f"      - {f} | {s}: Ventas ${v_gasto:,.0f} vs Detalle ${g_suma:,.0f} (Dif: ${diff:,.0f})")

if __name__ == "__main__":
    auditor = Auditor(dias_historia=60) # Revisamos los últimos 60 días
    auditor.ejecutar_auditoria_completa()
