from decimal import Decimal

from app.infrastructure.composition_api_client import CompositionApiClient
from app.repositories.composition_repository import CompositionRepository
from app.services.composition_resolver import CompositionResolver
from app.services.transport_aggregator import TransportAggregator


def _factors(code):
    resolver = CompositionResolver(
        repository=CompositionRepository(api_client=CompositionApiClient()),
    )
    tree = resolver.resolve_tree(code)
    return {
        (f.item_code, f.via): f
        for f in TransportAggregator().aggregate(tree)
    }


def test_usina_0919013_consolida_os_transportes_das_auxiliares():
    """
    A areia da montagem da usina aparece em 13 composições da árvore;
    o fator é a soma delas, igual nos três tipos de via.
    """
    factors = _factors("0919013")

    areia = {via: factors[("M0082", via)] for via in ("LN", "RP", "PV")}

    assert {f.occurrences for f in areia.values()} == {13}
    assert len({f.factor for f in areia.values()}) == 1
    assert areia["PV"].factor.quantize(Decimal("0.000001")) == Decimal("97.307622")
    assert areia["PV"].transport_code == "5914389"
    assert areia["PV"].item_group == "MA"


def test_tapa_buraco_4915757_tem_so_transportes_da_raiz():
    factors = _factors("4915757")

    assert set(factors) == {("M3507", "LN"), ("M3507", "RP"), ("M3507", "PV")}
    assert {f.factor for f in factors.values()} == {Decimal("2.40000")}
