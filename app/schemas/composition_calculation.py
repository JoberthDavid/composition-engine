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
    operational_unit_cost = execution_unit_cost + fic_cost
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


class CompositionCalculationResponse(BaseModel):
    composition_id: str
    reference_base_date: date
    unit_cost: Decimal
    costs: CompositionCostSummaryResponse
