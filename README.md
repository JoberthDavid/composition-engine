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

A porta 8001 é a que o manifold-api espera por padrão (o endereço da integração `composition-engine` no admin do manifold-api). A documentação interativa fica em `http://localhost:8001/docs`.

## Produção

O Railway constrói o `Dockerfile` (`railway.json`) e o uvicorn escuta na porta da variável `PORT`. O deploy só entra no ar depois que `GET /health` responde. Variáveis: as mesmas do `.env.example`, com os endereços públicos do manifold-api. Passo a passo da estrutura toda: `docs/deploy.md` do manifold-api.

## Testes e lint

```bash
pip install -r requirements-dev.txt
ruff check .
pytest
```

Os testes não precisam de rede nem de `.env`.

Os testes em `tests/recorded` exercitam o fluxo completo (árvore da composição 0919013, valores monetários, cálculo) com respostas reais do scraper gravadas em `tests/recorded/data`. Sem gravações, esses testes são pulados. Para gravar (ou regravar depois de mudar as consultas), suba o scraper local com a base do SICRO importada e rode:

```bash
SCRAPER_RECORD_URL=http://127.0.0.1:8003 pytest tests/recorded
```

Cada consulta que o composition-engine faria ao gateway do manifold-api é feita direto no scraper local e salva em `tests/recorded/data/<operação>/`. Faça commit desses arquivos. Se um teste passar a fazer uma consulta sem gravação, ele falha indicando o comando acima.

O CI (`.github/workflows/ci.yml`) roda lint e todos os testes a cada push na `main` e em cada pull request.

## Fatores de transporte

`GET /compositions/{codigo}/transports` (escopo `composition:explosion`, mesmos
parâmetros da explosão) resolve a árvore até as folhas e consolida os
transportes de todos os níveis (seção F do analítico: grupos LN, RP, PV e FO;
o tempo fixo TF já é uma composição da árvore e não entra).

Cada linha é um item transportado (material ou produto de auxiliar) × um
transporte, com `factor` em t por unidade da composição raiz:
soma de `input_quantity × quantidade acumulada` de cada ocorrência. Como cada
nível transporta só o que consome, nada é contado duas vezes.

Momento de transporte (t·km) = fator × quantidade do serviço × distância.

## Ferramentas de análise

`scripts/` reúne scripts manuais de depuração e análise de cálculo. Eles não fazem parte do serviço, não vão para a imagem Docker e consultam a API real. Rode da raiz do projeto, por exemplo:

```bash
PYTHONPATH=. python scripts/debug/debug_composition_0919013.py
```
