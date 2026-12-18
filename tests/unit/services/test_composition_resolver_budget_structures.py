"""UC-13, passo 2: estruturas de composição do orçamento.

A estrutura enviada pelo orçamento vale no lugar da do SICRO, na raiz e
em qualquer ponto da árvore, e nunca é buscada no pricebook.
"""

from decimal import Decimal

import pytest

from app.domain.composition import Composition
from app.repositories.composition_repository import CompositionRepository
from app.repositories.optimized_composition_repository import OptimizedCompositionRepository
from app.services.composition_resolver import CompositionResolver

# SICRO: A -> B, C ; B -> D.
CHILDREN = {"A": ["B", "C"], "B": ["D"], "C": [], "D": [], "E": []}


def _data(code: str, children: list[str], quantity: str = "1") -> dict:
    return {
        "id": 0,
        "composition_group": "CO",
        "generic_item": code,
        "generic_description": f"Composição {code}",
        "unit": "un",
        "fic": "0",
        "production": "1",
        "activities": [
            {"id": 0, "input_group": "AX", "generic_item": child, "generic_description": child,
             "unit": "un", "input_quantity": quantity}
            for child in children
        ],
    }


class FakeApiClient:
    def __init__(self) -> None:
        self.requested: list[str] = []

    def get_compositions_by_codes(self, codes, data_base=None):
        self.requested.extend(codes)
        return [_data(code, CHILDREN[code]) for code in codes]

    def get_composition_activities_by_codes(self, codes, data_base=None):
        self.requested.extend(f"atividades:{code}" for code in codes)
        return [{"composition_code": code, "generic_item": child} for code in codes for child in CHILDREN[code]]

    def get_composition_transports_by_codes(self, codes, data_base=None):
        return []


def _resolver(api_client, overrides):
    return CompositionResolver(
        repository=CompositionRepository(api_client=api_client, overrides=overrides),
        optimized_repository=OptimizedCompositionRepository(api_client=api_client, overrides=overrides),
    )


def test_auxiliar_do_orcamento_muda_a_arvore_sem_consultar_o_sicro() -> None:
    # No orçamento, B passa a usar E no lugar de D.
    api_client = FakeApiClient()
    resolver = _resolver(api_client, [Composition.from_api_data(_data("B", ["E"], quantity="2"))])

    tree = resolver.resolve_tree_optimized("A")

    b = next(child for child in tree.root.children if child.composition.code == "B")
    assert [child.composition.code for child in b.children] == ["E"]
    assert "B" not in api_client.requested
    assert "atividades:B" not in api_client.requested
    assert "D" not in api_client.requested
    assert resolver.repository.applied_overrides == {"B"}


def test_raiz_do_orcamento() -> None:
    api_client = FakeApiClient()
    resolver = _resolver(api_client, [Composition.from_api_data(_data("A", ["C"]))])

    tree = resolver.resolve_tree_optimized("A")

    assert [child.composition.code for child in tree.root.children] == ["C"]
    assert "A" not in api_client.requested
    assert resolver.repository.applied_overrides == {"A"}


def test_estrutura_nao_usada_nao_aparece_como_aplicada() -> None:
    api_client = FakeApiClient()
    resolver = _resolver(api_client, [Composition.from_api_data(_data("E", []))])

    resolver.resolve_tree_optimized("A")

    assert resolver.repository.applied_overrides == set()


def test_ciclo_criado_no_orcamento_e_recusado() -> None:
    api_client = FakeApiClient()
    resolver = _resolver(api_client, [Composition.from_api_data(_data("D", ["A"]))])

    with pytest.raises(ValueError, match="cycle"):
        resolver.resolve_tree_optimized("A")


def test_transportes_da_composicao_do_orcamento_sem_sicro() -> None:
    """UC-19, passo 3: composição própria (fora do SICRO) com auxiliar do
    SICRO; os transportes dela e os da auxiliar entram nos fatores."""
    from app.services.transport_aggregator import TransportAggregator

    own = _data("PC-0001", ["C"], quantity="0.5")
    own["materials"] = [
        {"id": 0, "input_group": "MA", "generic_item": "PM-0001", "generic_description": "Brita própria",
         "unit": "m3", "input_quantity": "1.1"},
    ]
    own["transports"] = [
        {"id": 0, "input_group": "LN", "generic_item": "5914359", "generic_description": "Transporte LN",
         "unit": "tkm", "input_quantity": "1.65", "proprietary_item": "PM-0001"},
    ]
    sicro_c = _data("C", [])
    sicro_c["transports"] = [
        {"id": 0, "input_group": "PV", "generic_item": "5914389", "generic_description": "Transporte PV",
         "unit": "tkm", "input_quantity": "2", "proprietary_item": "M0082"},
    ]

    class Api(FakeApiClient):
        def get_compositions_by_codes(self, codes, data_base=None):
            self.requested.extend(codes)
            return [sicro_c if code == "C" else _data(code, CHILDREN[code]) for code in codes]

    api_client = Api()
    resolver = _resolver(api_client, [Composition.from_api_data(own)])

    tree = resolver.resolve_tree_optimized("PC-0001")
    factors = {(item.item_code, item.via): item for item in TransportAggregator().aggregate(tree)}

    assert "PC-0001" not in api_client.requested
    assert factors[("PM-0001", "LN")].factor == Decimal("1.65")
    assert factors[("PM-0001", "LN")].item_description == "Brita própria"
    # A auxiliar entra com 0,5 por unidade da raiz.
    assert factors[("M0082", "PV")].factor == Decimal("1.0")
