import os
import sys
import smtplib
import datetime
from email.message import EmailMessage

# Aseguramos que la ruta 'src' esté en el PYTHONPATH para poder importar módulos de la app
sys.path.append(os.path.join(os.path.dirname(__file__), ".."))
from database import get_pg_connection

SMTP_HOST = os.environ.get("SMTP_HOST", "smtp.hostinger.com")
SMTP_PORT = int(os.environ.get("SMTP_PORT", 587))
SMTP_USER = os.environ.get("SMTP_USER", "")
SMTP_PASS = os.environ.get("SMTP_PASS", "")
REPORT_RECIPIENT = os.environ.get("REPORT_RECIPIENT", "support@agilearning.net")

# Límite máximo de horas sin éxito antes de alertar
MAX_HOURS_WITHOUT_SUCCESS = 26

def send_alert(details):
    if not SMTP_USER or not SMTP_PASS:
        print("❌ Error: Faltan credenciales SMTP. No se puede enviar alerta.")
        return

    msg = EmailMessage()
    msg.set_content(
        f"🚨 ALERTA CRÍTICA (DEAD-MAN SWITCH)\n\n"
        f"El pipeline del scraper no ha reportado un éxito completo en las últimas {MAX_HOURS_WITHOUT_SUCCESS} horas.\n"
        f"Posible IP baneo de Datalive o error silencioso en scheduler.\n\n"
        f"Detalle: {details}"
    )
    msg["Subject"] = "🚨 AuditFlow: Pipeline Caído o Scraper Bloqueado"
    msg["From"] = SMTP_USER
    msg["To"] = REPORT_RECIPIENT

    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
            server.starttls()
            server.login(SMTP_USER, SMTP_PASS)
            server.send_message(msg)
            print("📧 Alerta de falla enviada exitosamente por email.")
    except Exception as e:
        print(f"❌ Error enviando email: {e}")

def verify_system_status():
    conn = None
    try:
        conn = get_pg_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT last_success FROM system_status WHERE key = 'scraper_run';")
        row = cursor.fetchone()
        
        if row:
            last_success = row[0]
            # Calculamos diferencia asumiendo CURRENT_TIMESTAMP grabado por la base
            now = datetime.datetime.now()
            diff = now - last_success
            hours_passed = diff.total_seconds() / 3600
            
            if hours_passed > MAX_HOURS_WITHOUT_SUCCESS:
                print(f"⚠️ ALERTA: Han pasado {hours_passed:.1f}h desde el último éxito. (Límite: {MAX_HOURS_WITHOUT_SUCCESS}h)")
                send_alert(f"Último éxito registrado el: {last_success} ({hours_passed:.1f} horas atrás).")
            else:
                print(f"✅ Pipeline sano. Último éxito hace {hours_passed:.1f} horas.")
        else:
            print("⚠️ No existe registro de éxito previo en 'system_status'.")
            send_alert("El registro de 'scraper_run' en system_status no existe. ¿El pipeline corrió alguna vez?")
            
    except Exception as e:
        print(f"❌ Error verificando BD: {e}")
        send_alert(f"Excepción al conectar con PostgreSQL o leer el status: {e}")
    finally:
        if conn:
            conn.close()

if __name__ == "__main__":
    verify_system_status()
