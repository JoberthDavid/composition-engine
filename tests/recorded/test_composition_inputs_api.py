from decimal import Decimal

from fastapi.testclient import TestClient

from app.main import app

PARAMS = {
    "source_file_uf": "DF",
    "methodology": "SC",
    "type_system": "ON",
    "monetary_base_date": "2023-01-01",
    "reference_base_date": "2023-01-01",
}


def _inputs(jwt_headers):
    client = TestClient(app)
    response = client.post(
        "/compositions/0919013/inputs",
        headers=jwt_headers(["composition:calculate"]),
        params=PARAMS,
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_insumos_valorizados_somam_o_custo_unitario(jwt_headers) -> None:
    body = _inputs(jwt_headers)

    assert body["composition_id"] == "0919013"
    assert body["unit_cost"] == "124841.98"

    total = sum(Decimal(item["total_cost"]) for item in body["inputs"])
    assert Decimal(body["inputs_cost"]) == total

    # A raiz não tem FIC, mas a filha 4805751 tem (1,1111 por unidade dela).
    assert abs(Decimal(body["fic_cost"]) - Decimal("102.879363")) <= Decimal("0.000002")
    assert Decimal(body["unit_cost"]) - total == Decimal(body["unallocated_cost"])
    # Curvas ABC: os arredondamentos da marcha (linhas em 4 casas e custo
    # das filhas em 2 casas) ficam nos insumos de cada nível; o não alocado
    # é só o FIC (e o FIT).
    assert Decimal(body["unallocated_cost"]) == Decimal(body["fic_cost"]) + Decimal(body["fit_cost"])


def test_insumos_trazem_grupo_preco_e_ordem_por_custo(jwt_headers) -> None:
    inputs = _inputs(jwt_headers)["inputs"]

    assert {item["group"] for item in inputs} <= {"EQ", "MO", "MA"}
    costs = [Decimal(item["total_cost"]) for item in inputs]
    assert costs == sorted(costs, reverse=True)

    for item in inputs:
        if item["group"] == "EQ":
            assert item["unit_price"] is None
            expected = (
                Decimal(item["productive_quantity"]) * Decimal(item["productive_price"])
                + Decimal(item["unproductive_quantity"]) * Decimal(item["unproductive_price"])
            )
        else:
            assert item["productive_price"] is None
            expected = Decimal(item["quantity"]) * Decimal(item["unit_price"])
        # O custo leva a parte do insumo nos arredondamentos da marcha: perto
        # de quantidade × preço, mas não igual. Numa filha de custo baixo, as
        # 2 casas pesam mais (aqui, cerca de 1,1% nos insumos de uma delas).
        assert abs(expected - Decimal(item["total_cost"])) <= Decimal(item["total_cost"]) * Decimal("0.02") + Decimal("0.0001")


def test_insumos_exigem_o_escopo_de_calculo(jwt_headers) -> None:
    client = TestClient(app)
    response = client.post(
        "/compositions/0919013/inputs",
        headers=jwt_headers(["composition:explosion"]),
        params=PARAMS,
    )
    assert response.status_code == 403


def test_valor_do_orcamento_substitui_o_sicro_em_toda_a_arvore(jwt_headers) -> None:
    """UC-13, passo 1: o material com valor do orçamento muda o custo."""

    sicro = _inputs(jwt_headers)
    material = next(item for item in sicro["inputs"] if item["group"] == "MA")
    budget_price = Decimal(material["unit_price"]) * 2

    client = TestClient(app)
    response = client.post(
        "/compositions/0919013/inputs",
        headers=jwt_headers(["composition:calculate"]),
        params=PARAMS,
        json={"input_values": [{"code": material["code"], "value": str(budget_price)}]},
    )
    assert response.status_code == 200, response.text
    body = response.json()

    changed = next(item for item in body["inputs"] if item["code"] == material["code"])
    assert Decimal(changed["unit_price"]) == budget_price
    assert body["input_values_applied"] == [material["code"]]
    expected_increase = Decimal(material["total_cost"])
    increase = Decimal(body["inputs_cost"]) - Decimal(sicro["inputs_cost"])
    # Com os arredondamentos da marcha nos insumos, o aumento é exatamente o
    # do custo unitário oficial (o FIC não muda com o material), perto do
    # custo do material, dentro dos arredondamentos.
    official_increase = Decimal(body["unit_cost"]) - Decimal(sicro["unit_cost"])
    fic_increase = Decimal(body["fic_cost"]) - Decimal(sicro["fic_cost"])
    assert increase == official_increase - fic_increase
    assert abs(increase - expected_increase) < Decimal("2.00")
    assert Decimal(body["unit_cost"]) > Decimal(sicro["unit_cost"])

    calculated = client.post(
        "/compositions/0919013/calculate",
        headers=jwt_headers(["composition:calculate"]),
        params=PARAMS,
        json={"input_values": [{"code": material["code"], "value": str(budget_price)}]},
    ).json()
    assert calculated["unit_cost"] == body["unit_cost"]
    assert calculated["input_values_applied"] == [material["code"]]


def test_valor_do_orcamento_invalido_e_recusado(jwt_headers) -> None:
    client = TestClient(app)
    response = client.post(
        "/compositions/0919013/calculate",
        headers=jwt_headers(["composition:calculate"]),
        params=PARAMS,
        json={"input_values": [{"code": "M1335", "value": "-1"}]},
    )
    assert response.status_code == 422


def _root_structure() -> dict:
    """Estrutura SICRO da 0919013 (a mesma consulta gravada do cálculo)."""
    from app.infrastructure.composition_api_client import CompositionApiClient

    [data] = CompositionApiClient().get_compositions_by_codes(["0919013"], data_base="2023-01-01")
    return data


def test_estrutura_do_orcamento_substitui_a_do_sicro(jwt_headers) -> None:
    client = TestClient(app)
    original = _inputs(jwt_headers)
    structure = _root_structure()
    material = next(
        item for key in ("materials", "workmen", "equipments") for item in structure.get(key, [])
    )
    material["input_quantity"] = str(Decimal(str(material["input_quantity"])) * 2)

    response = client.post(
        "/compositions/0919013/inputs",
        headers=jwt_headers(["composition:calculate"]),
        params=PARAMS,
        json={"compositions": [structure]},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["compositions_applied"] == ["0919013"]
    assert Decimal(body["unit_cost"]) > Decimal(original["unit_cost"])
    quantity = {item["code"]: Decimal(item["quantity"]) for item in body["inputs"]}
    before = {item["code"]: Decimal(item["quantity"]) for item in original["inputs"]}
    assert quantity[material["generic_item"]] > before[material["generic_item"]]

    calculated = client.post(
        "/compositions/0919013/calculate",
        headers=jwt_headers(["composition:calculate"]),
        params=PARAMS,
        json={"compositions": [structure]},
    ).json()
    assert calculated["unit_cost"] == body["unit_cost"]
    assert calculated["compositions_applied"] == ["0919013"]


def test_estrutura_do_orcamento_invalida_e_recusada(jwt_headers) -> None:
    client = TestClient(app)
    structure = _root_structure()
    structure["production"] = "0"
    response = client.post(
        "/compositions/0919013/calculate",
        headers=jwt_headers(["composition:calculate"]),
        params=PARAMS,
        json={"compositions": [structure]},
    )
    assert response.status_code == 422


def test_insumo_substituido_recebe_o_custo_no_codigo_da_composicao(jwt_headers) -> None:
    """Insumo trocado (Cotações): as linhas do cálculo vêm com o código do
    substituto, mas o custo fica no insumo da composição, não em zero."""

    sicro = _inputs(jwt_headers)
    material = next(item for item in sicro["inputs"] if item["group"] == "MA")
    client = TestClient(app)
    response = client.post(
        "/compositions/0919013/inputs",
        headers=jwt_headers(["composition:calculate"]),
        params=PARAMS,
        json={"input_values": [{
            "code": material["code"], "value": "1.00",
            "substitute_code": "COT-1", "substitute_description": "Cotado",
        }]},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    changed = next(item for item in body["inputs"] if item["code"] == material["code"])
    expected = Decimal(changed["quantity"]) * Decimal(changed["unit_price"])
    assert Decimal(changed["total_cost"]) > 0
    assert abs(Decimal(changed["total_cost"]) - expected) <= expected * Decimal("0.02") + Decimal("0.0001")
