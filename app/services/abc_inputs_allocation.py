"""Custos dos insumos para as curvas ABC, com os arredondamentos do SICRO.

O cálculo oficial arredonda em cada nível da árvore: as linhas em 4 casas e
o custo unitário da composição em 2 casas, que é o valor que o pai usa. A
explosão simples (quantidade acumulada × preço) dá o custo exato de cada
insumo, e a soma deles não fecha com o custo unitário oficial: a diferença
acumulada aparecia como "arredondamentos" na curva ABC do orçamento.

Esta função percorre a árvore como o cálculo (pós-ordem) e, em cada
composição, monta o custo por unidade de cada insumo a partir das linhas
calculadas e das parcelas já ajustadas das filhas (AX e TF). A diferença
entre o custo unitário oficial e essa soma (o arredondamento daquele nível)
é distribuída entre os insumos da composição, na proporção do custo de
cada um. Assim, em cada nível, insumos + FIC + FIT = custo unitário oficial,
e o ajuste fica onde o arredondamento nasceu.

Só a valorização dos insumos (curvas ABC) usa esta função: o cálculo da
composição continua o mesmo.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from app.domain.composition_calculation_result import CompositionCalculationResult
from app.domain.composition_node import CompositionNode

ZERO = Decimal("0")
CHILD_GROUPS = ("AX", "TF")


@dataclass
class InputsAllocation:
    """Parcelas do custo unitário de uma composição, por unidade dela.

    shares: custo de cada insumo (EQ, MO, MA) pelo código;
    fic_cost e fit_cost: FIC e FIT da composição e das filhas;
    unallocated_cost: o que não tem insumo para receber (filha sem insumos
    com custo, por exemplo).
    """

    shares: dict[str, Decimal] = field(default_factory=dict)
    fic_cost: Decimal = ZERO
    fit_cost: Decimal = ZERO
    unallocated_cost: Decimal = ZERO

    @property
    def total(self) -> Decimal:
        return sum(self.shares.values(), ZERO) + self.fic_cost + self.fit_cost + self.unallocated_cost

    def add(self, code: str, value: Decimal) -> None:
        self.shares[code] = self.shares.get(code, ZERO) + value


def allocate_inputs(
    calculated: list[tuple[CompositionNode, CompositionCalculationResult]],
) -> InputsAllocation:
    """Parcelas da raiz a partir do cálculo da árvore (calculate_nodes)."""

    by_code: dict[str, InputsAllocation] = {}
    root_allocation = InputsAllocation()

    for index, (node, result) in enumerate(calculated):
        is_root = index == len(calculated) - 1
        code = str(node.composition.code)
        if not is_root and code in by_code:
            continue  # mesmo custo unitário em qualquer ocorrência
        allocation = _allocate_node(node, result, by_code)
        if is_root:
            root_allocation = allocation
        else:
            by_code[code] = allocation

    return root_allocation


def _allocate_node(
    node: CompositionNode,
    result: CompositionCalculationResult,
    by_code: dict[str, InputsAllocation],
) -> InputsAllocation:
    allocation = InputsAllocation()
    production = node.composition.production

    # Equipamentos e mão de obra: custo horário da linha ÷ produção.
    for item in (*result.equipment_items, *result.labor_items):
        allocation.add(item.code, item.line_cost / production if production else ZERO)

    for item in result.material_items:
        allocation.add(item.code, item.line_cost)

    allocation.fic_cost += result.fic_cost
    allocation.fit_cost += result.fit_cost

    # Filhas AX e TF: as parcelas já ajustadas delas, pela quantidade da linha.
    for child in node.children:
        reference = child.reference_input
        if reference is None or reference.input_group not in CHILD_GROUPS:
            continue
        child_allocation = by_code.get(str(child.composition.code))
        if child_allocation is None:
            continue
        quantity = reference.input_quantity
        for code, value in child_allocation.shares.items():
            allocation.add(code, value * quantity)
        allocation.fic_cost += child_allocation.fic_cost * quantity
        allocation.fit_cost += child_allocation.fit_cost * quantity
        allocation.unallocated_cost += child_allocation.unallocated_cost * quantity

    _spread(allocation, result.composition_unit_cost - allocation.total)
    return allocation


def _spread(allocation: InputsAllocation, difference: Decimal) -> None:
    """Distribui a diferença entre os insumos, na proporção do custo."""

    if not difference:
        return
    base = sum((value for value in allocation.shares.values() if value > 0), ZERO)
    if not base:
        allocation.unallocated_cost += difference
        return
    for code, value in allocation.shares.items():
        if value > 0:
            allocation.shares[code] = value + difference * value / base
