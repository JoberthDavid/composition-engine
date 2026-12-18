from fastapi.testclient import TestClient

from app.main import app


def test_calculate_composition_0919013(jwt_headers) -> None:
    client = TestClient(app)

    response = client.post(
        "/compositions/0919013/calculate",
        headers=jwt_headers(["composition:calculate"]),
        params={
            "source_file_uf": "DF",
            "methodology": "SC",
            "type_system": "ON",
            "monetary_base_date": "2023-01-01",
            "reference_base_date": "2023-01-01",
        },
    )

    assert response.status_code == 200

    assert response.json() == {
        "composition_id": "0919013",
        "reference_base_date": "2023-01-01",
        "unit_cost": "124841.98",
        # 16746.9610 + 108095.0177 = 124841.9787 -> 124841.98
        "costs": {
            "production": "0.01948",
            "equipment_hourly_cost": "171.9898",
            "labor_hourly_cost": "154.2410",
            "execution_hourly_cost": "326.2308",
            "execution_unit_cost": "16746.9610",
            "fic_percentage": "0.00000",
            "fic_cost": "0.0000",
            "fit_percentage": "0",
            "fit_cost": "0.0000",
            "operational_unit_cost": "16746.9610",
            "operational_total": "326.2308",
            "materials_cost": "0",
            "auxiliary_cost": "108095.0177",
            "fixed_time_cost": "0",
        },
        "input_values_applied": [],
        "compositions_applied": [],
    }