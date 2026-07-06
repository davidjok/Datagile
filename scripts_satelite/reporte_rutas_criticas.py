#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
╔══════════════════════════════════════════════════════════════════════════════╗
║          MAPA DE CRITICIDAD SEMANAL — Sistema de Alertas Tempranas          ║
║          Script Satélite · Read-Only · 100% Independiente del ETL           ║
╠══════════════════════════════════════════════════════════════════════════════╣
║  Propósito : Detectar tiendas críticas comparando las últimas 3 semanas     ║
║              contra el promedio histórico de 52 semanas.                    ║
║  Triggers  : Picos en Varios/Otros, pagos duplicados, desvíos >15%          ║
║              en Personal o Estructura.                                      ║
║  Output    : Email HTML corporativo (paleta oscura/premium) al Director     ║
║              de Operaciones con Ruta de Auditoría Sugerida.                 ║
║  Conexión  : PostgreSQL via SSH tunnel (localhost:15433) — SOLO SELECT.     ║
╠══════════════════════════════════════════════════════════════════════════════╣
║  Uso:                                                                       ║
║    python scripts_satelite/reporte_rutas_criticas.py           # Envía email ║
║    python scripts_satelite/reporte_rutas_criticas.py --dry-run # Solo HTML  ║
║    python scripts_satelite/reporte_rutas_criticas.py --preview # Print SQL  ║
╚══════════════════════════════════════════════════════════════════════════════╝
"""

import os
import re
import sys
import argparse
import smtplib
import textwrap
import traceback
from datetime import datetime, date
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

import pandas as pd
import psycopg2
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

# ─── Cargar variables de entorno ──────────────────────────────────────────────
# Sube dos niveles desde scripts_satelite/ → raíz del proyecto
_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(dotenv_path=_ROOT / ".env")


# ═══════════════════════════════════════════════════════════════════════════════
# CONFIGURACIÓN
# ═══════════════════════════════════════════════════════════════════════════════

# Modelos que representan operación propia (Prioridad 1 - Riesgo caja central)
MODELOS_PRIORIDAD_1 = {"PROPIA", "COFO", "CO-FRANQUICIADO"}
# Modelos de franquicia (Prioridad 2 - Riesgo margen comercial)
MODELOS_PRIORIDAD_2 = {"FRANQUICIA", "MASTER", "FRANQUICIADO"}

# Categorías CFO que mapean a "Gastos de Personal"
CATS_PERSONAL = {
    "Nómina y Cargas Sociales",
}
# Categorías CFO que mapean a "Estructura" (alquileres + ocupación)
CATS_ESTRUCTURA = {
    "Alquileres y Ocupación",
}
# Categorías "Varios / Otros" que disparan el pico inusual
CATS_VARIOS = {
    "Otros Gastos Operativos",
    "SG&A (Administración y Gtos Gral)",
}

# Umbral de desvío para alertas (15%)
UMBRAL_DESVIO_PCT = 15.0
# Umbral para nivel ROJO (40%)
UMBRAL_ROJO_PCT = 40.0
# Mínimo de semanas históricas para considerar una tienda con baseline válido
MIN_SEMANAS_HISTORICO = 4


# ═══════════════════════════════════════════════════════════════════════════════
# QUERIES SQL (READ-ONLY)
# ═══════════════════════════════════════════════════════════════════════════════

SQL_DESVIOS_SEMANALES = """
-- ============================================================
-- QUERY 1: Mapa de Criticidad — Desvíos Semanales por Tienda (Últimos 7 días)
-- ============================================================
WITH
semanas_recientes AS (
    SELECT DISTINCT anio, semana
    FROM   v_gastos_clasificados
    WHERE  fecha >= CURRENT_DATE - INTERVAL '7 days'
),
historico_base AS (
    SELECT
        sucursal,
        modelo,
        provincia,
        supervisor,
        categoria_cfo,
        anio,
        semana,
        SUM(monto) AS gasto_semana
    FROM   v_gastos_clasificados
    WHERE
        fecha >= CURRENT_DATE - INTERVAL '52 weeks'
        AND fecha < CURRENT_DATE - INTERVAL '7 days'
        AND modelo IS NOT NULL
    GROUP BY sucursal, modelo, provincia, supervisor, categoria_cfo, anio, semana
),
promedio_historico AS (
    SELECT
        sucursal,
        modelo,
        provincia,
        supervisor,
        categoria_cfo,
        AVG(gasto_semana)    AS avg_historico,
        STDDEV(gasto_semana) AS std_historico,
        COUNT(*)             AS semanas_con_datos
    FROM   historico_base
    GROUP BY sucursal, modelo, provincia, supervisor, categoria_cfo
    HAVING COUNT(*) >= {min_semanas}
),
gastos_recientes AS (
    SELECT
        g.sucursal,
        g.modelo,
        g.provincia,
        g.supervisor,
        g.categoria_cfo,
        g.anio,
        g.semana,
        SUM(g.monto)  AS gasto_semana,
        COUNT(g.id)   AS cant_transacciones,
        MAX(g.fecha)  AS ultima_fecha
    FROM   v_gastos_clasificados g
    WHERE  g.fecha >= CURRENT_DATE - INTERVAL '7 days'
      AND  g.modelo IS NOT NULL
    GROUP BY g.sucursal, g.modelo, g.provincia, g.supervisor, g.categoria_cfo, g.anio, g.semana
)
SELECT
    r.sucursal,
    r.modelo,
    COALESCE(r.provincia, 'Sin Datos')                               AS provincia,
    COALESCE(r.supervisor, 'Sin Supervisor')                         AS supervisor,
    r.categoria_cfo,
    r.anio,
    r.semana,
    1 AS semana_rel,
    r.gasto_semana                                                   AS gasto_actual,
    ROUND(h.avg_historico::numeric, 2)                               AS promedio_historico,
    ROUND(COALESCE(h.std_historico, 0)::numeric, 2)                  AS desvio_estandar,
    ROUND((r.gasto_semana - h.avg_historico)::numeric, 2)            AS delta_pesos,
    ROUND(
        ((r.gasto_semana - h.avg_historico)
         / NULLIF(h.avg_historico, 0) * 100)::numeric, 1
    )                                                                AS delta_pct,
    CASE
        WHEN ABS((r.gasto_semana - h.avg_historico) / NULLIF(h.avg_historico, 0)) > ({umbral_rojo} / 100.0) THEN 'ROJO'
        WHEN ABS((r.gasto_semana - h.avg_historico) / NULLIF(h.avg_historico, 0)) > ({umbral_desvio} / 100.0) THEN 'AMARILLO'
        ELSE 'VERDE'
    END                                                              AS semaforo,
    h.semanas_con_datos,
    r.ultima_fecha
FROM  gastos_recientes r
JOIN  promedio_historico h
      ON  h.sucursal    = r.sucursal
      AND h.categoria_cfo = r.categoria_cfo
ORDER BY
    ABS(r.gasto_semana - h.avg_historico) DESC;
""".format(
    min_semanas=MIN_SEMANAS_HISTORICO,
    umbral_desvio=UMBRAL_DESVIO_PCT,
    umbral_rojo=UMBRAL_ROJO_PCT,
)

SQL_PAGOS_DUPLICADOS = """
-- ============================================================
-- QUERY 2: Red Flag — Pagos Duplicados (Últimos 7 días)
-- ============================================================
SELECT
    g.sucursal,
    t.modelo,
    COALESCE(t.provincia, 'Sin Datos')     AS provincia,
    COALESCE(t.supervisor, 'Sin Supervisor') AS supervisor,
    df.anio,
    df.semana,
    g.descripcion,
    ROUND(g.monto::numeric, 2)             AS monto,
    COUNT(*)                               AS veces_repetido,
    MIN(g.fecha::date)                     AS primera_ocurrencia,
    MAX(g.fecha::date)                     AS ultima_ocurrencia,
    ROUND((COUNT(*) * g.monto)::numeric, 2) AS impacto_total_pesos,
    1 AS semana_rel
FROM  gastos g
JOIN  dim_fechas df ON df.fecha_iso = g.fecha
LEFT JOIN (
    SELECT DISTINCT ON (normalize_store_name(nombre_datalive))
        modelo, provincia, supervisor, nombre_datalive
    FROM tiendas
    ORDER BY normalize_store_name(nombre_datalive), id_tienda DESC
) t ON normalize_store_name(t.nombre_datalive) = normalize_store_name(g.sucursal)
WHERE
    g.fecha::date >= CURRENT_DATE - INTERVAL '7 days'
    AND g.monto  > 0
    AND g.descripcion IS NOT NULL
GROUP BY
    g.sucursal, t.modelo, t.provincia, t.supervisor,
    df.anio, df.semana, g.descripcion, g.monto
HAVING COUNT(*) >= 2
ORDER BY impacto_total_pesos DESC, g.sucursal;
"""

SQL_PICOS_VARIOS = """
-- ============================================================
-- QUERY 3: Red Flag — Picos inusuales en Varios (Últimos 7 días)
-- ============================================================
WITH
historico_varios AS (
    SELECT
        sucursal,
        modelo,
        anio,
        semana,
        SUM(monto) AS gasto_semana
    FROM   v_gastos_clasificados
    WHERE
        categoria_cfo IN ('Otros Gastos Operativos', 'SG&A (Administración y Gtos Gral)')
        AND fecha >= CURRENT_DATE - INTERVAL '52 weeks'
        AND fecha < CURRENT_DATE - INTERVAL '7 days'
        AND modelo IS NOT NULL
    GROUP BY sucursal, modelo, anio, semana
),
avg_historico_varios AS (
    SELECT
        sucursal,
        modelo,
        AVG(gasto_semana)    AS avg_varios,
        STDDEV(gasto_semana) AS std_varios,
        COUNT(*)             AS semanas_con_datos
    FROM   historico_varios
    GROUP BY sucursal, modelo
    HAVING COUNT(*) >= {min_semanas}
),
reciente_varios_transacciones AS (
    SELECT
        sucursal,
        modelo,
        provincia,
        supervisor,
        anio,
        semana,
        monto,
        descripcion,
        fecha,
        ROW_NUMBER() OVER (PARTITION BY sucursal, anio, semana ORDER BY monto DESC) AS rn,
        SUM(monto) OVER (PARTITION BY sucursal, anio, semana) AS gasto_varios_semana
    FROM   v_gastos_clasificados
    WHERE
        categoria_cfo IN ('Otros Gastos Operativos', 'SG&A (Administración y Gtos Gral)')
        AND fecha >= CURRENT_DATE - INTERVAL '7 days'
        AND modelo IS NOT NULL
)
SELECT
    rv.sucursal,
    rv.modelo,
    COALESCE(rv.provincia, 'Sin Datos')                              AS provincia,
    COALESCE(rv.supervisor, 'Sin Supervisor')                        AS supervisor,
    rv.anio,
    rv.semana,
    1 AS semana_rel,
    ROUND(rv.gasto_varios_semana::numeric, 2)                        AS gasto_varios_actual,
    ROUND(av.avg_varios::numeric, 2)                                 AS avg_varios_historico,
    ROUND((rv.gasto_varios_semana - av.avg_varios)::numeric, 2)      AS delta_pesos,
    ROUND(((rv.gasto_varios_semana - av.avg_varios) / NULLIF(av.avg_varios, 0) * 100)::numeric, 1) AS delta_pct_varios,
    rv.descripcion                                                   AS max_tx_desc,
    rv.monto                                                         AS max_tx_monto,
    rv.fecha                                                         AS max_tx_fecha
FROM   reciente_varios_transacciones rv
JOIN   avg_historico_varios av ON av.sucursal = rv.sucursal
WHERE  rv.rn = 1 AND rv.gasto_varios_semana > av.avg_varios * 1.30
ORDER BY delta_pesos DESC;
""".format(min_semanas=MIN_SEMANAS_HISTORICO)


# ═══════════════════════════════════════════════════════════════════════════════
# CONEXIÓN A BASE DE DATOS
# ═══════════════════════════════════════════════════════════════════════════════

def get_db_engine():
    """
    Crea un SQLAlchemy engine read-only para psycopg2 via SSH tunnel.
    Usa las credenciales DB_* del archivo .env.
    El tunnel debe estar activo (localhost:DB_PORT → VPS:5432).
    SQLAlchemy es el conector requerido por pd.read_sql_query (sin UserWarning).
    """
    host   = os.getenv("DB_HOST", "localhost")
    port   = int(os.getenv("DB_PORT", "15433"))
    dbname = os.getenv("DB_NAME", "postgres_datalive")
    user   = os.getenv("DB_USER", "auditflow_admin")
    passwd = os.getenv("DB_PASS") or os.getenv("DB_PASSWORD", "")
    url    = f"postgresql+psycopg2://{user}:{passwd}@{host}:{port}/{dbname}"
    return create_engine(
        url,
        connect_args={
            "options": "-c default_transaction_read_only=on",  # Fuerza read-only
            "connect_timeout": 15,
        },
        pool_pre_ping=True,   # Detecta tunnels caídos antes de ejecutar
    )


def run_query(engine, sql: str, label: str) -> pd.DataFrame:
    """Ejecuta una query SELECT y retorna un DataFrame de Pandas (sin warnings)."""
    print(f"  ▶ Ejecutando: {label}...", end=" ", flush=True)
    try:
        with engine.connect() as conn:
            df = pd.read_sql_query(text(sql), conn)
        print(f"✓ {len(df)} filas")
        return df
    except Exception as e:
        print(f"✗ ERROR")
        raise RuntimeError(f"Falló la query '{label}': {e}") from e


# ═══════════════════════════════════════════════════════════════════════════════
# LÓGICA DE CRITICIDAD
# ═══════════════════════════════════════════════════════════════════════════════

def format_spanish_date(date_val) -> str:
    """Formatea una fecha como DD-Mes (ej. 14-Junio)."""
    if date_val is None:
        return "Sin Fecha"
    if isinstance(date_val, (datetime, date)):
        dt = date_val
    else:
        try:
            # Intentar parsear si viene como string
            dt = datetime.strptime(str(date_val)[:10], "%Y-%m-%d")
        except Exception:
            return str(date_val)
    
    meses = {
        1: "Enero", 2: "Febrero", 3: "Marzo", 4: "Abril",
        5: "Mayo", 6: "Junio", 7: "Julio", 8: "Agosto",
        9: "Septiembre", 10: "Octubre", 11: "Noviembre", 12: "Diciembre"
    }
    return f"{dt.day}-{meses.get(dt.month, 'Mes')}"


def _fmt_pesos_clean(value) -> str:
    """Formatea un número con comas para miles (ej. $580,000)."""
    try:
        v = float(value)
        return f"${v:,.0f}"
    except (TypeError, ValueError):
        return "—"


def _get_store_block(modelo_str: str) -> str:
    """
    Clasifica una tienda en uno de los 3 bloques principales:
    - PROPIA (TIENDAS PROPIAS)
    - COFO (TIENDAS COFO)
    - FRANQUICIA (FRANQUICIAS)
    """
    if not modelo_str:
        return "FRANQUICIA"
    m = str(modelo_str).strip().upper()
    if "PROPIA" in m:
        return "PROPIA"
    elif "COFO" in m or "CO-FRANQUICIADO" in m:
        return "COFO"
    elif "FRANQUICIA" in m or "FRANQUICIADO" in m or "MASTER" in m:
        return "FRANQUICIA"
    else:
        if "PROP" in m:
            return "PROPIA"
        if "CONF" in m or "COF" in m:
            return "COFO"
        return "FRANQUICIA"


def _normalize_modelo(modelo_str: str) -> str:
    """Normaliza el valor de modelo para clasificación de prioridad."""
    if not modelo_str:
        return "DESCONOCIDO"
    return modelo_str.strip().upper()


def _get_prioridad(modelo: str) -> int:
    """Retorna 1 (Propias/COFO) o 2 (Franquicias) según el modelo."""
    m = _normalize_modelo(modelo)
    if m in MODELOS_PRIORIDAD_1:
        return 1
    if m in MODELOS_PRIORIDAD_2:
        return 2
    return 3  # Desconocido — se muestra al final


def _get_prioridad_label(prioridad: int) -> str:
    labels = {
        1: "PRIORIDAD 1 — PROPIAS & COFO (Riesgo Caja Central)",
        2: "PRIORIDAD 2 — FRANQUICIAS (Riesgo Margen Comercial)",
        3: "PRIORIDAD 3 — MODELO DESCONOCIDO",
    }
    return labels.get(prioridad, "PRIORIDAD 3")


def compute_criticality(df_desvios: pd.DataFrame,
                         df_duplicados: pd.DataFrame,
                         df_picos: pd.DataFrame) -> pd.DataFrame:
    """Calcula un score de criticidad limitando a las alertas de los últimos 7 días."""
    scores = {}

    def _init_store(row):
        key = row["sucursal"]
        if key not in scores:
            modelo = row.get("modelo", "")
            scores[key] = {
                "sucursal": key,
                "modelo": modelo,
                "store_block": _get_store_block(modelo),
                "provincia": row.get("provincia", "Sin Datos"),
                "supervisor": row.get("supervisor", "Sin Supervisor") if pd.notnull(row.get("supervisor")) else "Sin Supervisor",
                "score": 0,
                "flags": [],
                "capital_en_riesgo": 0.0,
            }
        return scores[key]

    if not df_desvios.empty:
        for _, row in df_desvios.iterrows():
            if row.get("semaforo") not in ("ROJO", "AMARILLO"): continue
            store = _init_store(row)
            cat = str(row.get("categoria_cfo", ""))
            delta = float(row.get("delta_pct", 0) or 0)
            delta_pesos = float(row.get("delta_pesos", 0) or 0)
            is_critical = (cat in CATS_PERSONAL or cat in CATS_ESTRUCTURA)
            pts = (40 if row["semaforo"] == "ROJO" else 25) if is_critical else (20 if row["semaforo"] == "ROJO" else 10)
            store["score"] += pts
            
            cat_label = "Nómina" if cat in CATS_PERSONAL else ("Estructura" if cat in CATS_ESTRUCTURA else cat.split("(")[0].strip())
            direction = "excedida" if delta > 0 else "disminuida"
            desc = f"Desvío de {cat_label} {direction} en {abs(delta):.0f}% vs histórico"
            store["flags"].append({"tipo": "DESVÍO", "semaforo": row["semaforo"], "desc": desc, "monto": delta_pesos, "pts": pts})

    if not df_duplicados.empty:
        for _, row in df_duplicados.iterrows():
            store = _init_store(row)
            impacto = float(row.get("impacto_total_pesos", 0) or 0)
            veces = int(row.get("veces_repetido", 2))
            desc = f"{veces} pagos duplicados idénticos por '{row.get('descripcion', '')}'"
            pts = 30 * (veces - 1)
            store["score"] += pts
            store["flags"].append({"tipo": "DUPLICADO", "semaforo": "ROJO", "desc": desc, "monto": impacto, "pts": pts})

    if not df_picos.empty:
        for _, row in df_picos.iterrows():
            store = _init_store(row)
            delta_pesos = float(row.get("delta_pesos", 0) or 0)
            monto = float(row.get("max_tx_monto", 0) or 0)
            desc = f"Pico en Varios de {_fmt_pesos_clean(monto)} por '{row.get('max_tx_desc', '')}'"
            pts = 20
            store["score"] += pts
            store["flags"].append({"tipo": "PICO", "semaforo": "ROJO" if float(row.get("delta_pct_varios", 0) or 0) > 40 else "AMARILLO", "desc": desc, "monto": delta_pesos, "pts": pts})

    if not scores: return pd.DataFrame()

    for store in scores.values():
        # Truncar a max 3 alertas por tienda ordenado por monto
        store["flags"] = sorted(store["flags"], key=lambda x: max(0, x["monto"]), reverse=True)[:3]
        store["capital_en_riesgo"] = sum(max(0, f["monto"]) for f in store["flags"])

    df = pd.DataFrame(list(scores.values()))
    df["prioridad"] = df["modelo"].apply(lambda m: _get_prioridad(str(m)))
    df["semaforo_global"] = df["score"].apply(lambda s: "ROJO" if s >= 40 else ("AMARILLO" if s >= 15 else "VERDE"))
    return df[df["semaforo_global"] != "VERDE"].reset_index(drop=True)

def get_truncated_criticality(df_criticality: pd.DataFrame) -> pd.DataFrame:
    # Retornamos el DF tal cual ya filtrado a Rojos/Amarillos. (Limitado 3 alertas internamente)
    return df_criticality

def build_audit_route(df_criticality: pd.DataFrame) -> pd.DataFrame:
    if df_criticality.empty: return pd.DataFrame()
    # Agrupar por Supervisor, luego ordenar por prioridad (PROPIA/COFO = 1) y luego por riesgo
    df_ruta = df_criticality.sort_values(
        ["supervisor", "prioridad", "capital_en_riesgo"],
        ascending=[True, True, False]
    )
    return df_ruta.reset_index(drop=True)

# ═══════════════════════════════════════════════════════════════════════════════
# RENDERIZADO HTML (MOBILE FIRST)
# ═══════════════════════════════════════════════════════════════════════════════

def render_html_report(df_criticality, df_route, df_desvios, df_duplicados, df_picos, semana_reporte) -> str:
    now_str = datetime.now().strftime("%d/%m/%Y %H:%M")
    total_capital = df_route["capital_en_riesgo"].sum() if not df_route.empty else 0
    total_alertas = len(df_route)
    
    sections = ""
    if not df_route.empty:
        # Group by Supervisor
        for supervisor, group in df_route.groupby("supervisor", sort=False):
            sections += f"""
            <div style="background-color: #1e293b; padding: 12px; margin: 16px 0 8px 0; border-radius: 8px; color: #f8fafc; font-size: 18px; font-weight: bold; border-left: 4px solid #3b82f6;">
                👤 Supervisor: {supervisor}
            </div>
            """
            for _, row in group.iterrows():
                tienda = row["sucursal"]
                sem = "🔴" if row["semaforo_global"] == "ROJO" else "🟡"
                modelo = row["store_block"]
                
                cards_html = ""
                for flag in row["flags"]:
                    # Inferir accion del supervisor
                    if flag["tipo"] == "DUPLICADO":
                        accion = "Validar caja y pedir tickets de los pagos repetidos."
                    elif flag["tipo"] == "PICO":
                        accion = "Pedir comprobante físico del gasto."
                    else:
                        accion = "Indagar con el encargado motivos del desvío operativo."
                        
                    monto_fmt = _fmt_pesos_clean(max(0, flag["monto"]))
                    cards_html += f"""
                    <div style="background-color: #0f172a; padding: 12px; margin-bottom: 8px; border-radius: 6px; border-left: 3px solid #ef4444; font-size: 15px; color: #e2e8f0; line-height: 1.5;">
                        <div style="margin-bottom: 4px;">🔴 <strong>[ERROR DETECTADO]:</strong> {flag['desc']}</div>
                        <div style="margin-bottom: 4px; color: #f87171;">💰 <strong>[MONTO EN RIESGO]:</strong> {monto_fmt}</div>
                        <div style="color: #60a5fa;">🔍 <strong>[ACCIÓN DEL SUPERVISOR]:</strong> {accion}</div>
                    </div>
                    """
                
                sections += f"""
                <div style="margin-bottom: 20px; padding: 16px; background-color: #1e293b; border-radius: 8px; box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1);">
                    <div style="font-size: 20px; font-weight: bold; color: #ffffff; margin-bottom: 4px;">{sem} {tienda}</div>
                    <div style="font-size: 14px; color: #94a3b8; margin-bottom: 12px; text-transform: uppercase;">{modelo} - Total Riesgo: {_fmt_pesos_clean(row["capital_en_riesgo"])}</div>
                    {cards_html}
                </div>
                """
    else:
        sections = "<div style='color: #4ade80; font-size: 18px; padding: 20px;'>✅ Sin anomalías detectadas en los últimos 7 días.</div>"

    html = f"""
    <!DOCTYPE html>
    <html lang="es">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <style>
            body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; background-color: #0f172a; margin: 0; padding: 16px; color: #f8fafc; }}
            .header {{ font-size: 24px; font-weight: bold; margin-bottom: 8px; color: #ffffff; }}
            .sub-header {{ font-size: 14px; color: #94a3b8; margin-bottom: 24px; }}
            .kpi-box {{ background-color: #1e293b; border-radius: 8px; padding: 16px; text-align: center; margin-bottom: 24px; border-top: 4px solid #ef4444; }}
            .kpi-title {{ font-size: 14px; color: #94a3b8; text-transform: uppercase; }}
            .kpi-value {{ font-size: 28px; font-weight: bold; color: #ef4444; margin-top: 8px; }}
        </style>
    </head>
    <body>
        <div class="header">Hoja de Ruta de Intervención Táctica</div>
        <div class="sub-header">{semana_reporte} | Ventana: Últimos 7 Días</div>
        
        <div class="kpi-box">
            <div class="kpi-title">Capital Total en Riesgo Inmediato</div>
            <div class="kpi-value">{_fmt_pesos_clean(total_capital)}</div>
            <div style="font-size: 14px; color: #cbd5e1; margin-top: 8px;">{total_alertas} sucursales afectadas</div>
        </div>

        {sections}
        
        <div style="margin-top: 32px; font-size: 12px; color: #64748b; text-align: center;">
            Reporte generado automáticamente · TDE Control Tower<br>{now_str}
        </div>
    </body>
    </html>
    """
    return html

def send_email(html_body: str, subject: str) -> bool:
    import smtplib, os
    from email.mime.multipart import MIMEMultipart
    from email.mime.text import MIMEText
    
    smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER", "")
    smtp_pass = os.getenv("SMTP_PASS", "")
    recipient  = os.getenv("REPORT_RECIPIENT", "")

    if not all([smtp_user, smtp_pass, recipient]):
        print("SMTP no configurado.")
        return False

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = smtp_user
    msg["To"] = recipient
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    recipients = [r.strip() for r in recipient.split(",") if r.strip()]

    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=30) as server:
            server.ehlo()
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.sendmail(smtp_user, recipients, msg.as_bytes())
        return True
    except Exception as e:
        print(f"Error SMTP: {e}")
        return False

def main():
    parser = argparse.ArgumentParser(
        description="Mapa de Criticidad Semanal — Sistema de Alertas Tempranas TDE"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Genera el HTML y lo guarda en disco pero NO envía el email.",
    )
    parser.add_argument(
        "--preview",
        action="store_true",
        help="Imprime las 3 queries SQL y sale sin conectar a la DB.",
    )
    parser.add_argument(
        "--output",
        default=None,
        metavar="ARCHIVO.html",
        help="Ruta para guardar el HTML generado (default: auto en el directorio del script).",
    )
    args = parser.parse_args()

    # ── Modo preview ────────────────────────────────────────────────────────
    if args.preview:
        print("\n" + "═" * 70)
        print("QUERY 1 — DESVÍOS SEMANALES")
        print("═" * 70)
        print(SQL_DESVIOS_SEMANALES)
        print("\n" + "═" * 70)
        print("QUERY 2 — PAGOS DUPLICADOS")
        print("═" * 70)
        print(SQL_PAGOS_DUPLICADOS)
        print("\n" + "═" * 70)
        print("QUERY 3 — PICOS EN VARIOS")
        print("═" * 70)
        print(SQL_PICOS_VARIOS)
        sys.exit(0)

    print("\n" + "═" * 60)
    print("  MAPA DE CRITICIDAD SEMANAL — TDE Control Tower")
    print("═" * 60)
    print(f"  Inicio: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"  Modo: {'dry-run (sin email)' if args.dry_run else 'PRODUCCIÓN (enviará email)'}")
    print()

    # ── Conexión y ejecución de queries ─────────────────────────────────────
    print("📡 Conectando a PostgreSQL (localhost:{})...".format(
        os.getenv("DB_PORT", "15433")
    ))
    try:
        engine = get_db_engine()
        # pool_pre_ping detecta el tunnel caído; forzamos una conexión de prueba
        with engine.connect():
            pass
        print("  ✓ Conexión establecida\n")
    except Exception as e:
        print(f"\n  ✗ No se pudo conectar a la DB: {e}")
        print("  → Verifica que el SSH tunnel esté activo.")
        print("  → Comando: /usr/bin/expect scratch/tunnel_vps.sh &")
        sys.exit(1)

    print("🔍 Ejecutando análisis...")
    try:
        df_desvios    = run_query(engine, SQL_DESVIOS_SEMANALES, "Desvíos semanales")
        df_duplicados = run_query(engine, SQL_PAGOS_DUPLICADOS,  "Pagos duplicados")
        df_picos      = run_query(engine, SQL_PICOS_VARIOS,      "Picos en Varios")
    finally:
        engine.dispose()

    # ── Detectar semana del reporte ─────────────────────────────────────────
    if not df_desvios.empty and "anio" in df_desvios.columns and "semana" in df_desvios.columns:
        latest = df_desvios.sort_values(["anio", "semana"], ascending=False).iloc[0]
        semana_reporte = f"Año {int(latest['anio'])} — Semana {int(latest['semana'])}"
    else:
        semana_reporte = f"Semana del {date.today().strftime('%d/%m/%Y')}"

    # ── Calcular criticidad y ruta ──────────────────────────────────────────
    print("\n🧮 Calculando criticidad...")
    df_criticality = compute_criticality(df_desvios, df_duplicados, df_picos)
    df_displayed   = get_truncated_criticality(df_criticality)
    df_route       = build_audit_route(df_displayed)

    criticas  = int((df_displayed["semaforo_global"] == "ROJO").sum()) if not df_displayed.empty else 0
    alertas   = int((df_displayed["semaforo_global"] == "AMARILLO").sum()) if not df_displayed.empty else 0
    print(f"  ✓ {criticas} tienda(s) ROJO · {alertas} AMARILLO · {len(df_route)} en ruta de auditoría")

    # Calcular capital en riesgo total
    total_capital_riesgo = df_displayed["capital_en_riesgo"].sum() if not df_displayed.empty else 0.0

    # ── Renderizar HTML ─────────────────────────────────────────────────────
    print("\n🎨 Generando reporte HTML...")
    html = render_html_report(
        df_criticality=df_displayed,
        df_route=df_route,
        df_desvios=df_desvios,
        df_duplicados=df_duplicados,
        df_picos=df_picos,
        semana_reporte=semana_reporte,
    )

    # ── Guardar HTML en disco ───────────────────────────────────────────────
    ts = datetime.now().strftime("%Y%m%d_%H%M")
    output_path = args.output or (
        Path(__file__).parent / f"criticidad_{ts}.html"
    )
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"  ✓ HTML guardado: {output_path}")

    # ── Enviar email ────────────────────────────────────────────────────────
    if not args.dry_run:
        print("\n📧 Enviando email...")
        subject = (
            f"[TDE] Mapa de Criticidad Semanal · {semana_reporte} · "
            f"Capital en Riesgo: {_fmt_pesos_clean(total_capital_riesgo)}"
        )
        send_email(html, subject)
    else:
        print("\n  ℹ️  Modo dry-run: email omitido.")

    print("\n" + "═" * 60)
    print(f"  ✅ Proceso completado: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("═" * 60 + "\n")


if __name__ == "__main__":
    main()
