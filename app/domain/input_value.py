from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class InputValue:
    """
    Valor de insumo definido no orçamento (UC-13, passo 1).

    Vale no lugar do valor monetário do SICRO para o mesmo código, em
    todas as composições da árvore. Para equipamento, a classificação
    (PR = produtivo, IM = improdutivo) diz qual dos dois valores muda;
    sem classificação, vale para qualquer uma (material e mão de obra).
    """

    code: str
    value: Decimal
    classification: str | None = None
