import os
import requests
import traceback
from dotenv import load_dotenv

load_dotenv()

SLACK_WEBHOOK_URL = os.getenv("SLACK_WEBHOOK_URL")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

def escape_html(text: str) -> str:
    """Escapa caracteres especiales HTML para que la API de Telegram no falle."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def send_alert(message: str, error: Exception = None):
    """
    Envía una alerta inmediata a través de un Webhook de Slack y/o un Bot de Telegram.
    
    Args:
        message (str): Breve descripción del error.
        error (Exception, optional): La excepción capturada para extraer su traceback.
    """
    tb = ""
    if error:
        tb = "".join(traceback.format_exception(type(error), error, error.__traceback__))

    # 1. Enviar a Slack si está configurado
    if SLACK_WEBHOOK_URL:
        try:
            slack_msg = f"🚨 *[Datalive Scraper Alert]*\n*{message}*"
            if error:
                slack_msg += f"\n\n*Error:*\n```{str(error)}```"
                if tb:
                    slack_msg += f"\n\n*Traceback:*\n```{tb}```"
            
            payload = {"text": slack_msg}
            response = requests.post(SLACK_WEBHOOK_URL, json=payload, timeout=10)
            response.raise_for_status()
            print("🚨 Alerta enviada a Slack con éxito.")
        except Exception as e:
            print(f"❌ Error al enviar alerta a Slack: {e}")

    # 2. Enviar a Telegram si está configurado
    if TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID:
        try:
            telegram_msg = f"🚨 <b>[Datalive Scraper Alert]</b>\n<b>{escape_html(message)}</b>"
            if error:
                telegram_msg += f"\n\n<b>Error:</b>\n<code>{escape_html(str(error))}</code>"
                if tb:
                    telegram_msg += f"\n\n<b>Traceback:</b>\n<pre>{escape_html(tb[:3000])}</pre>" # Truncado si es muy largo
            
            url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
            payload = {
                "chat_id": TELEGRAM_CHAT_ID,
                "text": telegram_msg,
                "parse_mode": "HTML"
            }
            response = requests.post(url, json=payload, timeout=10)
            
            # Si el parseo HTML falla por algún carácter extraño, reintentar sin formatear HTML
            if not response.ok:
                payload["parse_mode"] = ""
                payload["text"] = f"🚨 [Datalive Scraper Alert]\n{message}\n\nError: {str(error)}"
                response = requests.post(url, json=payload, timeout=10)
                
            response.raise_for_status()
            print("🚨 Alerta enviada a Telegram con éxito.")
        except Exception as e:
            print(f"❌ Error al enviar alerta a Telegram: {e}")

    # Fallback/Log si no hay Webhooks configurados
    if not SLACK_WEBHOOK_URL and not (TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID):
        print("⚠️ Advertencia: No se han configurado Webhooks de Slack ni Telegram en el archivo .env.")
        print(f"Mensaje de alerta omitido:\n{message}")
        if error:
            print(f"Detalles del error: {error}")
            if tb:
                print(tb)
