"""Dış servis/model dosyası gerektirmeyen, HTTP sınırında izole API testleri."""

import hashlib
import sqlite3
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import mhrs_noshow.api.service as service_module
from mhrs_noshow.api.app import create_app
from mhrs_noshow.api.routes import get_service
from mhrs_noshow.api.settings import Settings
from mhrs_noshow.features.schema import FEATURES
from mhrs_noshow.prediction.service import RiskBands
from mhrs_noshow.scheduling.repository import ModelRiskProvider


@pytest.fixture
def api_setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    database = tmp_path / "api.db"
    with sqlite3.connect(database) as connection:
        connection.executescript("""
            PRAGMA user_version=102;
            CREATE TABLE veri_bilgisi(veri_ani TEXT);
            INSERT INTO veri_bilgisi VALUES('2026-11-06 09:00:00');
            CREATE TABLE branslar(brans_id INTEGER,yas_min INTEGER,
              yas_max INTEGER,cinsiyet_kisiti TEXT);
            INSERT INTO branslar VALUES(1,NULL,NULL,NULL),(2,NULL,NULL,NULL);
            CREATE TABLE doktorlar(doktor_id INTEGER,brans_id INTEGER,
              hastane_id INTEGER,aktif INTEGER);
            INSERT INTO doktorlar VALUES
              (1,1,1,1),(2,1,1,1),(3,1,1,1),(4,1,1,1),(5,1,1,0);
            CREATE TABLE doktor_takvimi(doktor_id INTEGER,tarih TEXT,
              baslangic_saat TEXT,bitis_saat TEXT,ogle_baslangic TEXT,
              ogle_bitis TEXT,slot_dk INTEGER,toplam_slot INTEGER,calisiyor INTEGER);
            INSERT INTO doktor_takvimi VALUES
              (1,'2026-11-06','08:00','16:00','12:00','13:00',15,28,1),
              (1,'2026-11-09','08:00','16:00','12:00','13:00',15,28,1),
              (2,'2026-11-06','08:00','16:00','12:00','13:00',30,14,1),
              (3,'2026-11-06','09:00','10:00',NULL,NULL,15,4,1),
              (4,'2026-11-06','08:00','16:00','12:00','13:00',15,28,0),
              (5,'2026-11-06','08:00','16:00','12:00','13:00',15,28,1);
            CREATE TABLE tatiller(tarih TEXT,tur TEXT);
            CREATE TABLE hastalar(hasta_id INTEGER,dogum_tarihi TEXT,
              cinsiyet TEXT,kayit_tarihi TEXT);
            INSERT INTO hastalar VALUES
              (1,'1990-01-01','K','2020-01-01'),
              (2,'1990-01-01','E','2020-01-01'),
              (3,'1995-01-01','K','2020-01-01');
            CREATE TABLE randevular(randevu_id INTEGER,hasta_id INTEGER,
              doktor_id INTEGER,randevu_zamani TEXT,olusturma_zamani TEXT,
              cifte_randevu INTEGER,iptal_zamani TEXT,durum TEXT);
            INSERT INTO randevular VALUES
              (1,1,1,'2026-11-06 14:00:00','2026-11-01 09:00:00',0,NULL,'BEKLIYOR'),
              (2,2,1,'2026-11-09 14:00:00','2026-11-01 09:00:00',0,NULL,'BEKLIYOR'),
              (3,3,1,'2026-11-06 15:00:00','2026-11-01 09:00:00',0,
               '2026-11-05 09:00:00','IPTAL'),
              (4,1,1,'2026-11-06 08:00:00','2026-11-01 09:00:00',0,NULL,'GELDI'),
              (5,2,2,'2026-11-06 10:00:00','2026-11-01 09:00:00',0,NULL,'BEKLIYOR'),
              (6,3,1,'2026-11-06 15:30:00','2026-11-01 09:00:00',0,NULL,'BEKLIYOR'),
              (7,3,1,'2026-11-06 11:30:00','2026-11-01 09:00:00',0,NULL,'BEKLIYOR'),
              (9,3,1,'2026-11-06 11:00:00','2026-11-01 09:00:00',0,NULL,'BEKLIYOR'),
              (10,1,3,'2026-11-06 09:00:00','2026-11-01 09:00:00',0,NULL,'BEKLIYOR'),
              (11,2,3,'2026-11-06 09:15:00','2026-11-01 09:00:00',0,NULL,'BEKLIYOR'),
              (12,3,3,'2026-11-06 09:30:00','2026-11-01 09:00:00',0,NULL,'BEKLIYOR'),
              (13,1,3,'2026-11-06 09:45:00','2026-11-01 09:00:00',0,NULL,'BEKLIYOR');
        """)
    risk_config = tmp_path / "risk.toml"
    risk_config.write_text("low_threshold=0.3\nhigh_threshold=0.65\n", encoding="utf-8")
    policy = tmp_path / "policy.toml"
    policy.write_text("allow_standby_proposals=false\n", encoding="utf-8")
    evaluation = tmp_path / "evaluation.json"
    evaluation.write_text('{"tarih":"2026-11-28"}', encoding="utf-8")
    settings = Settings(
        database, tmp_path / "not-a-real-model.joblib", risk_config, policy, evaluation
    )
    loads, predictions = [], []

    class FakePredictor:
        metadata = {
            "model_version": "fixture-model-v1",
            "selected_model": "LogisticRegression",
            "features": list(FEATURES),
            "prediction_horizon_hours": 24,
        }
        risk_bands = RiskBands()

        def predict(
            self, appointment_id: int, *, frozen_simulation: bool = False
        ) -> dict:
            predictions.append((appointment_id, frozen_simulation))
            assert frozen_simulation is False
            if appointment_id == 2:
                raise ValueError("24 saat önceki tahmin anına henüz ulaşılmadı.")
            if appointment_id == 3:
                raise ValueError("Randevu bulunamadı veya iptal edilmiş.")
            if appointment_id == 4:
                raise ValueError(
                    "Yalnız gelecekteki BEKLIYOR randevuları tahmin edilir."
                )
            if appointment_id == 9:
                raise ValueError("PRIVATE_SQL C:/private/internal.db")
            if appointment_id == 7:
                raise ValueError("Eksik model özellikleri: ['yas']")
            probability = 0.0 if appointment_id == 6 else 0.25
            return {
                "randevu_id": appointment_id,
                "probability": probability,
                "risk_level": self.risk_bands.classify(probability),
                "model_version": "fixture-model-v1",
            }

    def loader(db: Path, model: Path) -> ModelRiskProvider:
        loads.append((db, model))
        provider = ModelRiskProvider.__new__(ModelRiskProvider)
        provider.service = FakePredictor()
        return provider

    monkeypatch.setattr(service_module, "ModelRiskProvider", loader)
    return SimpleNamespace(settings=settings, loads=loads, predictions=predictions)


@pytest.fixture
def client(api_setup: SimpleNamespace):
    with TestClient(create_app(api_setup.settings)) as session:
        yield session


def recommendation(**changes: object) -> dict:
    return {
        "patient_id": 1,
        "doctor_id": 1,
        "branch_id": 1,
        "date": "2026-11-06",
        "decision_time": "2026-11-06T09:00:00+03:00",
        **changes,
    }


def test_health_model_info_and_single_load(
    client: TestClient, api_setup: SimpleNamespace
) -> None:
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["data_snapshot_time"] == "2026-11-06T09:00:00+03:00"
    assert health.json()["system_time"].endswith("+03:00")
    info = client.get("/api/v1/model/info").json()
    assert info["model_version"] == "fixture-model-v1"
    assert info["supported_features"] == list(FEATURES)
    assert info["evaluation_date"] == "2026-11-28"
    assert info["risk_labels"]["clinically_validated"] is False
    client.get("/api/v1/appointments/1/risk")
    client.get("/api/v1/appointments/6/risk")
    assert len(api_setup.loads) == 1


def test_known_zero_and_unknown_risk_are_different(client: TestClient) -> None:
    known = client.get("/api/v1/appointments/1/risk").json()
    zero = client.get("/api/v1/appointments/6/risk").json()
    unknown = client.get("/api/v1/appointments/2/risk").json()
    assert known["status"] == "known" and known["probability"] == 0.25
    assert known["prediction_time"] == "2026-11-05T14:00:00+03:00"
    assert unknown["prediction_time"] == "2026-11-08T14:00:00+03:00"
    assert zero["status"] == "known" and zero["probability"] == 0.0
    assert unknown["status"] == "risk_unknown" and unknown["probability"] is None
    assert unknown["risk_level"] is None
    assert unknown["reason_code"] == "PREDICTION_WINDOW_NOT_REACHED"
    assert unknown["provenance"]["source"] == "bilinmiyor"
    for appointment_id in (3, 4, 7):
        response = client.get(f"/api/v1/appointments/{appointment_id}/risk")
        assert (
            response.status_code == 200 and response.json()["status"] == "risk_unknown"
        )


@pytest.mark.parametrize(
    "path,status",
    [
        ("/api/v1/appointments/999/risk", 404),
        ("/api/v1/appointments/0/risk", 422),
        ("/api/v1/doctors/999/schedule?date=2026-11-06", 404),
        ("/api/v1/doctors/1/schedule?date=2026-11-10", 404),
        ("/api/v1/doctors/1/schedule?date=2026-11-05", 400),
        ("/api/v1/doctors/1/schedule?date=2026-02-30", 422),
    ],
)
def test_not_found_invalid_and_past_dates(
    client: TestClient, path: str, status: int
) -> None:
    response = client.get(path)
    assert response.status_code == status
    assert set(response.json()) == {"error"}


def test_schedule_hours_breaks_cancellation_and_privacy(client: TestClient) -> None:
    response = client.get("/api/v1/doctors/1/schedule?date=2026-11-06")
    assert response.status_code == 200
    body = response.json()
    assert body["slot_minutes"] == 15 and body["capacity"]["computed_slots"] == 28
    assert body["breaks"] == [
        {"start": "2026-11-06T12:00:00+03:00", "end": "2026-11-06T13:00:00+03:00"}
    ]
    assert not any("T12:" in slot["start"] for slot in body["slots"])
    cancelled_slot = next(s for s in body["slots"] if "T15:00:" in s["start"])
    assert cancelled_slot["status"] == "free"
    assert not {"patient_id", "birth_date", "telefon", "cinsiyet", "soyad"} & set(
        response.text.split('"')
    )
    for doctor in (4, 5):
        assert (
            client.get(f"/api/v1/doctors/{doctor}/schedule?date=2026-11-06").json()[
                "slots"
            ]
            == []
        )


def test_recommendations_normal_constraints_and_provenance(client: TestClient) -> None:
    response = client.post("/api/v1/scheduling/recommendations", json=recommendation())
    assert response.status_code == 200
    proposals = response.json()["proposals"]
    assert proposals
    for proposal in proposals:
        assert proposal["kind"] == "NORMAL"
        assert (
            proposal["reason"]
            and proposal["provenance"]["data_source"] == "sqlite_sentetik"
        )
        assert (
            proposal["requires_human_approval"] is True
            and not proposal["automatically_approved"]
        )
        assert proposal["window"]["start"] > "2026-11-06T09:00:00+03:00"
        assert "T12:" not in proposal["window"]["start"]
        assert "T14:00:" not in proposal["window"]["start"]
    assert "birth_date" not in response.text and "patient_id" not in response.text


@pytest.mark.parametrize(
    "patient_id,start,end",
    [
        (1, "12:00", "13:00"),
        (1, "14:00", "14:15"),
        (2, "10:00", "10:30"),
        (1, "16:00", "16:30"),
    ],
)
def test_empty_list_for_lunch_doctor_patient_or_hours_conflict(
    client: TestClient, patient_id: int, start: str, end: str
) -> None:
    window = {
        "start": f"2026-11-06T{start}:00+03:00",
        "end": f"2026-11-06T{end}:00+03:00",
    }
    response = client.post(
        "/api/v1/scheduling/recommendations",
        json=recommendation(patient_id=patient_id, allowed_window=window),
    )
    assert response.status_code == 200
    assert response.json()["proposals"] == []
    assert response.json()["reason"]


def test_unavailable_doctor_and_full_day(client: TestClient) -> None:
    for doctor in (3, 4, 5):
        response = client.post(
            "/api/v1/scheduling/recommendations", json=recommendation(doctor_id=doctor)
        )
        assert response.status_code == 200 and not response.json()["proposals"]


def test_batch_preserves_priority_and_prevents_double_assignment(
    client: TestClient,
) -> None:
    body = recommendation()
    del body["patient_id"]
    window = {"start": "2026-11-06T09:15:00+03:00", "end": "2026-11-06T09:30:00+03:00"}
    body["candidates"] = [
        {"request_id": "Q1", "patient_id": 1, "allowed_window": window},
        {"request_id": "Q2", "patient_id": 2, "allowed_window": window},
    ]
    response = client.post("/api/v1/scheduling/recommendations", json=body)
    assert response.status_code == 200
    assert response.json()["mode"] == "batch_plan"
    assert [p["request_id"] for p in response.json()["proposals"]] == ["Q1"]
    assert response.json()["unassigned_request_ids"] == ["Q2"]


@pytest.mark.parametrize(
    "changes,status",
    [
        ({"patient_id": 999}, 404),
        ({"branch_id": 999}, 404),
        ({"branch_id": 2}, 409),
        ({"decision_time": "2026-11-07T09:00:00+03:00"}, 409),
        ({"decision_time": "2026-11-05T09:00:00+03:00"}, 409),
        ({"decision_time": "2026-11-06T09:00:00"}, 422),
        ({"date": "2026-02-30"}, 422),
        ({"duration_minutes": 0}, 422),
        ({"patient_id": True}, 422),
        ({"limit": 51}, 422),
        ({"automatically_approved": True}, 422),
        ({"hedef_gelmedi": 1}, 422),
    ],
)
def test_recommendation_validation_and_future_information(
    client: TestClient, api_setup: SimpleNamespace, changes: dict, status: int
) -> None:
    before = len(api_setup.predictions)
    response = client.post(
        "/api/v1/scheduling/recommendations", json=recommendation(**changes)
    )
    assert response.status_code == status
    assert "input" not in response.json()["error"]
    if "decision_time" in changes:
        assert len(api_setup.predictions) == before


def test_utc_conversion_is_explicit(client: TestClient) -> None:
    response = client.post(
        "/api/v1/scheduling/recommendations",
        json=recommendation(decision_time="2026-11-06T06:00:00Z"),
    )
    assert response.status_code == 200
    assert response.json()["provenance"]["decision_time"] == "2026-11-06T09:00:00+03:00"


def test_simulation_is_explicit_deterministic_and_independent(
    client: TestClient, api_setup: SimpleNamespace
) -> None:
    before = hashlib.sha256(api_setup.settings.database.read_bytes()).hexdigest()
    predicted = len(api_setup.predictions)
    request = {"scenario_id": "independent-day-v1", "seed": 42, "repeats": 5}
    first = client.post("/api/v1/simulations/compare", json=request)
    second = client.post("/api/v1/simulations/compare", json=request)
    assert first.status_code == 200 and first.json() == second.json()
    body = first.json()
    assert body["provenance"]["source"] == "senaryo"
    assert body["provenance"]["data_time"] is None
    assert body["new_forward_holdout"] is False
    assert {p["strategy"] for p in body["planning"]} == {"A", "B", "C"}
    assert body["metrics"] and body["differences"] and body["assumptions"]
    for plan in body["planning"]:
        for proposal in plan["proposals"]:
            assert proposal["reason"] and proposal["provenance"]["source"] == "senaryo"
            assert proposal["automatically_approved"] is False
    assert len(api_setup.predictions) == predicted
    assert (
        before == hashlib.sha256(api_setup.settings.database.read_bytes()).hexdigest()
    )


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"scenario_id": "real-database"},
        {"scenario_id": "independent-day-v1", "repeats": 1},
        {"scenario_id": "independent-day-v1", "repeats": 1001},
        {"scenario_id": "independent-day-v1", "capacity": 0},
        {"scenario_id": "independent-day-v1", "candidate_order": ["Q01", "Q01"]},
        {"scenario_id": "independent-day-v1", "common_shock": 1.1},
        {"scenario_id": "independent-day-v1", "outcomes": [True]},
    ],
)
def test_invalid_simulation_input(client: TestClient, body: dict) -> None:
    assert client.post("/api/v1/simulations/compare", json=body).status_code == 422


def test_simulation_busy_is_explicit(client: TestClient) -> None:
    service = client.app.state.service
    service.simulation_lock.acquire()
    try:
        response = client.post(
            "/api/v1/simulations/compare",
            json={"scenario_id": "independent-day-v1", "repeats": 2},
        )
    finally:
        service.simulation_lock.release()
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "SIMULATION_BUSY"


def test_model_load_failure_and_data_failure(
    api_setup: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*args: object) -> None:
        raise RuntimeError("PRIVATE_INTERNAL_PATH C:/private/model.joblib")

    monkeypatch.setattr(service_module, "ModelRiskProvider", fail)
    with TestClient(create_app(api_setup.settings)) as session:
        assert session.get("/health").json()["model_loaded"] is False
        for endpoint in ("/api/v1/model/info", "/api/v1/appointments/1/risk"):
            response = session.get(endpoint)
            assert response.status_code == 503 and "PRIVATE" not in response.text
        assert (
            session.get("/api/v1/doctors/1/schedule?date=2026-11-06").status_code == 200
        )
        assert (
            session.post(
                "/api/v1/simulations/compare",
                json={"scenario_id": "independent-day-v1", "repeats": 2},
            ).status_code
            == 200
        )
    missing = replace(
        api_setup.settings, database=api_setup.settings.database.with_name("missing.db")
    )
    with TestClient(create_app(missing)) as session:
        assert session.get("/health").json()["database_ready"] is False
        assert session.get("/api/v1/appointments/1/risk").status_code == 503


def test_no_internal_errors_or_validation_input_leak(client: TestClient) -> None:
    response = client.get("/api/v1/appointments/9/risk")
    assert response.status_code == 503
    assert "PRIVATE_SQL" not in response.text and "internal.db" not in response.text
    response = client.post(
        "/api/v1/scheduling/recommendations",
        json=recommendation(patient_id="sensitive-invalid-value"),
    )
    assert (
        response.status_code == 422 and "sensitive-invalid-value" not in response.text
    )


def test_dependency_override_and_unexpected_error_are_safe(
    api_setup: SimpleNamespace,
) -> None:
    class BrokenService:
        def health(self) -> None:
            raise RuntimeError("PRIVATE_UNEXPECTED")

    app = create_app(api_setup.settings)
    app.dependency_overrides[get_service] = lambda: BrokenService()
    with TestClient(app, raise_server_exceptions=False) as session:
        response = session.get("/health")
        assert response.status_code == 500 and "PRIVATE" not in response.text


def test_openapi_and_readonly_post_requests(
    client: TestClient, api_setup: SimpleNamespace
) -> None:
    before = hashlib.sha256(api_setup.settings.database.read_bytes()).hexdigest()
    schema = client.get("/openapi.json")
    assert schema.status_code == 200
    assert len(schema.json()["paths"]) == 6
    assert "ErrorResponse" in schema.json()["components"]["schemas"]
    assert client.get("/docs").status_code == 200
    client.post("/api/v1/scheduling/recommendations", json=recommendation())
    client.post(
        "/api/v1/simulations/compare",
        json={"scenario_id": "independent-day-v1", "repeats": 2},
    )
    assert (
        before == hashlib.sha256(api_setup.settings.database.read_bytes()).hexdigest()
    )


def test_evaluation_date_is_not_invented(
    client: TestClient, api_setup: SimpleNamespace
) -> None:
    api_setup.settings.evaluation_record.unlink()
    body = client.get("/api/v1/model/info").json()
    assert body["evaluation_date"] is None and body["limitations"]


def test_unsupported_method_keeps_allow_header(client: TestClient) -> None:
    response = client.delete("/api/v1/appointments/1/risk")
    assert response.status_code == 405
    assert "GET" in response.headers["allow"]
    assert "error" in response.json()


def test_invalid_model_metadata_marks_model_unavailable(
    api_setup: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    provider = service_module.ModelRiskProvider(
        api_setup.settings.database, api_setup.settings.model
    )
    provider.service.metadata = {**provider.service.metadata, "model_version": ""}
    monkeypatch.setattr(service_module, "ModelRiskProvider", lambda *args: provider)
    with TestClient(create_app(api_setup.settings)) as session:
        assert session.get("/health").json()["model_loaded"] is False
        assert session.get("/api/v1/model/info").status_code == 503
