from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.exceptions import value_error_handler
from app.api.router import router
from app.api.security import warm_up_jwks_in_background


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Chaves do Manifold carregadas ao iniciar, e não no meio da primeira
    # cadeia de chamadas (app/api/security.py).
    warm_up_jwks_in_background()
    yield


app = FastAPI(
    title="Composition Engine",
    version="1.0.0",
    description=(
        "API para resolução, explosão e cálculo de "
        "composições de custos de engenharia."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)

app.add_exception_handler(
    ValueError,
    value_error_handler,
)

app.include_router(router)

# Medição de desempenho (app/perf_timing.py): PERF_ENABLED=True liga.
# Devolve Python e chamadas de saída no cabeçalho Server-Timing, que o
# manifold guarda. Para remover: apagar estas linhas e o arquivo.
from app.perf_timing import ENABLED as PERF_ENABLED, PerfTimingASGIMiddleware  # noqa: E402

if PERF_ENABLED:
    app.add_middleware(PerfTimingASGIMiddleware)