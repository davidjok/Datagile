#!/usr/bin/env python3
"""
clean_taxonomy.py
=================
Script forense para la reclasificación masiva de gastos en PostgreSQL (VPS Hostinger).
Lee un archivo Excel ('taxonomia.xlsx' por defecto) y actualiza la tabla de 'gastos'
reemplazando la categoría por la 'Categoria_Homologada' basada en 'Concepto_Crudo'
(soporta coincidencia exacta o patrones LIKE/ILIKE).

Uso:
    # 1. Ver qué registros se actualizarían sin modificar la base de datos (Modo Seguro)
    python clean_taxonomy.py --preview

    # 2. Aplicar los cambios en la base de datos del VPS
    python clean_taxonomy.py --aplicar

    # 3. Especificar un archivo Excel diferente
    python clean_taxonomy.py --aplicar --file mi_archivo.xlsx

    # 4. Conectarse a la base de datos local (o vía túnel SSH manual en puerto 5433)
    python clean_taxonomy.py --aplicar --local

    # 5. Ejecutar la re-materialización de las vistas BI en Metabase al finalizar
    python clean_taxonomy.py --aplicar --materializar
"""

import os
import sys
import argparse
from pathlib import Path
import openpyxl
import psycopg2
from psycopg2 import extras
from dotenv import load_dotenv

# Cargar variables de entorno del archivo .env y .env.staging de la raíz del proyecto
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")
if os.path.exists(BASE_DIR / ".env.staging"):
    load_dotenv(BASE_DIR / ".env.staging")

# Configuración por defecto
EXCEL_DEFAULT = "taxonomia.xlsx"

# Configuración de base de datos extraída de variables de entorno
DB_HOST_VPS = os.getenv("HOSTINGER_IP") or "145.223.81.127"
DB_PORT_DEFAULT = os.getenv("POSTGRES_CLUSTER_PORT") or os.getenv("DB_PORT") or "5433"
DB_NAME_DEFAULT = os.getenv("DB_NAME_TDE") or os.getenv("DB_NAME") or "postgres_datalive"
DB_USER_DEFAULT = os.getenv("DB_USER") or "auditflow_admin"
DB_PASS_DEFAULT = os.getenv("DB_PASSWORD") or os.getenv("DB_PASS") or "tu_password_seguro"


def leer_excel(excel_path):
    """
    Lee el archivo Excel y retorna una lista de tuplas con (concepto, categoria).
    Auto-detecta las columnas 'Concepto_Crudo' y 'Categoria_Homologada'.
    """
    if not os.path.exists(excel_path):
        print(f"❌ Error: El archivo Excel no existe en: {excel_path}")
        print("Asegúrate de colocar el archivo Excel en la misma carpeta o usar el flag --file.")
        sys.exit(1)
        
    wb = openpyxl.load_workbook(excel_path, read_only=True, data_only=True)
    ws = wb.active  # Toma la primera pestaña activa
    print(f"📖 Leyendo Excel: {excel_path} (Hoja: '{ws.title}')")
    
    rows = list(ws.iter_rows(values_only=True))
    wb.close()
    
    if not rows:
        print("❌ Error: El archivo Excel está vacío.")
        sys.exit(1)
        
    # Buscar cabeceras en la primera fila
    header = [str(cell).strip().lower() if cell is not None else "" for cell in rows[0]]
    
    col_concepto_idx = None
    col_categoria_idx = None
    
    # Buscar índices basados en palabras clave comunes
    for idx, col_name in enumerate(header):
        normalized = col_name.replace("_", " ").replace("á", "a").replace("é", "e").replace("í", "i").replace("ó", "o").replace("ú", "u")
        if "concepto" in normalized or "crudo" in normalized:
            col_concepto_idx = idx
        elif "categoria" in normalized or "homologada" in normalized:
            col_categoria_idx = idx
            
    # Fallback posicional si no se encuentran por nombre de cabecera
    if col_concepto_idx is None:
        col_concepto_idx = 0
        print(f"⚠️ Cabecera 'Concepto_Crudo' no encontrada. Usando columna 1 (columna '{rows[0][0]}').")
    else:
        print(f"✅ Columna detectada para Concepto: '{rows[0][col_concepto_idx]}' (Columna {col_concepto_idx + 1})")
        
    if col_categoria_idx is None:
        col_categoria_idx = 1 if len(header) > 1 else 0
        print(f"⚠️ Cabecera 'Categoria_Homologada' no encontrada. Usando columna {col_categoria_idx + 1} (columna '{rows[0][col_categoria_idx]}').")
    else:
        print(f"✅ Columna detectada para Categoría: '{rows[0][col_categoria_idx]}' (Columna {col_categoria_idx + 1})")
        
    rules = []
    for r_idx, row in enumerate(rows[1:], start=2):
        if not row or all(cell is None for cell in row):
            continue
            
        concepto = row[col_concepto_idx]
        categoria = row[col_categoria_idx]
        
        if concepto is not None and categoria is not None:
            rules.append({
                "linea": r_idx,
                "concepto": str(concepto).strip(),
                "categoria": str(categoria).strip()
            })
            
    print(f"📋 Encontrados {len(rules)} registros válidos en el Excel.")
    return rules

def conectar_db(args):
    """Establece conexión a la base de datos PostgreSQL en base a los argumentos."""
    host = args.db_host or DB_HOST_VPS
    port = args.db_port or DB_PORT_DEFAULT
    dbname = args.db_name or DB_NAME_DEFAULT
    user = args.db_user or DB_USER_DEFAULT
    password = args.db_pass or DB_PASS_DEFAULT
    
    if args.local:
        host = "localhost"
        port = "5433"  # Puerto por defecto de docker-compose local
        
    print(f"🔌 Conectando a PostgreSQL en {host}:{port} ({dbname}) como '{user}'...")
    try:
        conn = psycopg2.connect(
            host=host,
            port=port,
            database=dbname,
            user=user,
            password=password,
            connect_timeout=10
        )
        print("✅ Conexión establecida con éxito.")
        return conn
    except Exception as e:
        print(f"❌ Error al conectar a la base de datos: {e}")
        print("\n💡 Sugerencias de resolución:")
        print("  1. Verifica que las credenciales en tu archivo .env o .env.staging sean correctas.")
        print("  2. Si estás intentando conectar al VPS, verifica que el puerto 5433 esté abierto y acepte conexiones externas.")
        print("  3. Si estás usando macOS, debido a restricciones TCC, puedes levantar un túnel SSH manual en tu terminal:")
        print(f"     ssh -L 5433:localhost:5433 root@{host}")
        print("     Y luego correr este script con el flag --local.")
        sys.exit(1)

def materializar_vistas_bi(conn):
    """
    Fuerza la recreación de las tablas físicas bi_* en PostgreSQL.
    Esto actualiza instantáneamente los paneles y dashboards en Metabase.
    """
    print("\n🔄 Iniciando materialización de vistas BI (tablas snapshot bi_*)...")
    cur = conn.cursor()
    
    # Vistas analíticas afectadas por reclasificación de gastos
    vistas_a_materializar = [
        ("v_gastos_clasificados", "bi_gastos_clasificados"),
        ("v_kpis_diarios", "bi_kpis_diarios"),
        ("v_anomalias_operativas", "bi_anomalias_operativas"),
        ("v_store_scoring", "bi_store_scoring"),
        ("v_auditoria_nominas", "bi_auditoria_nominas"),
    ]
    
    for view, table in vistas_a_materializar:
        print(f"   Recreando tabla: {table} desde vista {view}...")
        try:
            # Eliminar anterior
            cur.execute(f"DROP TABLE IF EXISTS {table} CASCADE;")
            # Crear nueva desde la vista curada
            cur.execute(f"CREATE TABLE {table} AS SELECT * FROM {view};")
            # Añadir índices para optimizar búsquedas en Metabase
            cur.execute(f"CREATE INDEX IF NOT EXISTS idx_{table}_fecha ON {table}(fecha);")
            cur.execute(f"CREATE INDEX IF NOT EXISTS idx_{table}_sucursal ON {table}(sucursal);")
            if "scoring" not in table:
                cur.execute(f"CREATE INDEX IF NOT EXISTS idx_{table}_modelo ON {table}(modelo);")
                cur.execute(f"CREATE INDEX IF NOT EXISTS idx_{table}_supervisor ON {table}(supervisor);")
            conn.commit()
            print(f"   ✅ Snapshot {table} recreado con índices.")
        except Exception as e:
            conn.rollback()
            print(f"   ❌ ERROR al materializar {table}: {e}")
            
    print("✅ Materialización analítica de Metabase finalizada.")

def main():
    parser = argparse.ArgumentParser(description="Script forense de reclasificación de taxonomía de gastos.")
    parser.add_argument("--preview", action="store_true", help="Modo seguro: Muestra coincidencias y montos sin guardar cambios.")
    parser.add_argument("--aplicar", action="store_true", help="Aplica la clasificación modificando la base de datos.")
    parser.add_argument("--file", type=str, default=EXCEL_DEFAULT, help="Ruta personalizada del archivo Excel de taxonomía.")
    parser.add_argument("--local", action="store_true", help="Usa localhost:5433 como host (túnel local o docker).")
    parser.add_argument("--vps", action="store_true", help="Fuerza la conexión directa al VPS IP (por defecto si no se pasa --local).")
    parser.add_argument("--materializar", action="store_true", help="Recrea las vistas materializadas bi_* al finalizar.")
    
    # Overrides manuales de conexión por línea de comandos
    parser.add_argument("--db-host", type=str, help="Override Host de la DB.")
    parser.add_argument("--db-port", type=str, help="Override Puerto de la DB.")
    parser.add_argument("--db-name", type=str, help="Override Nombre de la DB.")
    parser.add_argument("--db-user", type=str, help="Override Usuario de la DB.")
    parser.add_argument("--db-pass", type=str, help="Override Password de la DB.")
    
    args = parser.parse_args()
    
    if not args.preview and not args.aplicar:
        print("⚠️  Debes especificar una acción: --preview (modo seguro) o --aplicar (modificar base de datos).")
        parser.print_help()
        sys.exit(0)
        
    print("=" * 75)
    print("           CONTRASIGNAL — RECLASIFICADOR FORENSE DE TAXONOMÍA DE GASTOS")
    print("=" * 75)
    print(f"Acción       : {'APLICAR CAMBIOS (¡Cuidado!)' if args.aplicar else 'VISTA PREVIA (Dry Run)'}")
    print(f"Excel origen : {args.file}")
    
    # 1. Cargar datos del Excel
    excel_rules = leer_excel(args.file)
    
    # 2. Conectar a PostgreSQL
    conn = conectar_db(args)
    cur = conn.cursor()
    
    print("\n🔍 Analizando coincidencia en base de datos...")
    
    total_db_actualizados = 0
    total_monto_afectado = 0.0
    registros_actualizados_detalle = []
    
    try:
        for idx, rule in enumerate(excel_rules, start=1):
            concepto = rule["concepto"]
            categoria = rule["categoria"]
            
            # Determinar tipo de coincidencia (LIKE o Exacto)
            es_like = '%' in concepto or '_' in concepto
            
            # Consultar cuántos registros coinciden antes de aplicar
            if es_like:
                query_select = "SELECT COUNT(*), COALESCE(SUM(monto), 0) FROM gastos WHERE descripcion ILIKE %s"
                cur.execute(query_select, (concepto,))
            else:
                query_select = "SELECT COUNT(*), COALESCE(SUM(monto), 0) FROM gastos WHERE LOWER(TRIM(descripcion)) = LOWER(TRIM(%s))"
                cur.execute(query_select, (concepto,))
                
            match_count, match_monto = cur.fetchone()
            
            if match_count > 0:
                total_db_actualizados += match_count
                total_monto_afectado += float(match_monto)
                tipo_match_str = "LIKE" if es_like else "Exacto"
                print(f"   [{idx}/{len(excel_rules)}] '{concepto}' ({tipo_match_str}) → Categorizar como '{categoria}' "
                      f"(Coincide con {match_count} ticket(s) | total: ${float(match_monto):,.2f} ARS)")
                
                # Si se ejecuta con --aplicar, hacer la modificación real
                if args.aplicar:
                    # De acuerdo con CLAUDE.md, no tocamos tipo_gasto original.
                    # Se modifica tipo_gasto_auto (clasificador auto) y categoria_niif_1 (Metabase view)
                    if es_like:
                        query_update = """
                            UPDATE gastos 
                            SET tipo_gasto_auto = %s,
                                categoria_niif_1 = %s
                            WHERE descripcion ILIKE %s
                        """
                        cur.execute(query_update, (categoria, categoria, concepto))
                    else:
                        query_update = """
                            UPDATE gastos 
                            SET tipo_gasto_auto = %s,
                                categoria_niif_1 = %s
                            WHERE LOWER(TRIM(descripcion)) = LOWER(TRIM(%s))
                        """
                        cur.execute(query_update, (categoria, categoria, concepto))
                    
                    registros_actualizados_detalle.append((concepto, match_count, match_monto))
            else:
                # No coincide con ningún ticket en la base de datos
                tipo_match_str = "LIKE" if es_like else "Exacto"
                print(f"   [{idx}/{len(excel_rules)}] '{concepto}' ({tipo_match_str}) → Sin coincidencias en la DB actualmente.")
                
        # Confirmación de la transacción
        if args.aplicar:
            conn.commit()
            print(f"\n🚀 ¡ÉXITO! Se han actualizado {total_db_actualizados} registros de gastos en PostgreSQL.")
            print(f"   Monto total re-clasificado: ${total_monto_afectado:,.2f} ARS")
            
            # Re-materializar si se solicitó
            if args.materializar:
                materializar_vistas_bi(conn)
            else:
                print("\n💡 Nota: Ejecuta este script con el flag '--materializar' o corre 'python metabase_tools/materialize_bi_views.py' "
                      "en el VPS para ver los cambios reflejados en Metabase.")
        else:
            print("\n🔍 FIN DE VISTA PREVIA (Dry Run)")
            print(f"   Total de registros que se actualizarán: {total_db_actualizados}")
            print(f"   Monto financiero total a impactar:      ${total_monto_afectado:,.2f} ARS")
            print("💡 Ejecuta de nuevo añadiendo el flag '--aplicar' para guardar los cambios.")
            
    except Exception as e:
        conn.rollback()
        print(f"\n❌ ERROR CRÍTICO durante el proceso de actualización: {e}")
        sys.exit(1)
    finally:
        cur.close()
        conn.close()
        print("\n🔌 Conexión cerrada.")

if __name__ == "__main__":
    main()
