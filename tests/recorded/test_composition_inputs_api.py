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
    # O resto é arredondamento da marcha (linhas em 4 casas e custo das
    # filhas em 2 casas, multiplicados pela quantidade acumulada).
    assert body["fic_cost"] == "102.879363"
    assert Decimal(body["unit_cost"]) - total == Decimal(body["unallocated_cost"])
    rounding = Decimal(body["unallocated_cost"]) - Decimal(body["fic_cost"])
    assert abs(rounding) < Decimal("0.50")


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
        # As quantidades vêm com 6 casas; o custo, da quantidade sem arredondar.
        assert abs(expected - Decimal(item["total_cost"])) <= Decimal(item["total_cost"]) * Decimal("0.00001") + Decimal("0.000002")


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
    assert abs(increase - expected_increase) < Decimal("0.01")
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
