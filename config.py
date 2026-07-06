"""Configuración central — Scraper Datalive (Multi-tenant)."""
import os
from pathlib import Path
from dotenv import load_dotenv

# 1. Determinar el tenant activo (default: 'tde')
TENANT_ID = os.getenv("TENANT_ID", "tde").lower()

# 2. Cargar variables de entorno específicas del tenant
custom_env_paths = [
    Path(__file__).parent / "clientes" / TENANT_ID / "config" / f".env.{TENANT_ID}",
    Path(__file__).parent / "clientes" / TENANT_ID / "config" / ".env",
    Path(__file__).parent / f".env.{TENANT_ID}",
    Path(__file__).parent / ".env",
]

env_loaded = False
for path in custom_env_paths:
    if path.exists():
        load_dotenv(dotenv_path=path)
        print(f"ℹ️ Configuración cargada desde: {path}")
        env_loaded = True
        break

if not env_loaded:
    load_dotenv()  # Fallback estándar si no hay un archivo específico del tenant

# 3. Diccionario con la configuración específica de cada marca/franquicia
TENANTS_CONFIG = {
    "tde": {
        "nombre_franquicia": "Tienda de Empanadas",
        "id_empresa": "189",
        "url_base": "https://vm2.zona.dlsrvz.com/gen003/sistema/prd/",
        "url_login": os.getenv("DATALIVE_URL") or "https://vm2.zona.dlsrvz.com/gen003/sistema/prd/index.php",
        "usuario": os.getenv("DATALIVE_USER"),
        "password": os.getenv("DATALIVE_PASS"),
        "db_schema": "cliente_tde",  # Esquema PostgreSQL para aislamiento
        "primary_sucursal_name": "corrientes",  # Sucursal para bypass del modal inicial
        "todas_las_sucursales": [
            "4314", "4465", "4398", "4396", "4541", "3156", "3096", "3097", "4337",
            "3109", "3108", "3089", "3099", "3331", "3100", "4429", "4083", "4342",
            "3103", "3104", "3329", "4498", "3401", "4146", "4415", "3101", "3102",
            "3125", "4531", "4409", "3121", "3873", "4283", "3966", "3095", "3153",
            "3967", "3330", "4335", "4204", "3376", "3129", "3118", "4290", "3119",
            "3116", "4530", "4556"
        ],
        "sucursales_nombres": {
            "4314": "Corrientes",
            "4465": "Gascon",
            "4398": "Rosario_2",
            "4396": "Viamonte_2",
            "4541": "Anelo",
            "3156": "Avellaneda",
            "3096": "Ayacucho",
            "3097": "B_Mitre",
            "4337": "Bahia_Blanca",
            "3109": "Beiro",
            "3108": "Belgrano",
            "3089": "BERNAL",
            "3099": "Bolivar_CABA",
            "3331": "Burzaco",
            "3100": "Calasanz",
            "4429": "Canuelas",
            "4083": "Carros_Fabrica_TDE",
            "4342": "Caseros",
            "3103": "Curapaligue",
            "3104": "Del_Barco_Centenera",
            "3329": "Ecuador",
            "4498": "Florencio_Varela",
            "3401": "Hurlingham",
            "4146": "Lacroze",
            "4415": "LP19",
            "3101": "LP2",
            "3102": "LP5",
            "3125": "LP8",
            "4531": "Maipu",
            "4409": "Moreno",
            "3121": "Munro",
            "3873": "Neuquen",
            "4283": "Neuquen_Centenario",
            "3966": "Neuquen_Centro",
            "3095": "Paternal",
            "3153": "Piloto_TDE",
            "3967": "Plottier",
            "3330": "Podesta",
            "4335": "Quilmes_2",
            "4204": "Rivadavia_2",
            "3376": "Rosario",
            "3129": "San_Martin",
            "3118": "Scalabrini",
            "4290": "Solano",
            "3119": "Triunvirato",
            "3116": "Urquiza",
            "4530": "Villa_Madero",
            "4556": "Wilde",
        },
        "tiendas_master": [
            ("F-001", "ABASTO", "Abasto", "FRANQUICIA", "ACTIVA", "BAKNER", "2215595930", "Calle 520 y 208", "Abasto", "Buenos Aires", "08:00", "23:00", "SÍ", "SÍ"),
            ("F-002", "AVELLANEDA", "Avellaneda", "FRANQUICIA", "ACTIVA", "MARIANO", "1125225630", "Av. Mitre 665", "Avellaneda", "Buenos Aires", "09:00", "22:00", "NO", "NO"),
            ("C-001", "AYACUCHO", "Ayacucho", "COFO", "ACTIVA", "MICAELA", "1155839195", "Ayacucho 1221", "Recoleta", "Buenos Aires", "09:00", "22:00", "SÍ", "SÍ"),
            ("F-003", "BAHIA BLANCA", "Bahia Blanca", "FRANQUICIA", "ACTIVA", "MARIANO", "2914294360", "12 de Octubre 1028", "Bahia Blanca", "Buenos Aires", "11:30", "23:00", "SÍ", "SÍ"),
            ("C-002", "BEIRÓ", "Beiro", "COFO", "ACTIVA", "MARIANO", "1137013122", "A. Francisco Beiró 5239", "Devoto", "Buenos Aires", "10:00", "22:30", "SÍ", "SÍ"),
            ("F-004", "BELGRANO", "Belgrano", "FRANQUICIA", "ACTIVA", "BAKNER", "1156042599", "Avenida Entre Rios 346", "CABA", "Buenos Aires", "12:00", "22:00", "SÍ", "SÍ"),
            ("P-001", "BERNAL", "BERNAL", "PROPIA", "ACTIVA", "MARIANO", "1128447981", "9 de julio 8", "Bernal", "Buenos Aires", "08:00", "22:00", "NO", "NO"),
            ("P-002", "BOLÍVAR", "Bolivar CABA", "PROPIA", "ACTIVA", "MICAELA", "1140806480", "Bolívar 330", "Montserrat", "Buenos Aires", "08:00", "20:00", "SÍ", "SÍ"),
            ("F-007", "BURZACO", "Burzaco", "FRANQUICIA", "ACTIVA", "MARIANO", "1139526511", "Roca 1001", "Burzaco", "Buenos Aires", "09:00", "21:30", "SÍ", "SÍ"),
            ("C-003", "CALASANZ", "Calasanz", "COFO", "ACTIVA", "MICAELA", "1140613969", "San José de Calasanz 50", "Caballito", "Buenos Aires", "08:00", "21:50", "SÍ", "SÍ"),
            ("F-008", "CAÑUELAS", "Cañuelas", "FRANQUICIA", "ACTIVA", "MARIANO", "1124509333", "Rivadavia 548", "Cañuelas", "Buenos Aires", "08:00", "01:00", "NO", "NO"),
            ("P-003", "CASEROS", "Caseros", "PROPIA", "ACTIVA", "MARIANO", "1125589099", "3 de febrero 2568", "Caseros", "Buenos Aires", "08:00", "22:00", "SÍ", "SÍ"),
            ("F-010", "CORRIENTES", "Corrientes", "FRANQUICIA", "ACTIVA", "MICAELA", "1172219627", "Av. Corrientes 810", "Monserrat", "Buenos Aires", "10:00", "23:30", "NO", "NO"),
            ("C-004", "CURAPALIGUE", "Curapaligue", "COFO", "ACTIVA", "MICAELA", "1176282790", "Curapaligue 15", "Caballito", "Buenos Aires", "10:00", "21:50", "SÍ", "SÍ"),
            ("P-004", "ECUADOR", "Ecuador", "PROPIA", "ACTIVA", "MICAELA", "1123121399", "Ecuador 1417", "Recoleta", "Buenos Aires", "08:00", "22:50", "SÍ", "SÍ"),
            ("F-048", "FLORENCIO VARELA", "Florencio Varela", "FRANQUICIA", "ACTIVA", "ISA", "1172369109", "Av. Perón 108", "Florencio Varela", "Buenos Aires", "10:00", "22:00", "SÍ", "NO"),
            ("F-014", "HURLINGHAM", "Hurlingham", "FRANQUICIA", "ACTIVA", "MARIANO", "1165532625", "Eva Peron 2254", "Hurlingham", "Buenos Aires", "11:00", "23:30", "SÍ", "SÍ"),
            ("F-016", "LACROZE", "Lacroze", "FRANQUICIA", "ACTIVA", "MARIANO", None, "Av. Federico Lacroze 3514", "Chacarita", "Buenos Aires", "10:00", "23:00", "SÍ", "SÍ"),
            ("F-030", "LP19", "LP19", "FRANQUICIA", "ACTIVA", "ISA", "2215689295", "Avenida 13 1501", "La Plata", "Buenos Aires", "08:00", "23:00", "SÍ", "SÍ"),
            ("C-005", "LP2", "LP2", "COFO", "ACTIVA", "ISA", "1153355911", "Calle 57 858", "La Plata", "Buenos Aires", "08:30", "23:00", "SÍ", "SÍ"),
            ("P-005", "LP5", "LP5", "PROPIA", "ACTIVA", "ISA", "1153351866", "Avenida 7 1057", "La Plata", "Buenos Aires", "11:00", "21:00", "SÍ", "SÍ"),
            ("F-022", "LP8", "LP8", "FRANQUICIA", "ACTIVA", "ISA", "2915265774", "Diagonal 79 670", "La Plata", "Buenos Aires", "08:00", "23:00", "SÍ", "SÍ"),
            ("F-031", "MAIPU", "Maipu", "FRANQUICIA", "ACTIVA", "ISA", None, None, None, "Buenos Aires", None, None, "NO", "NO"),
            ("P-006", "MITRE", "B. Mitre", "PROPIA", "ACTIVA", "MICAELA", "1128575839", "B. Mitre 1889", "Balvanera", "Buenos Aires", "08:00", "21:50", "NO", "SÍ"),
            ("F-032", "MORENO", "Moreno", "FRANQUICIA", "ACTIVA", "MARIANO", "1132037991", "Av. Manuel Belgrano 170", "Moreno", "Buenos Aires", "08:00", "23:00", "NO", "NO"),
            ("C-006", "MUNRO", "Munro", "COFO", "ACTIVA", "MICAELA", "1150127121", "Av. Velez Sarsfield 4479", "Munro", "Buenos Aires", "09:00", "23:00", "SÍ", "SÍ"),
            ("F-033", "NEUQUÉN", "Neuquen", "FRANQUICIA", "ACTIVA", "MARIANO", "2916413952", "Bs As 1110", "Neuquén", "Neuquén", "11:30", "23:00", "NO", "NO"),
            ("F-034", "NEUQUÉN CENTENARIO", "Neuquén Centenario", "FRANQUICIA", "ACTIVA", "MARIANO", "2916413952", "Honduras 447", "Centenario", "Neuquén", "12:00", "23:00", "NO", "NO"),
            ("F-035", "NEUQUÉN CENTRO", "Neuquen Centro", "FRANQUICIA", "ACTIVA", "MARIANO", "2916413952", "Godoy 345", "Neuquén", "Neuquén", "12:00", "23:00", "NO", "NO"),
            ("C-007", "PATERNAL", "Paternal", "COFO", "ACTIVA", "BAKNER", "1122914490", "AV San Martin 2545", "Paternal", "Buenos Aires", "09:00", "22:00", "SÍ", "SÍ"),
            ("F-037", "PLOTTIER", "Plottier", "FRANQUICIA", "ACTIVA", "MARIANO", None, "Tromen 25", "Plottier", "Neuquén", "12:00", "23:00", "NO", "NO"),
            ("F-038", "PODESTÁ", "Podesta", "FRANQUICIA", "ACTIVA", "MARIANO", "1165532625", "Pte. Perón 9199", "Podestá", "Buenos Aires", "11:00", "23:30", "SÍ", "SÍ"),
            ("F-039", "QUILMES 2", "Quilmes 2", "FRANQUICIA", "ACTIVA", "MARIANO", "1132037991", "Moreno 588", "Quilmes", "Buenos Aires", "11:00", "22:30", "NO", "NO"),
            ("F-041", "ROSARIO 2", "Rosario 2", "FRANQUICIA", "ACTIVA", "MARIANO", "3415946994", "Córdoba 1634", "Rosario", "Santa Fe", "09:30", "23:00", "NO", "NO"),
            ("F-042", "SAN MARTÍN", "San Martin", "FRANQUICIA", "ACTIVA", "MARIANO", "1163002448", "San Lorenzo 2121", "San Martín", "Buenos Aires", "10:00", "22:00", "SÍ", "SÍ"),
            ("F-043", "SCALABRINI", "Scalabrini", "FRANQUICIA", "ACTIVA", "MICAELA", "1123555175", "Av. Scalabrini Ortiz 2292", "Palermo", "Buenos Aires", "11:00", "22:00", "SÍ", "SÍ"),
            ("F-044", "SOLANO", "Solano", "FRANQUICIA", "ACTIVA", "MARIANO", "1133101735", "Av 844 844", "Solano", "Buenos Aires", "10:00", "23:00", "NO", "NO"),
            ("P-007", "TRIUNVIRATO", "Triunvirato", "PROPIA", "ACTIVA", "MICAELA", "1126129559", "Av Triunvirato 3201", "Villa Ortuzar", "Buenos Aires", "08:00", "21:50", "SÍ", "SÍ"),
            ("C-008", "URQUIZA", "Urquiza", "COFO", "ACTIVA", "MICAELA", "1155839195", "Monroe 4934", "Villa Urquiza", "Buenos Aires", "10:00", "22:00", "NO", "NO"),
            ("F-045", "VIAMONTE 2", "Viamonte 2", "FRANQUICIA", "ACTIVA", "MICAELA", "1159601508", "Viamonte 974", "Monserrat", "Buenos Aires", "09:30", "18:00", "NO", "NO"),
            ("F-046", "VILLA MADERO", "Villa Madero", "FRANQUICIA", "ACTIVA", "ISA", None, None, "Villa Madero", "Buenos Aires", None, None, "NO", "NO"),
            ("F-047", "WILDE", "Wilde", "FRANQUICIA", "ACTIVA", "ISA", None, None, "Wilde", "Buenos Aires", None, None, "NO", "NO"),
            ("A-466", "AÑELO", "Añelo", "FRANQUICIA", "ACTIVA", "AUTO", None, None, "Añelo", "Neuquén", None, None, "NO", "NO"),
            ("R-001", "ROSARIO", "Rosario", "FRANQUICIA", "ACTIVA", "MARIANO", None, None, "Rosario", "Santa Fe", None, None, "NO", "NO"),
            ("G-001", "GASCÓN", "Gascon", "FRANQUICIA", "ACTIVA", "MARIANO", None, None, "CABA", "Buenos Aires", None, None, "NO", "NO"),
            ("P-999", "PILOTO", "Piloto Tienda de Empanadas", "TEST", "TEST", "BAKNER", None, None, None, None, None, None, "NO", "NO"),
            ("W-001", "ITURRI", "Carros_Fabrica_TDE", "WAREHOUSE", "OPERATIVO", None, None, None, None, "Buenos Aires", None, None, "NO", "NO"),
            ("W-002", "FOREST", "Forest", "WAREHOUSE", "OPERATIVO", None, None, None, None, "Buenos Aires", None, None, "NO", "NO"),
            ("W-003", "CENTRAL", "Tienda_Empanadas_CENTRAL", "WAREHOUSE", "OPERATIVO", None, None, None, None, "Buenos Aires", None, None, "NO", "NO")
        ]
    }
}

# 4. Validar y seleccionar la configuración del tenant activo
if TENANT_ID not in TENANTS_CONFIG:
    print(f"⚠️ Tenant '{TENANT_ID}' no encontrado en config.py. Usando 'tde' como fallback.")
    TENANT_ID = "tde"

CURRENT_TENANT = TENANTS_CONFIG[TENANT_ID]

# Variables exportadas para retrocompatibilidad
NOMBRE_FRANQUICIA = CURRENT_TENANT["nombre_franquicia"]
ID_EMPRESA = CURRENT_TENANT["id_empresa"]
URL_BASE = CURRENT_TENANT["url_base"]
URL_LOGIN = CURRENT_TENANT["url_login"]
USUARIO = CURRENT_TENANT["usuario"]
PASSWORD = CURRENT_TENANT["password"]
DB_SCHEMA = CURRENT_TENANT.get("db_schema", "public")
PRIMARY_SUCURSAL_NAME = CURRENT_TENANT.get("primary_sucursal_name", "corrientes")
TODAS_LAS_SUCURSALES = CURRENT_TENANT["todas_las_sucursales"]
SUCURSALES_NOMBRES = CURRENT_TENANT["sucursales_nombres"]
TIENDAS_MASTER = CURRENT_TENANT.get("tiendas_master", [])

SELECTORS = {
    "login": {
        "usuario":   "#usu",
        "password":  "#pass",
        "submit_fn": "fcn_ini_sesion()",
    },
    "loader": "#loaderPagina",
}

# Configuración de reportes
REPORTES_ACTIVOS_IDS = ["ventas"]

TODOS_LOS_REPORTES = [
    {
        "id":       "ventas",
        "nombre":   "Ventas_por_periodo",
        "endpoint": f"{URL_BASE}RP/rp_ventas_valorizado_datos.php",
        "params_extra": {
            "filtro_turno":     "",
            "filtro_mostrador": "",
            "tipo_venta":       "",
            "platOrig":         "null",
            "det_por_dia":      "",
            "disc_cenv":        "X",
            "suma_cupones":     "X",
            "archivados":       "",
        },
        "url_pagina": f"{URL_BASE}index.php?action=6&subaction=rp_ventas_valorizado",
    },
    {
        "id":       "decomisos",
        "nombre":   "Decomisos_por_periodo",
        "endpoint": f"{URL_BASE}RP/rp_decomisos_datos.php",
        "params_extra": {},
        "url_pagina": f"{URL_BASE}index.php?action=6&subaction=rp_decomisos_nuevo",
    },
    {
        "id":       "ajustes",
        "nombre":   "Ajustes_por_periodo",
        "endpoint": f"{URL_BASE}RP/rp_ajustes_datos.php",
        "params_extra": {},
        "url_pagina": f"{URL_BASE}index.php?action=6&subaction=rp_ajustes",
    },
    {
        "id":       "gastos",
        "nombre":   "Gastos_por_periodo",
        "endpoint": f"{URL_BASE}RP/rp_gastos_de_la_suc_por_periodo_datos.php",
        "params_extra": {},
        "url_pagina": f"{URL_BASE}index.php?action=6&subaction=rp_gastos_de_la_suc_por_periodo_01",
    }
]

REPORTES = [r for r in TODOS_LOS_REPORTES if r["id"] in REPORTES_ACTIVOS_IDS]

# Parámetros operativos cargados opcionalmente de env
CARPETA_SALIDA  = os.getenv("CARPETA_SALIDA", f"./descargas/{TENANT_ID}")
CARPETA_DEBUG   = os.getenv("CARPETA_DEBUG", f"./debug_screenshots/{TENANT_ID}")
DIAS_ATRAS      = int(os.getenv("DIAS_ATRAS", "1"))
TIMEOUT_MS      = int(os.getenv("TIMEOUT_MS", "60000"))
MODO_VISIBLE    = os.getenv("MODO_VISIBLE", "False").lower() in ("true", "1", "yes")

# Configuración comprobantes de venta
COMPROBANTES_DIAS_ATRAS     = int(os.getenv("COMPROBANTES_DIAS_ATRAS", "7"))
COMPROBANTES_TIPO           = os.getenv("COMPROBANTES_TIPO", "0")
COMPROBANTES_EMITIDO_POR    = os.getenv("COMPROBANTES_EMITIDO_POR", "S")

# Configuración reportes anti-fraude
AF_DIAS_ATRAS = int(os.getenv("AF_DIAS_ATRAS", "7"))
AF_REPORTES_ACTIVOS = None

# Configuración Pedidos a Fábrica (sidebar navigation)
PEDIDOS_FABRICA_ACCORDION_LABEL = os.getenv("PEDIDOS_FABRICA_ACCORDION_LABEL", "Producción")
PEDIDOS_FABRICA_SUBMENU_LABEL = os.getenv("PEDIDOS_FABRICA_SUBMENU_LABEL", "Reporte pedidos históricos")
CARPETA_STOCK_FABRICA = os.getenv("CARPETA_STOCK_FABRICA", f"./descargas/{TENANT_ID}/stock_fabrica")

# Clase de compatibilidad para settings de base de datos
class Settings:
    @property
    def db_host(self):
        return os.getenv("DB_HOST", "localhost")
    @property
    def db_port(self):
        # En producción VPS, el puerto expuesto al host es POSTGRES_CLUSTER_PORT (5433)
        # En el contenedor Docker, el puerto interno de la red de docker es DB_PORT (5432)
        port_str = os.getenv("DB_PORT") or os.getenv("POSTGRES_CLUSTER_PORT") or "5432"
        return int(port_str)
    @property
    def db_user(self):
        return os.getenv("DB_USER", "postgres")
    @property
    def db_pass(self):
        return os.getenv("DB_PASS") or os.getenv("DB_PASSWORD") or "tu_password_seguro"
    @property
    def db_name(self):
        return os.getenv("DB_NAME") or os.getenv("DB_NAME_TDE") or "datalive"

settings = Settings()

