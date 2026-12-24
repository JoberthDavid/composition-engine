from decimal import Decimal
from unittest.mock import Mock

from fastapi.testclient import TestClient

from app.api.dependencies import get_composition_explosion
from app.domain.aggregated_composition import AggregatedComposition
from app.domain.aggregated_input import AggregatedInput
from app.domain.composition import Composition
from app.domain.composition_node import CompositionNode
from app.domain.composition_tree import CompositionTree
from app.domain.composition_explosion_result import (
    CompositionExplosionResult,
)
from app.main import app


client = TestClient(app)

EXPLOSION_PARAMS = {
    "source_file_uf": "DF",
    "type_system": "ON",
    "monetary_base_date": "2021-10-01",
    "reference_base_date": "2021-10-01",
}

def create_explosion_result() -> CompositionExplosionResult:
    composition = Composition(
        id=1,
        composition_group="C",
        generic_item="4011209",
        generic_description="Composição de teste",
        unit="m3",
        fic=Decimal("0"),
        production=Decimal("1"),
        equipments=[],
        workmen=[],
        materials=[],
        activities=[],
        transports=[],
    )

    root_node = CompositionNode(
        composition=composition,
    )

    tree = CompositionTree(
        root=root_node,
    )

    aggregated_composition = AggregatedComposition(
        identifier=1,
        group="C",
        code="4011209",
        description="Composição de teste",
        unit="m3",
        quantity=Decimal("1.500"),
    )

    aggregated_input = AggregatedInput(
        identifier=10,
        group="EQ",
        code="E0001",
        description="Equipamento de teste",
        unit="h",
        quantity=Decimal("0"),
        productive_quantity=Decimal("1.250"),
        unproductive_quantity=Decimal("0.350"),
        proprietary_item=None,
    )

    return CompositionExplosionResult(
        root_node=tree,
        compositions=[aggregated_composition],
        inputs=[aggregated_input],
    )


def test_explode_composition(jwt_headers):
    explosion = Mock()
    explosion.explode.return_value = create_explosion_result()

    app.dependency_overrides[
        get_composition_explosion
    ] = lambda: explosion

    try:
        response = client.get(
            "/compositions/4011209/explosion",
            params=EXPLOSION_PARAMS,
            headers=jwt_headers(["composition:explosion"]),
        )
        assert response.status_code == 200

        assert response.json() == {
            "composition": {
                "code": "4011209",
                "nodes": 1,
            },
            "compositions": [
                {
                    "identifier": 1,
                    "group": "C",
                    "code": "4011209",
                    "description": "Composição de teste",
                    "unit": "m3",
                    "quantity": "1.500",
                }
            ],
            "inputs": [
                {
                    "identifier": 10,
                    "group": "EQ",
                    "code": "E0001",
                    "description": "Equipamento de teste",
                    "unit": "h",
                    "quantity": "0",
                    "productive_quantity": "1.250",
                    "unproductive_quantity": "0.350",
                    "proprietary_item": None,
                }
            ],
        }

        explosion.explode.assert_called_once_with(
            "4011209"
        )

    finally:
        app.dependency_overrides.clear()

def test_explode_composition_returns_404_when_composition_is_not_found(jwt_headers):
    explosion = Mock()
    explosion.explode.side_effect = ValueError(
        "Composition not found: 9999999"
    )

    app.dependency_overrides[
        get_composition_explosion
    ] = lambda: explosion

    try:
        response = client.get(
            "/compositions/9999999/explosion",
            params=EXPLOSION_PARAMS,
            headers=jwt_headers(["composition:explosion"]),
        )

        assert response.status_code == 404
        assert response.json() == {
            "detail": "Composition not found: 9999999"
        }

        explosion.explode.assert_called_once_with(
            "9999999"
        )

    finally:
        app.dependency_overrides.pop(
            get_composition_explosion,
            None,
        )

def test_explode_composition_propagates_unexpected_error(jwt_headers):
    explosion = Mock()
    explosion.explode.side_effect = RuntimeError(
        "Erro interno inesperado"
    )

    app.dependency_overrides[
        get_composition_explosion
    ] = lambda: explosion

    try:
        try:
            client.get(
                "/compositions/4011209/explosion",
                params=EXPLOSION_PARAMS,
                headers=jwt_headers(["composition:explosion"]),
            )
            assert False, "Era esperado RuntimeError"
        except RuntimeError as exc:
            assert str(exc) == "Erro interno inesperado"

        explosion.explode.assert_called_once_with(
            "4011209"
        )

    finally:
        app.dependency_overrides.pop(
            get_composition_explosion,
            None,
        )

def test_composition_transports_returns_factors_per_item_and_transport(jwt_headers):
    from app.domain.transport_factor import TransportFactor

    tree = create_explosion_result().root_node
    explosion = Mock()
    explosion.transports.return_value = (
        tree,
        [
            TransportFactor(
                item_code="M0082",
                item_description="Areia média lavada",
                item_unit="m³",
                item_group="MA",
                via="PV",
                transport_code="5914389",
                transport_description="Transporte com caminhão basculante de 10 m³ - rodovia pavimentada",
                transport_unit="tkm",
                factor=Decimal("1.2345678"),
                occurrences=3,
            )
        ],
    )

    app.dependency_overrides[
        get_composition_explosion
    ] = lambda: explosion

    try:
        response = client.get(
            "/compositions/4011209/transports",
            params=EXPLOSION_PARAMS,
            headers=jwt_headers(["composition:explosion"]),
        )

        assert response.status_code == 200
        assert response.json() == {
            "composition": {
                "code": "4011209",
                "description": "Composição de teste",
                "unit": "m3",
                "nodes": 1,
            },
            "mass_unit": "t",
            "transports": [
                {
                    "item_code": "M0082",
                    "item_description": "Areia média lavada",
                    "item_unit": "m³",
                    "item_group": "MA",
                    "via": "PV",
                    "transport_code": "5914389",
                    "transport_description": "Transporte com caminhão basculante de 10 m³ - rodovia pavimentada",
                    "transport_unit": "tkm",
                    "factor": "1.234568",
                    "occurrences": 3,
                }
            ],
        }
        explosion.transports.assert_called_once_with("4011209")

    finally:
        app.dependency_overrides.pop(get_composition_explosion, None)


def test_composition_transports_returns_404_and_requires_scope(jwt_headers):
    explosion = Mock()
    explosion.transports.side_effect = ValueError("Composition not found: 9999999")

    app.dependency_overrides[
        get_composition_explosion
    ] = lambda: explosion

    try:
        response = client.get(
            "/compositions/9999999/transports",
            params=EXPLOSION_PARAMS,
            headers=jwt_headers(["composition:explosion"]),
        )
        assert response.status_code == 404

        forbidden = client.get(
            "/compositions/9999999/transports",
            params=EXPLOSION_PARAMS,
            headers=jwt_headers(["composition:calculate"]),
        )
        assert forbidden.status_code == 403

    finally:
        app.dependency_overrides.pop(get_composition_explosion, None)


def test_composition_transports_post_uses_the_budget_structures(jwt_headers):
    """UC-19, passo 3: o POST leva as estruturas do orçamento no corpo e a
    explosão as usa no lugar das do SICRO (composição própria na raiz)."""
    from app.api.dependencies import get_composition_explosion_with_structures

    tree = create_explosion_result().root_node
    explosion = Mock()
    explosion.transports.return_value = (tree, [])
    app.dependency_overrides[get_composition_explosion_with_structures] = lambda: explosion

    try:
        response = client.post(
            "/compositions/PC-0001/transports",
            params=EXPLOSION_PARAMS,
            json={"compositions": []},
            headers=jwt_headers(["composition:explosion"]),
        )
        assert response.status_code == 200
        assert response.json()["transports"] == []
        explosion.transports.assert_called_once_with("PC-0001")

        forbidden = client.post(
            "/compositions/PC-0001/transports",
            params=EXPLOSION_PARAMS,
            json={},
            headers=jwt_headers(["composition:calculate"]),
        )
        assert forbidden.status_code == 403
    finally:
        app.dependency_overrides.pop(get_composition_explosion_with_structures, None)


def test_explosion_with_structures_passes_the_overrides_to_the_repositories():
    from datetime import date

    from app.api.dependencies import CalculationBody, get_composition_explosion_with_structures
    from app.domain.composition_operation_context import CompositionOperationContext

    context = CompositionOperationContext(
        source_file_uf="SP",
        type_system="ON",
        methodology="SC",
        monetary_base_date=date(2017, 1, 1),
        reference_base_date=date(2017, 1, 1),
    )
    body = CalculationBody.model_validate(
        {"compositions": [{"generic_item": "PC-0001", "unit": "m2", "production": "20"}]}
    )

    explosion = get_composition_explosion_with_structures(context, body)

    assert set(explosion.resolver.repository.overrides) == {"PC-0001"}
    assert set(explosion.resolver.optimized_repository.overrides) == {"PC-0001"}


def test_calculate_batch_devolve_cada_composicao_ou_o_erro(jwt_headers):
    from app.api.dependencies import create_batch_calculation
    from app.services.composition_calculation_service import BatchCalculationItem

    result = Mock(
        composition_unit_cost=Decimal("10.50"), production=Decimal("1"), equipment_cost=Decimal("0"),
        labor_cost=Decimal("0"), execution_hourly_cost=Decimal("0"), execution_unit_cost=Decimal("0"),
        fic_percentage=Decimal("0"), fic_cost=Decimal("0"), fit_percentage=Decimal("0.05"), fit_cost=Decimal("0"),
        operational_unit=Decimal("0"), operational_total=Decimal("0"), materials_cost=Decimal("0"),
        auxiliary_cost=Decimal("0"), fixed_time_cost=Decimal("0"),
    )
    service = Mock()
    service.calculate_many.return_value = [
        BatchCalculationItem("4011209", Decimal("0.05"), result=result, input_values_applied=["M001"]),
        BatchCalculationItem("9999999", Decimal("0"), error="Composition not found: 9999999"),
    ]
    items = [("4011209", Decimal("0.05")), ("9999999", Decimal("0"))]
    app.dependency_overrides[create_batch_calculation] = lambda: (service, items)

    try:
        response = client.post(
            "/compositions/calculate-batch",
            params={**EXPLOSION_PARAMS, "methodology": "SC"},
            json={"items": [{"composition_code": "4011209", "fit_percentage": "0.05"}]},
            headers=jwt_headers(["composition:calculate"]),
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    service.calculate_many.assert_called_once_with(items)
    assert body["results"][0]["unit_cost"] == "10.50"
    assert body["results"][0]["input_values_applied"] == ["M001"]
    assert body["results"][1] == {
        "composition_id": "9999999", "fit_percentage": "0", "unit_cost": None, "costs": None,
        "error": "Composition not found: 9999999", "input_values_applied": [], "compositions_applied": [],
    }


def test_calculate_batch_tira_os_repetidos():
    from app.api.dependencies import BatchCalculationBody, create_batch_calculation
    from app.domain.composition_operation_context import CompositionOperationContext
    from datetime import date

    context = CompositionOperationContext(
        source_file_uf="DF", type_system="ON", methodology="SC",
        monetary_base_date=date(2021, 10, 1), reference_base_date=date(2021, 10, 1),
    )
    body = BatchCalculationBody(items=[
        {"composition_code": "A"}, {"composition_code": "A"}, {"composition_code": "A", "fit_percentage": "0.1"},
    ])
    _service, items = create_batch_calculation(context=context, body=body)
    assert items == [("A", Decimal("0")), ("A", Decimal("0.1"))]


def test_inputs_batch_devolve_a_valorizacao_de_cada_composicao(jwt_headers):
    from app.api.dependencies import create_batch_valuation
    from app.domain.valued_input import CompositionInputsValuation, ValuedInput
    from app.services.composition_calculation_service import BatchCalculationItem

    valuation = CompositionInputsValuation(
        composition_code="4011209",
        unit_cost=Decimal("10"),
        inputs_cost=Decimal("9"),
        fic_cost=Decimal("0.5"),
        fit_cost=Decimal("0"),
        unallocated_cost=Decimal("1"),
        inputs=(
            ValuedInput(
                group="MA", code="M001", description="Areia", unit="m3", quantity=Decimal("1"),
                unit_price=Decimal("9"), productive_quantity=None, unproductive_quantity=None,
                productive_price=None, unproductive_price=None, total_cost=Decimal("9"),
            ),
        ),
    )
    service = Mock()
    service.value_inputs_many.return_value = [
        BatchCalculationItem("4011209", Decimal("0"), result=valuation, input_values_applied=["M001"]),
        BatchCalculationItem("9999999", Decimal("0"), error="Composition not found: 9999999"),
    ]
    app.dependency_overrides[create_batch_valuation] = lambda: (service, ["4011209", "9999999"])

    try:
        response = client.post(
            "/compositions/inputs-batch",
            params={**EXPLOSION_PARAMS, "methodology": "SC"},
            json={"codes": ["4011209", "9999999"]},
            headers=jwt_headers(["composition:calculate"]),
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    first = body["results"][0]
    assert first["composition_id"] == "4011209" and first["error"] is None
    assert first["valuation"]["unit_cost"] == "10"
    assert first["valuation"]["inputs"][0]["code"] == "M001"
    assert first["valuation"]["input_values_applied"] == ["M001"]
    assert body["results"][1] == {"composition_id": "9999999", "error": "Composition not found: 9999999", "valuation": None}
