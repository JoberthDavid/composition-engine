"""Cache do JWKS: prazo longo, chave nova, falha do Manifold e busca ao iniciar."""

import pytest

from app.api import security
from app.api.security import JwksCache, JwtAuthenticationError


def jwk(kid):
    return {"kty": "OKP", "crv": "Ed25519", "alg": "EdDSA", "kid": kid, "x": "AAAA"}


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def manifold(monkeypatch):
    """O JWKS publicado (lista de kids) e as buscas feitas."""
    state = {"kids": ["k1"], "calls": 0, "down": False}

    def load():
        state["calls"] += 1
        if state["down"]:
            raise JwtAuthenticationError("Não foi possível consultar o JWKS do Manifold.")
        return {"keys": [jwk(kid) for kid in state["kids"]]}

    monkeypatch.setattr(security, "_load_jwks", load)
    return state


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def cache(clock):
    return JwksCache(clock=clock)


def test_keys_are_kept_for_24_hours(manifold, cache, clock):
    cache.get_key("k1")
    clock.now += 23 * 3600
    cache.get_key("k1")
    assert manifold["calls"] == 1

    clock.now += 2 * 3600
    cache.get_key("k1")
    assert manifold["calls"] == 2


def test_new_key_on_the_manifold_is_fetched_on_first_use(manifold, cache):
    assert cache.get_key("k1")["kid"] == "k1"
    manifold["kids"] = ["k1", "k2"]

    assert cache.get_key("k2")["kid"] == "k2"
    assert manifold["calls"] == 2


def test_unknown_kids_do_not_turn_into_a_fetch_per_request(manifold, cache, clock):
    cache.get_key("k1")
    clock.now += 60
    for kid in ("x1", "x2", "x3"):
        assert cache.get_key(kid) is None
    assert manifold["calls"] == 2

    clock.now += cache.REFRESH_MIN_INTERVAL_SECONDS
    assert cache.get_key("x4") is None
    assert manifold["calls"] == 3


def test_manifold_down_keeps_the_cached_keys(manifold, cache, clock):
    cache.get_key("k1")
    manifold["down"] = True
    clock.now += cache.CACHE_TTL_SECONDS + 1

    assert cache.get_key("k1")["kid"] == "k1"
    assert manifold["calls"] == 2

    cache.get_key("k1")
    assert manifold["calls"] == 2
    clock.now += cache.RETRY_SECONDS
    manifold["down"] = False
    cache.get_key("k1")
    assert manifold["calls"] == 3


def test_manifold_down_without_keys_is_an_error(manifold, cache):
    manifold["down"] = True
    with pytest.raises(JwtAuthenticationError):
        cache.get_key("k1")


def test_expired_keys_are_served_while_another_thread_fetches(manifold, cache, clock):
    cache.get_key("k1")
    clock.now += cache.CACHE_TTL_SECONDS + 1
    cache._lock.acquire()
    try:
        assert cache.get_key("k1")["kid"] == "k1"
    finally:
        cache._lock.release()
    assert manifold["calls"] == 1


def test_warm_up_never_raises(manifold, cache):
    cache.warm_up()
    assert manifold["calls"] == 1

    other = JwksCache()
    manifold["down"] = True
    other.warm_up()
    assert manifold["calls"] == 2
