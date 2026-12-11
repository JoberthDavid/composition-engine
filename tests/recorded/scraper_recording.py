"""
Gravação e reprodução das respostas do scraper para os testes de
tests/recorded.

Todas as consultas do composition-engine ao scraper passam por
``ManifoldApiClient._request`` (rotas ``/api/integrations/pricebook-engine/<op>/``
do gateway do manifold-api, que repassa o JSON do scraper sem alterá-lo).
Os testes substituem esse método:

- Reprodução (padrão): a resposta vem de ``tests/recorded/data``.
  Nenhuma rede é usada.
- Gravação: com ``SCRAPER_RECORD_URL`` definida (ex.:
  ``http://127.0.0.1:8003``), cada consulta é feita direto no scraper
  local, que deve estar com a base do SICRO importada, e a resposta é
  salva em ``tests/recorded/data``.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
from pathlib import Path
from typing import Any

import requests

from app.infrastructure.manifold_api_client import ManifoldApiError


DATA_DIR = Path(__file__).parent / "data"

GATEWAY_PREFIX = "api/integrations/pricebook-engine/"

# Rota do scraper para cada operação cadastrada no gateway do Manifold
# (ver manifold-api/configurar_composition_scraper.py). Os parâmetros
# têm os mesmos nomes nos dois lados.
SCRAPER_PATHS = {
    "buscar-composicoes": "/composicoes/",
    "buscar-atividades-composicao": "/compositions/activities/",
    "buscar-transportes-composicao": "/compositions/transports/",
    "buscar-valores-monetarios": "/valores-monetarios/",
}

RECORD_URL_ENV = "SCRAPER_RECORD_URL"


class MissingRecordingError(AssertionError):
    """A consulta feita pelo teste não tem gravação correspondente."""


def record_url() -> str | None:
    value = os.environ.get(RECORD_URL_ENV, "").strip()

    return value.rstrip("/") or None


def has_recordings() -> bool:
    return any(DATA_DIR.glob("*/*.json.gz"))


def _operation(path: str) -> str:
    normalized = path.strip("/")

    if not normalized.startswith(GATEWAY_PREFIX):
        raise MissingRecordingError(
            "Consulta fora das rotas do scraper no gateway: "
            f"{path!r}. Só rotas /{GATEWAY_PREFIX}<operação>/ "
            "podem ser gravadas."
        )

    operation = normalized[len(GATEWAY_PREFIX):].strip("/")

    if operation not in SCRAPER_PATHS:
        raise MissingRecordingError(
            f"Operação do scraper desconhecida: {operation!r}."
        )

    return operation


# Parâmetros que não entram na chave da gravação. As gravações vêm de um
# scraper com uma única UF por data-base (DF), em que o filtro de UF dos
# valores monetários não muda a resposta; sem isso, acrescentar o filtro
# invalidaria todas as gravações.
IGNORED_IN_KEY = frozenset({"source_file_uf"})

# Pelo mesmo motivo (uma só data-base gravada, 2023-01-01), a data-base
# da estrutura no cabeçalho das composições não muda a resposta.
IGNORED_IN_KEY_BY_OPERATION = {
    "buscar-composicoes": frozenset({"data_base"}),
}


def _normalize_params(
    params: dict[str, Any] | None,
    operation: str | None = None,
) -> dict[str, str]:
    ignored = IGNORED_IN_KEY | IGNORED_IN_KEY_BY_OPERATION.get(
        operation or "",
        frozenset(),
    )

    return {
        str(key): str(value)
        for key, value in sorted((params or {}).items())
        if value is not None and key not in ignored
    }


def _recording_path(
    *,
    method: str,
    operation: str,
    params: dict[str, str],
    body: Any,
) -> Path:
    key = json.dumps(
        {
            "method": method.upper(),
            "operation": operation,
            "params": params,
            "json": body,
        },
        sort_keys=True,
        ensure_ascii=False,
    )

    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:20]

    return DATA_DIR / operation / f"{digest}.json.gz"


def _write(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    data = json.dumps(
        payload,
        sort_keys=True,
        ensure_ascii=False,
        indent=1,
    ).encode("utf-8")

    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")

    # mtime=0: o mesmo conteúdo gera sempre os mesmos bytes.
    with gzip.GzipFile(temporary, "wb", mtime=0) as file:
        file.write(data)

    os.replace(temporary, path)


def _read(path: Path) -> dict[str, Any]:
    with gzip.open(path, "rb") as file:
        return json.loads(file.read().decode("utf-8"))


def _response_or_error(status: int, body: Any) -> Any:
    """Reproduz o tratamento de status do ManifoldApiClient."""

    if status in (401, 403):
        raise ManifoldApiError(
            "O Manifold API rejeitou a autenticação."
        )

    if status >= 400:
        raise ManifoldApiError(
            f"O Manifold API retornou HTTP {status}."
        )

    return body


def _fetch_from_scraper(
    *,
    base_url: str,
    method: str,
    operation: str,
    params: dict[str, str],
    body: Any,
) -> tuple[int, Any]:
    response = requests.request(
        method,
        f"{base_url}{SCRAPER_PATHS[operation]}",
        params=params,
        json=body,
        headers={"Accept": "application/json"},
        timeout=120,
    )

    payload = response.json() if response.content else None

    return response.status_code, payload


def fake_request(
    client,
    *,
    method: str,
    path: str,
    params: dict[str, Any] | None = None,
    json: dict[str, Any] | None = None,
) -> Any:
    """Substituto de ManifoldApiClient._request usado nos testes."""

    operation = _operation(path)
    normalized_params = _normalize_params(params, operation)

    recording = _recording_path(
        method=method,
        operation=operation,
        params=normalized_params,
        body=json,
    )

    base_url = record_url()

    if base_url:
        status, body = _fetch_from_scraper(
            base_url=base_url,
            method=method,
            operation=operation,
            params=normalized_params,
            body=json,
        )

        _write(
            recording,
            {
                "request": {
                    "method": method.upper(),
                    "operation": operation,
                    "params": normalized_params,
                    "json": json,
                },
                "status": status,
                "body": body,
            },
        )

        return _response_or_error(status, body)

    if not recording.exists():
        raise MissingRecordingError(
            "Não há gravação para a consulta "
            f"{method.upper()} {operation} {normalized_params}. "
            "Grave de novo com o scraper local rodando: "
            f"{RECORD_URL_ENV}=http://127.0.0.1:8003 "
            "pytest tests/recorded"
        )

    saved = _read(recording)

    return _response_or_error(saved["status"], saved["body"])
