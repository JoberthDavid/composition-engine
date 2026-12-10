"""
O resolver otimizado deve gastar uma única espera de rede por nível.

Em cada nível saem juntas três consultas: as composições, as atividades e
os transportes dos mesmos códigos. O cliente falso abaixo obriga isso com
uma barreira de três participantes: se uma consulta só sair depois da
outra terminar, a barreira estoura o tempo e o teste falha.
"""

import threading

from app.repositories.composition_repository import CompositionRepository
from app.repositories.optimized_composition_repository import (
    OptimizedCompositionRepository,
)
from app.services.composition_resolver import CompositionResolver


# A -> B, C ; B -> D ; C e D são folhas.
CHILDREN = {
    "A": ["B", "C"],
    "B": ["D"],
    "C": [],
    "D": [],
}


def _composition(code: str) -> dict:
    return {
        "id": code,
        "composition_group": "CO",
        "generic_item": code,
        "generic_description": f"Composição {code}",
        "unit": "un",
        "fic": "0",
        "production": "1",
        "activities": [
            {
                "id": f"{code}-{child}",
                "input_group": "AX",
                "generic_item": child,
                "generic_description": f"Composição {child}",
                "unit": "un",
                "input_quantity": "1",
            }
            for child in CHILDREN[code]
        ],
    }


class BarrierApiClient:
    """Cliente falso: cada chamada espera as outras duas do mesmo nível."""

    def __init__(self) -> None:
        self.barrier = threading.Barrier(3)
        self.calls: list[tuple[str, tuple[str, ...]]] = []
        self._lock = threading.Lock()

    def _round(self, name: str, codes: list[str]) -> None:
        with self._lock:
            self.calls.append((name, tuple(codes)))

        self.barrier.wait(timeout=5)

    def get_compositions_by_codes(self, codes):
        self._round("composicoes", codes)
        return [_composition(code) for code in codes]

    def get_composition_activities_by_codes(self, codes, data_base=None):
        self._round("atividades", codes)
        return [
            {"composition_code": code, "generic_item": child}
            for code in codes
            for child in CHILDREN[code]
        ]

    def get_composition_transports_by_codes(self, codes, data_base=None):
        self._round("transportes", codes)
        return []


def test_each_level_costs_a_single_network_round() -> None:
    api_client = BarrierApiClient()

    resolver = CompositionResolver(
        repository=CompositionRepository(api_client=api_client),
        optimized_repository=OptimizedCompositionRepository(
            api_client=api_client,
        ),
    )

    tree = resolver.resolve_tree_optimized("A")

    assert sorted(
        child.composition.code for child in tree.root.children
    ) == ["B", "C"]

    # Raiz, nível 1 e nível 2: três rodadas de três consultas.
    assert len(api_client.calls) == 9
    assert not api_client.barrier.broken
