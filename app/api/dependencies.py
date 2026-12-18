from __future__ import annotations
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from fastapi import Depends, Query

from app.composition_root import CompositionRoot
from app.domain.calculation_context import CalculationContext

from app.services.composition_calculation_service import (
    CompositionCalculationService,
)
from app.services.composition_explosion import CompositionExplosion

from app.domain.composition_operation_context import (
    CompositionOperationContext,
)

def get_composition_operation_context(
    source_file_uf: str,
    type_system: Literal["ON", "DS", "NA"],
    methodology: Literal["SC", "SN"],
    monetary_base_date: date,
    reference_base_date: date,
    fit_percentage: Annotated[Decimal, Query(ge=0, le=1)] = Decimal("0"),
) -> CompositionOperationContext:
    """
    Constrói o contexto da operação a partir dos parâmetros
    recebidos pela API.

    Os parâmetros são recebidos pelo FastAPI como query parameters.
    fit_percentage (FIT do orçamento, em fração) é opcional: sem ele, o
    cálculo é o de referência do SICRO, sem interferência do tráfego.
    """
    return CompositionOperationContext(
        source_file_uf=source_file_uf,
        type_system=type_system,
        methodology=methodology,
        monetary_base_date=monetary_base_date,
        reference_base_date=reference_base_date,
        fit_percentage=fit_percentage,
    )

def get_composition_explosion(
    context: CompositionOperationContext = Depends(
        get_composition_operation_context,
    ),
    ) -> CompositionExplosion:
    """
    Constrói o serviço de explosão a partir do contexto
    recebido pela API.

    A referência estrutural da composição é definida por
    reference_base_date.
    """
    root = CompositionRoot(
        composition_data_base=(
            context.reference_base_date.isoformat()
        ),
    )

    return root.create_composition_explosion(
        context=context,
    )


def create_composition_calculation_service(
    context: CompositionOperationContext = Depends(
        get_composition_operation_context,
    ),
) -> CompositionCalculationService:
    """
    Constrói o serviço de cálculo a partir do contexto
    recebido pela API.
    """

    calculation_context = CalculationContext(
        source_file_uf=context.source_file_uf,
        source_file_data_base=context.monetary_base_date,
        type_system=context.type_system,
        methodology=context.methodology,
        fit_percentage=context.fit_percentage,
    )

    root = CompositionRoot(
        composition_data_base=(
            context.reference_base_date.isoformat()
        ),
    )

    return root.create_composition_calculation(
        calculation_context=calculation_context,
    )
