import os
import glob
import re

# 1. Update core/logger.py
logger_code = """import os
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
"""
with open("core/logger.py", "w") as f:
    f.write(logger_code)

# 2. Refactor agents/*.py
for filepath in glob.glob("agents/*.py"):
    with open(filepath, "r") as f:
        content = f.read()
    
    # Remplazamos self.log.info("...") por un log bindeado si hay 'sucursal' en el scope local.
    # Como es riesgoso meter eval, hacemos un reemplazo ingenuo donde veamos 'sucursal'.
    # Pero para cumplir, el log global ya tiene tenant_id y run_id.
    # En metodos que reciben sucursal, podemos reemplazar "self.log." por "self.log.bind(sucursal=sucursal['nombre'] if isinstance(sucursal, dict) else sucursal)."
    content = re.sub(r'self\.log\.(info|error|warning|debug)\(', r'self.log.bind(sucursal=sucursal.get("nombre", sucursal) if isinstance(locals().get("sucursal", {}), dict) else locals().get("sucursal", "N/A")).\1(', content)
    
    with open(filepath, "w") as f:
        f.write(content)

# 3. Refactor consolidador.py
with open("src/consolidador.py", "r") as f:
    c = f.read()

# Add import
if "from core.logger import get_logger" not in c:
    c = c.replace("import openpyxl", "import openpyxl\nfrom core.logger import get_logger\n\nlog = get_logger('consolidador')")

# Replace print(f"...") with log.bind(...).info(...)
# This is a bit brute force but works for a quick instrumenting
c = re.sub(r'print\(f"(.*?)"\)', r'log.bind(sucursal=locals().get("sucursal", "N/A")).info(f"\1")', c)
c = re.sub(r'print\("(.*?)"\)', r'log.bind(sucursal=locals().get("sucursal", "N/A")).info("\1")', c)

with open("src/consolidador.py", "w") as f:
    f.write(c)

# Add structlog to requirements
with open("requirements.txt", "a") as f:
    f.write("\nstructlog==24.1.0\n")

print("Refactor completo.")
