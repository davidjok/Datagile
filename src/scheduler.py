import time
import subprocess
import schedule
import logging
import os
from logging.handlers import RotatingFileHandler
from database import get_pg_connection

try:
    from bi_refresh import refresh_bi_tables as _refresh_bi
except ImportError:
    _refresh_bi = None

# ── Logging con rotación automática ──────────────────────────────────────────
# scheduler.log: máximo 10 MB por fichero, conserva 5 backups históricos
_log_handler = RotatingFileHandler(
    "/app/logs/scheduler.log",
    maxBytes=10_485_760,   # 10 MB
    backupCount=5,
    encoding="utf-8",
)
_log_handler.setFormatter(logging.Formatter("%(asctime)s - %(levelname)s - %(message)s"))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[_log_handler, logging.StreamHandler()],
)

SCRAPER_LOCK_ID = 1001001

def run_scraper():
    logging.info("🚀 Starting scheduled scraper run...")
    conn = None
    try:
        conn = get_pg_connection()
        cursor = conn.cursor()
        
        # 1. Advisory Lock para evitar colisiones
        cursor.execute("SELECT pg_try_advisory_lock(%s);", (SCRAPER_LOCK_ID,))
        locked = cursor.fetchone()[0]
        if not locked:
            logging.info("🔒 Otra instancia ya está ejecutando el scraper (lock tomado). Salida limpia.")
            return
            
        logging.info("🔓 Lock obtenido exitosamente. Procediendo con el scraping.")
    except Exception as e:
        logging.error(f"💥 Error crítico obteniendo DB connection/lock: {e}")
        return

    try:
        success = False
        # Ejecución normal
        result = subprocess.run(["python", "src/main.py", "todos"], capture_output=True, text=True)
        if result.returncode == 0:
            logging.info("✅ Scraper finished successfully.")
            success = True
        else:
            logging.error(f"❌ Scraper failed with return code {result.returncode}")
            logging.error(f"Error output: {result.stderr}")
            
            # 3. Reintentos con backoff exponencial por sucursal (usando el modo 'retry' de main.py)
            max_retries = 3
            backoff_seconds = 60
            
            for attempt in range(1, max_retries + 1):
                logging.info(f"⏳ Reintentando sucursales fallidas (Intento {attempt}/{max_retries}) en {backoff_seconds}s...")
                time.sleep(backoff_seconds)
                retry_res = subprocess.run(["python", "src/main.py", "retry"], capture_output=True, text=True)
                
                if retry_res.returncode == 0:
                    logging.info("✅ Reintentos exitosos.")
                    success = True
                    break
                else:
                    logging.error(f"❌ Retry attempt {attempt} failed: {retry_res.stderr}")
                    backoff_seconds *= 2
        
        if success:
            if _refresh_bi:
                logging.info("🔄 Refreshing BI tables for Metabase...")
                _refresh_bi()
                
            # 4. Registro de última ejecución exitosa
            try:
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS system_status (
                        key VARCHAR(50) PRIMARY KEY,
                        last_success TIMESTAMP
                    );
                """)
                cursor.execute("""
                    INSERT INTO system_status (key, last_success) 
                    VALUES ('scraper_run', CURRENT_TIMESTAMP)
                    ON CONFLICT (key) DO UPDATE SET last_success = CURRENT_TIMESTAMP;
                """)
                conn.commit()
                logging.info("💾 Registro de última ejecución exitosa actualizado en DB.")
            except Exception as db_err:
                logging.error(f"⚠️ No se pudo registrar last_success en DB: {db_err}")
                conn.rollback()

    except Exception as e:
        logging.error(f"💥 Critical error during scraper execution: {e}")
    finally:
        if conn:
            try:
                cursor = conn.cursor()
                cursor.execute("SELECT pg_advisory_unlock(%s);", (SCRAPER_LOCK_ID,))
                conn.commit()
                conn.close()
                logging.info("🔓 Lock liberado correctamente.")
            except Exception as e:
                logging.error(f"⚠️ Error al liberar el lock: {e}")

# Schedule the scraper to run every day at 08:00 AM (Madrid time)
schedule.every().day.at("08:00").do(run_scraper)

# 2. Control de ejecución en el inicio por env var
RUN_ON_STARTUP = os.environ.get("RUN_ON_STARTUP", "false").lower() == "true"
if RUN_ON_STARTUP:
    logging.info("⚙️ RUN_ON_STARTUP activado. Ejecutando scrapeo inicial...")
    run_scraper()
else:
    logging.info("⚙️ RUN_ON_STARTUP desactivado. Esperando al primer schedule programado.")

logging.info("⏰ Scheduler started. Waiting for next scheduled run...")

while True:
    schedule.run_pending()
    time.sleep(60) # Check every minute
