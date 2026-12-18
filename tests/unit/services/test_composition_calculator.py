from decimal import Decimal
from unittest.mock import MagicMock

from app.domain.composition import Composition
from app.domain.composition_input import CompositionInput
from app.domain.composition_node import CompositionNode
from app.domain.composition_tree import CompositionTree
from app.services.composition_calculator import CompositionCalculator
from app.domain.composition_line_result import (
    EquipmentLineResult,
    LaborLineResult,
    MaterialLineResult
)

def _build_composition(
    code: str = "0919001",
    production: str = "1",
    fic: str = "0",
    equipments: list[CompositionInput] | None = None,
    workmen: list[CompositionInput] | None = None,
    materials: list[CompositionInput] | None = None,
) -> Composition:
    return Composition(
        id=1,
        composition_group="C",
        generic_item=code,
        generic_description="Composição de teste",
        unit="UN",
        fic=Decimal(fic),
        production=Decimal(production),
        equipments=equipments or [],
        workmen=workmen or [],
        materials=materials or [],
        activities=[],
        transports=[],
    )


def _build_input(
    input_group: str,
    code: str,
    quantity: str = "1",
) -> CompositionInput:
    return CompositionInput(
        id=1,
        input_group=input_group,
        generic_item=code,
        generic_description="Insumo de teste",
        unit="UN",
        input_quantity=Decimal(quantity),
    )


def _build_calculator(fit_percentage: str = "0") -> CompositionCalculator:
    calculation_context = MagicMock()
    calculation_context.fit_percentage = Decimal(fit_percentage)

    equipment_calculator = MagicMock()
    labor_calculator = MagicMock()
    material_calculator = MagicMock()
    operational_cost_calculator = MagicMock()
    fic_calculator = MagicMock()

    calculator = CompositionCalculator(
        calculation_context=calculation_context,
        equipment_calculator=equipment_calculator,
        labor_calculator=labor_calculator,
        material_calculator=material_calculator,
        operational_cost_calculator=operational_cost_calculator,
        fic_calculator=fic_calculator,
        round_2=lambda value: value,
        round_4=lambda value: value,
    )

    return calculator


def _configure_zero_cost_calculators(
    calculator: CompositionCalculator,
) -> None:
    calculator.equipment_calculator.calculate.return_value = Decimal("0")

    calculator.labor_calculator.calculate.return_value = Decimal("0")

    calculator.material_calculator.calculate.return_value = Decimal("0")

    calculator.operational_cost_calculator.calculate_total.return_value = (
        Decimal("0")
    )

    calculator.operational_cost_calculator.calculate_unit.return_value = (
        Decimal("0")
    )

    calculator.fic_calculator.calculate.return_value = Decimal("0")


def test_calculate_returns_result_associated_with_root_occurrence() -> None:
    """
    O resultado retornado por calculate() deve estar associado
    à ocorrência exata do nó raiz da árvore.
    """

    calculator = _build_calculator()
    _configure_zero_cost_calculators(calculator)

    composition = _build_composition()

    root = CompositionNode(
        composition=composition,
    )

    tree = CompositionTree(
        root=root,
    )

    result = calculator.calculate(tree)

    assert result.node is root
    assert result.composition_unit_cost == Decimal("0")


def test_calculate_processes_children_before_parent() -> None:
    """
    O cálculo deve respeitar a pós-ordem da árvore:

        filho -> pai

    Isso garante que os resultados dos filhos estejam disponíveis
    quando o custo da composição pai for calculado.
    """

    calculator = _build_calculator()
    _configure_zero_cost_calculators(calculator)

    child_reference = _build_input(
        input_group="AX",
        code="0919002",
        quantity="2",
    )

    parent_composition = _build_composition(
        code="0919001",
    )

    child_composition = _build_composition(
        code="0919002",
    )

    root = CompositionNode(
        composition=parent_composition,
    )

    child = CompositionNode(
        composition=child_composition,
        reference_input=child_reference,
    )

    root.add_child(child)

    tree = CompositionTree(
        root=root,
    )

    calculator.operational_cost_calculator.calculate_total.side_effect = [
        Decimal("10"),
        Decimal("20"),
    ]

    calculator.operational_cost_calculator.calculate_unit.side_effect = [
        Decimal("10"),
        Decimal("20"),
    ]

    result = calculator.calculate(tree)

    assert result.node is root

    assert (
        calculator.operational_cost_calculator.calculate_total.call_count
        == 2
    )

    assert (
        calculator.operational_cost_calculator.calculate_unit.call_count
        == 2
    )


def test_calculate_reuses_result_for_repeated_composition_code() -> None:
    """
    Duas ocorrências da mesma composição continuam sendo nós distintos
    da árvore, mas o custo da composição é calculado uma única vez e
    reaproveitado na segunda ocorrência.
    """

    calculator = _build_calculator()
    _configure_zero_cost_calculators(calculator)

    root = CompositionNode(
        composition=_build_composition(
            code="0919000",
        ),
    )

    repeated = _build_composition(
        code="0919001",
    )

    child_1 = CompositionNode(
        composition=repeated,
    )

    child_2 = CompositionNode(
        composition=repeated,
    )

    root.add_child(child_1)
    root.add_child(child_2)

    tree = CompositionTree(
        root=root,
    )

    result = calculator.calculate(tree)

    assert result.node is root

    # Raiz + uma única vez para 0919001.
    assert (
        calculator.operational_cost_calculator.calculate_total.call_count
        == 2
    )

    assert (
        calculator.operational_cost_calculator.calculate_unit.call_count
        == 2
    )

    assert calculator.fic_calculator.calculate.call_count == 2


def test_calculate_does_not_reuse_results_across_calls() -> None:
    """
    O reaproveitamento por código vale apenas dentro de uma chamada.
    Cada chamada de calculate() recalcula todas as composições, mesmo
    com a mesma instância e os mesmos códigos: o motor sempre recalcula
    e nunca guarda resultados entre requisições.
    """

    calculator = _build_calculator()
    _configure_zero_cost_calculators(calculator)

    def build_tree() -> CompositionTree:
        root = CompositionNode(
            composition=_build_composition(
                code="0919000",
            ),
        )

        root.add_child(
            CompositionNode(
                composition=_build_composition(
                    code="0919001",
                ),
            )
        )

        return CompositionTree(
            root=root,
        )

    calculator.calculate(build_tree())
    calculator.calculate(build_tree())

    # Raiz + filho em cada uma das duas chamadas.
    assert (
        calculator.operational_cost_calculator.calculate_total.call_count
        == 4
    )

    assert calculator.fic_calculator.calculate.call_count == 4


def test_calculate_delegates_cost_components_to_specialized_calculators() -> None:
    """
    CompositionCalculator deve delegar o cálculo dos componentes
    de custo aos calculadores especializados.
    """

    equipment = _build_input(
        input_group="EQ",
        code="E0001",
        quantity="1",
    )

    labor = _build_input(
        input_group="MO",
        code="M0001",
        quantity="1",
    )

    material = _build_input(
        input_group="MA",
        code="MAT0001",
        quantity="1",
    )

    calculator = _build_calculator()

    calculator.equipment_calculator.calculate_detail.return_value = (
        EquipmentLineResult(
            code="E0001",
            description="Insumo de teste",
            unit="UN",
            quantity=Decimal("1"),
            input_use=Decimal("1"),
            productive_value=Decimal("10"),
            unproductive_value=Decimal("10"),
            line_cost=Decimal("10"),
        )
    )

    calculator.labor_calculator.calculate_detail.return_value = (
        LaborLineResult(
            code="P9800",
            description="Insumo de teste",
            unit="h",
            quantity=Decimal("1"),
            monetary_value=Decimal("20"),
            line_cost=Decimal("20"),
        )
    )

    calculator.material_calculator.calculate_detail.return_value = (
        MaterialLineResult(
            code="M0001",
            description="Insumo de teste",
            unit="kg",
            quantity=Decimal("1"),
            monetary_value=Decimal("30"),
            line_cost=Decimal("30"),
        )
    )

    calculator.operational_cost_calculator.calculate_total.return_value = (
        Decimal("40")
    )

    calculator.operational_cost_calculator.calculate_unit.return_value = (
        Decimal("40")
    )

    calculator.fic_calculator.calculate.return_value = Decimal(
        "5"
    )

    composition = _build_composition(
        equipments=[equipment],
        workmen=[labor],
        materials=[material],
    )

    root = CompositionNode(
        composition=composition,
    )

    tree = CompositionTree(
        root=root,
    )

    result = calculator.calculate(tree)

    assert result.node is root

    calculator.equipment_calculator.calculate_detail.assert_called_once_with(
        equipment=equipment
    )

    calculator.labor_calculator.calculate_detail.assert_called_once_with(
        labor=labor
    )

    calculator.material_calculator.calculate_detail.assert_called_once_with(
        material=material
    )

    calculator.operational_cost_calculator.calculate_total.assert_called_once_with(
        equipment_cost=Decimal("10"),
        labor_cost=Decimal("20"),
    )

    calculator.operational_cost_calculator.calculate_unit.assert_called_once_with(
        operational_total=Decimal("40"),
        production=Decimal("1"),
    )

    calculator.fic_calculator.calculate.assert_called_once_with(
        operational_unit_cost=Decimal("40"),
        fic_percentage=Decimal("0"),
    )

def test_calculate_uses_child_unit_cost_for_auxiliary_activity() -> None:
    """
    Uma composição pai com uma referência AX deve utilizar o
    custo unitário final da ocorrência filha calculada na mesma
    execução.

    Neste cenário:

        custo unitário da filha = 10
        quantidade da referência AX = 2

    Portanto:

        custo AX do pai = 2 × 10 = 20
    """

    calculator = _build_calculator()

    _configure_zero_cost_calculators(calculator)

    child_reference = _build_input(
        input_group="AX",
        code="0919002",
        quantity="2",
    )

    parent_composition = _build_composition(
        code="0919001",
    )

    child_composition = _build_composition(
        code="0919002",
    )

    root = CompositionNode(
        composition=parent_composition,
    )

    child = CompositionNode(
        composition=child_composition,
        reference_input=child_reference,
    )

    root.add_child(child)

    tree = CompositionTree(
        root=root,
    )

    # A filha será calculada primeiro:
    #
    #   custo operacional unitário = 10
    #
    # O pai será calculado depois:
    #
    #   custo operacional unitário = 0
    #
    # Assim, o único custo do pai será o AX:
    #
    #   2 × 10 = 20
    calculator.operational_cost_calculator.calculate_total.side_effect = [
        Decimal("10"),
        Decimal("0"),
    ]

    calculator.operational_cost_calculator.calculate_unit.side_effect = [
        Decimal("10"),
        Decimal("0"),
    ]

    result = calculator.calculate(tree)

    assert len(result.composition_reference_items) == 1

    reference_item = (
        result.composition_reference_items[0]
    )

    assert reference_item.group == "AX"
    assert reference_item.code == "0919002"
    assert reference_item.description == "Insumo de teste"
    assert reference_item.unit == "UN"
    assert reference_item.quantity == Decimal("2")
    assert reference_item.child_unit_cost == Decimal("10")
    assert reference_item.line_cost == Decimal("20")

def test_calculate_preserves_fixed_time_reference_detail() -> None:
    """
    Uma composição pai com uma referência TF deve preservar
    o detalhamento da linha de tempo fixo.
    """

    calculator = _build_calculator()

    _configure_zero_cost_calculators(
        calculator
    )

    child_reference = _build_input(
        input_group="TF",
        code="0900001",
        quantity="3",
    )

    parent_composition = _build_composition(
        code="0919001",
    )

    child_composition = _build_composition(
        code="0900001",
    )

    root = CompositionNode(
        composition=parent_composition,
    )

    child = CompositionNode(
        composition=child_composition,
        reference_input=child_reference,
    )

    root.add_child(child)

    tree = CompositionTree(
        root=root,
    )

    calculator.operational_cost_calculator.calculate_total.side_effect = [
        Decimal("10"),
        Decimal("0"),
    ]

    calculator.operational_cost_calculator.calculate_unit.side_effect = [
        Decimal("10"),
        Decimal("0"),
    ]

    result = calculator.calculate(tree)

    assert result.node is root

    assert result.fixed_time_cost == Decimal("30")

    assert len(
        result.composition_reference_items
    ) == 1

    reference_item = (
        result.composition_reference_items[0]
    )

    assert reference_item.group == "TF"
    assert reference_item.code == "0900001"
    assert reference_item.quantity == Decimal("3")
    assert reference_item.child_unit_cost == Decimal("10")
    assert reference_item.line_cost == Decimal("30")


def test_calculate_adds_fit_cost_over_execution_cost_in_every_node() -> None:
    """
    O FIT do orçamento incide, como o FIC, sobre o custo unitário de
    execução de cada composição da árvore (a filha AX também):

        filha: execução 10, FIT 2%  -> 10,20
        pai:   execução 40, FIC 5   -> 40 + 5 + 0,80 + AX 2 × 10,20
    """

    calculator = _build_calculator(fit_percentage="0.02")

    _configure_zero_cost_calculators(calculator)

    root = CompositionNode(composition=_build_composition(code="0919001"))
    child = CompositionNode(
        composition=_build_composition(code="0919002"),
        reference_input=_build_input(input_group="AX", code="0919002", quantity="2"),
    )
    root.add_child(child)

    calculator.operational_cost_calculator.calculate_total.side_effect = [
        Decimal("10"),
        Decimal("40"),
    ]
    calculator.operational_cost_calculator.calculate_unit.side_effect = [
        Decimal("10"),
        Decimal("40"),
    ]
    calculator.fic_calculator.calculate.side_effect = [Decimal("0"), Decimal("5")]

    result = calculator.calculate(CompositionTree(root=root))

    assert result.fit_percentage == Decimal("0.02")
    assert result.fit_cost == Decimal("0.80")
    assert result.operational_unit == Decimal("45.80")
    assert result.composition_reference_items[0].child_unit_cost == Decimal("10.20")
    assert result.composition_unit_cost == Decimal("66.20")


def test_calculate_without_fit_keeps_reference_cost() -> None:
    calculator = _build_calculator()

    _configure_zero_cost_calculators(calculator)
    calculator.operational_cost_calculator.calculate_unit.return_value = Decimal("40")

    result = calculator.calculate(
        CompositionTree(root=CompositionNode(composition=_build_composition()))
    )

    assert result.fit_cost == Decimal("0")
    assert result.operational_unit == Decimal("40")
