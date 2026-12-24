from __future__ import annotations
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from fastapi import Body, Depends, Query
from pydantic import BaseModel, Field, model_validator

from app.domain.composition import Composition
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
    # UC-19: insumo próprio, fora do SICRO: grupo e unidade obrigatórios.
    own: bool = False
    group: Literal["EQ", "MO", "MA"] | None = None
    unit: str | None = Field(default=None, max_length=30)
    # Cotações: código e descrição do insumo que substitui o do SICRO.
    substitute_code: str | None = Field(default=None, max_length=20)
    substitute_description: str | None = Field(default=None, max_length=250)

    @model_validator(mode="after")
    def _own_is_complete(self) -> "InputValueSchema":
        if self.own and (not self.group or not self.unit):
            raise ValueError("Insumo próprio precisa de grupo e unidade.")
        if self.own and self.group == "EQ" and not self.classification:
            raise ValueError("Equipamento próprio precisa da classificação (PR ou IM).")
        return self


_ITEM_GROUPS = Literal["EQ", "MO", "MA", "AX", "TF", "LN", "RP", "PV", "FO", "FR"]


class CompositionItemSchema(BaseModel):
    """Item de uma estrutura de composição do orçamento (UC-13, passo 2).

    Mesmo formato do pricebook-engine: insumo (EQ, MO, MA), composição
    auxiliar (AX), tempo fixo (TF) ou transporte (LN, RP, PV, FO).
    """

    id: int = 0
    input_group: _ITEM_GROUPS
    generic_item: str = Field(min_length=1, max_length=20)
    generic_description: str = ""
    unit: str = ""
    input_quantity: Decimal = Field(ge=0)
    # Equipamento: fração de utilização produtiva (0 a 1).
    input_use: Decimal | None = Field(default=None, ge=0, le=1)
    proprietary_item: str | None = None


class CompositionStructureSchema(BaseModel):
    """Estrutura de composição do orçamento: vale no lugar da do SICRO."""

    id: int = 0
    generic_item: str = Field(min_length=1, max_length=20)
    composition_group: str = ""
    generic_description: str = ""
    unit: str = ""
    fic: Decimal = Field(default=Decimal("0"), ge=0)
    production: Decimal = Field(gt=0)
    equipments: list[CompositionItemSchema] = Field(default_factory=list, max_length=500)
    workmen: list[CompositionItemSchema] = Field(default_factory=list, max_length=500)
    materials: list[CompositionItemSchema] = Field(default_factory=list, max_length=500)
    activities: list[CompositionItemSchema] = Field(default_factory=list, max_length=500)
    transports: list[CompositionItemSchema] = Field(default_factory=list, max_length=500)

    def to_domain(self) -> Composition:
        return Composition.from_api_data(self.model_dump())


class CalculationBody(BaseModel):
    input_values: list[InputValueSchema] = Field(default_factory=list, max_length=2000)
    compositions: list[CompositionStructureSchema] = Field(default_factory=list, max_length=200)


class BatchItemSchema(BaseModel):
    """Composição do cálculo em lote, com o FIT dela (fração; 0 = sem FIT)."""

    composition_code: str = Field(min_length=1, max_length=20)
    fit_percentage: Decimal = Field(default=Decimal("0"), ge=0, le=1)


class BatchCalculationBody(CalculationBody):
    items: list[BatchItemSchema] = Field(min_length=1, max_length=1000)


def create_batch_calculation(
    context: CompositionOperationContext = Depends(
        get_composition_operation_context,
    ),
    body: Annotated[BatchCalculationBody, Body()] = ...,
) -> tuple[CompositionCalculationService, list[tuple[str, Decimal]]]:
    """
    Serviço do cálculo em lote: o mesmo do cálculo avulso (mesmo contexto,
    valores de insumo e estruturas do orçamento) e os itens (código, FIT),
    sem repetidos.
    """

    service = create_composition_calculation_service(context=context, body=body)
    items = list(
        dict.fromkeys(
            (item.composition_code, item.fit_percentage)
            for item in body.items
        )
    )
    return service, items


class BatchValuationBody(CalculationBody):
    codes: list[str] = Field(min_length=1, max_length=1000)


def create_batch_valuation(
    context: CompositionOperationContext = Depends(
        get_composition_operation_context,
    ),
    body: Annotated[BatchValuationBody, Body()] = ...,
) -> tuple[CompositionCalculationService, list[str]]:
    """Serviço da valorização em lote (o mesmo do /inputs) e os códigos,
    sem repetidos."""

    service = create_composition_calculation_service(context=context, body=body)
    codes = list(dict.fromkeys(code for code in body.codes if code))
    return service, codes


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
    no orçamento, que valem no lugar dos valores monetários do SICRO, e
    compositions as estruturas de composição do orçamento, que valem no
    lugar das do SICRO (na raiz e em qualquer ponto da árvore).
    """

    calculation_context = CalculationContext(
        source_file_uf=context.source_file_uf,
        source_file_data_base=context.monetary_base_date,
        type_system=context.type_system,
        methodology=context.methodology,
        fit_percentage=context.fit_percentage,
        input_values=[
            InputValue(
                code=item.code,
                value=item.value,
                classification=item.classification,
                own=item.own,
                group=item.group,
                unit=item.unit,
                substitute_code=item.substitute_code,
                substitute_description=item.substitute_description,
            )
            for item in (body.input_values if body else [])
        ],
    )

    root = CompositionRoot(
        composition_data_base=(
            context.reference_base_date.isoformat()
        ),
        **(
            {"compositions": [item.to_domain() for item in body.compositions]}
            if body and body.compositions
            else {}
        ),
    )

    return root.create_composition_calculation(
        calculation_context=calculation_context,
    )


def get_composition_explosion_with_structures(
    context: CompositionOperationContext = Depends(
        get_composition_operation_context,
    ),
    body: Annotated[CalculationBody | None, Body()] = None,
) -> CompositionExplosion:
    """
    Explosão com as estruturas de composição do orçamento (UC-13, passo 2,
    e composições próprias, UC-19) no lugar das do SICRO, na raiz e em
    qualquer ponto da árvore. input_values não muda a explosão.
    """
    root = CompositionRoot(
        composition_data_base=(
            context.reference_base_date.isoformat()
        ),
        **(
            {"compositions": [item.to_domain() for item in body.compositions]}
            if body and body.compositions
            else {}
        ),
    )

    return root.create_composition_explosion(
        context=context,
    )
