from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class CompositionOperationContext:
    source_file_uf: str
    type_system: str
    methodology: str
    monetary_base_date: date
    reference_base_date: date
    # FIT do orçamento em fração; 0 = sem interferência do tráfego.
    fit_percentage: Decimal = Decimal("0")