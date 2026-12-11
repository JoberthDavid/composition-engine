"""
Cenário: um analítico por data-base + sintéticos de EQ/MO/MA por UF.
Um "pricebook" em memória responde como a API de valores monetários
(filtros: generic_item__in, type_system, source_file, source_file_uf, group).
"""
from datetime import date
import pytest

from app.domain.calculation_context import CalculationContext
from app.repositories.monetary_value_repository import MonetaryValueRepository
from app.services.monetary_value_resolver import MonetaryValueResolver

ROWS = []
def add(code, group, uf, ts, value, cls="CT"):
    ROWS.append({
        "id": len(ROWS) + 1, "generic_item": code, "monetary_value": value, "unit": "h",
        "classification": cls, "group": group, "type_system": ts,
        "source_file": {"id": 1, "uf": uf, "data_base": "2025-01-01"},
    })

for uf, base in (("GO", 100), ("DF", 120)):
    add("P9999", "MO", uf, "ON", f"{base}.00")       # mão de obra onerada
    add("P9999", "MO", uf, "DS", f"{base - 10}.00")  # desonerada
    add("M0001", "MA", uf, "NA", f"{base / 2}")       # material

class FakeApi:
    def __init__(self):
        self.calls = []
    def get_values(self, **kw):
        self.calls.append(kw)
        out = ROWS
        if kw.get("generic_item_in"):
            out = [r for r in out if r["generic_item"] in kw["generic_item_in"]]
        if kw.get("type_system"):
            out = [r for r in out if r["type_system"].startswith(kw["type_system"])]
        if kw.get("source_file_uf"):
            out = [r for r in out if r["source_file"]["uf"] == kw["source_file_uf"]]
        if kw.get("group"):
            out = [r for r in out if r["group"].startswith(kw["group"])]
        return out

@pytest.mark.parametrize("uf,ts,expected", [
    ("GO", "ON", "100.00"), ("GO", "DS", "90.00"),
    ("DF", "ON", "120.00"), ("DF", "DS", "110.00"),
])
def test_mao_de_obra_por_uf_e_sistema(uf, ts, expected):
    api = FakeApi()
    repo = MonetaryValueRepository(api_client=api)
    repo.load_cache({"MO": {"P9999"}, "MA": {"M0001"}}, type_system=ts,
                    source_file_uf=uf, source_file_data_base=date(2025, 1, 1))
    ctx = CalculationContext(source_file_uf=uf, source_file_data_base=date(2025, 1, 1), type_system=ts)
    resolver = MonetaryValueResolver(repository=repo)
    value = resolver.resolve(code="P9999", context=ctx)
    assert str(value.monetary_value) == expected


def test_material_continua_sem_desoneracao():
    api = FakeApi()
    repo = MonetaryValueRepository(api_client=api)
    repo.load_cache({"MA": {"M0001"}}, type_system="DS",
                    source_file_uf="GO", source_file_data_base=date(2025, 1, 1))

    assert [call["type_system"] for call in api.calls] == ["NA"]


def test_cabecalho_da_composicao_usa_a_data_base_da_estrutura():
    from app.repositories.composition_repository import CompositionRepository

    class FakeCompositionApi:
        def __init__(self):
            self.calls = []
        def get_compositions_by_codes(self, codes, data_base=None):
            self.calls.append((tuple(codes), data_base))
            return []

    api = FakeCompositionApi()
    CompositionRepository(api_client=api, composition_data_base="2025-01-01").get_by_codes(["0919013"])
    CompositionRepository(api_client=api).get_by_code("0919013")

    assert api.calls == [(("0919013",), "2025-01-01"), (("0919013",), None)]
