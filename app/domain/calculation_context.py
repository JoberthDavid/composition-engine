from datetime import date
from decimal import Decimal

from app.domain.input_value import InputValue


class CalculationContext:
    """
    Representa o contexto utilizado para calcular
    uma composição.
    """
    def __init__(
        self,
        source_file_uf: str | None = None,
        source_file_data_base: date | None = None,
        classification: str | None = None,
        group: str | None = None,
        type_system: str | None = None,
        methodology: str | None = None,
        fit_percentage: Decimal = Decimal("0"),
        input_values: list[InputValue] | tuple[InputValue, ...] = (),
    ) -> None:

        self.source_file_uf = source_file_uf
        self.source_file_data_base = source_file_data_base

        self.classification = classification
        self.group = group
        self.type_system = type_system
        self.methodology = methodology

        # FIT (fator de interferência do tráfego) do orçamento, em fração
        # (0.0193 = 1,93%). Vem do budget-engine e vale para todas as
        # composições da árvore; 0 quando o serviço não sofre interferência.
        self.fit_percentage = fit_percentage

        # Valores de insumo do orçamento (UC-13): valem no lugar do SICRO.
        self.input_values: dict[tuple[str, str | None], InputValue] = {
            (item.code, item.classification or None): item
            for item in input_values
        }
        # Códigos cujo valor do orçamento foi usado neste cálculo.
        self.applied_input_values: set[str] = set()

    def input_value(
        self,
        code: str,
        classification: str | None,
    ) -> InputValue | None:
        """Valor do orçamento para o insumo: o da classificação pedida,
        ou o que vale para qualquer classificação."""

        return (
            self.input_values.get((code, classification))
            or self.input_values.get((code, None))
        )

    def display(self, code: str, description: str) -> tuple[str, str]:
        """Código e descrição da linha: os do substituto (Cotações), se o
        orçamento trocou o insumo; senão, os da composição."""

        for (item_code, _), item in self.input_values.items():
            if item_code == code and item.substitute_code:
                return item.substitute_code, item.substitute_description or description
        return code, description

    def __repr__(
        self,
    ) -> str:

        return (
            "CalculationContext("
            f"source_file_uf='{self.source_file_uf}', "
            f"source_file_data_base={self.source_file_data_base}, "
            f"classification='{self.classification}', "
            f"group='{self.group}', "
            f"type_system='{self.type_system}', "
            f"methodology='{self.methodology}', "
            f"fit_percentage={self.fit_percentage}, "
            f"input_values={len(self.input_values)}"
            ")"
        )