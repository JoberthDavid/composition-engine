from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel


class CompositionCalculationRequest(BaseModel):
    composition_id: str
    source_file_uf: str
    methodology: Literal["SC", "SN"]
    type_system: str
    monetary_base_date: date
    reference_base_date: date
    # FIT do orçamento, em fração; 0 = sem interferência do tráfego.
    fit_percentage: Decimal = Decimal("0")

class EquipmentLineResponse(BaseModel):
    code: str
    description: str
    unit: str
    quantity: Decimal
    input_use: Decimal
    productive_value: Decimal
    unproductive_value: Decimal
    line_cost: Decimal


class LaborLineResponse(BaseModel):
    code: str
    description: str
    unit: str
    quantity: Decimal
    monetary_value: Decimal
    line_cost: Decimal


class MaterialLineResponse(BaseModel):
    code: str
    description: str
    unit: str
    quantity: Decimal
    monetary_value: Decimal
    line_cost: Decimal

class CompositionReferenceLineResponse(BaseModel):
    group: str
    code: str
    description: str
    unit: str
    quantity: Decimal
    child_unit_cost: Decimal
    line_cost: Decimal

class CompositionCalculationLinesResponse(BaseModel):
    equipment: list[EquipmentLineResponse]
    labor: list[LaborLineResponse]
    materials: list[MaterialLineResponse]
    composition_references: list[CompositionReferenceLineResponse]

class CompositionCostSummaryResponse(BaseModel):
    """
    Subtotais da marcha de cálculo da composição raiz.

    execution_hourly_cost = equipment_hourly_cost + labor_hourly_cost
    execution_unit_cost   = execution_hourly_cost ÷ production
    fic_cost              = execution_unit_cost × fic_percentage
    fit_cost              = execution_unit_cost × fit_percentage
    operational_unit_cost = execution_unit_cost + fic_cost + fit_cost
    operational_total     = operational_unit_cost × production

    unit_cost = operational_unit_cost + materials_cost
                + auxiliary_cost + fixed_time_cost
                (arredondado em 2 casas)
    """

    production: Decimal
    equipment_hourly_cost: Decimal
    labor_hourly_cost: Decimal
    execution_hourly_cost: Decimal
    execution_unit_cost: Decimal
    fic_percentage: Decimal
    fic_cost: Decimal
    # FIT do orçamento (fração) e seu custo; 0 sem interferência.
    fit_percentage: Decimal = Decimal("0")
    fit_cost: Decimal = Decimal("0")
    operational_unit_cost: Decimal
    operational_total: Decimal
    materials_cost: Decimal
    auxiliary_cost: Decimal
    fixed_time_cost: Decimal


class CompositionCalculationDetailResponse(BaseModel):
    composition_id: str
    reference_base_date: date
    unit_cost: Decimal
    costs: CompositionCostSummaryResponse
    detail: CompositionCalculationLinesResponse
    # Códigos com valor do orçamento no lugar do SICRO (UC-13).
    input_values_applied: list[str] = []
    # Composições com estrutura do orçamento no lugar do SICRO (UC-13).
    compositions_applied: list[str] = []


class CompositionCalculationResponse(BaseModel):
    composition_id: str
    reference_base_date: date
    unit_cost: Decimal
    costs: CompositionCostSummaryResponse
    # Códigos com valor do orçamento no lugar do SICRO (UC-13).
    input_values_applied: list[str] = []
    # Composições com estrutura do orçamento no lugar do SICRO (UC-13).
    compositions_applied: list[str] = []


class BatchCalculationResultResponse(BaseModel):
    """Uma composição do cálculo em lote: unit_cost ou error."""

    composition_id: str
    fit_percentage: Decimal
    unit_cost: Decimal | None = None
    costs: CompositionCostSummaryResponse | None = None
    # O mesmo detalhe do 404 do cálculo avulso (composição ou preço ausente).
    error: str | None = None
    input_values_applied: list[str] = []
    compositions_applied: list[str] = []


class BatchCalculationResponse(BaseModel):
    reference_base_date: date
    results: list[BatchCalculationResultResponse]


class ValuedInputResponse(BaseModel):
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


class CompositionInputsResponse(BaseModel):
    """
    Insumos explodidos e valorizados, por unidade da composição.

    unallocated_cost = unit_cost - inputs_cost: o FIC das composições da
    árvore (fic_cost e fit_cost) mais os arredondamentos da marcha de cálculo.
    """

    composition_id: str
    reference_base_date: date
    monetary_base_date: date
    unit_cost: Decimal
    inputs_cost: Decimal
    fic_cost: Decimal
    fit_cost: Decimal = Decimal("0")
    unallocated_cost: Decimal
    inputs: list[ValuedInputResponse]
    # Códigos com valor do orçamento no lugar do SICRO (UC-13).
    input_values_applied: list[str] = []
    # Composições com estrutura do orçamento no lugar do SICRO (UC-13).
    compositions_applied: list[str] = []


class BatchInputsResultResponse(BaseModel):
    """Uma composição da valorização em lote: valuation ou error."""

    composition_id: str
    error: str | None = None
    valuation: CompositionInputsResponse | None = None


class BatchInputsResponse(BaseModel):
    reference_base_date: date
    monetary_base_date: date
    results: list[BatchInputsResultResponse]
