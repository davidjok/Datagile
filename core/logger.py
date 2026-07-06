import os
import structlog
import logging
from logging.handlers import RotatingFileHandler
import uuid

_LOG_DIR = os.environ.get("LOG_DIR", "logs")
os.makedirs(_LOG_DIR, exist_ok=True)

RUN_ID = os.environ.get("RUN_ID", str(uuid.uuid4()))
TENANT_ID = os.environ.get("TENANT_ID", "default")

structlog.configure(
    processors=[
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.JSONRenderer(),
    ],
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    wrapper_class=structlog.stdlib.BoundLogger,
    cache_logger_on_first_use=True,
)

def suc_label(scope):
    """Etiqueta de sucursal segura para log.bind(); nunca lanza NameError.

    Recibe locals() del llamador: si 'sucursal' no existe devuelve "N/A";
    si es dict usa su clave 'nombre'; cualquier otro valor se convierte a str.
    """
    s = scope.get("sucursal", "N/A")
    if isinstance(s, dict):
        return str(s.get("nombre", s))
    return "N/A" if s is None else str(s)


def get_logger(name="scraper_datalive"):
    logger = logging.getLogger(name)
    if not logger.handlers:
        logger.setLevel(logging.INFO)
        formatter = logging.Formatter("%(message)s")
        
        ch = logging.StreamHandler()
        ch.setFormatter(formatter)
        logger.addHandler(ch)
        
        fh = RotatingFileHandler(
            os.path.join(_LOG_DIR, "scraper.log"),
            maxBytes=10_485_760,
            backupCount=5,
            encoding="utf-8"
        )
        fh.setFormatter(formatter)
        logger.addHandler(fh)
        
    return structlog.get_logger(name).bind(tenant_id=TENANT_ID, run_id=RUN_ID)
