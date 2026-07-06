import os
import smtplib
import ssl
from email.message import EmailMessage
from dotenv import load_dotenv
from pathlib import Path
import datetime

def send_audit_report(to_emails=None):
    load_dotenv()
    
    smtp_host = os.getenv("SMTP_HOST")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER")
    smtp_pass = os.getenv("SMTP_PASS")
    recipients_str = os.getenv("REPORT_RECIPIENT", "")
    
    if not smtp_host or not smtp_user or not smtp_pass:
        print("Error: Credenciales SMTP incompletas en el archivo .env")
        return False
        
    if to_emails:
        recipients = to_emails
    else:
        recipients = [r.strip() for r in recipients_str.split(",") if r.strip()]
        
    if not recipients:
        print("Error: No hay destinatarios configurados")
        return False
        
    # Buscar el reporte
    report_path = Path("artifacts/Alertas_Loss_Prevention_Email.xlsx")
    if not report_path.exists():
        print(f"Error: No se encontro el archivo {report_path}")
        return False
        
    report_content = report_path.read_bytes()
    today = datetime.date.today().isoformat()
    
    # Construir el email
    msg = EmailMessage()
    msg['Subject'] = f"🚨 Alertas Semanales Loss Prevention - {today}"
    msg['From'] = smtp_user
    msg['To'] = ", ".join(recipients)
    
    # Contenido del correo (texto plano y HTML simple)
    msg.set_content(f"Adjunto encontrará el reporte de alertas de pérdida correspondiente a los últimos 7 días.\nPor favor complete las columnas de acciones y estado.\n\nSaludos,\nDatalive Bot")
    
    # Adjuntar el archivo Excel
    msg.add_attachment(
        report_content,
        maintype='application',
        subtype='vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        filename=f"Alertas_Semanales_{today}.xlsx"
    )
    
    print(f"Conectando a {smtp_host}:{smtp_port}...")
    context = ssl.create_default_context()
    
    try:
        with smtplib.SMTP(smtp_host, smtp_port) as server:
            server.ehlo()
            server.starttls(context=context)
            server.ehlo()
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)
            print(f"✅ Reporte enviado exitosamente a: {', '.join(recipients)}")
            return True
    except Exception as e:
        print(f"❌ Error al enviar el correo: {e}")
        return False

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "--test-support":
        print("Enviando modelo a support@agilearning.net...")
        send_audit_report(["support@agilearning.net"])
    else:
        send_audit_report()
