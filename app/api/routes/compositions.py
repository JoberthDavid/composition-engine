from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException

from app.api.dependencies import (
    create_batch_calculation,
    create_batch_valuation,
    create_composition_calculation_service,
    get_composition_explosion,
    get_composition_explosion_with_structures,
    get_composition_operation_context,
)
from app.api.schemas import CompositionExplosionResponse
from app.schemas.composition_calculation import (
    BatchCalculationResponse,
    BatchCalculationResultResponse,
    BatchInputsResponse,
    BatchInputsResultResponse,
    CompositionCalculationDetailResponse,
    CompositionCostSummaryResponse,
    CompositionCalculationLinesResponse,
    CompositionCalculationResponse,
    CompositionInputsResponse,
    CompositionReferenceLineResponse,
    EquipmentLineResponse,
    LaborLineResponse,
    MaterialLineResponse,
    ValuedInputResponse,
)
from app.domain.composition_operation_context import (
    CompositionOperationContext,
)
from app.services.composition_calculation_service import (
    CompositionCalculationService,
)
from app.services.composition_explosion import CompositionExplosion

from app.api.security import require_scope

# Fatores de transporte: t por unidade da composição raiz.
SIX_PLACES = Decimal("0.000001")


router = APIRouter(
    prefix="/compositions",
    tags=["compositions"],
)


def _count_nodes(node) -> int:
    return 1 + sum(
        _count_nodes(child)
        for child in node.children
    )


def _build_costs(result) -> CompositionCostSummaryResponse:
    return CompositionCostSummaryResponse(
        production=result.production,
        equipment_hourly_cost=result.equipment_cost,
        labor_hourly_cost=result.labor_cost,
        execution_hourly_cost=result.execution_hourly_cost,
        execution_unit_cost=result.execution_unit_cost,
        fic_percentage=result.fic_percentage,
        fic_cost=result.fic_cost,
        fit_percentage=result.fit_percentage,
        fit_cost=result.fit_cost,
        operational_unit_cost=result.operational_unit,
        operational_total=result.operational_total,
        materials_cost=result.materials_cost,
        auxiliary_cost=result.auxiliary_cost,
        fixed_time_cost=result.fixed_time_cost,
    )


@router.post(
    "/{composition_code}/calculate",
    response_model=CompositionCalculationResponse,
    dependencies=[
        Depends(
            require_scope("composition:calculate")
        )
    ],
)
def calculate(
    composition_code: str,
    context: CompositionOperationContext = Depends(
        get_composition_operation_context,
    ),
    service: CompositionCalculationService = Depends(
        create_composition_calculation_service,
    ),
) -> CompositionCalculationResponse:

    result = service.calculate(
        composition_id=composition_code,
    )

    return CompositionCalculationResponse(
        composition_id=result.composition_code,
        reference_base_date=context.reference_base_date,
        unit_cost=result.composition_unit_cost,
        costs=_build_costs(result),
        input_values_applied=service.applied_input_values(),
        compositions_applied=service.applied_compositions(),
    )

@router.post(
    "/calculate-batch",
    response_model=BatchCalculationResponse,
    dependencies=[
        Depends(
            require_scope("composition:calculate")
        )
    ],
)
def calculate_batch(
    context: CompositionOperationContext = Depends(
        get_composition_operation_context,
    ),
    batch=Depends(create_batch_calculation),
) -> BatchCalculationResponse:
    """
    Várias composições do mesmo orçamento numa chamada: o mesmo cálculo do
    /calculate, com as consultas ao pricebook feitas uma vez por código no
    lote. Composição sem dados volta com error, sem derrubar as outras.
    """

    service, items = batch

    return BatchCalculationResponse(
        reference_base_date=context.reference_base_date,
        results=[
            BatchCalculationResultResponse(
                composition_id=item.composition_code,
                fit_percentage=item.fit_percentage,
                unit_cost=item.result.composition_unit_cost if item.result else None,
                costs=_build_costs(item.result) if item.result else None,
                error=item.error,
                input_values_applied=item.input_values_applied,
                compositions_applied=item.compositions_applied,
            )
            for item in service.calculate_many(items)
        ],
    )


@router.post(
    "/{composition_code}/calculate-detail",
    response_model=CompositionCalculationDetailResponse,
    dependencies=[
        Depends(
            require_scope("composition:calculate")
        )
    ],
)
def calculate_detail(
    composition_code: str,
    context: CompositionOperationContext = Depends(
        get_composition_operation_context,
    ),
    service: CompositionCalculationService = Depends(
        create_composition_calculation_service,
    ),
) -> CompositionCalculationDetailResponse:

    result = service.calculate(
        composition_id=composition_code,
    )

    return CompositionCalculationDetailResponse(
        composition_id=result.composition_code,
        reference_base_date=context.reference_base_date,
        unit_cost=result.composition_unit_cost,
        costs=_build_costs(result),
        input_values_applied=service.applied_input_values(),
        compositions_applied=service.applied_compositions(),
        detail=CompositionCalculationLinesResponse(
            equipment=[
                EquipmentLineResponse(
                    code=item.code,
                    description=item.description,
                    unit=item.unit,
                    quantity=item.quantity,
                    input_use=item.input_use,
                    productive_value=item.productive_value,
                    unproductive_value=item.unproductive_value,
                    line_cost=item.line_cost,
                )
                for item in result.equipment_items
            ],
            labor=[
                LaborLineResponse(
                    code=item.code,
                    description=item.description,
                    unit=item.unit,
                    quantity=item.quantity,
                    monetary_value=item.monetary_value,
                    line_cost=item.line_cost,
                )
                for item in result.labor_items
            ],
            materials=[
                MaterialLineResponse(
                    code=item.code,
                    description=item.description,
                    unit=item.unit,
                    quantity=item.quantity,
                    monetary_value=item.monetary_value,
                    line_cost=item.line_cost,
                )
                for item in result.material_items
            ],
            composition_references=[
                CompositionReferenceLineResponse(
                    group=item.group,
                    code=item.code,
                    description=item.description,
                    unit=item.unit,
                    quantity=item.quantity,
                    child_unit_cost=item.child_unit_cost,
                    line_cost=item.line_cost,
                )
                for item in result.composition_reference_items
            ],
        ),
    )


@router.post(
    "/{composition_code}/inputs",
    response_model=CompositionInputsResponse,
    dependencies=[
        Depends(
            require_scope("composition:calculate")
        )
    ],
)
def value_inputs(
    composition_code: str,
    context: CompositionOperationContext = Depends(
        get_composition_operation_context,
    ),
    service: CompositionCalculationService = Depends(
        create_composition_calculation_service,
    ),
) -> CompositionInputsResponse:
    """
    Insumos (EQ, MO, MA) explodidos até as filhas AX e TF e valorizados
    com os preços da data-base monetária, por unidade da composição.
    """

    result = service.value_inputs(
        composition_id=composition_code,
    )

    return _inputs_response(
        result,
        context,
        input_values_applied=service.applied_input_values(),
        compositions_applied=service.applied_compositions(),
    )


def _inputs_response(
    result,
    context: CompositionOperationContext,
    *,
    input_values_applied: list[str],
    compositions_applied: list[str],
) -> CompositionInputsResponse:
    """Resposta da valorização dos insumos (avulsa e em lote)."""

    return CompositionInputsResponse(
        composition_id=result.composition_code,
        reference_base_date=context.reference_base_date,
        monetary_base_date=context.monetary_base_date,
        unit_cost=result.unit_cost,
        inputs_cost=result.inputs_cost,
        fic_cost=result.fic_cost,
        fit_cost=result.fit_cost,
        unallocated_cost=result.unallocated_cost,
        inputs=[
            ValuedInputResponse(
                group=item.group,
                code=item.code,
                description=item.description,
                unit=item.unit,
                quantity=item.quantity,
                unit_price=item.unit_price,
                productive_quantity=item.productive_quantity,
                unproductive_quantity=item.unproductive_quantity,
                productive_price=item.productive_price,
                unproductive_price=item.unproductive_price,
                total_cost=item.total_cost,
            )
            for item in result.inputs
        ],
        input_values_applied=input_values_applied,
        compositions_applied=compositions_applied,
    )


@router.post(
    "/inputs-batch",
    response_model=BatchInputsResponse,
    dependencies=[
        Depends(
            require_scope("composition:calculate")
        )
    ],
)
def value_inputs_batch(
    context: CompositionOperationContext = Depends(
        get_composition_operation_context,
    ),
    batch=Depends(create_batch_valuation),
) -> BatchInputsResponse:
    """
    Insumos valorizados de várias composições do mesmo orçamento numa
    chamada: o mesmo /inputs de cada uma, com as consultas ao pricebook
    feitas uma vez por código no lote. Sem dados: error no item.
    """

    service, codes = batch

    return BatchInputsResponse(
        reference_base_date=context.reference_base_date,
        monetary_base_date=context.monetary_base_date,
        results=[
            BatchInputsResultResponse(
                composition_id=item.composition_code,
                error=item.error,
                valuation=(
                    _inputs_response(
                        item.result,
                        context,
                        input_values_applied=item.input_values_applied,
                        compositions_applied=item.compositions_applied,
                    )
                    if item.result is not None
                    else None
                ),
            )
            for item in service.value_inputs_many(codes)
        ],
    )


@router.get(
    "/{composition_code}/explosion",
    response_model=CompositionExplosionResponse,
    dependencies=[
        Depends(
            require_scope("composition:explosion")
        )
    ],
)
def explode_composition(
    composition_code: str,
    explosion: CompositionExplosion = Depends(
        get_composition_explosion,
    ),
):
    try:
        result = explosion.explode(composition_code)

    except ValueError as exc:
        raise HTTPException(
            status_code=404,
            detail=str(exc),
        ) from exc

    return {
        "composition": {
            "code": result.root_node.root.composition.generic_item,
            "nodes": _count_nodes(result.root_node.root),
        },
        "compositions": [
            {
                "identifier": item.identifier,
                "group": item.group,
                "code": item.code,
                "description": item.description,
                "unit": item.unit,
                "quantity": str(item.quantity),
            }
            for item in result.compositions
        ],
        "inputs": [
            {
                "identifier": item.identifier,
                "group": item.group,
                "code": item.code,
                "description": item.description,
                "unit": item.unit,
                "quantity": str(item.quantity),
                "productive_quantity": str(
                    item.productive_quantity
                ),
                "unproductive_quantity": str(
                    item.unproductive_quantity
                ),
                "proprietary_item": item.proprietary_item,
            }
            for item in result.inputs
        ],
    }


def _transports_response(composition_code: str, explosion: CompositionExplosion) -> dict:
    """
    Fatores de utilização dos transportes da composição, consolidados
    de todos os níveis da árvore (auxiliares e tempos fixos incluídos).

    Cada fator é a massa transportada, em t, por unidade da composição
    raiz, para um item transportado (material ou produto de auxiliar)
    e um transporte (tipo de via LN, RP, PV ou FO). Fator × quantidade
    do serviço × distância = momento de transporte (t·km).
    """
    try:
        tree, factors = explosion.transports(composition_code)

    except ValueError as exc:
        raise HTTPException(
            status_code=404,
            detail=str(exc),
        ) from exc

    root = tree.root.composition

    return {
        "composition": {
            "code": root.generic_item,
            "description": root.generic_description,
            "unit": root.unit,
            "nodes": _count_nodes(tree.root),
        },
        "mass_unit": "t",
        "transports": [
            {
                "item_code": item.item_code,
                "item_description": item.item_description,
                "item_unit": item.item_unit,
                "item_group": item.item_group,
                "via": item.via,
                "transport_code": item.transport_code,
                "transport_description": item.transport_description,
                "transport_unit": item.transport_unit,
                "factor": str(item.factor.quantize(SIX_PLACES)),
                "occurrences": item.occurrences,
            }
            for item in factors
        ],
    }


@router.get(
    "/{composition_code}/transports",
    dependencies=[
        Depends(
            require_scope("composition:explosion")
        )
    ],
)
def composition_transports(
    composition_code: str,
    explosion: CompositionExplosion = Depends(
        get_composition_explosion,
    ),
):
    """Fatores de transporte da composição do SICRO."""
    return _transports_response(composition_code, explosion)


@router.post(
    "/{composition_code}/transports",
    dependencies=[
        Depends(
            require_scope("composition:explosion")
        )
    ],
)
def composition_transports_with_structures(
    composition_code: str,
    explosion: CompositionExplosion = Depends(
        get_composition_explosion_with_structures,
    ),
):
    """
    Fatores de transporte com as estruturas do orçamento no corpo
    (compositions, como no cálculo): estruturas alteradas no orçamento e
    composições próprias, que o SICRO não tem.
    """
    return _transports_response(composition_code, explosion)
