from typing import Callable

from app.infrastructure import concurrency
from app.infrastructure.composition_api_client import CompositionApiClient


class OptimizedCompositionRepository:
    """
    Repositório otimizado para descoberta da estrutura
    das composições.

    A data-base utilizada neste repositório é exclusivamente
    a data-base da estrutura das composições.
    """


    def __init__(
        self,
        api_client: CompositionApiClient,
        composition_data_base: str | None = None,
    ) -> None:
        self.api_client = api_client

        self.composition_data_base = (
            composition_data_base
        )

    def get_child_codes_by_composition_codes(
        self,
        composition_codes: list[str],
    ) -> dict[str, list[str]]:
        """
        Obtém os códigos dos filhos diretos de várias composições.

        As relações estruturais podem estar presentes tanto nas
        atividades quanto nos transportes do tipo TF (tempo fixo).

        Os transportes LN, RP, PV e FR não participam desta
        descoberta estrutural e serão tratados separadamente.
        """
        return self.prefetch_child_codes(
            composition_codes
        )()

    def prefetch_child_codes(
        self,
        composition_codes: list[str],
    ) -> Callable[[], dict[str, list[str]]]:
        """
        Dispara agora as consultas de atividades e transportes e
        devolve uma função que espera as respostas e monta o mesmo
        resultado de get_child_codes_by_composition_codes().
        """
        normalized_codes = list(
            dict.fromkeys(
                str(code)
                for code in composition_codes
                if str(code)
            )
        )

        if not normalized_codes:
            return lambda: {}

        # As duas consultas são independentes e saem em paralelo.
        activities_future = concurrency.submit(
            self.api_client.get_composition_activities_by_codes,
            normalized_codes,
            data_base=self.composition_data_base,
        )

        transports_future = concurrency.submit(
            self.api_client.get_composition_transports_by_codes,
            normalized_codes,
            data_base=self.composition_data_base,
        )

        def collect() -> dict[str, list[str]]:
            return self._build_children(
                activities=activities_future.result(),
                transports=transports_future.result(),
            )

        return collect

    @staticmethod
    def _build_children(
        *,
        activities: list[dict],
        transports: list[dict],
    ) -> dict[str, list[str]]:
        children_by_composition: dict[str, list[str]] = {}

        for activity in activities:
            composition_code = str(
                activity["composition_code"]
            )
            child_code = str(
                activity["generic_item"]
            )

            children = children_by_composition.setdefault(
                composition_code,
                [],
            )

            if child_code not in children:
                children.append(child_code)

        for transport in transports:
            if str(transport["input_group"]) != "TF":
                continue

            composition_code = str(
                transport["composition_code"]
            )
            child_code = str(
                transport["generic_item"]
            )

            children = children_by_composition.setdefault(
                composition_code,
                [],
            )

            if child_code not in children:
                children.append(child_code)

        return children_by_composition