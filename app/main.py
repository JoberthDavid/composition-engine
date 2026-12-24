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

# Medição de desempenho (app/perf_timing.py): mede as requisições que o
# manifold marca (X-Perf: 1) quando a medição está ligada no admin dele; as
# outras só passam. PERF_ENABLED=True força medir tudo. Para remover:
# apagar estas linhas e o arquivo.
from app.perf_timing import PerfTimingASGIMiddleware  # noqa: E402

app.add_middleware(PerfTimingASGIMiddleware)