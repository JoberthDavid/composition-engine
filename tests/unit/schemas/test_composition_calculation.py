from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.schemas.composition_calculation import (
    CompositionCalculationDetailResponse,
    CompositionCalculationLinesResponse,
    CompositionCalculationRequest,
    CompositionCalculationResponse,
    CompositionCostSummaryResponse,
    CompositionReferenceLineResponse,
)


def test_request_accepts_valid_data() -> None:
    request = CompositionCalculationRequest(
        composition_id="0919013",
        source_file_uf="DF",
        type_system="ON",
        methodology="SC",
        monetary_base_date="2021-10-01",
        reference_base_date="2021-10-01",
    )

    assert request.composition_id == "0919013"
    assert request.source_file_uf == "DF"
    assert request.type_system == "ON"

    assert request.monetary_base_date == date(
        2021,
        10,
        1,
    )

    assert request.reference_base_date == date(
        2021,
        10,
        1,
    )


def test_request_rejects_missing_composition_id() -> None:
    with pytest.raises(ValidationError):
        CompositionCalculationRequest(
            source_file_uf="DF",
            type_system="ON",
            monetary_base_date="2021-10-01",
            reference_base_date="2021-10-01",
        )


def test_request_rejects_missing_source_file_uf() -> None:
    with pytest.raises(ValidationError):
        CompositionCalculationRequest(
            composition_id="0919013",
            type_system="ON",
            monetary_base_date="2021-10-01",
            reference_base_date="2021-10-01",
        )


def test_request_rejects_invalid_monetary_base_date() -> None:
    with pytest.raises(ValidationError):
        CompositionCalculationRequest(
            composition_id="0919013",
            source_file_uf="DF",
            type_system="ON",
            monetary_base_date="data-invalida",
            reference_base_date="2021-10-01",
        )


def test_request_rejects_invalid_reference_base_date() -> None:
    with pytest.raises(ValidationError):
        CompositionCalculationRequest(
            composition_id="0919013",
            source_file_uf="DF",
            type_system="ON",
            monetary_base_date="2021-10-01",
            reference_base_date="data-invalida",
        )


def _costs() -> CompositionCostSummaryResponse:
    return CompositionCostSummaryResponse(
        production=Decimal("1"),
        equipment_hourly_cost=Decimal("0"),
        labor_hourly_cost=Decimal("0"),
        execution_hourly_cost=Decimal("0"),
        execution_unit_cost=Decimal("0"),
        fic_percentage=Decimal("0"),
        fic_cost=Decimal("0"),
        operational_unit_cost=Decimal("0"),
        operational_total=Decimal("0"),
        materials_cost=Decimal("0"),
        auxiliary_cost=Decimal("0"),
        fixed_time_cost=Decimal("0"),
    )


def test_response_accepts_decimal_unit_cost() -> None:
    response = CompositionCalculationResponse(
        composition_id="0919013",
        reference_base_date="2021-10-01",
        unit_cost=Decimal("105890.00"),
        costs=_costs(),
    )

    assert response.unit_cost == Decimal("105890.00")


def test_response_serializes_decimal_without_float_conversion() -> None:
    response = CompositionCalculationResponse(
        composition_id="0919013",
        reference_base_date="2021-10-01",
        unit_cost=Decimal("105890.00"),
        costs=_costs(),
    )

    data = response.model_dump()

    assert data["unit_cost"] == Decimal("105890.00")

def test_detail_response_accepts_composition_reference() -> None:
    reference = CompositionReferenceLineResponse(
        group="AX",
        code="0919002",
        description="Insumo de teste",
        unit="UN",
        quantity=Decimal("2"),
        child_unit_cost=Decimal("10"),
        line_cost=Decimal("20"),
    )

    detail = CompositionCalculationDetailResponse(
        composition_id="0919013",
        reference_base_date="2021-10-01",
        unit_cost=Decimal("20"),
        costs=_costs(),
        detail=CompositionCalculationLinesResponse(
            equipment=[],
            labor=[],
            materials=[],
            composition_references=[reference],
        ),
    )

    assert (
        detail.detail.composition_references[0].group
        == "AX"
    )

    assert (
        detail.detail.composition_references[0].line_cost
        == Decimal("20")
    )