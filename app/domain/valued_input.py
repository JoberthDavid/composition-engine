from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class ValuedInput:
    """
    Insumo explodido e valorizado, por unidade da composição raiz.

    Equipamentos têm horas produtivas e improdutivas, cada uma com o seu
    custo horário (PR e IM). Mão de obra e materiais têm quantidade e
    preço unitário.
    """

    group: str
    code: str
    description: str
    unit: str
    quantity: Decimal
    unit_price: Decimal | None
    productive_quantity: Decimal | None
    unproductive_quantity: Decimal | None
    productive_price: Decimal | None
    unproductive_price: Decimal | None
    total_cost: Decimal


@dataclass(frozen=True)
class CompositionInputsValuation:
    """
    Insumos valorizados de uma composição.

    inputs_cost é a soma dos insumos. A diferença para o custo unitário
    (unallocated_cost) é o FIC e o FIT de cada composição da árvore,
    que incide sobre o custo de execução e não pertence a um insumo,
    mais os arredondamentos da marcha de cálculo. Transportes (LN, RP,
    PV, FR) não entram no custo unitário.
    """

    composition_code: str
    unit_cost: Decimal
    inputs_cost: Decimal
    fic_cost: Decimal
    # FIT de cada composição da árvore, por unidade da raiz (como o FIC,
    # fica fora dos insumos).
    fit_cost: Decimal
    unallocated_cost: Decimal
    inputs: tuple[ValuedInput, ...]
