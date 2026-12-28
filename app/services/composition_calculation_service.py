from app.domain.calculation_context import CalculationContext
from app.domain.composition_calculation_result import (
    CompositionCalculationResult,
)
from app.repositories.monetary_value_repository import (
    MonetaryValueRepository,
)
import logging
from dataclasses import dataclass, field, replace
from decimal import Decimal

from app.domain.valued_input import (
    CompositionInputsValuation,
    ValuedInput,
)
from app.services.abc_inputs_allocation import allocate_inputs
from app.services.composition_calculator import CompositionCalculator
from app.services.composition_resolver import CompositionResolver
from app.services.input_aggregator import InputAggregator
from app.services.monetary_value_resolver import MonetaryValueResolver

logger = logging.getLogger(__name__)

# Quantidades e custos por unidade da composição: 6 casas.
SIX_PLACES = Decimal("0.000001")


@dataclass(frozen=True)
class BatchCalculationItem:
    """Resultado de uma composição no cálculo em lote: o cálculo ou o erro."""

    composition_code: str
    fit_percentage: Decimal
    # CompositionCalculationResult (cálculo) ou CompositionInputsValuation
    # (valorização dos insumos).
    result: object | None = None
    error: str | None = None
    input_values_applied: list[str] = field(default_factory=list)
    compositions_applied: list[str] = field(default_factory=list)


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

    def calculate_many(
        self,
        items: list[tuple[str, Decimal]],
    ) -> list[BatchCalculationItem]:
        """
        Calcula várias composições do mesmo orçamento: (código, FIT).

        Usa o próprio calculate() para cada uma. Como o serviço (e os
        repositórios dele) é o mesmo, composições, estruturas e preços já
        buscados no pricebook valem para as seguintes: cada código é
        consultado uma vez no lote. O FIT é o de cada item, e os valores e
        estruturas aplicados são os de cada cálculo.

        Composição sem dados (ValueError, o 404 do cálculo avulso) vira o
        erro do item; os outros erros (pricebook fora do ar) derrubam o
        lote, como derrubariam o cálculo avulso.
        """

        return self._run_batch(
            items,
            lambda code: self.calculate(composition_id=code),
        )

    def value_inputs_many(
        self,
        codes: list[str],
    ) -> list[BatchCalculationItem]:
        """
        Valoriza os insumos de várias composições do mesmo orçamento, com
        o próprio value_inputs() de cada uma; como no calculate_many(), o
        que já veio do pricebook vale para as seguintes. result é o
        CompositionInputsValuation da composição.
        """

        return self._run_batch(
            [(code, self._calculation_context.fit_percentage) for code in codes],
            lambda code: self.value_inputs(composition_id=code),
        )

    def _run_batch(self, items, compute) -> list[BatchCalculationItem]:
        """Laço do lote: FIT e aplicados por item; ValueError vira o erro
        do item; o FIT do contexto volta ao fim."""

        self._prefetch_batch(list(dict.fromkeys(code for code, _fit in items)))

        context = self._calculation_context
        repository = getattr(self._resolver, "repository", None)
        original_fit = context.fit_percentage
        results: list[BatchCalculationItem] = []

        try:
            for code, fit_percentage in items:
                context.fit_percentage = fit_percentage
                context.applied_input_values.clear()
                if repository is not None and hasattr(repository, "applied_overrides"):
                    repository.applied_overrides.clear()

                try:
                    result = compute(code)
                except ValueError as exc:
                    results.append(
                        BatchCalculationItem(
                            composition_code=code,
                            fit_percentage=fit_percentage,
                            error=str(exc),
                        )
                    )
                    continue

                results.append(
                    BatchCalculationItem(
                        composition_code=code,
                        fit_percentage=fit_percentage,
                        result=result,
                        input_values_applied=self.applied_input_values(),
                        compositions_applied=self.applied_compositions(),
                    )
                )
        finally:
            context.fit_percentage = original_fit

        return results

    @staticmethod
    def _allocated_totals(allocation, aggregated, resolver, context) -> dict[str, Decimal]:
        """Custo atribuído a cada insumo pelo código da composição.

        As linhas do cálculo trazem o código exibido, que é o do substituto
        quando o orçamento trocou o insumo (Cotações); os insumos agregados
        trazem o código da composição. Liga um ao outro pelo context.display;
        se mais de um insumo vira o mesmo substituto, divide pelo custo
        exato (quantidade × preço) de cada um.
        """

        def exact(item) -> Decimal:
            if item.is_equipment():
                return (
                    item.productive_quantity
                    * resolver.resolve(code=item.code, context=context, classification="PR").monetary_value
                    + item.unproductive_quantity
                    * resolver.resolve(code=item.code, context=context, classification="IM").monetary_value
                )
            return item.quantity * resolver.resolve(
                code=item.code,
                context=context,
                **({"group": "MA", "type_system": "NA"} if item.is_material() else {}),
            ).monetary_value

        by_share: dict[str, list] = {}
        for item in aggregated:
            shown = str(context.display(str(item.code), item.description or "")[0])
            by_share.setdefault(shown, []).append(item)

        totals: dict[str, Decimal] = {}
        for shown, items in by_share.items():
            share = allocation.shares.get(shown, Decimal("0"))
            if len(items) == 1:
                totals[items[0].code] = share
                continue
            weights = [exact(item) for item in items]
            base = sum(weights, Decimal("0"))
            for item, weight in zip(items, weights):
                totals[item.code] = share * weight / base if base else share / len(items)
        return totals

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

        # Curvas ABC: custo de cada insumo com os arredondamentos do SICRO
        # atribuídos nível a nível (insumos + FIC + FIT = custo unitário).
        allocation = allocate_inputs(calculated)

        # FIC e FIT incidem sobre o custo de execução e não pertencem a
        # nenhum insumo.
        fic_cost = allocation.fic_cost.quantize(SIX_PLACES)
        fit_cost = allocation.fit_cost.quantize(SIX_PLACES)

        resolver = MonetaryValueResolver(
            repository=self._monetary_value_repository,
        )
        context = self._calculation_context

        inputs: list[ValuedInput] = []

        aggregated = InputAggregator().aggregate(composition_tree)
        totals = self._allocated_totals(allocation, aggregated, resolver, context)

        for item in aggregated:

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
                total = totals.get(item.code, Decimal("0"))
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
                    total_cost=totals.get(item.code, Decimal("0")).quantize(SIX_PLACES),
                )
            )

        inputs.sort(key=lambda item: (-item.total_cost, item.group, item.code))

        # Sobra das 6 casas no insumo de maior custo: a soma fecha exata.
        expected = (
            result.composition_unit_cost
            - fic_cost
            - fit_cost
            - allocation.unallocated_cost.quantize(SIX_PLACES)
        )
        leftover = expected - sum((item.total_cost for item in inputs), Decimal("0"))
        if inputs and leftover and inputs[0].total_cost > 0:
            inputs[0] = replace(inputs[0], total_cost=inputs[0].total_cost + leftover)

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

        self._load_prices(
            composition_tree.monetary_item_codes_by_group
        )

        return composition_tree

    def _load_prices(self, codes_by_group: dict[str, set[str]]) -> None:
        """Preços dos insumos no contexto do cálculo (só os que faltam no
        cache do repositório)."""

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

    def _prefetch_batch(self, codes: list[str]) -> None:
        """
        Antes do laço do lote: as árvores de todas as composições, nível a
        nível, e os preços de todos os insumos delas, de uma vez. Sem isso
        o lote também funciona (cada árvore busca o que faltar); por isso
        uma falha aqui só fica no log.
        """

        prefetch = getattr(self._resolver, "prefetch_trees", None)
        repository = getattr(self._resolver, "repository", None)
        if prefetch is None or repository is None:
            return

        try:
            seen = prefetch(codes)
            codes_by_group: dict[str, set[str]] = {"EQ": set(), "MO": set(), "MA": set()}
            for composition in repository.get_by_codes(seen):
                for composition_input in composition.inputs:
                    if composition_input.is_equipment():
                        codes_by_group["EQ"].add(composition_input.code)
                    elif composition_input.is_workman():
                        codes_by_group["MO"].add(composition_input.code)
                    elif composition_input.is_material():
                        codes_by_group["MA"].add(composition_input.code)
            self._load_prices(codes_by_group)
        except Exception:  # noqa: BLE001 - o laço busca o que faltar
            logger.warning("Pré-carga do lote falhou; cada composição busca o que faltar.", exc_info=True)