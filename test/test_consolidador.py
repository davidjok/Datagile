"""Tests unitarios de las funciones puras de parseo de src/consolidador.py.

Son tests de CARACTERIZACIÓN: fijan el comportamiento ACTUAL de producción como
red de seguridad previa a refactors (Sprint 2 del plan de reparación).

Dos comportamientos actuales están marcados como defectos conocidos en la
auditoría (scratch/audit_report.md) y se testean tal cual son hoy:
  - ETL-001: montos malformados retornan el default 0.0 en silencio.
  - ETL-002: parse_date_to_iso devuelve el string crudo si ningún formato
    matchea (en vez de None).
Cuando esos defectos se corrijan, estos tests deben actualizarse en el MISMO
commit que el fix — un fallo aquí es la señal de que el contrato cambió.

Ejecución:  python3 -m pytest test/test_consolidador.py -v
No requiere PostgreSQL ni red: solo se importan funciones puras.
"""
from datetime import date, datetime

import pytest

from consolidador import parse_currency, parse_date_to_iso, safe


# ══════════════════════════════════════════════════════════════════
# parse_currency()
# ══════════════════════════════════════════════════════════════════
class TestParseCurrency:
    """Montos monetarios con '$', separadores EU/US y basura."""

    @pytest.mark.parametrize("valor, esperado", [
        # Formato EU: punto = miles, coma = decimal
        ("1.234,56", 1234.56),
        ("12.345.678,90", 12345678.90),
        ("$1.234,56", 1234.56),
        ("$ 1.234,56", 1234.56),
        # Formato US: coma = miles, punto = decimal
        ("$1,234.56", 1234.56),
        ("1,234.56", 1234.56),
        ("$12,345,678.90", 12345678.90),
        # Enteros y decimales simples
        ("1234", 1234.0),
        ("0", 0.0),
        ("1234.5", 1234.5),
        # Solo coma → coma decimal
        ("1,5", 1.5),
        # Negativos
        ("-1.234,56", -1234.56),
        ("-500", -500.0),
        # Numéricos nativos (celdas Excel ya tipadas)
        (1234.56, 1234.56),
        (1234, 1234.0),
    ])
    def test_formatos_validos(self, valor, esperado):
        assert parse_currency(valor) == pytest.approx(esperado)

    @pytest.mark.parametrize("valor", [
        "invalid",
        "N/A",
        "--",
        "12,34,56.78,9",   # separadores incoherentes
    ])
    def test_invalidos_retornan_default(self, valor):
        # ⚠️ Comportamiento actual (defecto conocido ETL-001): la basura se
        # convierte en 0.0 sin señal de error.
        assert parse_currency(valor) == 0.0

    def test_invalido_respeta_default_custom(self):
        assert parse_currency("invalid", default=-1.0) == -1.0

    @pytest.mark.parametrize("valor", [None, "", "   ", float("nan")])
    def test_vacios_y_nulos_retornan_default(self, valor):
        assert parse_currency(valor) == 0.0

    def test_ambiguedad_eu_miles_documentada(self):
        # ⚠️ Ambigüedad conocida: "1.234" (miles EU) se interpreta como
        # decimal US → 1.234, NO como 1234. Test de caracterización.
        assert parse_currency("1.234") == pytest.approx(1.234)


# ══════════════════════════════════════════════════════════════════
# parse_date_to_iso()
# ══════════════════════════════════════════════════════════════════
class TestParseDateToIso:
    """Fechas en los 6 formatos soportados + casos límite."""

    @pytest.mark.parametrize("valor, esperado", [
        ("15/03/2024", "2024-03-15"),   # DD/MM/YYYY
        ("2024-03-15", "2024-03-15"),   # ya en ISO
        ("15-03-2024", "2024-03-15"),   # DD-MM-YYYY
        ("2024/03/15", "2024-03-15"),   # YYYY/MM/DD
        ("20240315",   "2024-03-15"),   # YYYYMMDD
        ("15032024",   "2024-03-15"),   # DDMMYYYY (formato de nombres de archivo)
        ("01/01/2026", "2026-01-01"),
        ("31/12/2025", "2025-12-31"),
    ])
    def test_formatos_validos(self, valor, esperado):
        assert parse_date_to_iso(valor) == esperado

    def test_objeto_datetime(self):
        assert parse_date_to_iso(datetime(2024, 3, 15, 14, 30)) == "2024-03-15"

    def test_objeto_date(self):
        assert parse_date_to_iso(date(2024, 3, 15)) == "2024-03-15"

    def test_none_sin_default_retorna_none(self):
        assert parse_date_to_iso(None) is None

    def test_vacio_sin_default_retorna_none(self):
        assert parse_date_to_iso("") is None

    def test_none_usa_default_fecha(self):
        assert parse_date_to_iso(None, default_fecha="15/03/2024") == "2024-03-15"

    def test_vacio_usa_default_fecha(self):
        assert parse_date_to_iso("", default_fecha="20240315") == "2024-03-15"

    def test_invalido_con_default_usa_default(self):
        assert parse_date_to_iso("garbage", default_fecha="01/01/2024") == "2024-01-01"

    def test_invalido_sin_default_retorna_string_crudo(self):
        # ⚠️ Comportamiento actual (defecto conocido ETL-002): si ningún
        # formato matchea y no hay default, devuelve el string original en
        # vez de None. Cuando se corrija, este test debe cambiar a `is None`.
        assert parse_date_to_iso("garbage") == "garbage"

    def test_ddmmyyyy_ambiguo_resuelve_como_yyyymmdd_primero(self):
        # "20052026" no es válido como %Y%m%d (mes 20) → cae a %d%m%Y
        assert parse_date_to_iso("20052026") == "2026-05-20"


# ══════════════════════════════════════════════════════════════════
# safe()
# ══════════════════════════════════════════════════════════════════
class TestSafe:
    """Conversión defensiva de celdas de Excel."""

    # --- valores válidos ---
    def test_string_valido(self):
        assert safe("hola") == "hola"

    def test_numero_a_string(self):
        assert safe(123) == "123"

    def test_string_a_float(self):
        assert safe("3.14", float) == 3.14

    def test_string_a_int(self):
        assert safe("7", int) == 7

    def test_float_a_float_identidad(self):
        assert safe(2.5, float) == 2.5

    # --- None ---
    def test_none_retorna_default_none(self):
        assert safe(None) is None

    def test_none_retorna_default_custom(self):
        assert safe(None, float, 0.0) == 0.0

    def test_none_default_no_se_convierte(self):
        # El default se retorna tal cual, sin pasar por tipo()
        assert safe(None, int, "sin_dato") == "sin_dato"

    # --- cadenas vacías ---
    def test_vacio_a_float_aplica_default(self):
        # float("") lanza ValueError → default
        assert safe("", float, 0.0) == 0.0

    def test_vacio_a_int_aplica_default(self):
        assert safe("", int, -1) == -1

    def test_vacio_a_str_NO_aplica_default(self):
        # ⚠️ Caracterización: str("") es válido → retorna "" y NO el default.
        # Solo None dispara el default; la conversión fallida también.
        assert safe("", str, "default") == ""

    # --- tipos inesperados / conversiones imposibles ---
    def test_string_no_numerico_a_float(self):
        assert safe("abc", float, 0.0) == 0.0

    def test_decimal_string_a_int_falla_y_usa_default(self):
        # int("7.5") lanza ValueError → default
        assert safe("7.5", int, 0) == 0

    def test_lista_a_int_typeerror_usa_default(self):
        assert safe([1, 2], int, -1) == -1

    def test_dict_a_float_typeerror_usa_default(self):
        assert safe({"x": 1}, float, 0.0) == 0.0
