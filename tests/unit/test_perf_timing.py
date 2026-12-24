from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import perf_timing
from app.perf_timing import PerfTimingASGIMiddleware, parse_server_timing


def make_client():
    app = FastAPI()
    app.add_middleware(PerfTimingASGIMiddleware)

    @app.get("/x")
    def rota():
        # Rotas síncronas rodam numa thread: a medição tem de chegar lá.
        return {"medindo": perf_timing.current() is not None}

    return TestClient(app)


def test_marcada_devolve_server_timing_e_mede_rota_sincrona():
    response = make_client().get("/x", headers={"X-Perf": "1"})

    assert response.json() == {"medindo": True}
    values = parse_server_timing(response.headers["server-timing"])
    assert values["total"] >= 0
    assert values["deep-queries"] == 0


def test_sem_marca_so_passa():
    response = make_client().get("/x")

    assert response.json() == {"medindo": False}
    assert "server-timing" not in response.headers
