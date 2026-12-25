"""Cálculo em lote: o mesmo calculate() de cada composição, num só serviço."""

from datetime import date
from decimal import Decimal
from unittest.mock import Mock

from app.domain.calculation_context import CalculationContext
from app.repositories.composition_repository import CompositionRepository
from app.repositories.optimized_composition_repository import (
    OptimizedCompositionRepository,
)
from app.services.composition_calculation_service import (
    CompositionCalculationService,
)
from app.services.composition_resolver import CompositionResolver
from tests.unit.services.test_composition_resolver_concurrency import (
    CHILDREN,
    _composition,
)


def make_service():
    context = CalculationContext(
        source_file_uf="DF",
        source_file_data_base=date(2021, 10, 1),
        type_system="ON",
    )
    resolver = Mock()
    resolver.repository.applied_overrides = set()
    resolver.resolve_tree_optimized.return_value = Mock(monetary_item_codes_by_group={})
    calculator = Mock()
    service = CompositionCalculationService(
        resolver=resolver,
        monetary_value_repository=Mock(),
        composition_calculator=calculator,
        calculation_context=context,
    )
    return service, context, resolver, calculator


def test_cada_item_com_o_seu_fit_e_os_seus_aplicados():
    service, context, resolver, calculator = make_service()
    seen = []

    def calculate(tree):
        seen.append(context.fit_percentage)
        # Cada cálculo registra o que aplicou; o item seguinte começa limpo.
        context.applied_input_values.add(f"I{len(seen)}")
        resolver.repository.applied_overrides.add(f"C{len(seen)}")
        return Mock(composition_unit_cost=Decimal(len(seen)))

    calculator.calculate.side_effect = calculate

    results = service.calculate_many([("A", Decimal("0")), ("B", Decimal("0.05"))])

    assert seen == [Decimal("0"), Decimal("0.05")]
    assert [item.result.composition_unit_cost for item in results] == [Decimal(1), Decimal(2)]
    assert [item.input_values_applied for item in results] == [["I1"], ["I2"]]
    assert [item.compositions_applied for item in results] == [["C1"], ["C2"]]
    assert context.fit_percentage == Decimal("0")  # volta ao do contexto


def test_composicao_sem_dados_vira_erro_do_item():
    service, _context, resolver, calculator = make_service()
    resolver.resolve_tree_optimized.side_effect = [
        ValueError("Composition not found: X"),
        Mock(monetary_item_codes_by_group={}),
    ]
    calculator.calculate.return_value = Mock(composition_unit_cost=Decimal("7"))

    results = service.calculate_many([("X", Decimal("0")), ("A", Decimal("0"))])

    assert results[0].error == "Composition not found: X" and results[0].result is None
    assert results[1].result.composition_unit_cost == Decimal("7")


class CountingApiClient:
    def __init__(self):
        self.calls = []

    def get_compositions_by_codes(self, codes, data_base=None):
        self.calls.append(("composicoes", tuple(codes)))
        return [_composition(code) for code in codes]

    def get_composition_activities_by_codes(self, codes, data_base=None):
        self.calls.append(("atividades", tuple(codes)))
        return [{"composition_code": code, "generic_item": child} for code in codes for child in CHILDREN[code]]

    def get_composition_transports_by_codes(self, codes, data_base=None):
        self.calls.append(("transportes", tuple(codes)))
        return []


def test_segunda_arvore_do_mesmo_resolver_nao_consulta_o_que_ja_veio():
    api_client = CountingApiClient()
    resolver = CompositionResolver(
        repository=CompositionRepository(api_client=api_client),
        optimized_repository=OptimizedCompositionRepository(api_client=api_client),
    )

    first = resolver.resolve_tree_optimized("A")
    calls_after_first = len(api_client.calls)
    second = resolver.resolve_tree_optimized("B")  # B e D já vieram com A

    assert sorted(child.composition.code for child in first.root.children) == ["B", "C"]
    assert [child.composition.code for child in second.root.children] == ["D"]
    assert len(api_client.calls) == calls_after_first


def test_valorizacao_em_lote_usa_value_inputs_de_cada_composicao():
    service, context, _resolver, _calculator = make_service()
    calls = []

    def value_inputs(composition_id):
        calls.append(composition_id)
        if composition_id == "X":
            raise ValueError("Composition not found: X")
        context.applied_input_values.add(f"I-{composition_id}")
        return Mock(composition_code=composition_id)

    service.value_inputs = value_inputs
    results = service.value_inputs_many(["A", "X", "B"])

    assert calls == ["A", "X", "B"]
    assert [item.composition_code for item in results] == ["A", "X", "B"]
    assert results[1].error == "Composition not found: X"
    assert results[0].input_values_applied == ["I-A"]
    assert results[2].input_values_applied == ["I-B"]


def test_pre_carga_busca_todas_as_arvores_nivel_a_nivel():
    api_client = CountingApiClient()
    resolver = CompositionResolver(
        repository=CompositionRepository(api_client=api_client),
        optimized_repository=OptimizedCompositionRepository(api_client=api_client),
    )

    seen = resolver.prefetch_trees(["A", "C"])

    # A e C na raiz; B no nível 1; D no nível 2: três rodadas de três consultas.
    assert seen == ["A", "C", "B", "D"]
    assert len(api_client.calls) == 9
    assert ("composicoes", ("A", "C")) in api_client.calls

    resolver.resolve_tree_optimized("A")
    resolver.resolve_tree_optimized("C")
    assert len(api_client.calls) == 9  # as árvores saem dos caches


def test_lote_com_resolver_real_nao_volta_a_api_depois_da_pre_carga():
    api_client = CountingApiClient()
    resolver = CompositionResolver(
        repository=CompositionRepository(api_client=api_client),
        optimized_repository=OptimizedCompositionRepository(api_client=api_client),
    )
    prices = Mock()
    calculator = Mock()
    calculator.calculate.return_value = Mock(composition_unit_cost=Decimal("1"))
    service = CompositionCalculationService(
        resolver=resolver,
        monetary_value_repository=prices,
        composition_calculator=calculator,
        calculation_context=CalculationContext(
            source_file_uf="DF", source_file_data_base=date(2021, 10, 1), type_system="ON",
        ),
    )

    results = service.calculate_many([("A", Decimal("0")), ("B", Decimal("0")), ("C", Decimal("0"))])

    assert [item.result.composition_unit_cost for item in results] == [Decimal("1")] * 3
    # A, B e C juntos no primeiro nível; D no segundo: duas rodadas de três
    # consultas para as três árvores, e nada depois.
    assert len(api_client.calls) == 6
    # Preços: uma carga com os insumos de todas as árvores, antes do laço.
    first_load = prices.load_cache.call_args_list[0].kwargs
    assert set(first_load["codes_by_group"]) == {"EQ", "MO", "MA"}
