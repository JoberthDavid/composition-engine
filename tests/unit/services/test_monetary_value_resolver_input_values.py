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
