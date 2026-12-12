from dataclasses import dataclass
from decimal import Decimal


@dataclass
class TransportFactor:
    """
    Fator de utilização de um transporte por item transportado, no
    nível da composição raiz.

    `factor` é a massa transportada (t) por unidade da composição raiz:
    a soma de `input_quantity × quantidade acumulada` de cada ocorrência
    do transporte na árvore. Multiplicado pela quantidade do serviço e
    pela distância (km), dá o momento de transporte (t·km).

    O item transportado é um material (MA) ou o produto de uma atividade
    auxiliar (AX), como o material escavado em uma jazida.
    """

    item_code: str
    item_description: str
    item_unit: str
    item_group: str | None
    via: str
    transport_code: str
    transport_description: str
    transport_unit: str
    factor: Decimal
    occurrences: int = 0

    def add(self, mass: Decimal) -> None:
        self.factor += mass
        self.occurrences += 1
