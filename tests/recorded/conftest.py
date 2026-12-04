import pytest

from app.infrastructure.manifold_api_client import ManifoldApiClient
from tests.recorded import scraper_recording


@pytest.fixture(autouse=True)
def _scraper_gravado(monkeypatch):
    """
    Substitui as chamadas HTTP ao Manifold/scraper por respostas
    gravadas (ou grava, com SCRAPER_RECORD_URL definida).
    """
    if (
        not scraper_recording.record_url()
        and not scraper_recording.has_recordings()
    ):
        pytest.skip(
            "Sem gravações do scraper em tests/recorded/data. "
            "Grave com: SCRAPER_RECORD_URL=http://127.0.0.1:8003 "
            "pytest tests/recorded"
        )

    monkeypatch.setattr(
        ManifoldApiClient,
        "_request",
        scraper_recording.fake_request,
    )
