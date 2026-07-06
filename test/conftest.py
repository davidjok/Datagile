"""Configuración de pytest: resuelve los imports del proyecto.

`src/consolidador.py` importa `core.logger`, `database` y `config` asumiendo que
la raíz del proyecto está en sys.path (así lo ejecuta `python src/main.py` desde
la raíz). Para que los tests importen `consolidador` sin tocar el código de
producción, insertamos aquí la raíz y `src/` en sys.path.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for p in (str(ROOT), str(ROOT / "src")):
    if p not in sys.path:
        sys.path.insert(0, p)
