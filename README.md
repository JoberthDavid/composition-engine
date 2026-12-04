# Composition Engine

API FastAPI para resolução, explosão e cálculo de composições de custos de engenharia.

## Configuração

Crie um `.env` a partir do `.env.example`. As variáveis obrigatórias são:

- `MANIFOLD_API_BASE_URL`: endereço do manifold-api, por onde o serviço consulta os dados de composições e preços.
- `MANIFOLD_JWKS_URL`: endereço das chaves públicas usadas para validar os tokens JWT.
- Opcionais: `MANIFOLD_API_TOKEN`, `MANIFOLD_JWT_ISSUER` (padrão `manifold-api`) e `MANIFOLD_JWT_AUDIENCE` (padrão `composition-engine`).

## Execução

```bash
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8001 --reload
```

A porta 8001 é a que o manifold-api espera por padrão (`COMPOSITION_ENGINE_BASE_URL=http://localhost:8001`). A documentação interativa fica em `http://localhost:8001/docs`. Para produção, use o `Dockerfile`.

## Testes e lint

```bash
pip install -r requirements-dev.txt
ruff check .
pytest                 # testes unitários; não precisam de rede nem de .env
pytest -m integration  # testes de tests/integration; chamam o manifold-api real
```

Todo teste dentro de `tests/integration` recebe o marcador `integration` automaticamente e fica fora do `pytest` padrão.

O CI (`.github/workflows/ci.yml`) roda lint e testes unitários a cada push na `main` e em cada pull request. Os testes de integração rodam só sob demanda, pela aba Actions (Run workflow, marcando "Rodar também os testes de integração"). Para isso, cadastre no repositório as variáveis `MANIFOLD_API_BASE_URL` e `MANIFOLD_JWKS_URL` e o segredo `MANIFOLD_API_TOKEN`.
