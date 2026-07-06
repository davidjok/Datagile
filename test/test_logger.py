"""Tests de core.logger.suc_label — fix del bug LOG-001.

LOG-001: el patrón de logging inyectado en agents/ evaluaba `sucursal.get(...)`
con el nombre desnudo cuando `sucursal` no existía en el scope → NameError
latente en 139 llamadas. `suc_label(locals())` es el sustituto seguro: por
contrato NUNCA lanza excepción, reciba lo que reciba en el scope.
"""
import py_compile
from pathlib import Path

import pytest

from core.logger import suc_label

ROOT = Path(__file__).resolve().parent.parent


class TestSucLabel:
    def test_scope_sin_sucursal_retorna_na(self):
        # El caso que producía NameError en producción
        assert suc_label({}) == "N/A"

    def test_dict_con_nombre(self):
        assert suc_label({"sucursal": {"nombre": "Corrientes"}}) == "Corrientes"

    def test_dict_sin_nombre_devuelve_str_del_dict(self):
        assert suc_label({"sucursal": {"id": "4314"}}) == str({"id": "4314"})

    def test_string_directo(self):
        assert suc_label({"sucursal": "Burzaco"}) == "Burzaco"

    def test_none_retorna_na(self):
        assert suc_label({"sucursal": None}) == "N/A"

    def test_numero_a_string(self):
        assert suc_label({"sucursal": 4314}) == "4314"

    def test_dict_vacio_como_valor(self):
        # {} es dict → rama .get("nombre") → str({}) — sin excepción
        assert suc_label({"sucursal": {}}) == "{}"

    def test_scope_real_de_funcion(self):
        def caso_definida():
            sucursal = "Wilde"  # noqa: F841 — entra vía locals()
            return suc_label(locals())

        def caso_no_definida():
            return suc_label(locals())

        assert caso_definida() == "Wilde"
        assert caso_no_definida() == "N/A"


class TestAgentsCompilan:
    """Humo: los 7 agentes compilan tras el parche masivo (139 reemplazos)."""

    @pytest.mark.parametrize("agente", [
        "anti_fraude_agent", "auth_agent", "comprobantes_agent",
        "orchestrator", "pedidos_fabrica_agent", "report_agent", "retry_agent",
    ])
    def test_compila(self, agente):
        py_compile.compile(str(ROOT / "agents" / f"{agente}.py"), doraise=True)

    def test_patron_inseguro_erradicado(self):
        # Ninguna referencia desnuda a `sucursal.get("nombre"...` debe quedar
        patron = 'sucursal=sucursal.get("nombre", sucursal)'
        restos = [
            f.name for f in (ROOT / "agents").glob("*.py")
            if patron in f.read_text(encoding="utf-8")
        ]
        assert restos == []
