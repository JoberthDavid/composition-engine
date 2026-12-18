from app.domain.calculation_context import CalculationContext
from app.domain.composition_calculation_result import (
    CompositionCalculationResult,
)
from app.repositories.monetary_value_repository import (
    MonetaryValueRepository,
)
from decimal import Decimal

from app.domain.valued_input import (
    CompositionInputsValuation,
    ValuedInput,
)
from app.services.composition_calculator import CompositionCalculator
from app.services.composition_resolver import CompositionResolver
from app.services.input_aggregator import InputAggregator
from app.services.monetary_value_resolver import MonetaryValueResolver

# Quantidades e custos por unidade da composição: 6 casas.
SIX_PLACES = Decimal("0.000001")


class CompositionCalculationService:
    """
    Serviço de aplicação responsável pelo cálculo de uma composição.

    A classe não conhece FastAPI, HTTP ou schemas da API.

    Todas as dependências concretas são recebidas por injeção.
    """

    def __init__(
        self,
        resolver: CompositionResolver,
        monetary_value_repository: MonetaryValueRepository,
        composition_calculator: CompositionCalculator,
        calculation_context: CalculationContext,
    ) -> None:
        self._resolver = resolver
        self._monetary_value_repository = (
            monetary_value_repository
        )
        self._composition_calculator = (
            composition_calculator
        )
        self._calculation_context = calculation_context


    def applied_input_values(self) -> list[str]:
        """Códigos cujo valor do orçamento entrou no cálculo (UC-13)."""

        return sorted(self._calculation_context.applied_input_values)

    def applied_compositions(self) -> list[str]:
        """Composições com estrutura do orçamento usadas (UC-13, passo 2)."""

        repository = getattr(self._resolver, "repository", None)
        return sorted(getattr(repository, "applied_overrides", set()))

    def calculate(
        self,
        composition_id: str,
    ) -> CompositionCalculationResult:
        """
        Resolve a árvore, carrega os valores monetários necessários
        e executa o cálculo completo da composição.
        """

        composition_tree = self._load_tree(composition_id)

        return self._composition_calculator.calculate(
            composition_tree,
        )

    def value_inputs(
        self,
        composition_id: str,
    ) -> CompositionInputsValuation:
        """
        Explode a composição até os insumos (EQ, MO e MA), por unidade
        da composição, e valoriza cada um com os preços do contexto.

        Usa a mesma árvore e os mesmos preços do cálculo, que também é
        executado para informar o custo unitário e a parcela que não
        pertence a nenhum insumo (FIC, FIT e arredondamentos).
        """

        composition_tree = self._load_tree(composition_id)

        calculated = self._composition_calculator.calculate_nodes(
            composition_tree,
        )
        result = calculated[-1][1]

        # FIC de cada ocorrência, por unidade da raiz: incide sobre o
        # custo de execução e não pertence a nenhum insumo.
        fic_cost = sum(
            (
                node_result.fic_cost * node.accumulated_quantity
                for node, node_result in calculated
            ),
            Decimal("0"),
        ).quantize(SIX_PLACES)

        fit_cost = sum(
            (
                node_result.fit_cost * node.accumulated_quantity
                for node, node_result in calculated
            ),
            Decimal("0"),
        ).quantize(SIX_PLACES)

        resolver = MonetaryValueResolver(
            repository=self._monetary_value_repository,
        )
        context = self._calculation_context

        inputs: list[ValuedInput] = []

        for item in InputAggregator().aggregate(composition_tree):

            if item.is_equipment():
                productive_price = resolver.resolve(
                    code=item.code,
                    context=context,
                    classification="PR",
                ).monetary_value
                unproductive_price = resolver.resolve(
                    code=item.code,
                    context=context,
                    classification="IM",
                ).monetary_value
                total = (
                    item.productive_quantity * productive_price
                    + item.unproductive_quantity * unproductive_price
                )
                inputs.append(
                    ValuedInput(
                        group=item.group,
                        code=item.code,
                        description=item.description,
                        unit=item.unit,
                        quantity=(
                            item.productive_quantity
                            + item.unproductive_quantity
                        ).quantize(SIX_PLACES),
                        unit_price=None,
                        productive_quantity=item.productive_quantity.quantize(SIX_PLACES),
                        unproductive_quantity=item.unproductive_quantity.quantize(SIX_PLACES),
                        productive_price=productive_price,
                        unproductive_price=unproductive_price,
                        total_cost=total.quantize(SIX_PLACES),
                    )
                )
                continue

            # Material tem preço não desonerado (NA); mão de obra segue o
            # sistema do contexto, como nos calculadores.
            price = resolver.resolve(
                code=item.code,
                context=context,
                **(
                    {"group": "MA", "type_system": "NA"}
                    if item.is_material()
                    else {}
                ),
            ).monetary_value

            inputs.append(
                ValuedInput(
                    group=item.group,
                    code=item.code,
                    description=item.description,
                    unit=item.unit,
                    quantity=item.quantity.quantize(SIX_PLACES),
                    unit_price=price,
                    productive_quantity=None,
                    unproductive_quantity=None,
                    productive_price=None,
                    unproductive_price=None,
                    total_cost=(item.quantity * price).quantize(SIX_PLACES),
                )
            )

        inputs.sort(key=lambda item: (-item.total_cost, item.group, item.code))

        inputs_cost = sum(
            (item.total_cost for item in inputs),
            Decimal("0"),
        )

        return CompositionInputsValuation(
            composition_code=result.composition_code,
            unit_cost=result.composition_unit_cost,
            inputs_cost=inputs_cost,
            fic_cost=fic_cost,
            fit_cost=fit_cost,
            unallocated_cost=result.composition_unit_cost - inputs_cost,
            inputs=tuple(inputs),
        )

    def _load_tree(self, composition_id: str):
        composition_tree = (
            self._resolver.resolve_tree_optimized(
                composition_id,
            )
        )

        codes_by_group = (
            composition_tree.monetary_item_codes_by_group
        )

        self._monetary_value_repository.load_cache(
            codes_by_group=codes_by_group,
            type_system=(
                self._calculation_context.type_system
            ),
            source_file_uf=(
                self._calculation_context.source_file_uf
            ),
            source_file_data_base=(
                self._calculation_context.source_file_data_base
            ),
        )

        return composition_tree