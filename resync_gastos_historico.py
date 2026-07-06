#!/usr/bin/env python3
"""
resync_gastos_historico.py
==========================
Script de resync TOTAL para recuperar gastos faltantes de Enero-Junio 2026.

DIAGNOSTICO PREVIO:
  - El AntiFraudeAgent falla con timeout en Gastos_por_periodo (100% de los runs desde 12-May).
  - El scheduler crasheo el 11-May (pandas faltante) y el 25-May (directorio inexistente).
  - No hay ejecucion del pipeline desde el 25-May hasta hoy (17-Jun-2026): GAP de 23 dias.
  - La carpeta descargas/ esta completamente vacia -> datos nunca llegaron a PostgreSQL.
  - Formato de fecha inconsistente en tabla gastos -> JOIN con dim_fechas falla silenciosamente
    -> registros invisibles en bi_gastos_clasificados -> vacíos en Metabase.

ESTRATEGIA:
  Paso 1: Fix de fechas en tabla gastos (YYYYMMDD / DDMMYYYY -> YYYY-MM-DD).
  Paso 2: Deteccion mes a mes de gaps (Ene-Jun 2026).
  Paso 3: Descarga por rango via ReportAgent / AntiFraudeAgent.
  Paso 4: Consolidacion e insercion en PostgreSQL.
  Paso 5: Reclasificacion automatica (clasificador.py).
  Paso 6: Regeneracion de dim_fechas.
  Paso 7: Verificacion final con conteo por mes.

Uso:
  source venv/bin/activate
  PYTHONPATH=. python resync_gastos_historico.py
  PYTHONPATH=. python resync_gastos_historico.py --dry-run
  PYTHONPATH=. python resync_gastos_historico.py --skip-download --desde 2026-01-01 --hasta 2026-06-16
"""

import argparse
import asyncio
import sys
import os
from datetime import date, datetime, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.resolve()
sys.path.insert(0, str(PROJECT_ROOT))

try:
    import psycopg2
    from psycopg2 import extras
    from database import get_pg_connection
    from core.logger import get_logger
except ImportError as e:
    print(f"[ERROR] Falta dependencia: {e}")
    print("  Asegurate de activar el venv: source venv/bin/activate")
    sys.exit(1)

log = get_logger("ResyncGastosHistorico")
SEP = "=" * 70


# ==============================================================================
# PASO 1 - FIX DE FORMATO DE FECHAS EN TABLA GASTOS
# ==============================================================================

def fix_fechas_gastos(conn, dry_run: bool = False) -> int:
    """
    Normaliza registros de gastos con fecha en formato incorrecto.

    El pipeline inserta fechas en 3 formatos segun la funcion:
      - to_date(YYYYMMDD) -> DATE object serializado como YYYY-MM-DD (correcto)
      - importar_gastos_af() -> string ISO YYYY-MM-DD directo (correcto)
      - importar_gastos() con to_date(DDMMYYYY) -> puede quedar como YYYYMMDD string

    El JOIN con dim_fechas (fecha_iso TEXT YYYY-MM-DD) falla silenciosamente
    cuando gastos.fecha tiene formato YYYYMMDD de 8 digitos.
    """
    log.info(SEP)
    log.info("PASO 1 - Diagnostico y fix de formato de fechas en tabla gastos")
    log.info(SEP)

    with conn.cursor() as cur:
        cur.execute("""
            SELECT
                COUNT(*) FILTER (WHERE fecha ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$') AS iso_ok,
                COUNT(*) FILTER (WHERE fecha ~ '^[0-9]{8}$')                    AS formato_8dig,
                COUNT(*) FILTER (WHERE fecha IS NULL)                            AS nulos,
                COUNT(*)                                                         AS total
            FROM gastos
        """)
        stats = cur.fetchone()
        log.info(f"  Estado actual de fechas en gastos:")
        log.info(f"    ISO OK (YYYY-MM-DD)  : {stats[0]:>7,}")
        log.info(f"    8 digitos (YYYYMMDD) : {stats[1]:>7,}  <- NECESITAN FIX")
        log.info(f"    NULL                 : {stats[2]:>7,}")
        log.info(f"    TOTAL                : {stats[3]:>7,}")

        if stats[1] == 0:
            log.info("  OK No hay registros con formato de 8 digitos. Nada que corregir.")
            return 0

        # Muestra de las fechas que se van a convertir
        cur.execute("""
            SELECT DISTINCT fecha, COUNT(*) as n
            FROM gastos WHERE fecha ~ '^[0-9]{8}$'
            GROUP BY fecha ORDER BY fecha LIMIT 20
        """)
        rows = cur.fetchall()
        log.info(f"\n  Muestra de fechas a convertir (primeras 20):")
        for fecha_raw, n in rows:
            try:
                d = datetime.strptime(fecha_raw, "%Y%m%d")
                log.info(f"    {fecha_raw} -> {d.strftime('%Y-%m-%d')} ({n} registros)")
            except ValueError:
                try:
                    d = datetime.strptime(fecha_raw, "%d%m%Y")
                    log.info(f"    {fecha_raw} -> {d.strftime('%Y-%m-%d')} ({n} registros) [DDMMYYYY]")
                except ValueError:
                    log.warning(f"    {fecha_raw} -> FORMATO DESCONOCIDO ({n} registros)")

        if dry_run:
            log.info(f"\n  [DRY RUN] Se convertiran {stats[1]} registros. No se aplico nada.")
            return stats[1]

        # Convertir YYYYMMDD -> YYYY-MM-DD (formato del pipeline principal)
        cur.execute("""
            UPDATE gastos
            SET fecha = to_char(to_date(fecha, 'YYYYMMDD'), 'YYYY-MM-DD')
            WHERE fecha ~ '^[0-9]{8}$'
        """)
        n_updated = cur.rowcount
        conn.commit()
        log.info(f"\n  OK {n_updated} registros de gastos normalizados a formato ISO YYYY-MM-DD.")
        return n_updated


# ==============================================================================
# PASO 2 - DETECCION DE GAPS POR MES
# ==============================================================================

def detectar_gaps_por_mes(conn, fecha_desde: date, fecha_hasta: date) -> dict:
    """Analiza la tabla gastos y retorna el estado de cobertura por mes."""
    log.info(SEP)
    log.info("PASO 2 - Deteccion de gaps por mes")
    log.info(SEP)

    meses_info = {}

    with conn.cursor() as cur:
        cur.execute("""
            SELECT
                TO_CHAR(fecha::date, 'YYYY-MM')  AS mes,
                COUNT(DISTINCT fecha::date)       AS dias_con_datos,
                COUNT(*)                          AS total_registros,
                COALESCE(SUM(monto), 0)           AS monto_total
            FROM gastos
            WHERE fecha::date >= %s AND fecha::date <= %s
            GROUP BY 1 ORDER BY 1
        """, (fecha_desde, fecha_hasta))
        cobertura = {row[0]: row for row in cur.fetchall()}

    cursor = date(fecha_desde.year, fecha_desde.month, 1)
    while cursor <= fecha_hasta:
        mes_label = cursor.strftime("%Y-%m")
        # Dias habiles del mes (Lun-Sab)
        dias_habiles = 0
        d = cursor
        while d.month == cursor.month and d <= fecha_hasta:
            if d.weekday() < 6:
                dias_habiles += 1
            d += timedelta(days=1)

        row = cobertura.get(mes_label)
        if row:
            pct = (row[1] / max(dias_habiles, 1)) * 100
            estado = "OK" if pct >= 80 else "PARCIAL" if pct >= 20 else "VACIO"
        else:
            pct = 0
            estado = "VACIO_TOTAL"

        meses_info[mes_label] = {
            "mes": cursor,
            "dias_habiles": dias_habiles,
            "dias_con_datos": row[1] if row else 0,
            "total_registros": row[2] if row else 0,
            "monto_total": float(row[3]) if row else 0.0,
            "cobertura_pct": pct,
            "estado": estado,
        }

        icono = "OK" if estado == "OK" else "!!" if estado == "PARCIAL" else "XX"
        log.info(f"  [{icono}] {mes_label}  dias={row[1] if row else 0:>2}/{dias_habiles:<2}  "
                 f"registros={row[2] if row else 0:>6,}  "
                 f"${float(row[3]) if row and row[3] else 0:>14,.0f}  ({pct:.0f}%)")

        # Siguiente mes
        if cursor.month == 12:
            cursor = date(cursor.year + 1, 1, 1)
        else:
            cursor = date(cursor.year, cursor.month + 1, 1)

    meses_con_gap = [m for m, i in meses_info.items() if i["estado"] != "OK"]
    log.info(f"\n  Meses con cobertura insuficiente (<80%): {meses_con_gap}")
    return meses_info


# ==============================================================================
# PASO 3 - DESCARGA HISTORICA
# ==============================================================================

async def descargar_gastos_rango(fecha_desde: date, fecha_hasta: date) -> Path:
    """Descarga reportes de gastos via AntiFraudeAgent para el rango indicado."""
    import config
    from core.browser import BrowserSession
    from agents.auth_agent import AuthAgent
    from agents.anti_fraude_agent import AntiFraudeAgent

    carpeta = Path(config.CARPETA_SALIDA)
    carpeta_af = carpeta / "anti_fraude"
    carpeta_af.mkdir(parents=True, exist_ok=True)

    log.info(SEP)
    log.info(f"PASO 3 - Descarga historica: {fecha_desde} -> {fecha_hasta}")
    log.info(SEP)

    total_dias = (fecha_hasta - fecha_desde).days + 1
    hoy = datetime.now()
    dias_offset = (hoy.date() - fecha_hasta).days

    log.info(f"  Total dias: {total_dias} | offset: {dias_offset}")

    session = BrowserSession()
    try:
        page = await session.start()
        auth = AuthAgent(page)
        await auth.login()
        log.info("  OK Login exitoso")

        af_agent = AntiFraudeAgent(page)
        resultados = await af_agent.descargar_todos(
            carpeta=carpeta,
            dias_atras=total_dias,
            reportes_ids=["gastos"],
            dias_offset=dias_offset,
        )

        archivos = resultados.get("gastos", [])
        archivos_validos = [a for a in archivos if Path(str(a)).stat().st_size > 1000]
        log.info(f"  OK {len(archivos_validos)}/{len(archivos)} archivos con datos reales")

    except Exception as e:
        log.error(f"  ERROR en descarga: {e}")
        import traceback
        traceback.print_exc()
    finally:
        await session.close()

    return carpeta_af


# ==============================================================================
# PASO 4 - CONSOLIDACION EN POSTGRESQL
# ==============================================================================

def consolidar_archivos_gastos(conn, carpeta_af: Path, fecha_desde: date, fecha_hasta: date) -> int:
    """Consolida archivos XLS de gastos al rango indicado."""
    log.info(SEP)
    log.info("PASO 4 - Consolidacion de archivos a PostgreSQL")
    log.info(SEP)

    from src.consolidador import importar_gastos_af, PATRON_GASTOS_AF

    archivos = sorted(carpeta_af.glob("*Gastos_por_periodo*.xls*"))
    archivos_rango = []

    for archivo in archivos:
        m = PATRON_GASTOS_AF.search(archivo.name)
        if m:
            fecha_str = m.group(1)
            try:
                fecha_archivo = datetime.strptime(fecha_str, "%Y%m%d").date()
                if fecha_desde <= fecha_archivo <= fecha_hasta:
                    archivos_rango.append((fecha_archivo, m.group(2), archivo))
            except ValueError:
                continue

    log.info(f"  Archivos de gastos en rango: {len(archivos_rango)}")

    total_insertados = 0
    for fecha_archivo, sucursal, archivo in archivos_rango:
        try:
            n = importar_gastos_af(conn, archivo, fecha_archivo.strftime("%Y%m%d"), sucursal)
            if n > 0:
                log.info(f"  OK {archivo.name}: {n} registros")
                total_insertados += n
            else:
                log.warning(f"  -- {archivo.name}: 0 registros")
        except Exception as e:
            log.error(f"  ERROR {archivo.name}: {e}")

    log.info(f"\n  Total insertados: {total_insertados:,}")
    return total_insertados


# ==============================================================================
# PASO 5 - RECLASIFICACION
# ==============================================================================

def reclasificar_gastos(conn) -> int:
    log.info(SEP)
    log.info("PASO 5 - Reclasificacion automatica de gastos")
    log.info(SEP)
    try:
        from src.clasificador import clasificar_nuevos
        n = clasificar_nuevos(conn)
        log.info(f"  OK {n} gastos clasificados automaticamente")
        return n
    except Exception as e:
        log.error(f"  ERROR en clasificador: {e}")
        return 0


# ==============================================================================
# PASO 6 - REGENERAR DIM_FECHAS
# ==============================================================================

def regenerar_dim_fechas(conn) -> None:
    log.info(SEP)
    log.info("PASO 6 - Regeneracion de dim_fechas")
    log.info(SEP)
    try:
        from src.consolidador import actualizar_dim_fechas
        actualizar_dim_fechas(conn)
        log.info("  OK dim_fechas actualizada")
    except Exception as e:
        log.error(f"  ERROR: {e}")


# ==============================================================================
# PASO 7 - VERIFICACION FINAL
# ==============================================================================

def verificacion_final(conn, fecha_desde: date, fecha_hasta: date) -> None:
    log.info(SEP)
    log.info("PASO 7 - VERIFICACION FINAL")
    log.info(SEP)

    with conn.cursor() as cur:
        cur.execute("""
            SELECT
                TO_CHAR(fecha::date, 'YYYY-MM')   AS mes,
                COUNT(DISTINCT fecha::date)         AS dias,
                COUNT(*)                            AS registros,
                ROUND(COALESCE(SUM(monto),0)::numeric, 0) AS monto_total
            FROM gastos
            WHERE fecha::date >= %s AND fecha::date <= %s
            GROUP BY 1 ORDER BY 1
        """, (fecha_desde, fecha_hasta))
        rows = cur.fetchall()

        log.info(f"  {'MES':<10} {'DIAS':>5} {'REGISTROS':>10} {'MONTO TOTAL':>16}")
        log.info(f"  {'-'*45}")
        for mes, dias, regs, monto in rows:
            log.info(f"  {mes:<10} {dias:>5} {regs:>10,} ${float(monto or 0):>14,.0f}")

        # Gastos sin dim_fechas (invisibles en BI)
        cur.execute("""
            SELECT COUNT(*) FROM gastos g
            WHERE NOT EXISTS (
                SELECT 1 FROM dim_fechas df WHERE df.fecha_iso::text = g.fecha
            ) AND g.fecha IS NOT NULL
        """)
        huerfanos = cur.fetchone()[0]
        if huerfanos > 0:
            log.warning(f"\n  ALERTA: {huerfanos} gastos SIN entrada en dim_fechas -> invisibles en Metabase")
            log.warning("  Ejecuta nuevamente: python -c 'from src.consolidador import actualizar_dim_fechas; ...'")
        else:
            log.info(f"\n  OK Todos los gastos tienen entrada en dim_fechas")

        # Verificar vista BI
        for vista in ("bi_gastos_clasificados", "v_gastos_clasificados"):
            try:
                cur.execute(f"SELECT COUNT(*) FROM {vista} WHERE fecha::date >= %s", (fecha_desde,))
                n = cur.fetchone()[0]
                log.info(f"  OK {vista}: {n:,} registros visibles para Metabase")
                break
            except Exception:
                conn.rollback()


# ==============================================================================
# MAIN
# ==============================================================================

async def main():
    parser = argparse.ArgumentParser(
        description="Resync historico completo de gastos Enero-Junio 2026"
    )
    parser.add_argument("--dry-run", action="store_true",
                        help="Solo diagnostica, no aplica cambios")
    parser.add_argument("--skip-download", action="store_true",
                        help="Omite la descarga, usa archivos existentes en descargas/anti_fraude/")
    parser.add_argument("--skip-fix-fechas", action="store_true",
                        help="Omite el fix de formato de fechas")
    parser.add_argument("--desde", default="2026-01-01",
                        help="Fecha inicio YYYY-MM-DD (default: 2026-01-01)")
    parser.add_argument("--hasta", default=date.today().strftime("%Y-%m-%d"),
                        help="Fecha fin YYYY-MM-DD (default: hoy)")
    args = parser.parse_args()

    fecha_desde = datetime.strptime(args.desde, "%Y-%m-%d").date()
    fecha_hasta  = datetime.strptime(args.hasta, "%Y-%m-%d").date()

    log.info(SEP)
    log.info("RESYNC HISTORICO GASTOS - AuditFlow TDE")
    log.info(f"  Rango : {fecha_desde} -> {fecha_hasta}")
    log.info(f"  Modo  : {'DRY RUN (solo diagnostico)' if args.dry_run else 'PRODUCCION'}")
    log.info(SEP)

    # Conectar
    try:
        conn = get_pg_connection()
        log.info("OK Conectado a PostgreSQL")
    except Exception as e:
        log.error(f"ERROR No se pudo conectar a PostgreSQL: {e}")
        log.error("  Verifica que el tunnel SSH este activo:")
        log.error("  ssh -L 15433:localhost:5432 root@145.223.81.127 -N &")
        sys.exit(1)

    try:
        # Paso 1
        if not args.skip_fix_fechas:
            fix_fechas_gastos(conn, dry_run=args.dry_run)

        # Paso 2
        gaps = detectar_gaps_por_mes(conn, fecha_desde, fecha_hasta)
        meses_con_gap = [m for m, i in gaps.items() if i["estado"] != "OK"]

        if not meses_con_gap:
            log.info("OK Todos los meses tienen cobertura suficiente (>=80%).")
            if not args.dry_run:
                regenerar_dim_fechas(conn)
                reclasificar_gastos(conn)
                verificacion_final(conn, fecha_desde, fecha_hasta)
            return

        if args.dry_run:
            log.info("\n[DRY RUN] Diagnostico completado. Meses que necesitan resync:")
            for mes in meses_con_gap:
                info = gaps[mes]
                log.info(f"  - {mes}: {info['estado']} ({info['cobertura_pct']:.0f}% cobertura)")
            return

        # Paso 3
        import config
        carpeta_af = Path(config.CARPETA_SALIDA) / "anti_fraude"
        if not args.skip_download:
            carpeta_af = await descargar_gastos_rango(fecha_desde, fecha_hasta)
        else:
            log.info(f"  [SKIP] Usando archivos existentes en {carpeta_af}")

        # Paso 4
        n_insertados = consolidar_archivos_gastos(conn, carpeta_af, fecha_desde, fecha_hasta)

        # Paso 5
        reclasificar_gastos(conn)

        # Paso 6
        regenerar_dim_fechas(conn)

        # Paso 7
        verificacion_final(conn, fecha_desde, fecha_hasta)

        log.info(SEP)
        log.info(f"RESYNC COMPLETADO - {n_insertados:,} registros insertados en PostgreSQL")
        log.info(SEP)

    except Exception as e:
        log.error(f"ERROR CRITICO: {e}")
        import traceback
        traceback.print_exc()
        try:
            conn.rollback()
        except Exception:
            pass
        sys.exit(1)
    finally:
        try:
            conn.close()
        except Exception:
            pass


if __name__ == "__main__":
    asyncio.run(main())
