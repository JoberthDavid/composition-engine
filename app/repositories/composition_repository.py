from typing import Callable

from app.domain.composition import Composition
from app.infrastructure import concurrency
from app.infrastructure.composition_api_client import CompositionApiClient


class CompositionRepository:
    """
    Repositório responsável pelo acesso às composições.

    Mantém um cache em memória durante a execução do processo
    para evitar consultas repetidas à API para o mesmo código.
    """

    """
    BATCH_SIZE é o limite de registros retornados pela API em uma única página.
    """

    BATCH_SIZE = 20

    def __init__(
        self,
        api_client: CompositionApiClient,
        composition_data_base: str | None = None,
        overrides: list[Composition] | tuple[Composition, ...] = (),
    ) -> None:
        self.api_client = api_client

        # Data-base da estrutura (analítico do mês) usada no cabeçalho.
        self.composition_data_base = composition_data_base

        # Estruturas próprias do orçamento (UC-13, passo 2): valem no
        # lugar das do SICRO e nunca são buscadas no pricebook.
        self.overrides: dict[str, Composition] = {
            str(composition.code): composition for composition in overrides
        }
        self.applied_overrides: set[str] = set()

        self._cache: dict[str, Composition] = dict(self.overrides)

    def get_by_code(
        self,
        code: str,
    ) -> Composition | None:
        """
        Retorna uma composição pelo código.

        Se a composição já estiver no cache, evita uma nova
        requisição à API.
        """
        normalized_code = str(code)

        if normalized_code in self._cache:
            self._mark(normalized_code)
            return self._cache[normalized_code]

        compositions = self._fetch([normalized_code])

        if not compositions:
            return None

        composition = Composition.from_api_data(
            compositions[0]
        )

        self._cache[normalized_code] = composition

        return composition

    def get_by_codes(
        self,
        codes: list[str],
    ) -> list[Composition]:
        """
        Retorna várias composições.

        O cache é consultado antes da API. Somente os códigos
        ainda não presentes no cache são consultados.

        Os códigos ausentes são enviados em lotes limitados por
        BATCH_SIZE para respeitar a paginação da API.
        """

        return self.prefetch_by_codes(codes)()

    def prefetch_by_codes(
        self,
        codes: list[str],
    ) -> Callable[[], list[Composition]]:
        """
        Dispara agora as consultas dos códigos ausentes do cache e
        devolve uma função que espera as respostas.

        Os lotes saem em paralelo. Enquanto eles estão em andamento,
        quem chamou pode disparar outras consultas (por exemplo, a
        estrutura dos mesmos códigos) e só depois chamar a função
        devolvida. O cache é atualizado na thread que espera.
        """

        normalized_codes = list(
            dict.fromkeys(
                str(code)
                for code in codes
            )
        )

        missing_codes = [
            code
            for code in normalized_codes
            if code not in self._cache
        ]

        futures = [
            concurrency.submit(
                self._fetch,
                batch,
            )
            for batch in self._build_batches(
                missing_codes,
            )
        ]

        def collect() -> list[Composition]:
            for future in futures:
                for composition_data in future.result():
                    composition = Composition.from_api_data(
                        composition_data
                    )

                    self._cache[
                        str(composition.code)
                    ] = composition

            for code in normalized_codes:
                self._mark(code)

            return [
                self._cache[code]
                for code in normalized_codes
                if code in self._cache
            ]

        return collect

    def _mark(self, code: str) -> None:
        if code in self.overrides:
            self.applied_overrides.add(code)

    def _fetch(
        self,
        codes: list[str],
    ) -> list[dict]:
        if self.composition_data_base:
            return self.api_client.get_compositions_by_codes(
                codes,
                data_base=self.composition_data_base,
            )

        return self.api_client.get_compositions_by_codes(codes)

    def _build_batches(
        self,
        codes: list[str],
    ) -> list[list[str]]:
        """
        Divide os códigos em lotes compatíveis com o limite
        de registros da API.
        """
        return [
            codes[index:index + self.BATCH_SIZE]
            for index in range(
                0,
                len(codes),
                self.BATCH_SIZE,
            )
        ]

    def clear_cache(self) -> None:
        """
        Limpa o cache de composições (as estruturas do orçamento ficam).
        """
        self._cache.clear()
        self._cache.update(self.overrides)

    @property
    def cache_size(self) -> int:
        """
        Retorna a quantidade de composições armazenadas no cache.
        """
        return len(self._cache)