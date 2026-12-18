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

    Insumo próprio (UC-19): código que não existe no SICRO, com grupo e
    unidade informados; o valor é usado sem consultar o SICRO.
    """

    code: str
    value: Decimal
    classification: str | None = None
    # UC-19: insumo próprio (fora do SICRO). Vem completo do budget-engine
    # (grupo e unidade) e não é procurado no pricebook-engine.
    own: bool = False
    group: str | None = None
    unit: str | None = None
    # Cotações: insumo novo que substitui o do SICRO em todo o orçamento.
    # O valor vale no lugar do SICRO (como acima) e a linha mostra o
    # código e a descrição do substituto; quantidade e unidade continuam
    # as da composição.
    substitute_code: str | None = None
    substitute_description: str | None = None
