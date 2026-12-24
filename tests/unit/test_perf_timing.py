from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import perf_timing
from app.perf_timing import PerfTimingASGIMiddleware, parse_server_timing


def test_devolve_server_timing_e_mede_rota_sincrona():
    app = FastAPI()
    app.add_middleware(PerfTimingASGIMiddleware)

    @app.get("/x")
    def rota():
        # Rotas síncronas rodam numa thread: a medição tem de chegar lá.
        return {"medindo": perf_timing.current() is not None}

    response = TestClient(app).get("/x")

    assert response.json() == {"medindo": True}
    values = parse_server_timing(response.headers["server-timing"])
    assert values["total"] >= 0
    assert values["deep-queries"] == 0
