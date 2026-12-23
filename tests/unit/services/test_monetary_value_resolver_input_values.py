"""Valores de insumo do orçamento no lugar do SICRO (UC-13, passo 1)."""

from datetime import date
from decimal import Decimal

import pytest

from app.domain.calculation_context import CalculationContext
from app.domain.input_value import InputValue
from app.domain.monetary_value import MonetaryValue
from app.services.monetary_value_resolver import MonetaryValueResolver


def _value(code: str, value: str, classification: str, group: str, type_system: str = "NA") -> MonetaryValue:
    return MonetaryValue(
        id=1,
        generic_item=code,
        monetary_value=Decimal(value),
        unit="m³" if group == "MA" else "h",
        classification=classification,
        group=group,
        type_system=type_system,
        source_file_uf="DF",
        source_file_data_base=date(2023, 7, 1),
    )


class FakeRepository:
    VALUES = {
        "M1335": [_value("M1335", "80.0000", "CU", "MA")],
        "E9155": [
            _value("E9155", "200.0000", "PR", "EQ", "ON"),
            _value("E9155", "50.0000", "IM", "EQ", "ON"),
        ],
    }

    def get_by_code(self, code):
        return self.VALUES.get(code, [])


def _context(*values: InputValue) -> CalculationContext:
    return CalculationContext(
        source_file_uf="DF",
        source_file_data_base=date(2023, 7, 1),
        type_system="ON",
        input_values=values,
    )


@pytest.fixture
def resolver():
    return MonetaryValueResolver(FakeRepository())


def test_without_budget_value_uses_sicro(resolver):
    context = _context()
    assert resolver.resolve("M1335", context, type_system="NA").monetary_value == Decimal("80.0000")
    assert context.applied_input_values == set()


def test_budget_value_replaces_sicro_and_keeps_unit(resolver):
    context = _context(InputValue(code="M1335", value=Decimal("95.5")))
    value = resolver.resolve("M1335", context, type_system="NA")
    assert value.monetary_value == Decimal("95.5")
    assert value.unit == "m³"
    assert value.group == "MA"
    assert context.applied_input_values == {"M1335"}


def test_equipment_budget_value_only_for_its_classification(resolver):
    context = _context(InputValue(code="E9155", value=Decimal("180"), classification="PR"))
    assert resolver.resolve("E9155", context, classification="PR").monetary_value == Decimal("180")
    assert resolver.resolve("E9155", context, classification="IM").monetary_value == Decimal("50.0000")


# UC-19: insumo próprio, fora do SICRO.


def test_own_material_without_sicro_uses_budget_data(resolver):
    context = _context(InputValue(code="PM-0001", value=Decimal("12.5"), own=True, group="MA", unit="kg"))
    value = resolver.resolve("PM-0001", context, type_system="NA")
    assert (value.monetary_value, value.unit, value.group) == (Decimal("12.5"), "kg", "MA")
    assert context.applied_input_values == {"PM-0001"}


def test_own_equipment_by_classification(resolver):
    context = _context(
        InputValue(code="PE-0001", value=Decimal("150"), classification="PR", own=True, group="EQ", unit="h"),
        InputValue(code="PE-0001", value=Decimal("40"), classification="IM", own=True, group="EQ", unit="h"),
    )
    assert resolver.resolve("PE-0001", context, classification="PR").monetary_value == Decimal("150")
    assert resolver.resolve("PE-0001", context, classification="IM").monetary_value == Decimal("40")


def test_unknown_code_without_own_value_still_fails(resolver):
    with pytest.raises(ValueError):
        resolver.resolve("PM-0002", _context(), type_system="NA")


# Cotações: item do SICRO substituído que não tem preço no SICRO da UF/data-base.


def test_substitute_without_sicro_price_uses_budget_group_and_unit(resolver):
    context = _context(InputValue(code="M1943", value=Decimal("3100.5"), group="MA", unit="t",
                                  substitute_code="CT-MA-001", substitute_description="CAP (ANP)"))
    value = resolver.resolve("M1943", context, type_system="NA")
    assert (value.monetary_value, value.unit, value.group) == (Decimal("3100.5"), "t", "MA")
    assert context.applied_input_values == {"M1943"}


def test_substitute_with_sicro_price_keeps_sicro_unit(resolver):
    context = _context(InputValue(code="M1335", value=Decimal("90"), group="MA", unit="kg"))
    assert resolver.resolve("M1335", context, type_system="NA").unit == "m³"


def test_budget_value_without_unit_still_needs_sicro(resolver):
    with pytest.raises(ValueError, match="No monetary values"):
        resolver.resolve("M1943", _context(InputValue(code="M1943", value=Decimal("1"))), type_system="NA")
