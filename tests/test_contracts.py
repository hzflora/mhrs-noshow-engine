"""Grup 2/5/6 mock tüketicileri; gerçek ekip entegrasyonu tamamlandı iddiası yok."""

from copy import deepcopy

import pytest
from contract_support import Contract, group5_consume, group6_risk, group6_simulation
from fastapi.testclient import TestClient
from jsonschema import ValidationError
from test_api import api_setup as api_setup
from test_api import client as client
from test_api import recommendation

pytestmark = pytest.mark.contract
PATH = "/api/v1/scheduling/recommendations"


@pytest.fixture(scope="module")
def contract() -> Contract:
    return Contract()


def checked(client: TestClient, contract: Contract, body: dict, status: int) -> dict:
    response = client.post(PATH, json=body)
    assert response.status_code == status
    contract.response(PATH, "post", status, response.json())
    return response.json()


@pytest.mark.parametrize(
    "branch,status", [(1, 200), (0, 422), (-1, 422), ("1", 422), (999, 404), (2, 409)]
)
def test_group2_routing_branch_contract(
    client: TestClient, contract: Contract, branch: object, status: int
) -> None:
    body = recommendation(branch_id=branch)
    if status == 200:
        contract.request(PATH, body)
    result = checked(client, contract, body, status)
    assert "proposals" in result if status == 200 else bool(result["error"]["code"])


def batch(order: tuple[int, ...] = (1, 2)) -> dict:
    body = recommendation()
    del body["patient_id"]
    body["candidates"] = [
        {
            "request_id": f"G5_{patient}",
            "patient_id": patient,
            "allowed_window": {
                "start": "2026-11-06T10:45:00+03:00",
                "end": "2026-11-06T11:00:00+03:00",
            },
        }
        for patient in order
    ]
    return body


@pytest.mark.parametrize("order", [(1, 2), (2, 1)])
def test_group5_order_is_external_priority(
    client: TestClient, contract: Contract, order: tuple[int, ...]
) -> None:
    body = batch(order)
    contract.request(PATH, body)
    result = checked(client, contract, body, 200)
    group5_consume(body, result)
    assert result["proposals"][0]["request_id"] == f"G5_{order[0]}"
    assert result["unassigned_request_ids"] == [f"G5_{order[1]}"]
    assert result["proposals"][0]["provenance"]["source"] == "bilinmiyor"


@pytest.mark.parametrize("field", ["request_id", "patient_id"])
def test_group5_duplicate_rejected(
    client: TestClient, contract: Contract, field: str
) -> None:
    body = batch()
    body["candidates"][1][field] = body["candidates"][0][field]
    checked(client, contract, body, 422)


@pytest.mark.parametrize("start,end", [("09:30", "09:15"), ("09:15", "09:15")])
def test_group5_invalid_window(
    client: TestClient, contract: Contract, start: str, end: str
) -> None:
    body = batch()
    body["candidates"][0]["allowed_window"] = {
        "start": f"2026-11-06T{start}:00+03:00",
        "end": f"2026-11-06T{end}:00+03:00",
    }
    checked(client, contract, body, 422)


@pytest.mark.parametrize(
    "patient,start,end", [(1, "14:00", "14:15"), (2, "10:00", "10:30")]
)
def test_group5_doctor_patient_conflicts(
    client: TestClient, contract: Contract, patient: int, start: str, end: str
) -> None:
    body = batch((patient,))
    body["candidates"][0]["allowed_window"] = {
        "start": f"2026-11-06T{start}:00+03:00",
        "end": f"2026-11-06T{end}:00+03:00",
    }
    result = checked(client, contract, body, 200)
    group5_consume(body, result)
    assert not result["proposals"] and result["unassigned_request_ids"]


@pytest.mark.parametrize("appointment", [1, 2, 6])
def test_group6_risk_null_zero_known(
    client: TestClient, contract: Contract, appointment: int
) -> None:
    response = client.get(f"/api/v1/appointments/{appointment}/risk")
    assert response.status_code == 200
    contract.response(
        "/api/v1/appointments/{appointment_id}/risk", "get", 200, response.json()
    )
    group6_risk(response.json())


def test_group6_schedule_and_units(client: TestClient, contract: Contract) -> None:
    response = client.get("/api/v1/doctors/1/schedule?date=2026-11-06")
    value = response.json()
    contract.response("/api/v1/doctors/{doctor_id}/schedule", "get", 200, value)
    capacity = value["capacity"]
    assert (
        capacity["computed_slots"]
        == capacity["occupied_slots"] + capacity["free_slots"]
    )
    assert capacity["scheduled_occupancy"] == pytest.approx(
        capacity["active_bookings"] / capacity["computed_slots"]
    )
    assert value["provenance"]["data_source"] == "sqlite_sentetik"
    sim_path = "/api/v1/simulations/compare"
    body = {"scenario_id": "independent-day-v1", "seed": 42, "repeats": 5}
    contract.request(sim_path, body)
    simulation = client.post(sim_path, json=body)
    contract.response(sim_path, "post", 200, simulation.json())
    group6_simulation(simulation.json())


def test_contract_rejects_broken_mock_provider(
    client: TestClient, contract: Contract
) -> None:
    value = client.get("/api/v1/appointments/1/risk").json()
    broken = deepcopy(value)
    broken["probability"] = 1.1
    with pytest.raises(ValidationError):
        contract.response(
            "/api/v1/appointments/{appointment_id}/risk", "get", 200, broken
        )
    broken = deepcopy(value)
    del broken["provenance"]
    with pytest.raises(ValidationError):
        contract.response(
            "/api/v1/appointments/{appointment_id}/risk", "get", 200, broken
        )
    value["prediction_time"] = "2030-01-01T09:00:00"
    with pytest.raises(ValidationError):
        contract.response(
            "/api/v1/appointments/{appointment_id}/risk", "get", 200, value
        )
