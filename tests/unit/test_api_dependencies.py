from datetime import date

from app.api.dependencies import (
    create_composition_calculation_service,
)
from app.schemas.composition_calculation import (
    CompositionCalculationRequest,
)
from app.services.composition_calculation_service import (
    CompositionCalculationService,
)


def _build_request() -> CompositionCalculationRequest:
    return CompositionCalculationRequest(
        composition_id="0919013",
        source_file_uf="DF",
        type_system="ON",
        methodology="SC",
        monetary_base_date=date(2023, 1, 1),
        reference_base_date=date(2023, 1, 1),
    )

def test_factory_passes_source_file_uf_to_calculation_context(
    monkeypatch,
) -> None:
    captured = {}

    class FakeService:
        pass

    class FakeRoot:
        def __init__(
            self,
            composition_data_base,
        ) -> None:
            captured["composition_data_base"] = (
                composition_data_base
            )

        def create_composition_calculation(
            self,
            calculation_context,
        ):
            captured["context"] = calculation_context
            return FakeService()


    monkeypatch.setattr(
        "app.api.dependencies.CompositionRoot",
        FakeRoot,
    )

    request = _build_request()

    create_composition_calculation_service(
        request
    )

    assert captured["context"].source_file_uf == "DF"


def test_factory_passes_monetary_base_date_to_calculation_context(
    monkeypatch,
) -> None:
    captured = {}

    class FakeService:
        pass

    class FakeRoot:
        def __init__(
            self,
            composition_data_base,
        ) -> None:
            pass

        def create_composition_calculation(
            self,
            calculation_context,
        ):
            captured["context"] = calculation_context
            return FakeService()

    monkeypatch.setattr(
        "app.api.dependencies.CompositionRoot",
        FakeRoot,
    )

    request = _build_request()

    create_composition_calculation_service(
        request
    )

    context = captured["context"]

    assert (
        context.source_file_data_base
        == date(2023, 1, 1)
    )


def test_factory_passes_reference_base_date_to_composition_root(
    monkeypatch,
) -> None:
    captured = {}

    class FakeService:
        pass

    class FakeRoot:
        def __init__(
            self,
            composition_data_base,
        ) -> None:
            captured["composition_data_base"] = (
                composition_data_base
            )

        def create_composition_calculation(
            self,
            calculation_context,
        ):
            captured["context"] = calculation_context
            return FakeService()

    monkeypatch.setattr(
        "app.api.dependencies.CompositionRoot",
        FakeRoot,
    )

    request = _build_request()

    create_composition_calculation_service(
        request
    )

    assert (
        captured["composition_data_base"]
        == "2023-01-01"
    )

def test_factory_returns_composition_calculation_service(
    monkeypatch,
) -> None:
    captured = {}

    class FakeRoot:
        def __init__(
            self,
            composition_data_base,
        ) -> None:
            pass

        def create_composition_calculation(
            self,
            calculation_context,
        ):
            captured["context"] = calculation_context

            return CompositionCalculationService(
                resolver=None,
                monetary_value_repository=None,
                composition_calculator=None,
                calculation_context=calculation_context,
            )

    monkeypatch.setattr(
        "app.api.dependencies.CompositionRoot",
        FakeRoot,
    )

    request = _build_request()

    service = create_composition_calculation_service(
        request
    )

    assert isinstance(
        service,
        CompositionCalculationService,
    )


def test_factory_passes_methodology_to_calculation_context(
    monkeypatch,
) -> None:
    captured = {}

    class FakeService:
        pass

    class FakeRoot:
        def __init__(
            self,
            composition_data_base,
        ) -> None:
            pass

        def create_composition_calculation(
            self,
            calculation_context,
        ):
            captured["context"] = calculation_context
            return FakeService()

    monkeypatch.setattr(
        "app.api.dependencies.CompositionRoot",
        FakeRoot,
    )

    request = _build_request()

    create_composition_calculation_service(
        request
    )

    assert (
        captured["context"].methodology
        == "SC"
    )


def test_factory_passes_fit_percentage_to_calculation_context(
    monkeypatch,
) -> None:
    from decimal import Decimal

    captured = {}

    class FakeRoot:
        def __init__(self, composition_data_base) -> None:
            pass

        def create_composition_calculation(self, calculation_context):
            captured["context"] = calculation_context
            return object()

    monkeypatch.setattr("app.api.dependencies.CompositionRoot", FakeRoot)

    request = _build_request().model_copy(update={"fit_percentage": Decimal("0.0193")})
    create_composition_calculation_service(request)

    assert captured["context"].fit_percentage == Decimal("0.0193")



def test_factory_passes_budget_input_values_to_calculation_context(
    monkeypatch,
) -> None:
    from decimal import Decimal

    from app.api.dependencies import CalculationBody

    captured = {}

    class FakeRoot:
        def __init__(self, composition_data_base) -> None:
            pass

        def create_composition_calculation(self, calculation_context):
            captured["context"] = calculation_context
            return object()

    monkeypatch.setattr("app.api.dependencies.CompositionRoot", FakeRoot)

    body = CalculationBody.model_validate(
        {
            "input_values": [
                {"code": "M1335", "value": "95.5"},
                {"code": "E9155", "value": "120", "classification": "PR"},
                {"code": "P9824", "value": "30", "substitute_code": "COT-1", "substitute_description": "Servente cotado"},
            ]
        }
    )
    create_composition_calculation_service(_build_request(), body)

    context = captured["context"]
    assert context.display("P9824", "Servente") == ("COT-1", "Servente cotado")
    assert context.input_value("M1335", "CU").value == Decimal("95.5")
    assert context.input_value("E9155", "PR").value == Decimal("120")
    assert context.input_value("E9155", "IM") is None


def test_factory_without_body_has_no_input_values(monkeypatch) -> None:
    captured = {}

    class FakeRoot:
        def __init__(self, composition_data_base) -> None:
            pass

        def create_composition_calculation(self, calculation_context):
            captured["context"] = calculation_context
            return object()

    monkeypatch.setattr("app.api.dependencies.CompositionRoot", FakeRoot)
    create_composition_calculation_service(_build_request())

    assert captured["context"].input_values == {}


def test_own_input_value_needs_group_and_unit() -> None:
    import pytest
    from pydantic import ValidationError

    from app.api.dependencies import CalculationBody

    with pytest.raises(ValidationError):
        CalculationBody.model_validate({"input_values": [{"code": "PM-0001", "value": "1", "own": True}]})
    with pytest.raises(ValidationError):
        CalculationBody.model_validate(
            {"input_values": [{"code": "PE-0001", "value": "1", "own": True, "group": "EQ", "unit": "h"}]}
        )
    body = CalculationBody.model_validate(
        {"input_values": [{"code": "PM-0001", "value": "1", "own": True, "group": "MA", "unit": "kg"}]}
    )
    assert body.input_values[0].own is True

