# scripts_satelite/

## Mapa de Criticidad Semanal

Sistema de alertas tempranas para el Director de Operaciones.
Script 100% independiente del ETL — solo realiza consultas `SELECT` (read-only).

---

## Requisitos previos

### 1. Tunnel SSH activo

El script se conecta a PostgreSQL vía tunnel local. El tunnel debe estar activo antes de ejecutar:

```bash
/usr/bin/expect scratch/tunnel_vps.sh &
# Verifica con: pg_isready -h localhost -p 15433
```

### 2. Variables SMTP en el `.env`

Agrega estas variables al archivo `.env` raíz del proyecto:

```dotenv
# ─── SMTP — Mapa de Criticidad Semanal ──────────────────────
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=tumail@dominio.com
SMTP_PASS=tu_app_password_de_16_caracteres
REPORT_RECIPIENT=director@tuempresa.com
```

> **Gmail**: Activa "Contraseñas de aplicación" en tu cuenta Google y usa esa como `SMTP_PASS`.
> **Outlook / Office365**: Usa `smtp.office365.com` con puerto `587`.

### 3. Dependencias Python

El script usa las mismas dependencias del proyecto principal (`psycopg2`, `pandas`, `python-dotenv`).
Si alguna falta:

```bash
cd /path/to/scraper_datalive
source venv/bin/activate
pip install psycopg2-binary pandas python-dotenv
```

---

## Uso

```bash
# Activar entorno virtual
source venv/bin/activate

# Modo producción (envía email)
python scripts_satelite/reporte_rutas_criticas.py

# Modo dry-run (genera HTML pero NO envía email)
python scripts_satelite/reporte_rutas_criticas.py --dry-run

# Modo preview (solo imprime las 3 queries SQL, sin conectar a DB)
python scripts_satelite/reporte_rutas_criticas.py --preview

# Especificar archivo de salida HTML
python scripts_satelite/reporte_rutas_criticas.py --dry-run --output /tmp/reporte.html
```

---

## Lógica de negocio

### Triggers de criticidad (Red Flags)

| Tipo | Condición | Puntos |
|------|-----------|--------|
| Desvío ROJO en Personal/Estructura | >±40% vs. histórico | 40 pts |
| Desvío AMARILLO en Personal/Estructura | >±15% vs. histórico | 20 pts |
| Desvío ROJO en cualquier categoría | >±40% vs. histórico | 25 pts |
| Desvío AMARILLO en cualquier categoría | >±15% vs. histórico | 10 pts |
| Pago duplicado | Mismo monto + concepto + semana | 30 pts × duplicados |
| Pico en Varios/Otros | >30% sobre promedio histórico | 20 pts |

### Semáforo global por tienda

- 🔴 **ROJO**: Score ≥ 40
- 🟡 **AMARILLO**: Score ≥ 15
- 🟢 **VERDE**: Score < 15

### Clasificación por modelo de negocio

- **Prioridad 1** (PROPIAS & COFO): Riesgo de fuga de caja central
- **Prioridad 2** (FRANQUICIAS): Riesgo de margen comercial

### Ruta de Auditoría

Ordena las tiendas ROJO/AMARILLO por:
1. Corredor geográfico (agrupado por `provincia`)
2. Dentro de cada corredor: mayor score primero (gravedad financiera)

---

## Automatización (cron)

Para ejecutar cada lunes a las 07:00:

```bash
# Editar crontab:
crontab -e

# Agregar línea:
0 7 * * 1 /path/to/venv/bin/python /path/to/scraper_datalive/scripts_satelite/reporte_rutas_criticas.py >> /path/to/scraper_datalive/logs/criticidad.log 2>&1
```

---

## Restricción absoluta

Este script es un **satélite de solo lectura**.
- **NO** modifica tablas de la DB
- **NO** escribe en archivos de datos del ETL
- **NO** llama APIs externas de IA o LLMs
- La sesión PostgreSQL se abre con `default_transaction_read_only=on`
