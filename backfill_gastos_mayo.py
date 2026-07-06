"""
backfill_gastos_mayo.py
=======================
Script de backfill puntual para recuperar gastos faltantes (2026-05-09 al 2026-05-24).

Estrategia:
  - Usa el ReportAgent en modo AJAX para descargar el reporte consolidado de gastos
    DIA A DIA (FechaDesde = FechaHasta = dia_objetivo).
  - Consolida los archivos descargados a PostgreSQL local (puerto 5433).
  - Lleva registro de qué días ya se procesaron.

Uso:
  source venv/bin/activate
  PYTHONPATH=. python backfill_gastos_mayo.py
"""

import asyncio
import sys
import os
from datetime import datetime, timedelta, date
from pathlib import Path

# ── PostgreSQL connection settings ─────────────────────────

import config
from core.browser import BrowserSession
from core.logger import get_logger
from agents.auth_agent import AuthAgent
from agents.anti_fraude_agent import AntiFraudeAgent

import psycopg2

log = get_logger("BackfillGastosMayo")


from database import get_pg_connection

def conectar_local():
    return get_pg_connection()


def get_dias_faltantes(conn):
    """Retorna la lista de fechas con datos faltantes en la tabla gastos."""
    # Rango objetivo: 2026-05-09 → ayer
    fecha_inicio = date(2026, 5, 9)
    fecha_fin = date.today() - timedelta(days=1)
    
    with conn.cursor() as cur:
        cur.execute("""
            SELECT DISTINCT fecha::date FROM gastos
            WHERE fecha::date >= %s AND fecha::date <= %s
            ORDER BY fecha::date
        """, (fecha_inicio, fecha_fin))
        fechas_con_datos = {row[0] for row in cur.fetchall()}
    
    dias_totales = []
    d = fecha_inicio
    while d <= fecha_fin:
        # Solo días de semana (lunes a sábado — domingo la cadena no opera)
        if d.weekday() < 6:  # 0=lun ... 5=sab, 6=dom
            dias_totales.append(d)
        d += timedelta(days=1)
    
    faltantes = [d for d in dias_totales if d not in fechas_con_datos]
    return faltantes, fechas_con_datos


def consolidar_dia(conn, carpeta_af: Path, fecha: date):
    """Consolida los archivos XLS de un día específico a PostgreSQL."""
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    
    # Importar consolidador con la conexión local
    from src.consolidador import procesar_carpeta_gastos_af
    
    # Buscar archivos del día específico
    fecha_str = fecha.strftime("%Y%m%d")
    archivos = list(carpeta_af.glob(f"{fecha_str}_Gastos_por_periodo_*.xls"))
    
    if not archivos:
        log.warning(f"  ⚠️  No hay archivos para {fecha_str} en {carpeta_af}")
        return 0
    
    log.info(f"  📂 {len(archivos)} archivos para {fecha.strftime('%d/%m/%Y')}")
    
    # Filtrar los que tienen datos reales (> 1000 bytes)
    archivos_validos = [a for a in archivos if a.stat().st_size > 1000]
    log.info(f"  ✅ {len(archivos_validos)} con datos reales")
    
    count = 0
    for archivo in archivos_validos:
        try:
            n = _insertar_gastos_af(conn, archivo, fecha)
            count += n
        except Exception as e:
            log.error(f"  ❌ Error en {archivo.name}: {e}")
    
    return count


def _insertar_gastos_af(conn, archivo: Path, fecha: date) -> int:
    """Lee un archivo XLS de anti_fraude y lo inserta en PostgreSQL."""
    import pandas as pd
    import re
    
    try:
        # Los archivos generados por AntiFraudeAgent son Excel (openpyxl) con extensión .xls
        # Intentar como HTML primero (servidor), luego como Excel (generado localmente)
        try:
            tables = pd.read_html(str(archivo), flavor='lxml')
            df = tables[0] if tables else None
        except Exception:
            df = None
        
        if df is None or df.empty:
            # Probar como Excel de openpyxl
            try:
                df = pd.read_excel(str(archivo), engine='openpyxl')
            except Exception:
                return 0
        
        if df is None or len(df) < 2:
            return 0
        
        # Detectar columnas relevantes
        cols = [str(c).strip().lower() for c in df.columns]
        
        # El formato del agente tiene: Fecha, Gasto/Descripcion, Grupo de Gasto, Tipo Gasto, Monto
        # Buscar las columnas por nombre
        col_fecha = next((i for i, c in enumerate(cols) if 'fecha' in c), None)
        col_desc = next((i for i, c in enumerate(cols) if 'gasto' in c and 'grupo' not in c and 'tipo' not in c), None)
        if col_desc is None:
            col_desc = next((i for i, c in enumerate(cols) if 'descripci' in c), None)
        col_grupo = next((i for i, c in enumerate(cols) if 'grupo' in c), None)
        col_tipo = next((i for i, c in enumerate(cols) if 'tipo' in c), None)
        col_monto = next((i for i, c in enumerate(cols) if 'monto' in c), None)
        
        if col_monto is None:
            # Formato alternativo: última columna
            col_monto = len(cols) - 1
        
        # Extraer nombre de sucursal del archivo
        nombre_archivo = archivo.stem  # ej: 20260524_Gastos_por_periodo_Corrientes
        partes = nombre_archivo.split('_', 3)
        sucursal_raw = partes[3] if len(partes) > 3 else "DESCONOCIDA"
        sucursal = sucursal_raw.replace('_', ' ')
        
        count = 0
        current_section = sucursal  # sección actual (nombre de sucursal del HTML)
        
        with conn.cursor() as cur:
            for _, row in df.iterrows():
                try:
                    vals = row.tolist()
                    
                    # Extraer monto
                    monto_raw = str(vals[col_monto]).strip() if col_monto < len(vals) else ""
                    if not monto_raw or monto_raw in ('nan', 'None', '-'):
                        continue
                    
                    # Limpiar monto (formato argentino: 1.234,56 → 1234.56)
                    monto_str = re.sub(r'[^\d,\.-]', '', monto_raw)
                    if ',' in monto_str and '.' in monto_str:
                        # Tiene separador de miles y decimales
                        if monto_str.rindex(',') > monto_str.rindex('.'):
                            monto_str = monto_str.replace('.', '').replace(',', '.')
                        else:
                            monto_str = monto_str.replace(',', '')
                    elif ',' in monto_str:
                        monto_str = monto_str.replace(',', '.')
                    
                    try:
                        monto = float(monto_str)
                    except ValueError:
                        continue
                    
                    if monto == 0:
                        continue
                    
                    # Extraer descripcion
                    desc = str(vals[col_desc]).strip() if col_desc is not None and col_desc < len(vals) else ""
                    if not desc or desc in ('nan', 'None', 'Fecha', 'FECHA'):
                        continue
                    
                    # Extraer tipo
                    tipo = str(vals[col_tipo]).strip() if col_tipo is not None and col_tipo < len(vals) else ""
                    if tipo in ('nan', 'None'):
                        tipo = ""
                    
                    # Extraer grupo
                    grupo = str(vals[col_grupo]).strip() if col_grupo is not None and col_grupo < len(vals) else ""
                    if grupo in ('nan', 'None'):
                        grupo = ""
                    
                    # Insertar con ON CONFLICT DO NOTHING
                    cur.execute("""
                        INSERT INTO gastos (fecha, sucursal, descripcion, grupo_gasto, tipo_gasto, monto)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        ON CONFLICT (fecha, sucursal, descripcion, monto) DO NOTHING
                    """, (fecha, sucursal, desc, grupo, tipo, monto))
                    count += 1
                    
                except Exception as e:
                    continue
            
            conn.commit()
        
        return count
        
    except Exception as e:
        log.error(f"  ❌ Error leyendo {archivo.name}: {e}")
        import traceback
        traceback.print_exc()
        return 0


async def descargar_gastos_dia(page, fecha: date, carpeta_af: Path) -> int:
    """Descarga los gastos de un día específico usando AntiFraudeAgent."""
    af_agent = AntiFraudeAgent(page)
    
    # Calcular dias_atras y offset para apuntar exactamente a fecha objetivo
    hoy = datetime.now().date()
    dias_diff = (hoy - fecha).days
    
    log.info(f"  📅 Descargando gastos {fecha.strftime('%d/%m/%Y')} (hace {dias_diff} días)...")
    
    try:
        resultados = await af_agent.descargar_todos(
            carpeta=carpeta_af.parent,  # La función añade /anti_fraude internamente
            dias_atras=1,
            reportes_ids=["gastos"],
            dias_offset=dias_diff,
        )
        archivos = resultados.get("gastos", [])
        archivos_validos = [a for a in archivos if Path(str(a)).stat().st_size > 1000]
        log.info(f"  ✅ {len(archivos_validos)}/{len(archivos)} archivos con datos")
        return len(archivos_validos)
    except Exception as e:
        log.error(f"  ❌ Error descargando {fecha}: {e}")
        return 0


async def main():
    log.info("=" * 70)
    log.info("🔄 BACKFILL GASTOS MAYO 2026 — AuditFlow")
    log.info("=" * 70)
    
    # 1. Conectar a PostgreSQL local
    try:
        conn = conectar_local()
        log.info("✅ Conectado a PostgreSQL")
    except Exception as e:
        log.error(f"❌ Error conectando a PostgreSQL: {e}")
        sys.exit(1)
    
    # 2. Analizar qué días faltan
    dias_faltantes, dias_existentes = get_dias_faltantes(conn)
    log.info(f"\n📊 Estado actual de gastos:")
    log.info(f"  Días con datos (2026-05-09 en adelante): {len(dias_existentes)}")
    log.info(f"  Días FALTANTES: {len(dias_faltantes)}")
    for d in dias_faltantes:
        log.info(f"    ❌ {d.strftime('%d/%m/%Y (%A)')}")
    
    if not dias_faltantes:
        log.info("\n✅ No hay días faltantes. Base de datos al día.")
        conn.close()
        return
    
    log.info(f"\n🚀 Iniciando descarga de {len(dias_faltantes)} días...")
    
    # 3. Abrir sesión del browser
    carpeta_af = Path(config.CARPETA_SALIDA) / "anti_fraude"
    carpeta_af.mkdir(parents=True, exist_ok=True)
    
    session = BrowserSession()
    try:
        page = await session.start()
        auth = AuthAgent(page)
        await auth.login()
        log.info("✅ Login OK\n")
        
        total_registros = 0
        
        for i, fecha in enumerate(dias_faltantes):
            log.info(f"\n[{i+1}/{len(dias_faltantes)}] {fecha.strftime('%d/%m/%Y')}")
            
            # Descargar
            n_archivos = await descargar_gastos_dia(page, fecha, carpeta_af)
            
            if n_archivos > 0:
                # Consolidar a PostgreSQL
                n_registros = consolidar_dia(conn, carpeta_af, fecha)
                total_registros += n_registros
                log.info(f"  🗄️  {n_registros} registros insertados en PostgreSQL")
            else:
                log.warning(f"  ⚠️  Sin datos disponibles para {fecha.strftime('%d/%m/%Y')}")
        
        log.info(f"\n{'='*70}")
        log.info(f"✅ BACKFILL COMPLETADO")
        log.info(f"   Total registros insertados: {total_registros}")
        
    except Exception as e:
        log.error(f"❌ Error crítico: {e}")
        import traceback
        traceback.print_exc()
    finally:
        await session.close()
        
        # Verificación final
        log.info("\n📊 VERIFICACIÓN FINAL:")
        with conn.cursor() as cur:
            cur.execute("""
                SELECT 
                    MIN(fecha) as desde,
                    MAX(fecha) as hasta,
                    COUNT(*) as total,
                    COUNT(DISTINCT fecha) as dias
                FROM gastos
                WHERE fecha >= '2026-05-01'
            """)
            row = cur.fetchone()
            log.info(f"  Gastos mayo 2026: {row[2]} registros, {row[3]} días ({row[0]} → {row[1]})")
        
        conn.close()


if __name__ == "__main__":
    asyncio.run(main())
