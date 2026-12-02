"""Gerçek TCP/HTTP, gerçek kayıtlı model; diğer grupların uygulamaları değildir."""

import hashlib
import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from contract_support import ROOT, group5_consume, group6_risk, group6_simulation
from http_support import LocalServer

from mhrs_noshow.data.repository import connect
from mhrs_noshow.demo.fixture import create_fixture

pytestmark = pytest.mark.http
REC = "/api/v1/scheduling/recommendations"
RISK = "/api/v1/appointments/{appointment_id}/risk"
SCHEDULE = "/api/v1/doctors/{doctor_id}/schedule"


@pytest.fixture(scope="module")
def servers(tmp_path_factory: pytest.TempPathFactory):
    directory = tmp_path_factory.mktemp("release-http")
    source, model = ROOT / "data/mhrs.db", ROOT / "models/noshow.joblib"
    assert source.is_file() and model.is_file(), (
        "Önce bootstrap, eğitim ve demo hazırlığı gerekli."
    )
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    independent = directory / "independent.db"
    create_fixture(independent)
    with LocalServer(directory / "source", source, model, demo=True) as reference:
        with LocalServer(directory / "known", independent, model) as known:
            yield reference, known
    after = hashlib.sha256(source.read_bytes()).hexdigest()
    assert before == after
    output = ROOT / "tmp/release/http-observations.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(
            {
                "transport": "real_http_loopback",
                "model_mocked": False,
                "source_database_sha256_before": before,
                "source_database_sha256_after": after,
                "source_database_unchanged": before == after,
                "servers_stopped": reference.process.poll() is not None
                and known.process.poll() is not None,
                "reference": reference.records,
                "independent_fixture": known.records,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def fixture_request(**changes: object) -> dict:
    return {
        "patient_id": 9002,
        "doctor_id": 901,
        "branch_id": 1,
        "date": "2030-01-07",
        "decision_time": "2030-01-06T09:00:00+03:00",
        **changes,
    }


def test_real_health_info_unknown_and_demo(
    servers: tuple[LocalServer, LocalServer],
) -> None:
    source, known = servers
    health = source.call("GET", "/health")
    assert health["model_loaded"] and health["database_ready"]
    info = source.call("GET", "/api/v1/model/info")
    assert info["prediction_horizon_hours"] == 24
    demo = source.call("GET", "/api/v1/demo/e2e")
    assert demo["demo_only"] and demo["requires_human_approval"]
    unknown = demo["reference_unknown_risk"]
    result = source.call(
        "GET",
        f"/api/v1/appointments/{unknown['appointment_id']}/risk",
        schema_path=RISK,
    )
    group6_risk(result)
    assert result == unknown and result["probability"] is None
    prediction = demo["independent_model_flow"]["prediction"]
    group6_risk(prediction)
    assert prediction["provenance"]["data_source"] == "bagimsiz_fixture"
    actual = known.call("GET", "/api/v1/appointments/9001/risk", schema_path=RISK)
    group6_risk(actual)
    assert actual["probability"] == prediction["probability"]
    assert actual["model_version"] == info["model_version"]
    assert datetime.fromisoformat(actual["prediction_time"]) + timedelta(
        hours=24
    ) == datetime.fromisoformat("2030-01-07T09:00:00+03:00")
    assert source.call("GET", "/api/v1/demo/e2e") == demo


def test_real_calendar_and_alternatives(
    servers: tuple[LocalServer, LocalServer],
) -> None:
    source, known = servers
    value = known.call(
        "GET", "/api/v1/doctors/901/schedule?date=2030-01-07", schema_path=SCHEDULE
    )
    assert value["capacity"]["computed_slots"] == 28
    assert value["capacity"]["free_slots"] == 25
    assert value["provenance"]["data_source"] == "sqlite_sentetik"
    response = known.call("POST", REC, fixture_request())
    assert response["mode"] == "alternatives" and response["proposals"]
    assert all(
        p["kind"] == "NORMAL" and not p["automatically_approved"]
        for p in response["proposals"]
    )
    assert response["provenance"]["source"] == "bilinmiyor"
    calendar = source.call("GET", "/api/v1/demo/e2e")["reference_calendar"]
    assert (
        source.call(
            "GET",
            f"/api/v1/doctors/{calendar['doctor_id']}/schedule?date={calendar['date']}",
            schema_path=SCHEDULE,
        )
        == calendar
    )


@pytest.mark.parametrize("order", [(9002, 9004), (9004, 9002)])
def test_real_batch_priority(
    servers: tuple[LocalServer, LocalServer], order: tuple[int, int]
) -> None:
    _, known = servers
    body = fixture_request()
    del body["patient_id"]
    body["candidates"] = [
        {
            "patient_id": patient,
            "request_id": f"G5_{patient}",
            "allowed_window": {
                "start": "2030-01-07T08:30:00+03:00",
                "end": "2030-01-07T08:45:00+03:00",
            },
        }
        for patient in order
    ]
    result = known.call("POST", REC, body)
    group5_consume(body, result)
    assert [p["request_id"] for p in result["proposals"]] == [f"G5_{order[0]}"]
    assert result["unassigned_request_ids"] == [f"G5_{order[1]}"]


@pytest.mark.parametrize("patient,start", [(9002, "09:00"), (9001, "09:15")])
def test_real_conflicts(
    servers: tuple[LocalServer, LocalServer], patient: int, start: str
) -> None:
    _, known = servers
    begin = datetime.fromisoformat(f"2030-01-07T{start}:00+03:00")
    result = known.call(
        "POST",
        REC,
        fixture_request(
            patient_id=patient,
            allowed_window={
                "start": begin.isoformat(),
                "end": (begin + timedelta(minutes=15)).isoformat(),
            },
        ),
    )
    assert not result["proposals"] and result["unassigned_request_ids"]


def test_real_abc_metrics(servers: tuple[LocalServer, LocalServer]) -> None:
    source, _ = servers
    body = {"scenario_id": "independent-day-v1", "seed": 42, "repeats": 10}
    result = source.call("POST", "/api/v1/simulations/compare", body)
    group6_simulation(result)
    assert source.call("POST", "/api/v1/simulations/compare", body) == result


def test_real_group2_branch_mismatch(servers: tuple[LocalServer, LocalServer]) -> None:
    source, _ = servers
    body = json.loads(
        (ROOT / "integration/examples/recommendation.request.json").read_text(
            encoding="utf-8"
        )
    )
    body["branch_id"] = 1
    error = source.call("POST", REC, body, status=409)
    assert error["error"]["code"] == "BRANCH_MISMATCH"


@pytest.mark.parametrize("field", ["request_id", "patient_id"])
def test_real_duplicate_batch_rejected(
    servers: tuple[LocalServer, LocalServer], field: str
) -> None:
    body = fixture_request()
    del body["patient_id"]
    body["candidates"] = [
        {"request_id": "A", "patient_id": 9002},
        {"request_id": "B", "patient_id": 9004},
    ]
    body["candidates"][1][field] = body["candidates"][0][field]
    servers[1].call("POST", REC, body, status=422)


@pytest.mark.parametrize(
    "path,schema,status",
    [
        ("/api/v1/appointments/2147483647/risk", RISK, 404),
        ("/api/v1/appointments/-1/risk", RISK, 422),
        ("/api/v1/doctors/901/schedule?date=2029-01-01", SCHEDULE, 400),
    ],
)
def test_real_negative_gets(
    servers: tuple[LocalServer, LocalServer], path: str, schema: str, status: int
) -> None:
    servers[1].call("GET", path, status=status, schema_path=schema)


@pytest.mark.parametrize(
    "changes,status",
    [
        ({"branch_id": 0}, 422),
        ({"branch_id": 999999}, 404),
        ({"decision_time": "2030-01-06T09:00:00"}, 422),
        ({"decision_time": "2030-01-06T10:00:00+03:00"}, 409),
        (
            {
                "allowed_window": {
                    "start": "2030-01-07T10:00:00+03:00",
                    "end": "2030-01-07T09:00:00+03:00",
                }
            },
            422,
        ),
        ({"probability": 0.9}, 422),
    ],
)
def test_real_invalid_requests(
    servers: tuple[LocalServer, LocalServer], changes: dict, status: int
) -> None:
    result = servers[1].call("POST", REC, fixture_request(**changes), status=status)
    assert result["error"]["code"] and "Traceback" not in json.dumps(result)


def test_source_connection_cannot_write_while_http_runs(
    servers: tuple[LocalServer, LocalServer],
) -> None:
    with (
        connect(servers[0].database) as connection,
        pytest.raises(sqlite3.OperationalError, match="readonly"),
    ):
        connection.execute("UPDATE veri_bilgisi SET tohum=tohum")


@pytest.mark.parametrize("missing", ["model", "database"])
def test_real_dependency_outages(tmp_path: Path, missing: str) -> None:
    database, model = ROOT / "data/mhrs.db", ROOT / "models/noshow.joblib"
    if missing == "model":
        model = tmp_path / "PRIVATE_MODEL.joblib"
    else:
        database = tmp_path / "PRIVATE_DATABASE.db"
    with LocalServer(tmp_path / "server", database, model) as server:
        assert server.call("GET", "/health")["status"] == "degraded"
        error = server.call(
            "GET", "/api/v1/appointments/5512/risk", schema_path=RISK, status=503
        )
        assert "PRIVATE_" not in json.dumps(error)
        if missing == "model":
            server.call("GET", "/api/v1/model/info", status=503)
        else:
            server.call(
                "GET",
                "/api/v1/doctors/15/schedule?date=2026-11-09",
                schema_path=SCHEDULE,
                status=503,
            )
        group6_simulation(
            server.call(
                "POST",
                "/api/v1/simulations/compare",
                {"scenario_id": "independent-day-v1", "seed": 42, "repeats": 2},
            )
        )
    output = ROOT / f"tmp/release/http-outage-{missing}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(
            {
                "transport": "real_http_loopback",
                "missing": missing,
                "server_stopped": server.process.poll() is not None,
                "observations": server.records,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
