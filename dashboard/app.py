"""Dashboard Datalive — Ventas por sucursal (Modern UI)."""
import os
import psycopg2
from datetime import date, timedelta
from pathlib import Path
from typing import List, Optional

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

DB_PATH = os.getenv("DATALIVE_DB", str(Path(__file__).parent.parent / "datalive.db")) # Mantenido por ref de variable pero no se usará
PG_HOST = os.getenv("DB_HOST", "localhost")
PG_PORT = os.getenv("DB_PORT", "5433")
PG_USER = os.getenv("DB_USER", "postgres")
PG_PASS = os.getenv("DB_PASS", "tu_password_seguro")
PG_DB = os.getenv("DB_NAME", "datalive")

st.set_page_config(page_title="Datalive Dashboard", page_icon="📈", layout="wide")

# ── Estética Premium (Inspirada en SaaS Fintech) ──────────────────────────────
CUSTOM_CSS = """
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

    /* Fondo general de la app */
    [data-testid="stAppViewContainer"] {
        background-color: #F7F9FC; /* Gris/Azul súper claro, estilo ACRU */
        font-family: 'Inter', sans-serif;
    }
    
    /* Sidebar limpio */
    [data-testid="stSidebar"] {
        background-color: #FFFFFF;
        border-right: 1px solid #EAEFFF;
    }

    #MainMenu {visibility: hidden;}
    header {visibility: hidden;}
    footer {visibility: hidden;}

    /* Tarjetas de Métricas (KPIs) idénticas a los diseños */
    [data-testid="stMetric"] {
        background-color: #FFFFFF;
        border-radius: 24px;
        padding: 24px;
        box-shadow: 0px 4px 24px -8px rgba(22, 36, 65, 0.08);
        border: 1px solid #F0F3F8;
        transition: transform 0.2s ease, box-shadow 0.2s ease;
    }
    [data-testid="stMetric"]:hover {
        transform: translateY(-2px);
        box-shadow: 0px 12px 32px -8px rgba(22, 36, 65, 0.12);
    }
    [data-testid="stMetricLabel"] {
        font-size: 14px;
        color: #8F9BBA;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.5px;
    }
    [data-testid="stMetricValue"] {
        font-size: 34px;
        font-weight: 800;
        color: #1B254B;
        letter-spacing: -1px;
        padding-top: 8px;
    }
    [data-testid="stMetricDelta"] {
        font-size: 14px;
        font-weight: 700;
        background: #F4F7FE;
        padding: 4px 8px;
        border-radius: 8px;
        display: inline-block;
        margin-top: 8px;
    }

    /* Títulos */
    h1, h2, h3 {
        color: #1B254B !important;
        font-weight: 800 !important;
        letter-spacing: -0.5px;
    }

    /* Botones estilo Pill */
    .stButton > button {
        border-radius: 14px;
        font-weight: 600;
        border: none;
        box-shadow: 0px 4px 12px rgba(0, 0, 0, 0.04);
        transition: all 0.2s ease;
    }
    .stButton > button[kind="primary"] {
        background: linear-gradient(135deg, #7A5AF8 0%, #5228F5 100%);
        color: white;
    }
    .stButton > button[kind="primary"]:hover {
        box-shadow: 0px 8px 20px rgba(82, 40, 245, 0.3);
        transform: translateY(-2px);
    }
    
    hr {
        border-top-color: #E2E8F0 !important;
    }
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

# ── Data ──────────────────────────────────────────────────────────────────────
@st.cache_data(ttl=300)
def load_data() -> pd.DataFrame:
    conn = psycopg2.connect(
        host=PG_HOST, port=PG_PORT, database=PG_DB, user=PG_USER, password=PG_PASS
    )
    df = pd.read_sql(
        """
        SELECT
            v.fecha, v.sucursal, v.tot_comandas, v.total_vtas,
            v.vtas_efectivo, v.vtas_online,
            v.total_gastos, v.total_sueldos, v.neto_dia,
            COALESCE(t.modelo,     'Sin clasificar') AS modelo,
            COALESCE(t.supervisor, 'Sin asignar')    AS supervisor
        FROM ventas v
        LEFT JOIN tiendas t
            ON normalize_store_name(v.sucursal) = normalize_store_name(t.nombre_datalive)
        """,
        conn,
    )
    conn.close()
    df["fecha"] = pd.to_datetime(df["fecha"], errors="coerce")
    return df.dropna(subset=["fecha"])

df_raw = load_data()
if df_raw.empty:
    st.error("La base de datos está vacía o no se pudo cargar.")
    st.stop()

FECHA_MIN = df_raw["fecha"].min().date()
FECHA_MAX = df_raw["fecha"].max().date()
TODAS_SUC  = sorted(df_raw["sucursal"].dropna().unique())
MAX_TOP_N  = len(TODAS_SUC)

# ── Session state ─────────────────────────────────────────────────────────────
_DEFAULTS = {"cross_suc": None, "cross_modelo": None, "date_preset": None}
for _k, _v in _DEFAULTS.items():
    if _k not in st.session_state:
        st.session_state[_k] = _v

# ── Date-preset helpers ───────────────────────────────────────────────────────
def _preset_dates(preset: str):
    hoy = date.today()
    if preset == "Hoy": return hoy, hoy
    if preset == "Ayer":
        d = hoy - timedelta(days=1)
        return d, d
    if preset == "7 días": return hoy - timedelta(days=6), hoy
    if preset == "Este Mes": return hoy.replace(day=1), hoy
    if preset == "Mes Pasado":
        first_this = hoy.replace(day=1)
        last_prev  = first_this - timedelta(days=1)
        return last_prev.replace(day=1), last_prev
    return FECHA_MIN, FECHA_MAX

# ── Sidebar ───────────────────────────────────────────────────────────────────
st.sidebar.title("Configuración")
PRESETS = ["Hoy", "Ayer", "7 días", "Este Mes", "Mes Pasado"]
st.sidebar.markdown("**Período de Análisis**")
p_cols = st.sidebar.columns(3)
for i, p in enumerate(PRESETS):
    is_active = st.session_state.date_preset == p
    if p_cols[i % 3].button(p, key=f"btn_{p}", type="primary" if is_active else "secondary", use_container_width=True):
        st.session_state.date_preset = None if is_active else p
        st.rerun()

if st.session_state.date_preset:
    _d0, _d1 = _preset_dates(st.session_state.date_preset)
    _d0, _d1 = max(_d0, FECHA_MIN), min(_d1, FECHA_MAX)
else:
    _d0, _d1 = FECHA_MIN, FECHA_MAX

rango = st.sidebar.date_input(" ", value=(_d0, _d1), min_value=FECHA_MIN, max_value=FECHA_MAX, label_visibility="collapsed")
if isinstance(rango, (list, tuple)) and len(rango) == 2:
    f_desde, f_hasta = pd.Timestamp(rango[0]), pd.Timestamp(rango[1])
    if (rango[0] != _d0 or rango[1] != _d1) and st.session_state.date_preset:
        st.session_state.date_preset = None
else:
    f_desde, f_hasta = pd.Timestamp(_d0), pd.Timestamp(_d1)

st.sidebar.markdown("---")
top_n = st.sidebar.slider("Top Sucursales a mostrar", min_value=5, max_value=MAX_TOP_N, value=10)
st.sidebar.markdown("---")

all_supervisors = sorted(df_raw["supervisor"].dropna().unique())
sup_sel = st.sidebar.multiselect("Supervisor", options=all_supervisors, default=[], placeholder="Todos los supervisores")

all_modelos = sorted(df_raw["modelo"].dropna().unique())
mod_sel_sidebar = st.sidebar.multiselect("Modelo de negocio", options=all_modelos, default=[], placeholder="Todos los modelos")

_pool = df_raw.copy()
if sup_sel: _pool = _pool[_pool["supervisor"].isin(sup_sel)]
if mod_sel_sidebar: _pool = _pool[_pool["modelo"].isin(mod_sel_sidebar)]
suc_pool = sorted(_pool["sucursal"].dropna().unique())
suc_sel = st.sidebar.multiselect("Sucursales", options=suc_pool, default=suc_pool)

_chips_activos = bool(st.session_state.cross_suc or st.session_state.cross_modelo)
if _chips_activos:
    st.sidebar.markdown("---")
    if st.sidebar.button("🗑️ Limpiar Filtros Interactivos", type="primary"):
        st.session_state.cross_suc = None
        st.session_state.cross_modelo = None
        st.rerun()

# ── Apply filters ─────────────────────────────────────────────────────────────
df = df_raw[df_raw["fecha"].between(f_desde, f_hasta) & df_raw["sucursal"].isin(suc_sel)].copy()

if st.session_state.cross_modelo: df = df[df["modelo"] == st.session_state.cross_modelo]
if st.session_state.cross_suc: df = df[df["sucursal"] == st.session_state.cross_suc]

_period_days = max((f_hasta - f_desde).days + 1, 1)
_prev_hasta  = f_desde - pd.Timedelta(days=1)
_prev_desde  = f_desde - pd.Timedelta(days=_period_days)
df_prev = df_raw[df_raw["fecha"].between(_prev_desde, _prev_hasta) & df_raw["sucursal"].isin(suc_sel)].copy()

if st.session_state.cross_modelo: df_prev = df_prev[df_prev["modelo"] == st.session_state.cross_modelo]
if st.session_state.cross_suc: df_prev = df_prev[df_prev["sucursal"] == st.session_state.cross_suc]

# ── Utilities ─────────────────────────────────────────────────────────────────
def fmt(n: float) -> str: return f"$ {n:,.0f}".replace(",", ".")
def delta_str(curr: float, prev: float) -> Optional[str]:
    if prev == 0: return None
    d = (curr - prev) / abs(prev) * 100
    return f"{'+' if d >= 0 else ''}{d:.1f}%"

def top_suc(frame: pd.DataFrame, col: str) -> List[str]:
    if st.session_state.cross_suc: return frame["sucursal"].unique().tolist()
    return frame.groupby("sucursal")[col].sum().nlargest(top_n).index.tolist()

def empty_chart(msg: str = "Sin datos") -> object:
    fig = px.bar(pd.DataFrame({"x": [0], "y": [""]}), x="x", y="y", orientation="h")
    fig.update_layout(
        annotations=[dict(text=msg, xref="paper", yref="paper", x=0.5, y=0.5, showarrow=False, font=dict(size=14, color="#A3AED0"))],
        xaxis_visible=False, yaxis_visible=False, height=250, margin=dict(l=0, r=0, t=0, b=0),
        plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)"
    )
    return fig

gastos_vacios = (df["total_gastos"].sum() + df["total_sueldos"].sum()) == 0

# ── Header ─────────────────────────────────────────────────────
st.title("Panel de Rendimiento")

if _chips_activos:
    chips = ""
    if st.session_state.cross_modelo:
        chips += f'<span style="background:linear-gradient(135deg, #7A5AF8 0%, #5228F5 100%);color:white;padding:6px 16px;border-radius:20px;margin-right:8px;font-size:13px;font-weight:600;box-shadow:0px 4px 10px rgba(82,40,245,0.2);">🏷️ {st.session_state.cross_modelo}</span>'
    if st.session_state.cross_suc:
        chips += f'<span style="background:#1B254B;color:white;padding:6px 16px;border-radius:20px;margin-right:8px;font-size:13px;font-weight:600;box-shadow:0px 4px 10px rgba(27,37,75,0.2);">📍 {st.session_state.cross_suc}</span>'
    st.markdown(chips, unsafe_allow_html=True)
    st.markdown("<br>", unsafe_allow_html=True)

# ── KPIs ───────────────────────────────────────────────────────────
total_vtas     = df["total_vtas"].sum()
prev_vtas      = df_prev["total_vtas"].sum()
total_neto     = df["neto_dia"].sum()
prev_neto      = df_prev["neto_dia"].sum()
total_gastos   = df["total_gastos"].sum() + df["total_sueldos"].sum()
total_comandas = df["tot_comandas"].sum()
ticket_prom    = total_vtas / total_comandas if total_comandas > 0 else 0
prev_comandas  = df_prev["tot_comandas"].sum()
prev_ticket    = df_prev["total_vtas"].sum() / prev_comandas if prev_comandas > 0 else 0

c1, c2, c3, c4 = st.columns(4)
c1.metric("Ingresos Totales", fmt(total_vtas), delta_str(total_vtas, prev_vtas))
c2.metric("Neto Generado",    fmt(total_neto), delta_str(total_neto, prev_neto))
c3.metric("Ticket Promedio",  fmt(ticket_prom) if ticket_prom else "—", delta_str(ticket_prom, prev_ticket))
c4.metric("Operaciones",      f"{total_comandas:,.0f}".replace(",", "."), delta_str(total_comandas, prev_comandas))

st.markdown("<br>", unsafe_allow_html=True)

if df.empty:
    st.warning("⚠️ Sin datos para los filtros seleccionados.")
    st.stop()

# ── Gráficos Principales ───────────────────────────
col_l, col_r = st.columns([1, 1.5]) # Damos un poco más de espacio al gráfico de tiempo

with col_l:
    st.subheader(f"Top Ventas" if not st.session_state.cross_suc else f"📍 {st.session_state.cross_suc}")
    by_suc = df.groupby("sucursal", as_index=False)["total_vtas"].sum()
    _top1  = top_suc(by_suc, "total_vtas")
    by_suc_top = by_suc[by_suc["sucursal"].isin(_top1)].sort_values("total_vtas", ascending=True)

    if by_suc_top.empty:
        st.plotly_chart(empty_chart(), use_container_width=True)
    else:
        # Gráfico de barras horizontales limpio, sin grid, barras más finas
        fig1 = px.bar(by_suc_top, x="total_vtas", y="sucursal", orientation="h", text_auto=".2s")
        fig1.update_traces(
            marker_color="#7A5AF8", # Púrpura moderno
            marker_line_width=0,
            textfont_size=13, 
            textfont_color="#1B254B",
            textposition="outside", 
            cliponaxis=False,
            width=0.6 # Barras más finas y estilizadas
        )
        fig1.update_layout(
            plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
            height=320, margin=dict(l=0, r=40, t=10, b=0),
            yaxis_categoryorder="total ascending",
            xaxis=dict(visible=False, showgrid=False),
            yaxis=dict(title="", showgrid=False, tickfont=dict(color="#8F9BBA", size=13))
        )
        ev1 = st.plotly_chart(fig1, use_container_width=True, on_select="rerun", selection_mode="points")
        if ev1 and ev1.selection and ev1.selection.points:
            _clicked = ev1.selection.points[0].get("y")
            if _clicked and _clicked != st.session_state.cross_suc:
                st.session_state.cross_suc = _clicked
                st.rerun()

with col_r:
    st.subheader("Evolución de Ingresos")
    by_day = df.groupby("fecha", as_index=False)["total_vtas"].sum()

    if by_day.empty:
        st.plotly_chart(empty_chart(), use_container_width=True)
    else:
        # Gráfico de área suavizada (Spline) idéntico a Thrive y ACRU
        fig2 = px.area(by_day, x="fecha", y="total_vtas")
        fig2.update_traces(
            line=dict(color="#05CD99", width=3, shape="spline"), # Verde vibrante, línea curva
            fillcolor="rgba(5, 205, 153, 0.15)", # Verde con transparencia
            mode="lines+markers",
            marker=dict(color="#05CD99", size=6, symbol="circle", line=dict(color="#FFFFFF", width=2))
        )
        fig2.update_layout(
            plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
            height=320, margin=dict(l=0, r=10, t=10, b=0),
            xaxis=dict(title="", showgrid=False, tickfont=dict(color="#8F9BBA")),
            yaxis=dict(title="", showgrid=True, gridcolor="#EAEFFF", gridwidth=1, tickfont=dict(color="#8F9BBA"))
        )
        st.plotly_chart(fig2, use_container_width=True)

# ── Fila 2 ───────────────────────────────
st.markdown("<br>", unsafe_allow_html=True)
col_l2, col_r2, col_r3 = st.columns([1, 1, 1])

with col_l2:
    st.subheader("Efectivo vs Online")
    by_efvo = df.groupby("sucursal", as_index=False)[["vtas_efectivo", "vtas_online"]].sum()
    _top3   = top_suc(by_efvo, "vtas_efectivo")
    by_efvo_top = by_efvo[by_efvo["sucursal"].isin(_top3)].sort_values("vtas_efectivo", ascending=True)

    if by_efvo_top.empty or by_efvo_top[["vtas_efectivo", "vtas_online"]].sum().sum() == 0:
        st.plotly_chart(empty_chart("Sin datos"), use_container_width=True)
    else:
        melted3 = by_efvo_top.melt(id_vars="sucursal", value_vars=["vtas_efectivo", "vtas_online"], var_name="tipo", value_name="monto")
        melted3["tipo"] = melted3["tipo"].map({"vtas_efectivo": "Efectivo", "vtas_online": "Online"})
        fig3 = px.bar(melted3, y="sucursal", x="monto", color="tipo", orientation="h", barmode="stack", 
                      color_discrete_map={"Efectivo": "#FF8A4C", "Online": "#7A5AF8"}) # Naranja y Púrpura
        fig3.update_traces(width=0.5)
        fig3.update_layout(
            plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
            height=300, margin=dict(l=0, r=10, t=10, b=0), 
            legend=dict(orientation="h", yanchor="bottom", y=1.05, xanchor="left", x=0, title="", font=dict(color="#8F9BBA")),
            xaxis=dict(visible=False, showgrid=False),
            yaxis=dict(title="", showgrid=False, tickfont=dict(color="#8F9BBA"))
        )
        st.plotly_chart(fig3, use_container_width=True)

with col_r2:
    st.subheader("Por Modelo")
    by_modelo = df.groupby("modelo", as_index=False)["total_vtas"].sum()

    if by_modelo.empty or by_modelo["total_vtas"].sum() == 0:
        st.plotly_chart(empty_chart(), use_container_width=True)
    else:
        # Donut Chart muy limpio con agujero amplio
        fig4 = px.pie(by_modelo, names="modelo", values="total_vtas", hole=0.75, 
                      color_discrete_sequence=["#7A5AF8", "#05CD99", "#FF8A4C", "#EAEFFF"])
        fig4.update_traces(textposition="none", hoverinfo="label+value", marker=dict(line=dict(color='#FFFFFF', width=4)))
        fig4.update_layout(
            plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)", 
            height=300, margin=dict(l=0, r=0, t=10, b=0), 
            legend=dict(orientation="v", yanchor="middle", y=0.5, xanchor="left", x=0.9, font=dict(color="#8F9BBA"))
        )
        ev4 = st.plotly_chart(fig4, use_container_width=True, on_select="rerun", selection_mode="points")
        if ev4 and ev4.selection and ev4.selection.points:
            _clicked_mod = ev4.selection.points[0].get("label")
            if _clicked_mod and _clicked_mod != st.session_state.cross_modelo:
                st.session_state.cross_modelo = _clicked_mod
                st.session_state.cross_suc    = None
                st.rerun()

with col_r3:
    st.subheader("Resumen General")
    st.markdown("<br>", unsafe_allow_html=True)
    st.metric("Sucursales Activas", df["sucursal"].nunique())
    st.metric("Gastos Totales", "Sincronizando..." if gastos_vacios else fmt(total_gastos))
    prom_diario = total_vtas / _period_days if _period_days > 0 else 0
    st.metric("Promedio Diario ($)", fmt(prom_diario))

# ── Drill-down ────────────────────────────────────────────────────────────────
if st.session_state.cross_suc:
    st.markdown("---")
    st.subheader(f"Detalle Operativo: {st.session_state.cross_suc}")

    drill = df[["fecha", "tot_comandas", "total_vtas", "vtas_efectivo", "vtas_online", "neto_dia"]].copy().sort_values("fecha", ascending=False)
    drill["fecha"] = drill["fecha"].dt.strftime("%d/%m/%Y")
    drill.columns = ["Fecha", "Comandas", "Ventas", "Efectivo", "Online", "Neto"]

    st.dataframe(
        drill.style.format({
            "Ventas": "${:,.0f}", "Efectivo": "${:,.0f}", "Online": "${:,.0f}", "Neto": "${:,.0f}", "Comandas": "{:.0f}"
        }).set_properties(**{'background-color': 'white', 'color': '#1B254B', 'border-color': '#EAEFFF'}),
        use_container_width=True, height=250
    )