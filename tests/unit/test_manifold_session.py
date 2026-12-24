from app.infrastructure.manifold_api_client import _SESSION


def test_sessao_sem_cookies_e_com_https_no_proxy():
    assert _SESSION.headers["X-Forwarded-Proto"] == "https"
    assert _SESSION.cookies._policy.allowed_domains() == ()
