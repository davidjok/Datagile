import os
import re
from pathlib import Path
from datetime import datetime
import uuid

import openpyxl
from core.logger import get_logger

log = get_logger('consolidador')
from database import ejecutar_lote_pg, get_pg_connection

from psycopg2 import extras

try:
    import pandas as pd
    _PANDAS_OK = True
except ImportError:
    _PANDAS_OK = False

def normalize_text(text):
    if not text:
        return text
    if not isinstance(text, str):
        text = str(text)
    # Fix common encoding issues
    replacements = {
        'Ã©': 'é', 'Ã¡': 'á', 'Ã­': 'í', 'Ã³': 'ó', 'Ãº': 'ú', 'Ã±': 'ñ',
        'Ã‰': 'É', 'Ã ': 'À', 
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    
    # Normalize underscores to spaces for consistent matching (especially for sucursal names)
    text = text.replace("_", " ")
    
    return text.strip()

def clean_store_name(name):
    if not name:
        return ""
    normalized = normalize_text(name)
    cleaned = re.sub(r'(?i)^(sucursal|tienda|tde)\s+', '', normalized)
    return cleaned.strip().lower()

# ─── Configuración ───────────────────────────────────────
CARPETA_DESCARGAS = "./descargas"

# Patrones de nombre de archivo — carpeta raíz (reportes diarios consolidados)
PATRON_VENTAS   = re.compile(r"(\d{8})_(?:(.+)_)?Ventas_por_periodo\.xlsx?$",   re.IGNORECASE)
PATRON_COMANDAS = re.compile(r"(\d{8})_(?:(.+)_)?Reporte_de_comandas\.xlsx?$",  re.IGNORECASE)
PATRON_GASTOS   = re.compile(r"(\d{8})_(?:(.+)_)?Gastos_por_periodo\.xlsx?$",   re.IGNORECASE)
PATRON_GASTOS_PERIODO = re.compile(r"Reporte_gastos_por_periodo(?:\s*\(\d+\))?\.xls$", re.IGNORECASE)

# Patrones carpeta anti_fraude/
PATRON_DECOMISOS  = re.compile(r"(\d{8})_Reporte_decomisos_(.+)\.xlsx?$",          re.IGNORECASE)
PATRON_GASTOS_AF  = re.compile(r"(\d{8})_Gastos_por_periodo_(.+)\.xlsx?$",         re.IGNORECASE)
PATRON_INGRESOS   = re.compile(r"(\d{8})_Ingresos_de_mercaderia_(.+)\.xlsx?$",     re.IGNORECASE)
PATRON_PROD_BETA  = re.compile(r"(\d{8})_Productos_Beta_(.+)\.xlsx?$",             re.IGNORECASE)
PATRON_STOCK_MODIF = re.compile(r"(\d{8})_Modificaciones_manuales_stock_(.+)\.xlsx?$", re.IGNORECASE)
PATRON_PEDIDOS_FABRICA = re.compile(r"(?:(\d{8})_pedidos_fabrica|planilla_(\d{2}_\d{2}_\d{4})(?:_\d{6})?)\.xlsx?$", re.IGNORECASE)

# Patrones carpeta comprobantes/
PATRON_COMPROBANTES = re.compile(r"(\d{8})_(.+)\.xlsx?$", re.IGNORECASE)


def conectar_db():
    """Conecta a PostgreSQL (reemplaza a SQLite)."""
    conn = get_pg_connection()
    cur  = conn.cursor()

    # Note: Table schemas are assumed to exist in Postgres already,
    # as they were migrated in db/init.sql. 
    # Skipping schema recreation to avoid syntax errors with SQLite script in PG.

    import config
    tiendas_data = getattr(config, "TIENDAS_MASTER", [])

    query_pg = """
        INSERT INTO tiendas (
            id_tienda, nombre, nombre_datalive, modelo, estado, supervisor,
            telefono, direccion, barrio, provincia, horario_apertura, horario_cierre,
            tiene_pedidosya, tiene_rappi
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (id_tienda) DO UPDATE SET
            nombre = EXCLUDED.nombre,
            nombre_datalive = EXCLUDED.nombre_datalive,
            modelo = EXCLUDED.modelo,
            estado = EXCLUDED.estado,
            supervisor = EXCLUDED.supervisor,
            telefono = EXCLUDED.telefono,
            direccion = EXCLUDED.direccion,
            barrio = EXCLUDED.barrio,
            provincia = EXCLUDED.provincia,
            horario_apertura = EXCLUDED.horario_apertura,
            horario_cierre = EXCLUDED.horario_cierre,
            tiene_pedidosya = EXCLUDED.tiene_pedidosya,
            tiene_rappi = EXCLUDED.tiene_rappi
    """
    
    if tiendas_data:
        ejecutar_lote_pg(query_pg, tiendas_data, conn)

    return conn


def ya_procesado(conn, archivo: str) -> bool:
    """Verifica si el archivo ya fue importado anteriormente en PostgreSQL."""
    cur = conn.cursor()
    cur.execute(
        "SELECT 1 FROM archivos_procesados WHERE archivo = %s", (archivo,)
    )
    return cur.fetchone() is not None


def marcar_procesado(conn, archivo: str):
    """Registra el archivo como procesado en PostgreSQL."""
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO archivos_procesados (archivo, fecha_proceso) VALUES (%s, %s) ON CONFLICT (archivo) DO NOTHING",
        (archivo, datetime.now().isoformat())
    )
    conn.commit()


def leer_excel(path: Path) -> list:
    """Lee un Excel (.xlsx) y devuelve lista de filas (sin la cabecera)."""
    wb  = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws  = wb.active
    rows = list(ws.iter_rows(values_only=True))
    wb.close()
    if len(rows) < 2:
        return []
    return rows[1:]  # Saltar cabecera


def leer_html_xls(path: Path) -> list[tuple]:
    """Lee un archivo .xls (HTML) o un archivo .xlsx (Excel real).
    Devuelve lista de tuplas con los datos reales (omite cabeceras del reporte).
    Retorna lista vacía si el archivo no tiene filas de datos (solo encabezado).
    """
    if not _PANDAS_OK:
        raise RuntimeError("pandas no está instalado — ejecutá: pip install pandas lxml openpyxl")
    
    df = None
    if path.suffix.lower() == ".xlsx":
        try:
            # Para excel real, no tiene header por defecto (leemos crudo)
            df = pd.read_excel(str(path), header=None)
        except Exception as e:
            log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"Error al leer excel real {path.name}: {e}")
            return []
    else:
        try:
            tables = pd.read_html(str(path), encoding="latin1", flavor="lxml")
            if tables:
                df = tables[0]
        except Exception:
            # Si falla read_html en .xls, intentar read_excel por si es binario
            try:
                df = pd.read_excel(str(path), header=None)
            except Exception:
                return []

    if df is None:
        return []

    # Buscar la fila que actúa como header real (contiene texto en columna 1 o 2)
    # Los reportes Datalive tienen 3 filas de encabezado (título, período, hora) + fila de header + fila vacía
    header_idx = None
    for i, row in df.iterrows():
        vals = [str(v).strip() for v in row if pd.notna(v) and str(v).strip()]
        # La fila header real tiene 3+ celdas no vacías y no empieza con 'Reporte' ni 'Periodo'
        if len(vals) >= 3 and not any(k in " ".join(vals) for k in ["Reporte", "Periodo", "Hora"]):
            header_idx = i
            break
    if header_idx is None:
        return []
    # Filas de datos = después del header. Si la fila siguiente al header está vacía o contiene solo celdas vacías/NaN, saltarla.
    # Caso contrario, los datos empiezan justo después del header.
    next_row_idx = header_idx + 1
    if next_row_idx < len(df):
        next_row_vals = [v for v in df.iloc[next_row_idx] if pd.notna(v) and str(v).strip() not in ("", "nan")]
        if len(next_row_vals) == 0:
            next_row_idx += 1
    data_rows = df.iloc[next_row_idx:].values.tolist()
    # Filtrar filas completamente vacías
    result = []
    for row in data_rows:
        vals = [v for v in row if pd.notna(v) and str(v).strip() not in ("", "nan")]
        if vals:
            result.append(tuple(row))
    return result


def safe(valor, tipo=str, default=None):
    """Convierte un valor de celda de forma segura."""
    if valor is None:
        return default
    try:
        return tipo(valor)
    except (ValueError, TypeError):
        return default


def parse_currency(valor, default=0.0):
    """Convierte un valor monetario (que puede tener '$', ',' y '.') a float."""
    if pd.isna(valor) or valor is None:
        return default
    try:
        s = str(valor).replace("$", "").strip()
        if not s:
            return default
        # Lógica robusta para detectar y conservar formato sin dividir/multiplicar erróneamente
        if "." in s and "," in s:
            if s.rfind(",") > s.rfind("."):
                s = s.replace(".", "").replace(",", ".")
            else:
                s = s.replace(",", "")
        elif "," in s:
            s = s.replace(",", ".")
        return float(s)
    except:
        return default


def parse_date_to_iso(val, default_fecha=None):
    """Convierte un valor de fecha (string, datetime, etc.) a formato ISO YYYY-MM-DD.
    Si falla, retorna default_fecha formateada (o el default_fecha tal cual si no se puede parsear).
    """
    if not val:
        val = default_fecha
    if not val:
        return None
    
    # Si ya es un objeto datetime o date, convertir a YYYY-MM-DD
    if hasattr(val, 'strftime'):
        return val.strftime('%Y-%m-%d')
        
    s = str(val).strip()
    if not s:
        return default_fecha

    # Intentar varios formatos conocidos
    formatos = [
        '%d/%m/%Y',  # DD/MM/YYYY (ej: 15/05/2026)
        '%Y-%m-%d',  # YYYY-MM-DD (ej: 2026-05-15)
        '%Y%m%d',    # YYYYMMDD   (ej: 20260515)
        '%d%m%Y',    # DDMMYYYY   (ej: 20052026 → 2026-05-20)
        '%d-%m-%Y',  # DD-MM-YYYY
        '%Y/%m/%d',  # YYYY/MM/DD
    ]
    
    for fmt in formatos:
        try:
            dt = datetime.strptime(s, fmt)
            return dt.strftime('%Y-%m-%d')
        except ValueError:
            continue

    # Si todo falla, intentar normalizar el default_fecha si existe
    if default_fecha and default_fecha != val:
        return parse_date_to_iso(default_fecha)

    return s


def importar_ventas(conn, path: Path, fecha: str, sucursal: str):
    """Importa filas de un Excel de Ventas."""
    filas = leer_excel(path)
    if not filas:
        return 0

    datos = []
    for fila in filas:
        if not fila or all(v is None for v in fila):
            continue
        # Columnas: SUCURSAL, COD_CAJA, FECHA, DÍA, TURNO, TOT_COMANDAS,
        #           INICIO_CAJA, TOTAL_VTAS, VTAS_EFECTIVO, VTAS_ONLINE,
        #           COSTO_ENVIO, TOTAL_GASTOS, TOTAL_SUELDOS, NETO_DÍA,
        #           TOTAL_INGRESOS, TOTAL_EGRESOS
        datos.append((
            fecha,
            normalize_text(fila[0] if len(fila) > 0 else sucursal),
            safe(fila[1] if len(fila) > 1 else None),
            safe(fila[3] if len(fila) > 3 else None),
            safe(fila[4] if len(fila) > 4 else None),
            safe(fila[5] if len(fila) > 5 else None, float, 0),
            safe(fila[6] if len(fila) > 6 else None, float, 0),
            safe(fila[7] if len(fila) > 7 else None, float, 0),
            safe(fila[8] if len(fila) > 8 else None, float, 0),
            safe(fila[9] if len(fila) > 9 else None, float, 0),
            safe(fila[10] if len(fila) > 10 else None, float, 0),
            safe(fila[11] if len(fila) > 11 else None, float, 0),
            safe(fila[12] if len(fila) > 12 else None, float, 0),
            safe(fila[13] if len(fila) > 13 else None, float, 0),
            safe(fila[14] if len(fila) > 14 else None, float, 0),
            safe(fila[15] if len(fila) > 15 else None, float, 0),
            path.name,
            datetime.now().isoformat(),
        ))

    query_pg = """
        INSERT INTO ventas (
            fecha, sucursal, cod_caja, dia, turno,
            tot_comandas, inicio_caja, total_vtas,
            vtas_efectivo, vtas_online, costo_envio,
            total_gastos, total_sueldos, neto_dia,
            total_ingresos, total_egresos,
            archivo_origen, fecha_carga
        ) VALUES (to_date(%s, 'DDMMYYYY'),%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT (fecha, sucursal, cod_caja) DO NOTHING
    """

    ejecutar_lote_pg(query_pg, datos, conn)
    return len(datos)


def importar_comandas(conn, path: Path, fecha: str, sucursal: str):
    """Importa filas de un Excel de Comandas."""
    filas = leer_excel(path)
    if not filas:
        return 0

    datos = []
    for fila in filas:
        if not fila or all(v is None for v in fila):
            continue
        # Columnas: SUCURSAL, FECHA, COD_COMANDA, ESTADO, TIPO, TOTAL, ORIGEN
        datos.append((
            fecha,
            normalize_text(fila[0] if len(fila) > 0 else sucursal),
            safe(fila[2] if len(fila) > 2 else None),
            safe(fila[3] if len(fila) > 3 else None),
            safe(fila[4] if len(fila) > 4 else None),
            safe(fila[5] if len(fila) > 5 else float(0)),
            safe(fila[6] if len(fila) > 6 else None),
            path.name,
            datetime.now().isoformat(),
        ))

    query_pg = """
        INSERT INTO comandas (
            fecha, sucursal, cod_comanda, estado, tipo,
            total, origen, archivo_origen, fecha_carga
        ) VALUES (to_date(%s, 'DDMMYYYY'),%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT (fecha, sucursal, cod_comanda) DO NOTHING
    """

    ejecutar_lote_pg(query_pg, datos, conn)
    return len(datos)


def importar_gastos(conn, path: Path, fecha: str, sucursal: str):
    """Importa filas de un Excel de Gastos."""
    filas = leer_excel(path)
    if not filas:
        return 0

    datos = []
    for fila in filas:
        if not fila or all(v is None for v in fila):
            continue
        # Columnas: SUCURSAL, FECHA, DESCRIPCION, MONTO, TURNO
        datos.append((
            fecha,
            normalize_text(fila[0] if len(fila) > 0 else sucursal),
            normalize_text(fila[2] if len(fila) > 2 else None),
            safe(fila[3] if len(fila) > 3 else None, float, 0),
            safe(fila[4] if len(fila) > 4 else None),
            path.name,
            datetime.now().isoformat(),
        ))

    query_pg = """
        INSERT INTO gastos (
            fecha, sucursal, descripcion, monto, turno,
            archivo_origen, fecha_carga
        ) VALUES (to_date(%s, 'DDMMYYYY'),%s,%s,%s,%s,%s,%s)
        ON CONFLICT (fecha, sucursal, descripcion, monto) DO NOTHING
    """

    ejecutar_lote_pg(query_pg, datos, conn)
    return len(datos)


def importar_gastos_periodo_consolidado(conn, path: Path) -> int:
    """Importa filas de un Reporte_gastos_por_periodo HTML-XLS que contiene múltiples sucursales."""
    if not _PANDAS_OK:
        return 0
    try:
        tables = pd.read_html(str(path), encoding="latin1", flavor="lxml")
    except Exception:
        return 0
    if not tables:
        return 0
    
    df = tables[0]
    current_sucursal = None
    datos = []
    fecha_carga = datetime.now().isoformat()
    
    for _, row in df.iterrows():
        row_list = [str(v).strip() for v in row if pd.notna(v)]
        if not row_list:
            continue
            
        # Detectar fila de sucursal
        if "Sucursal" in row_list[0]:
            current_sucursal = normalize_text(row_list[0].replace("Sucursal", "").strip())
            continue
            
        if current_sucursal and len(row_list) >= 4:
            fecha_str = row_list[0]
            date_match = re.search(r"(\d{2})/(\d{2})/(\d{4})", fecha_str)
            
            if date_match:
                d, m, y = date_match.groups()
                fecha_str_db = f"{d}{m}{y}" # Formato DDMMYYYY estándar en este proyecto
                
                desc = row_list[1]
                grupo = row_list[2]
                tipo = row_list[3]
                monto_str = row_list[4].replace("$", "").strip()
                # Lógica robusta para detectar y conservar formato sin dividir/multiplicar erróneamente
                if "." in monto_str and "," in monto_str:
                    if monto_str.rfind(",") > monto_str.rfind("."):
                        monto_str = monto_str.replace(".", "").replace(",", ".")
                    else:
                        monto_str = monto_str.replace(",", "")
                elif "," in monto_str:
                    monto_str = monto_str.replace(",", ".")
                try:
                    monto = float(monto_str)
                except:
                    monto = 0.0
                
                # --- REGLA B: Deduplicación Semántica ---
                # Antes de agregar, verificamos si este gasto ya existe con una descripción 'casi igual'
                desc_norm = normalize_text(desc).lower()
                
                # Buscamos en la lista de datos que estamos por insertar (evitar duplicados en el mismo lote)
                es_duplicado_lote = False
                for d_existente in datos:
                    if (d_existente[0] == fecha_str_db and 
                        d_existente[1] == current_sucursal and 
                        d_existente[3] == monto and 
                        normalize_text(d_existente[2]).lower() == desc_norm):
                        es_duplicado_lote = True
                        break
                
                if es_duplicado_lote:
                    continue
 
                if any(x in row_list[0] for x in ["TOTAL", "Sueldos", "Gastos por Tipo", "RESUMEN"]):
                    continue
                if desc == grupo == tipo:
                    continue
                    
                datos.append((
                    fecha_str_db, current_sucursal, desc, monto, None, # turno
                    grupo, tipo, path.name, fecha_carga
                ))
 
    if datos:
        query_pg = """
            INSERT INTO gastos (fecha, sucursal, descripcion, monto, turno, grupo_gasto, tipo_gasto, archivo_origen, fecha_carga)
            VALUES (to_date(%s, 'DDMMYYYY'),%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (fecha, sucursal, descripcion, monto) DO NOTHING
        """
        ejecutar_lote_pg(query_pg, datos, conn)
    return len(datos)
 
 
 
def importar_gastos_af(conn, path: Path, fecha: str, sucursal: str) -> int:
    """Importa filas de un Gastos_por_periodo (Anti Fraude) HTML-XLS.

    Formatos soportados:
    - Nuevo (rp_gastos_excel_sformato.php, Mayo 2026):
        0: Fecha | 1: Descripcion | 2: Monto | 3: Es Pago Remito
        4: Grupo gasto | 5: Tipo gasto | 6: Proveedor | 7: Sucursal
    - Viejo (fallback):
        0: Fecha | 1: Turno | 2: Descripcion | 3: Monto
    Detección automática: si col[2] es numérica → formato nuevo.
    """
    filas = leer_html_xls(path)
    if not filas:
        return 0
    datos = []
    for fila in filas:
        # Detectar formato por si col[2] es numérica (Monto en el nuevo formato)
        _val2 = safe(fila[2] if len(fila) > 2 else None)
        _is_new_fmt = False
        if _val2 is not None:
            _monto_val = parse_currency(_val2, -999999.9)
            if _monto_val != -999999.9:
                _is_new_fmt = True

        if _is_new_fmt:
            # Nuevo formato sformato
            f_gasto     = parse_date_to_iso(safe(fila[0] if len(fila) > 0 else fecha), fecha)
            desc        = safe(fila[1] if len(fila) > 1 else None)
            monto       = parse_currency(fila[2] if len(fila) > 2 else None, 0.0)
            grupo_gasto = safe(fila[4] if len(fila) > 4 else None)
            tipo_gasto  = safe(fila[5] if len(fila) > 5 else None)
            suc_fila    = safe(fila[7] if len(fila) > 7 else None) or sucursal
            turno       = None
        else:
            # Formato antiguo: Fecha, Turno, Gasto (Desc), Monto
            f_gasto     = parse_date_to_iso(safe(fila[0] if len(fila) > 0 else fecha), fecha)
            turno       = safe(fila[1] if len(fila) > 1 else None)
            desc        = safe(fila[2] if len(fila) > 2 else None)
            monto       = parse_currency(fila[3] if len(fila) > 3 else None, 0.0)
            grupo_gasto = None
            tipo_gasto  = None
            suc_fila    = sucursal

        if desc is None and monto == 0:
            continue

        datos.append((
            f_gasto,
            normalize_text(suc_fila),
            normalize_text(desc),
            monto,
            turno,
            normalize_text(grupo_gasto) if grupo_gasto else None,
            normalize_text(tipo_gasto) if tipo_gasto else None,
            path.name,
            datetime.now().isoformat()
        ))

    if not datos:
        return 0

    query_pg = """
        INSERT INTO gastos (fecha, sucursal, descripcion, monto, turno, grupo_gasto, tipo_gasto, archivo_origen, fecha_carga)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT (fecha, sucursal, descripcion, monto) DO NOTHING
    """
    ejecutar_lote_pg(query_pg, datos, conn)
    return len(datos)



def format_to_yyyymmdd(date_str_or_obj):
    if not date_str_or_obj:
        return None
    iso = parse_date_to_iso(date_str_or_obj)
    if iso and len(iso) >= 10:
        return iso[:10].replace("-", "")
    return date_str_or_obj

def importar_decomisos(conn, path: Path, fecha: str, sucursal: str) -> int:
    """Importa filas de un Reporte_decomisos HTML-XLS (admite 5 y 13 columnas)."""
    filas = leer_html_xls(path)
    if not filas:
        return 0
    datos = []
    for fila in filas:
        if not fila or all(v is None for v in fila):
            continue

        # Detectar si hay columna de fecha (solo en el nuevo formato de 13+ columnas, columna 2)
        row_fecha = None
        if len(fila) >= 13:
            parsed = parse_date_to_iso(safe(fila[2]))
            if parsed and re.match(r"^\d{4}-\d{2}-\d{2}$", parsed):
                row_fecha = parsed
        if not row_fecha:
            row_fecha_db = fecha
        else:
            row_fecha_db = format_to_yyyymmdd(row_fecha)

        if len(fila) >= 13:
            # Nuevo formato (rp_decomisos_nuevo)
            cod  = safe(fila[1])
            desc = safe(fila[4])
            suc_fila = safe(fila[5]) or sucursal
            rub  = safe(fila[8])
            ci   = 0.0
            dec  = safe(fila[10], float, 0.0)
        else:
            # Formato legacy (rp_decomisos)
            cod  = safe(fila[0] if len(fila) > 0 else None)
            desc = safe(fila[1] if len(fila) > 1 else None)
            rub  = safe(fila[2] if len(fila) > 2 else None)
            ci   = safe(fila[3] if len(fila) > 3 else None, float, 0.0)
            dec  = safe(fila[4] if len(fila) > 4 else None, float, 0.0)
            suc_fila = sucursal

        if cod is None and desc is None:
            continue

        datos.append((
            row_fecha_db,
            clean_store_name(suc_fila),
            cod,
            normalize_text(desc),
            rub,
            ci,
            dec,
            path.name,
            datetime.now().isoformat()
        ))
    if not datos:
        return 0

    query_pg = """
        INSERT INTO decomisos
            (fecha, sucursal, cod_producto, descripcion, rubro, ci_total, decomiso_total, archivo_origen, fecha_carga)
        VALUES (to_date(%s, 'YYYYMMDD'),%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT (fecha, sucursal, cod_producto) DO NOTHING
    """
    ejecutar_lote_pg(query_pg, datos, conn)
    return len(datos)


def importar_modificaciones_stock(conn, path: Path, fecha: str, sucursal: str) -> int:
    """Importa filas de un Reporte de modificaciones manuales de stock HTML-XLS."""
    filas = leer_html_xls(path)
    if not filas:
        return 0
    datos = []
    for fila in filas:
        if not fila or all(v is None for v in fila):
            continue

        # Detectar si la columna 0 es una fecha
        col0_parsed = parse_date_to_iso(fila[0]) if len(fila) > 0 else None
        is_date_col = False
        if col0_parsed and re.match(r"^\d{4}-\d{2}-\d{2}$", col0_parsed):
            is_date_col = True

        offset = 1 if is_date_col else 0
        row_fecha = col0_parsed if is_date_col else parse_date_to_iso(fecha)
        row_fecha_db = format_to_yyyymmdd(row_fecha)

        suc_val = safe(fila[offset] if len(fila) > offset else None) or sucursal
        cod = safe(fila[offset+1] if len(fila) > offset+1 else None)
        desc = safe(fila[offset+2] if len(fila) > offset+2 else None)
        rub = safe(fila[offset+3] if len(fila) > offset+3 else None)
        util_mp = safe(fila[offset+4] if len(fila) > offset+4 else None, float, 0.0)
        stk_ant = safe(fila[offset+5] if len(fila) > offset+5 else None, float, 0.0)
        stk_new = safe(fila[offset+6] if len(fila) > offset+6 else None, float, 0.0)
        prec = safe(fila[offset+7] if len(fila) > offset+7 else None, float, 0.0)
        prec_mp = safe(fila[offset+8] if len(fila) > offset+8 else None, float, 0.0)

        if cod is None and desc is None:
            continue

        datos.append((
            row_fecha_db,
            normalize_text(suc_val),
            cod,
            clean_store_name(desc),
            rub,
            util_mp,
            stk_ant,
            stk_new,
            prec,
            prec_mp,
            path.name,
            datetime.now().isoformat()
        ))

    if not datos:
        return 0

    query_pg = """
        INSERT INTO modificaciones_stock (
            fecha, sucursal, cod_producto, descripcion, rubro,
            utilizacion_mp, stock_anterior, stock_nuevo, precision,
            precision_stock_mp, archivo_origen, fecha_carga
        ) VALUES (to_date(%s, 'YYYYMMDD'), %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (fecha, sucursal, cod_producto) DO NOTHING
    """
    ejecutar_lote_pg(query_pg, datos, conn)
    return len(datos)



def importar_ingresos(conn, path: Path, fecha: str, origen: str) -> int:
    """Importa filas de un Ingresos_de_mercaderia HTML-XLS."""
    filas = leer_html_xls(path)
    if not filas:
        return 0

    # 1. Intentar obtener y parsear la fecha de entrada a formato ISO (YYYY-MM-DD)
    fecha_iso = parse_date_to_iso(fecha)

    # 2. Si no es válida, intentar extraerla del nombre de archivo (ej: YYYYMMDD_Ingresos...)
    if not fecha_iso or not re.match(r"^\d{4}-\d{2}-\d{2}$", fecha_iso):
        m = re.search(r"(\d{8})_Ingresos", path.name, re.IGNORECASE)
        if m:
            fecha_iso = parse_date_to_iso(m.group(1))

    # 3. Si sigue sin ser válida, buscar en el contenido del archivo (celda de Periodo)
    if not fecha_iso or not re.match(r"^\d{4}-\d{2}-\d{2}$", fecha_iso):
        try:
            with open(path, 'r', encoding='latin1', errors='ignore') as f:
                content = f.read()
            # Buscar "Periodo: 01/05/2026 - 07/05/2026" o similar en la tabla HTML
            m_periodo = re.search(
                r"Periodo:.*?(?:(\d{2}/\d{2}/\d{4})\s*-\s*)?(\d{2}/\d{2}/\d{4})",
                content,
                re.IGNORECASE
            )
            if m_periodo:
                fecha_iso = parse_date_to_iso(m_periodo.group(2))
        except Exception as e:
            log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"⚠️ Error al leer contenido de {path.name} para buscar fecha: {e}")

    # 4. Si la fecha sigue siendo inválida, saltar el archivo para no insertar filas sin fecha
    if not fecha_iso or not re.match(r"^\d{4}-\d{2}-\d{2}$", fecha_iso):
        log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"⚠️ [importar_ingresos] Saltando {path.name} porque no se pudo determinar una fecha válida.")
        return 0

    datos = []
    for fila in filas:
        cod   = safe(fila[0] if len(fila) > 0 else None)
        desc  = safe(fila[1] if len(fila) > 1 else None)
        rub   = safe(fila[2] if len(fila) > 2 else None)
        total = safe(fila[3] if len(fila) > 3 else None, float, 0)
        if cod is None and desc is None:
            continue
        datos.append((fecha_iso, cod, desc, rub, total, path.name, datetime.now().isoformat()))
        
    if not datos:
        return 0

    # Insertamos usando to_date(%s, 'YYYY-MM-DD') para mantener consistencia con tipos nativos DATE
    query_pg = """
        INSERT INTO ingresos_mercaderia
            (fecha, cod_producto, descripcion, rubro, ingreso_total, archivo_origen, fecha_carga)
        VALUES (to_date(%s, 'YYYY-MM-DD'),%s,%s,%s,%s,%s,%s)
        ON CONFLICT (fecha, cod_producto) DO NOTHING
    """
    ejecutar_lote_pg(query_pg, datos, conn)
    return len(datos)


def _desc_es_numerica(val) -> bool:
    """Devuelve True si el valor puede parsearse como número (product_id en ventas)."""
    if val is None:
        return False
    try:
        float(str(val))
        return True
    except (ValueError, TypeError):
        return False


def importar_productos_beta(conn, path: Path, fecha: str, sucursal: str) -> int:
    """
    Refactor del Scraper (Tarea 1):
    Procesa el Excel de Productos Beta separando el catálogo de las ventas reales.
    """
    if not _PANDAS_OK:
        log.bind(sucursal=locals().get("sucursal", "N/A")).info("⚠️ Pandas no está instalado. Saltando Productos Beta.")
        return 0

    try:
        # Leer Excel sin cabeceras
        df = pd.read_excel(path, header=None)
        if df.empty:
            return 0
        
        # Renombrar columnas para claridad
        # col 0: id_tab (catálogo) / cod_caja (venta)
        # col 1: descripcion (catálogo) / cod_producto (venta)
        # col 2: color
        # col 3: cantidad
        # col 4: monto
        cols = {0: 'id_raw', 1: 'desc_raw', 2: 'color', 3: 'cantidad', 4: 'monto'}
        df = df.rename(columns=cols)

        # 1. CONSTRUIR CATÁLOGO (Sección 1)
        # El catálogo tiene color != 0 y la descripción es el nombre del producto
        catalog_mask = df['color'].astype(str).str.strip() != '0'
        df_catalog = df[catalog_mask].copy()
        
        # Diccionario de búsqueda: {id_producto: nombre_producto}
        # Nota: En el catálogo, id_raw es el ID del producto y desc_raw es el nombre
        catalogo = {}
        for _, row in df_catalog.iterrows():
            try:
                if pd.notna(row['id_raw']) and pd.notna(row['desc_raw']):
                    # Si desc_raw no es numérico, es un nombre válido
                    if not str(row['desc_raw']).replace('.','',1).isdigit():
                        cod_prod = str(int(float(str(row['id_raw']))))
                        catalogo[cod_prod] = str(row['desc_raw']).strip()
            except:
                continue

        # 2. PROCESAR VENTAS REALES (Sección 2)
        # Ventas: color == 0 Y desc_raw es numérico (product_id)
        sales_mask = (df['color'].astype(str).str.strip() == '0') & \
                    (df['desc_raw'].astype(str).str.replace('.','',1).str.isdigit())
        df_sales = df[sales_mask].copy()

        datos_ventas = []
        ahora = datetime.now().isoformat()
        sucursal_norm = clean_store_name(sucursal)

        for _, row in df_sales.iterrows():
            try:
                cod_caja = str(int(float(str(row['id_raw']))))
                cod_prod = str(int(float(str(row['desc_raw']))))
                
                # Cruce con catálogo para obtener nombre
                nombre_prod = catalogo.get(cod_prod, f"Producto {cod_prod}")
                
                cantidad = parse_currency(row['cantidad'], 0.0)
                monto = parse_currency(row['monto'], 0.0)

                if cantidad > 0:
                    datos_ventas.append((
                        fecha, sucursal_norm, cod_caja, cod_prod, nombre_prod,
                        cantidad, monto, path.name, ahora
                    ))
            except:
                continue

        # 3. INSERCIÓN EN POSTGRESQL (Tarea 1: ON CONFLICT DO NOTHING)
        if datos_ventas:
            query_pg = """
                INSERT INTO ventas_producto 
                (fecha, sucursal, cod_caja, cod_producto, descripcion, cantidad, monto, archivo_origen, fecha_carga)
                VALUES (to_date(%s, 'YYYYMMDD'),%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (fecha, sucursal, cod_caja, cod_producto) DO NOTHING
            """
            ejecutar_lote_pg(query_pg, datos_ventas, conn)
            return len(datos_ventas)

    except Exception as e:
        log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"❌ Error procesando ventas por producto en {path.name}: {e}")
        return 0

    return 0



def importar_comprobantes_iva(conn, path: Path, fecha: str, sucursal: str) -> int:
    """Importa filas de un archivo Subdiario IVA Ventas HTML-XLS (carpeta comprobantes/)."""
    if not _PANDAS_OK:
        raise RuntimeError("pandas no está instalado — ejecutá: pip install pandas lxml")
    try:
        tables = pd.read_html(str(path), encoding="latin1", flavor="lxml")
    except Exception:
        return 0
    if not tables:
        return 0
    df = tables[0]
    # Buscar fila de encabezado de columnas (contiene 'Comprobante', 'Fecha', 'CUIT', etc.)
    header_idx = None
    cols_lower = [str(c).strip().lower() for c in df.columns]
    if any("comprobante" in c for c in cols_lower) and any("cuit" in c for c in cols_lower):
        header_idx = -1
    else:
        for i, row in df.iterrows():
            vals = [str(v).strip().lower() for v in row if pd.notna(v)]
            if any("comprobante" in v for v in vals) and any("cuit" in v for v in vals):
                header_idx = i
                break
    if header_idx is None:
        return 0

    if header_idx == -1:
        data_df = df.copy()
    else:
        # Asignar el header encontrado como nombres de columna
        new_header = [str(v).strip() if pd.notna(v) else f"col_{j}" for j, v in enumerate(df.iloc[header_idx])]
        data_df = df.iloc[header_idx + 1:].copy()
        data_df.columns = new_header

    datos = []
    for _, row in data_df.iterrows():
        vals = [v for v in row if pd.notna(v) and str(v).strip() not in ("", "nan")]
        if not vals or len(vals) < 3:
            continue
        
        # Validar que sea una fila con CUIT válido para evitar basura
        cuit = str(row.iloc[3]).strip() if len(row) > 3 and pd.notna(row.iloc[3]) else ""
        cuit_clean = cuit.replace("-", "").replace(" ", "")
        if not cuit_clean.isdigit():
            continue

        # Saltar filas de totales
        comp_val = str(row.iloc[0]).strip()
        if comp_val.upper().startswith("TOTAL"):
            continue
        def _f(v):
            try:
                s = str(v).replace("$", "").strip()
                if "." in s and "," in s:
                    if s.rfind(",") > s.rfind("."):
                        s = s.replace(".", "").replace(",", ".")
                    else:
                        s = s.replace(",", "")
                elif "," in s:
                    s = s.replace(",", ".")
                return float(s) if pd.notna(v) else None
            except:
                return None
        datos.append((
            fecha, normalize_text(sucursal),
            safe(row.iloc[0] if len(row) > 0 else None),   # comprobante
            safe(row.iloc[1] if len(row) > 1 else None),   # fecha_comp
            safe(row.iloc[2] if len(row) > 2 else None),   # razon_social
            safe(row.iloc[3] if len(row) > 3 else None),   # cuit
            _f(row.iloc[4] if len(row) > 4 else None),     # neto_21
            _f(row.iloc[5] if len(row) > 5 else None),     # neto_105
            _f(row.iloc[6] if len(row) > 6 else None),     # no_gravado
            _f(row.iloc[8] if len(row) > 8 else None),     # iva_21
            _f(row.iloc[9] if len(row) > 9 else None),     # iva_105
            _f(row.iloc[13] if len(row) > 13 else None),   # total
            path.name, datetime.now().isoformat(),
        ))
    if not datos:
        return 0
    query_pg = """
        INSERT INTO comprobantes_iva (
            fecha, sucursal, comprobante, fecha_comp, razon_social, cuit,
            neto_21, neto_105, no_gravado, iva_21, iva_105, total,
            archivo_origen, fecha_carga
        ) VALUES (to_date(%s, 'YYYYMMDD'),%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT (fecha, sucursal, comprobante) DO NOTHING
    """
    cur = conn.cursor()
    extras.execute_batch(cur, query_pg, datos)
    conn.commit()
    return len(datos)


def importar_pedidos_fabrica(conn, path: Path, fecha: str) -> int:
    """Importa filas del reporte histórico de pedidos a fábrica, incluyendo detalle de sucursales."""
    if not _PANDAS_OK:
        log.bind(sucursal=locals().get("sucursal", "N/A")).info("❌ Pandas no está instalado — no se puede importar pedidos a fábrica.")
        return 0

    try:
        tables = pd.read_html(str(path), encoding="latin1", flavor="lxml")
    except Exception as e:
        log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"❌ Error al leer HTML con pandas para {path.name}: {e}")
        return 0

    if not tables:
        return 0

    df = tables[0]

    # 1. Identificar la fila que sirve de cabecera real
    header_idx = None
    for i, row in df.iterrows():
        vals = [str(v).strip() for v in row if pd.notna(v) and str(v).strip()]
        if len(vals) >= 3 and "Producto" in vals and "STOCK" in vals:
            header_idx = i
            break

    if header_idx is None:
        log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"⚠️ No se encontró la cabecera real (Producto/STOCK) en {path.name}")
        return 0

    # Obtener nombres de columnas
    columnas = [str(col).strip() for col in df.iloc[header_idx]]
    num_cols = len(columnas)

    # Validar estructura básica
    if num_cols < 6 or "Producto" not in columnas or "STOCK" not in columnas or "TOTAL Pedido" not in columnas:
        log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"⚠️ Estructura de columnas no válida en {path.name}: {columnas}")
        return 0

    idx_producto = columnas.index("Producto")
    idx_stock = columnas.index("STOCK")
    idx_total_pedido = columnas.index("TOTAL Pedido")
    idx_restante = columnas.index("RESTANTE") if "RESTANTE" in columnas else -3
    idx_hacer = columnas.index("HACER") if "HACER" in columnas else -2
    idx_prod_total = columnas.index("Prod. total") if "Prod. total" in columnas else -1

    # Los índices de las sucursales son todos los que están entre idx_stock y idx_total_pedido
    idx_sucursales = list(range(idx_stock + 1, idx_total_pedido))
    sucursales_nombres = [columnas[idx] for idx in idx_sucursales]

    # 2. Iterar sobre las filas de datos
    datos_cabecera = []
    datos_detalle = []
    fecha_iso = parse_date_to_iso(fecha)
    if not fecha_iso:
        fecha_iso = datetime.now().strftime("%Y-%m-%d")

    for idx_row in range(header_idx + 1, len(df)):
        fila = df.iloc[idx_row]
        producto = safe(str(fila.iloc[idx_producto]).strip())
        
        # Ignorar si no es una fila de producto válida o es fila de totales
        if not producto or producto in ("nan", "", "Producto", "TOTAL", "TOTALES", "Observaciones:"):
            continue
        
        # Filtrar cabeceras de sección (ej: "Tarta", "Tarta", ...)
        fila_vals = [str(v).strip() for v in fila if pd.notna(v)]
        if len(set(fila_vals)) <= 2:
            continue

        stock_actual = safe(fila.iloc[idx_stock], float, 0.0)
        total_pedido = safe(fila.iloc[idx_total_pedido], float, 0.0)
        restante = safe(fila.iloc[idx_restante], float, 0.0)
        hacer = safe(fila.iloc[idx_hacer], float, 0.0)
        prod_total = safe(fila.iloc[idx_prod_total], float, 0.0)

        # Agregar a la cabecera/resumen
        datos_cabecera.append((
            fecha_iso,
            producto,
            stock_actual,
            total_pedido,
            restante,
            hacer,
            prod_total,
            path.name,
            datetime.now().isoformat()
        ))

        # Detalle de sucursales
        for i_suc, idx_col_suc in enumerate(idx_sucursales):
            nombre_suc = sucursales_nombres[i_suc]
            nombre_suc_norm = clean_store_name(nombre_suc)
            if not nombre_suc_norm or nombre_suc_norm in ("nan", ""):
                continue
            
            cantidad = safe(fila.iloc[idx_col_suc], float, 0.0)
            if cantidad > 0:
                datos_detalle.append((
                    fecha_iso,
                    producto,
                    nombre_suc_norm,
                    cantidad,
                    path.name,
                    datetime.now().isoformat()
                ))

    # 3. Guardar en la base de datos
    n_cabecera = 0
    if datos_cabecera:
        query_cabecera = """
            INSERT INTO pedidos_fabrica (
                fecha_reporte, producto, stock_actual, total_pedido,
                restante, hacer, prod_total,
                archivo_origen, fecha_carga
            ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (fecha_reporte, producto) DO UPDATE SET
                stock_actual = EXCLUDED.stock_actual,
                total_pedido = EXCLUDED.total_pedido,
                restante = EXCLUDED.restante,
                hacer = EXCLUDED.hacer,
                prod_total = EXCLUDED.prod_total,
                archivo_origen = EXCLUDED.archivo_origen,
                fecha_carga = EXCLUDED.fecha_carga
        """
        ejecutar_lote_pg(query_cabecera, datos_cabecera, conn)
        n_cabecera = len(datos_cabecera)

    n_detalle = 0
    if datos_detalle:
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS pedidos_fabrica_detalle (
                id SERIAL PRIMARY KEY,
                fecha_reporte DATE NOT NULL,
                producto TEXT NOT NULL,
                sucursal TEXT NOT NULL,
                cantidad DOUBLE PRECISION DEFAULT 0,
                archivo_origen TEXT,
                fecha_carga TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(fecha_reporte, producto, sucursal)
            );
            CREATE INDEX IF NOT EXISTS idx_pedidos_fabrica_detalle_fecha ON pedidos_fabrica_detalle(fecha_reporte);
            CREATE INDEX IF NOT EXISTS idx_pedidos_fabrica_detalle_producto ON pedidos_fabrica_detalle(producto);
            CREATE INDEX IF NOT EXISTS idx_pedidos_fabrica_detalle_sucursal ON pedidos_fabrica_detalle(sucursal);
        """)
        conn.commit()

        query_detalle = """
            INSERT INTO pedidos_fabrica_detalle (
                fecha_reporte, producto, sucursal, cantidad,
                archivo_origen, fecha_carga
            ) VALUES (%s,%s,%s,%s,%s,%s)
            ON CONFLICT (fecha_reporte, producto, sucursal) DO UPDATE SET
                cantidad = EXCLUDED.cantidad,
                archivo_origen = EXCLUDED.archivo_origen,
                fecha_carga = EXCLUDED.fecha_carga
        """
        ejecutar_lote_pg(query_detalle, datos_detalle, conn)
        n_detalle = len(datos_detalle)

    log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"   ✅ Pedidos Fábrica: {n_cabecera} productos y {n_detalle} detalles de sucursales importados.")
    return n_cabecera


def procesar_carpeta(conn, carpeta: str):
    """Procesa todos los Excel nuevos de la carpeta de descargas (recursivo)."""
    carpeta_path = Path(carpeta)
    if not carpeta_path.exists():
        log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"❌ Carpeta no encontrada: {carpeta}")
        return

    archivos = sorted(carpeta_path.rglob("*.xls*"))
    if not archivos:
        log.bind(sucursal=locals().get("sucursal", "N/A")).info("⚠️  No hay archivos Excel en la carpeta de descargas.")
        return

    # Cargar todos los archivos ya procesados en un set para evitar consultas repetitivas en el bucle
    log.bind(sucursal=locals().get("sucursal", "N/A")).info("📡 Obteniendo lista de archivos ya procesados en DB...")
    cur = conn.cursor()
    cur.execute("SELECT archivo FROM archivos_procesados")
    procesados = {row[0] for row in cur.fetchall()}
    log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"✅ {len(procesados)} archivos previamente procesados en DB.")

    total_nuevos    = 0
    total_ignorados = 0
    total_vacios    = 0
    errores         = []

    log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"📂 Encontrados {len(archivos)} archivos Excel")
    print("=" * 55)

    for archivo in archivos:
        nombre = archivo.name

        # Saltar si ya fue procesado
        if nombre in procesados:
            total_ignorados += 1
            continue

        log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"📥 Procesando: {nombre}")

        try:
            # Detectar tipo de reporte por nombre de archivo
            m_ventas      = PATRON_VENTAS.search(nombre)
            m_comandas    = PATRON_COMANDAS.search(nombre)
            m_gastos      = PATRON_GASTOS.search(nombre)
            m_decomisos   = PATRON_DECOMISOS.search(nombre)
            m_gastos_af   = PATRON_GASTOS_AF.search(nombre)
            m_gastos_periodo = PATRON_GASTOS_PERIODO.search(nombre)
            m_ingresos    = PATRON_INGRESOS.search(nombre)
            m_prod_beta   = PATRON_PROD_BETA.search(nombre)
            m_stock_modif = PATRON_STOCK_MODIF.search(nombre)
            m_pedidos_fabrica = PATRON_PEDIDOS_FABRICA.search(nombre)
            is_comprobante = "comprobantes" in str(archivo)

            if m_ventas:
                fecha    = m_ventas.group(1)
                sucursal = (m_ventas.group(2) or "CONSOLIDADO").replace("_", " ")
                n = importar_ventas(conn, archivo, fecha, sucursal)
                log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"   ✅ Ventas: {n} filas importadas")

            elif m_comandas:
                fecha    = m_comandas.group(1)
                sucursal = (m_comandas.group(2) or "CONSOLIDADO").replace("_", " ")
                n = importar_comandas(conn, archivo, fecha, sucursal)
                log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"   ✅ Comandas: {n} filas importadas")

            elif m_gastos and "anti_fraude" not in str(archivo):
                # Solo gastos en carpeta raíz (no los de anti_fraude)
                fecha    = m_gastos.group(1)
                sucursal = (m_gastos.group(2) or "CONSOLIDADO").replace("_", " ")
                n = importar_gastos(conn, archivo, fecha, sucursal)
                log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"   ✅ Gastos: {n} filas importadas")

            elif m_decomisos:
                fecha    = m_decomisos.group(1)
                sucursal = (m_decomisos.group(2) or "").replace("_", " ")
                n = importar_decomisos(conn, archivo, fecha, sucursal)
                if n == 0:
                    log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"   ⏭️  Decomisos: sin datos (archivo vacío)")
                    total_vacios += 1
                else:
                    log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"   ✅ Decomisos: {n} filas importadas")

            elif m_gastos_af:
                fecha    = m_gastos_af.group(1)
                sucursal = (m_gastos_af.group(2) or "").replace("_", " ")
                n = importar_gastos_af(conn, archivo, fecha, sucursal)
                if n == 0:
                    log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"   ⏭️  Gastos AF: sin datos (archivo vacío)")
                    total_vacios += 1
                else:
                    log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"   ✅ Gastos AF: {n} filas importadas")

            elif m_gastos_periodo:
                n = importar_gastos_periodo_consolidado(conn, archivo)
                if n == 0:
                    log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"   ⏭️  Gastos Periodo: sin datos")
                    total_vacios += 1
                else:
                    log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"   ✅ Gastos Periodo: {n} filas importadas")

            elif m_ingresos:
                fecha  = m_ingresos.group(1)
                origen = m_ingresos.group(2)
                n = importar_ingresos(conn, archivo, fecha, origen)
                if n == 0:
                    log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"   ⏭️  Ingresos: sin datos")
                    total_vacios += 1
                else:
                    log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"   ✅ Ingresos mercadería: {n} filas importadas")

            elif m_prod_beta:
                fecha    = m_prod_beta.group(1)
                sucursal = m_prod_beta.group(2)
                n = importar_productos_beta(conn, archivo, fecha, sucursal)
                if n == 0:
                    log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"   ⏭️  Productos Beta: sin datos")
                    total_vacios += 1
                else:
                    log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"   ✅ Productos Beta: {n} filas importadas")

            elif m_stock_modif:
                fecha    = m_stock_modif.group(1)
                sucursal = (m_stock_modif.group(2) or "").replace("_", " ")
                n = importar_modificaciones_stock(conn, archivo, fecha, sucursal)
                if n == 0:
                    log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"   ⏭️  Ajustes Stock: sin datos")
                    total_vacios += 1
                else:
                    log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"   ✅ Ajustes Stock: {n} filas importadas")

            elif m_pedidos_fabrica:
                fecha_raw = m_pedidos_fabrica.group(1) or m_pedidos_fabrica.group(2)
                fecha = fecha_raw.replace("_", "")
                n = importar_pedidos_fabrica(conn, archivo, fecha)
                if n == 0:
                    log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"   ⏭️  Pedidos Fábrica: sin datos")
                    total_vacios += 1
                else:
                    log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"   ✅ Pedidos Fábrica: {n} filas importadas")

            elif is_comprobante:
                m_comp = PATRON_COMPROBANTES.search(nombre)
                if m_comp:
                    fecha    = m_comp.group(1)
                    sucursal = m_comp.group(2)
                    n = importar_comprobantes_iva(conn, archivo, fecha, sucursal)
                    if n == 0:
                        log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"   ⏭️  Comprobante IVA: sin datos")
                        total_vacios += 1
                    else:
                        log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"   ✅ Comprobante IVA: {n} filas importadas")
                else:
                    log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"   ⚠️  No reconocido, saltando")
                    continue

            else:
                log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"   ⚠️  No reconocido, saltando")
                continue

            if n > 0:
                marcar_procesado(conn, nombre)
                procesados.add(nombre)
                total_nuevos += 1

        except Exception as e:
            log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"   ❌ Error: {e}")
            errores.append(nombre)

    print("=" * 55)
    log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"✅ Nuevos procesados : {total_nuevos}")
    log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"⏭️  Ya existían       : {total_ignorados}")
    if total_vacios:
        log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"📭 Sin datos (vacíos): {total_vacios}")
    if errores:
        log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"❌ Con errores       : {len(errores)}")
        for e in errores:
            log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"   - {e}")

import unicodedata

def normalize_store_name(name):
    if not name: return ""
    # Remove accents
    name = unicodedata.normalize('NFKD', name).encode('ASCII', 'ignore').decode('utf-8')
    # Remove spaces, underscores, dots, make lowercase
    return re.sub(r'[\s_\.]+', '', name).lower()

def auto_registrar_tiendas(conn):
    """Sincroniza los nombres de sucursales de ventas con la tabla tiendas."""
    cur = conn.cursor()
    
    # 1. Obtener tiendas actuales
    cur.execute("SELECT id_tienda, nombre_datalive FROM tiendas")
    tiendas_db = cur.fetchall()
    tiendas_map = {normalize_store_name(row[1]): row[0] for row in tiendas_db if row[1]}
    
    # 2. Obtener todas las sucursales únicas de ventas
    cur.execute("SELECT DISTINCT sucursal FROM ventas WHERE sucursal IS NOT NULL AND sucursal != 'CONSOLIDADO'")
    ventas_sucursales = cur.fetchall()
    
    datos_insert = []
    
    for row in ventas_sucursales:
        sucursal = row[0]
        norm = normalize_store_name(sucursal)
        
        if norm in tiendas_map:
            # Ya existe, pero el string exacto en ventas puede tener espacios o tildes
            # Actualizamos el nombre_datalive para que el JOIN SQL (LOWER(TRIM(...))) funcione 100%
            id_tienda = tiendas_map[norm]
            cur.execute("UPDATE tiendas SET nombre_datalive = %s WHERE id_tienda = %s", (sucursal, id_tienda))
        else:
            # Es verdaderamente nueva
            log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"✨ Nueva tienda detectada: {sucursal}")
            id_tienda = f"AUTO-{str(uuid.uuid4())[:4].upper()}"
            nombre = sucursal.strip().replace("_", " ").upper()
            datos_insert.append((
                id_tienda, nombre, sucursal, "AUTO", "ACTIVA", "AUTO",
                None, None, None, None, None, None, "NO", "NO"
            ))
            tiendas_map[norm] = id_tienda # Agregar al mapa por si aparece duplicada en el mismo lote
            
    if datos_insert:
        # Postgres
        from database import ejecutar_lote_pg
        query_pg = """
            INSERT INTO tiendas (
                id_tienda, nombre, nombre_datalive, modelo, estado, supervisor,
                telefono, direccion, barrio, provincia, horario_apertura, horario_cierre,
                tiene_pedidosya, tiene_rappi
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (id_tienda) DO NOTHING
        """
        ejecutar_lote_pg(query_pg, datos_insert, conn)
        conn.commit()
        
    conn.commit()


def mostrar_resumen(conn):
    """Muestra un resumen de lo que hay en la base de datos."""
    cur = conn.cursor()

    log.bind(sucursal=locals().get("sucursal", "N/A")).info("\n📊 RESUMEN DE LA BASE DE DATOS")
    print("=" * 55)

    # Total de registros por tabla
    for tabla in ["ventas", "comandas", "gastos"]:
        try:
            cur.execute(f"SELECT COUNT(*) FROM {tabla}")
            total = cur.fetchone()[0]
            log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"   {tabla.capitalize():12} → {total:>6} registros")
        except Exception as e:
            log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"   {tabla.capitalize():12} → Error: {e}")

    # Rango de fechas
    try:
        cur.execute("""
            SELECT 
                MIN(fecha),
                MAX(fecha)
            FROM ventas 
            WHERE fecha IS NOT NULL
        """)
        row = cur.fetchone()
        if row and row[0]:
            f_min = str(row[0])
            f_max = str(row[1])
            log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"\n   Período cubierto: {f_min} → {f_max}")
    except Exception as e:
        log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"   Error al obtener período: {e}")

    # Top 5 sucursales por ventas totales
    cur.execute("""
        SELECT sucursal, SUM(total_vtas) as total
        FROM ventas
        WHERE total_vtas IS NOT NULL
        GROUP BY sucursal
        ORDER BY total DESC
        LIMIT 5
    """)
    rows = cur.fetchall()
    if rows:
        log.bind(sucursal=locals().get("sucursal", "N/A")).info("\n   🏆 Top 5 sucursales por ventas:")
        for r in rows:
            log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"      {str(r[0])[:25]:25} ${r[1]:>12,.0f}")

    # Anti-fraude y comprobantes summary
    for tabla, label in [("decomisos", "Decomisos"), ("ingresos_mercaderia", "Ingresos mercadería"),
                         ("productos_beta", "Productos Beta"), ("comprobantes_iva", "Comprobantes IVA"),
                         ("modificaciones_stock", "Modificaciones stock")]:
        try:
            cur.execute(f"SELECT COUNT(*) FROM {tabla}")
            total = cur.fetchone()[0]
            log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"   {label:20} → {total:>6} registros")
        except Exception:
            pass

    print("=" * 55)
    log.bind(sucursal=locals().get("sucursal", "N/A")).info("   Base de datos: PostgreSQL (Docker)")


def actualizar_dim_fechas(conn):
    """Puebla dim_fechas con cualquier fecha nueva de gastos o ventas en Postgres."""
    cur = conn.cursor()
    
    # 1. Crear tabla dim_fechas en Postgres si no existe
    cur.execute("""
        CREATE TABLE IF NOT EXISTS dim_fechas (
            fecha_ddmmyyyy TEXT PRIMARY KEY,
            fecha_iso      DATE NOT NULL,
            anio           INTEGER NOT NULL,
            mes            INTEGER NOT NULL,
            dia            INTEGER NOT NULL,
            semana         INTEGER NOT NULL,
            trimestre      INTEGER NOT NULL,
            nombre_mes     TEXT NOT NULL,
            dia_semana     TEXT NOT NULL,
            es_fin_semana  INTEGER NOT NULL
        )
    """)
    conn.commit()

    # 2. Obtener todas las fechas únicas de gastos y ventas (que son native date objects)
    cur.execute("SELECT DISTINCT fecha FROM gastos WHERE fecha IS NOT NULL")
    fechas_gastos = [row[0] for row in cur.fetchall()]
    
    cur.execute("SELECT DISTINCT fecha FROM ventas WHERE fecha IS NOT NULL")
    fechas_ventas = [row[0] for row in cur.fetchall()]
    
    fechas_unicas = set(fechas_gastos + fechas_ventas)
    if not fechas_unicas:
        return
        
    datos_insert = []
    
    nombres_meses = {
        1: 'Enero', 2: 'Febrero', 3: 'Marzo', 4: 'Abril', 5: 'Mayo', 6: 'Junio',
        7: 'Julio', 8: 'Agosto', 9: 'Septiembre', 10: 'Octubre', 11: 'Noviembre', 12: 'Diciembre'
    }
    nombres_dias = {
        0: 'Lunes', 1: 'Martes', 2: 'Miercoles', 3: 'Jueves', 4: 'Viernes', 5: 'Sabado', 6: 'Domingo'
    }
    
    for dt in fechas_unicas:
        try:
            # dt es un objeto datetime.date
            f = dt.strftime("%d%m%Y")
            iso = dt
            anio = dt.year
            mes = dt.month
            dia = dt.day
            semana = dt.isocalendar()[1]
            trimestre = (mes - 1) // 3 + 1
            nombre_mes = nombres_meses[mes]
            dia_semana = nombres_dias[dt.weekday()]
            es_fin_semana = 1 if dt.weekday() in (5, 6) else 0 # 5=Sabado, 6=Domingo
            
            datos_insert.append((
                f, iso, anio, mes, dia, semana, trimestre, nombre_mes, dia_semana, es_fin_semana
            ))
        except Exception:
            continue
            
    if datos_insert:
        query_pg = """
            INSERT INTO dim_fechas (
                fecha_ddmmyyyy, fecha_iso, anio, mes, dia, semana, trimestre, nombre_mes, dia_semana, es_fin_semana
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (fecha_ddmmyyyy) DO NOTHING
        """
        extras.execute_batch(cur, query_pg, datos_insert)
        conn.commit()


if __name__ == "__main__":
    log.bind(sucursal=locals().get("sucursal", "N/A")).info("🚀 Consolidador Datalive")
    print("=" * 55)

    conn = conectar_db()
    procesar_carpeta(conn, CARPETA_DESCARGAS)
    auto_registrar_tiendas(conn)
    actualizar_dim_fechas(conn)

    # Clasificar gastos nuevos automáticamente
    try:
        from clasificador import clasificar_nuevos
        n = clasificar_nuevos(conn)
        if n:
            log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"🏷️  Clasificador: {n} gastos clasificados automáticamente")
    except Exception as e:
        log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"⚠️  Clasificador (no crítico): {e}")
        try:
            conn.rollback()
        except Exception:
            pass

    mostrar_resumen(conn)
    conn.close()

    log.bind(sucursal=locals().get("sucursal", "N/A")).info("\n✅ Listo. Base de datos PostgreSQL actualizada.")
