from __future__ import annotations
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from fastapi import Body, Depends, Query
from pydantic import BaseModel, Field

from app.domain.input_value import InputValue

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


class InputValueSchema(BaseModel):
    """Valor de insumo do orçamento (UC-13): vale no lugar do SICRO."""

    code: str = Field(min_length=1, max_length=20)
    value: Decimal = Field(ge=0)
    # Equipamento: PR (produtivo) ou IM (improdutivo); sem ela, qualquer.
    classification: Literal["PR", "IM"] | None = None


class CalculationBody(BaseModel):
    input_values: list[InputValueSchema] = Field(default_factory=list, max_length=2000)


def create_composition_calculation_service(
    context: CompositionOperationContext = Depends(
        get_composition_operation_context,
    ),
    body: Annotated[CalculationBody | None, Body()] = None,
) -> CompositionCalculationService:
    """
    Constrói o serviço de cálculo a partir do contexto
    recebido pela API.

    O corpo é opcional: input_values traz os valores de insumo definidos
    no orçamento, que valem no lugar dos valores monetários do SICRO.
    """

    calculation_context = CalculationContext(
        source_file_uf=context.source_file_uf,
        source_file_data_base=context.monetary_base_date,
        type_system=context.type_system,
        methodology=context.methodology,
        fit_percentage=context.fit_percentage,
        input_values=[
            InputValue(code=item.code, value=item.value, classification=item.classification)
            for item in (body.input_values if body else [])
        ],
    )

    root = CompositionRoot(
        composition_data_base=(
            context.reference_base_date.isoformat()
        ),
    )

    return root.create_composition_calculation(
        calculation_context=calculation_context,
    )
