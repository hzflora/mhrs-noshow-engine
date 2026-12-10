"""Mevcut joblib ile bağımsız demo; yeniden eğitim veya kohort seçimi yok."""

import hashlib
import json
import sqlite3
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import joblib
import pytest
from fastapi.testclient import TestClient
from sklearn.pipeline import Pipeline

import mhrs_noshow.demo.app as demo_app
from mhrs_noshow.api.app import create_app
from mhrs_noshow.api.service import ApiService
from mhrs_noshow.api.settings import Settings
from mhrs_noshow.data.repository import audited_frame, connect
from mhrs_noshow.demo.fixture import (
    APPOINTMENT_ID,
    DAY,
    DOCTOR_ID,
    SNAPSHOT,
    create_fixture,
)
from mhrs_noshow.demo.service import DemoResponse, build_demo, model_flow
from mhrs_noshow.features.schema import FEATURES, feature_frame
from mhrs_noshow.prediction.service import PredictionService
from mhrs_noshow.scheduling.domain import usable_risk
from mhrs_noshow.scheduling.repository import ModelRiskProvider, load_day

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def settings() -> Settings:
    result = Settings.from_workspace()
    assert result.model.is_file(), "E2E için mevcut models/noshow.joblib gerekli."
    assert result.database.is_file(), "E2E için mevcut data/mhrs.db gerekli."
    return result


@pytest.fixture
def database(tmp_path: Path) -> Path:
    path = tmp_path / "independent.db"
    create_fixture(path)
    return path


@pytest.fixture(scope="module")
def demo(settings: Settings) -> DemoResponse:
    return build_demo(ApiService(settings))


def test_fixture_deterministic_and_independent(tmp_path: Path) -> None:
    first, second = tmp_path / "a.db", tmp_path / "b.db"
    create_fixture(first)
    create_fixture(second)
    assert first.read_bytes() == second.read_bytes()
    with connect(first) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert not connection.execute("PRAGMA foreign_key_check").fetchall()
        assert connection.execute("SELECT COUNT(*) FROM hastalar").fetchone()[0] == 4
        assert connection.execute("SELECT COUNT(*) FROM randevular").fetchone()[0] == 8
        assert (
            connection.execute("SELECT MIN(hasta_id) FROM hastalar").fetchone()[0]
            == 9001
        )


def test_fixture_never_overwrites_existing_file(database: Path) -> None:
    before = database.read_bytes()
    with pytest.raises(FileExistsError):
        create_fixture(database)
    assert database.read_bytes() == before


def test_fixture_uses_source_schema_without_source_data() -> None:
    bundled = ROOT / "src/mhrs_noshow/demo/schema_v102.sql"
    assert (
        bundled.read_bytes()
        == (ROOT / "external/mhrs-veri/schema/schema.sql").read_bytes()
    )


def test_fixture_database_stays_read_only(database: Path) -> None:
    with connect(database) as connection, pytest.raises(sqlite3.OperationalError):
        connection.execute("DELETE FROM randevular")


def test_real_pipeline_schema_probability_and_history(
    database: Path, settings: Settings
) -> None:
    with connect(database) as connection:
        frame, _ = audited_frame(connection, APPOINTMENT_ID)
    features = feature_frame(frame)
    assert list(features.columns) == list(FEATURES)
    assert frame.iloc[0]["tahmin_zamani"].to_pydatetime() == SNAPSHOT
    assert frame.iloc[0]["randevu_zamani"].to_pydatetime() == SNAPSHOT + timedelta(
        hours=24
    )
    assert features.iloc[0]["onceki_randevu_sayisi"] == 2
    assert features.iloc[0]["onceki_gelmeme_sayisi"] == 1
    assert features.iloc[0]["onceki_iptal_sayisi"] == 1
    artifact = joblib.load(settings.model)
    measured = artifact["pipeline"].predict_proba(features)[0, 1]
    flow = model_flow(database, settings)
    assert flow.prediction.probability == measured
    assert 0 <= measured <= 1


def test_no_outcome_or_id_features(demo: DemoResponse) -> None:
    columns = set(demo.independent_model_flow.feature_values)
    assert not columns.intersection(
        {
            "randevu_id",
            "hasta_id",
            "hedef_gelmedi",
            "durum",
            "hava",
            "hatirlatma_gonderildi",
            "katilim_teyidi",
            "iptal_zamani",
        }
    )


def test_demo_does_not_fit_or_mutate_artifacts(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    protected = [settings.database, settings.model]
    before = [hashlib.sha256(path.read_bytes()).hexdigest() for path in protected]

    def forbidden_fit(*args: object, **kwargs: object) -> None:
        raise AssertionError("Demo eğitim çalıştıramaz.")

    monkeypatch.setattr(Pipeline, "fit", forbidden_fit)
    build_demo(ApiService(settings))
    assert [
        hashlib.sha256(path.read_bytes()).hexdigest() for path in protected
    ] == before


def test_demo_response_deterministic(settings: Settings, demo: DemoResponse) -> None:
    assert build_demo(ApiService(settings)).model_dump_json() == demo.model_dump_json()


def test_source_fixture_scenario_provenance_distinct(demo: DemoResponse) -> None:
    assert demo.demo_only
    assert demo.reference_calendar.provenance.data_source == "sqlite_sentetik"
    assert demo.independent_model_flow.prediction.provenance.source == "model"
    assert (
        demo.independent_model_flow.prediction.provenance.data_source
        == "bagimsiz_fixture"
    )
    assert (
        demo.independent_model_flow.fixture_id
        != demo.independent_abc_simulation.scenario_id
    )
    assert demo.independent_abc_simulation.provenance.source == "senaryo"
    assert not demo.independent_abc_simulation.new_forward_holdout


def test_model_probability_enters_engine_without_time_transfer(
    database: Path, settings: Settings
) -> None:
    provider = ModelRiskProvider(database, settings.model)
    state = provider.enrich(load_day(database, DOCTOR_ID, DAY))
    target = next(b for b in state.bookings if b.booking_id == str(APPOINTMENT_ID))
    assert target.risk.source == "model"
    assert target.risk.known_at == SNAPSHOT
    assert (
        target.risk.probability
        == provider.service.predict(APPOINTMENT_ID)["probability"]
    )
    assert usable_risk(target.risk, target.window.start, SNAPSHOT).source == "model"
    assert (
        usable_risk(
            target.risk, target.window.start + timedelta(minutes=30), SNAPSHOT
        ).probability
        is None
    )


def test_cutoff_not_reached_stays_unknown(database: Path, settings: Settings) -> None:
    with sqlite3.connect(database) as connection:
        connection.execute("UPDATE veri_bilgisi SET veri_ani='2030-01-06 08:59:59'")
    prediction = ApiService(replace(settings, database=database)).risk(APPOINTMENT_ID)
    assert prediction.status == "risk_unknown" and prediction.probability is None
    with pytest.raises(ValueError, match="henüz"):
        PredictionService(database, settings.model).predict(APPOINTMENT_ID)


def test_model_risk_changes_neighbor_ranking_not_constraints(
    demo: DemoResponse,
) -> None:
    flow = demo.independent_model_flow
    a = flow.chronological_recommendation.proposals[0]
    b = flow.risk_aware_recommendation.proposals[0]
    assert a.window.start.hour == 8 and a.window.start.minute == 30
    assert b.window.start.hour == 9 and b.window.start.minute == 30
    assert b.pressure == pytest.approx(1 - flow.prediction.probability)
    assert b.provenance.source == "bilinmiyor"
    assert b.provenance.data_source == "bagimsiz_fixture"
    assert flow.alternative_probability is None


def test_doctor_patient_conflicts_and_cancellation(demo: DemoResponse) -> None:
    flow = demo.independent_model_flow
    assert "DOLU_SLOT" in flow.conflicts[0].rejection_codes
    assert "HASTA_CAKISMASI" in flow.conflicts[0].rejection_codes
    assert flow.conflicts[1].rejection_codes == ["HASTA_CAKISMASI"]
    assert flow.calendar.capacity.free_slots == 25
    assert flow.calendar.capacity.cancelled_bookings == 1
    assert all(
        p.window.start.minute == 30 for p in flow.risk_aware_recommendation.proposals
    )


def test_unknown_is_null_not_zero(demo: DemoResponse) -> None:
    risk = demo.reference_unknown_risk
    assert risk.status == "risk_unknown" and risk.probability is None
    assert risk.risk_level is None
    assert risk.reason_code == "PREDICTION_WINDOW_NOT_REACHED"


def test_simulation_and_standby_never_approve(demo: DemoResponse) -> None:
    sim = demo.independent_abc_simulation
    assert {p.strategy for p in sim.planning} == {"A", "B", "C"}
    standby = [
        p
        for plan in sim.planning
        for p in plan.proposals
        if p.kind == "YEDEK_SIMULASYON"
    ]
    assert standby
    assert all(
        p.requires_human_approval and not p.automatically_approved for p in standby
    )
    assert all(p.provenance.source == "senaryo" for p in standby)


def test_default_api_contract_unchanged() -> None:
    assert len(create_app().openapi()["paths"]) == 7
    assert "/api/v1/demo/e2e" not in create_app().openapi()["paths"]


def test_demo_http_cached_offline_and_original_risk(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, demo: DemoResponse
) -> None:
    calls = []

    def cached(service: ApiService) -> DemoResponse:
        calls.append(service)
        return demo

    monkeypatch.setattr(demo_app, "build_demo", cached)
    with TestClient(demo_app.create_demo_app(settings)) as client:
        first = client.get("/api/v1/demo/e2e")
        assert first.status_code == 200 and first.json()["demo_only"]
        assert first.content == client.get("/api/v1/demo/e2e").content
        assert len(calls) == 1
        assert len(client.get("/openapi.json").json()["paths"]) == 11
        original = client.get(
            f"/api/v1/appointments/{demo.reference_unknown_risk.appointment_id}/risk"
        )
        assert original.json()["probability"] is None
        docs = client.get("/docs")
        assert docs.status_code == 200
        assert "https://" not in docs.text and "http://" not in docs.text
        assert '"validatorUrl": null' in docs.text
        for file in ("swagger-ui-bundle.js", "swagger-ui.css", "favicon.svg"):
            assert client.get(f"/demo-assets/{file}").status_code == 200
        assert client.get("/demo-assets/../schema_v102.sql").status_code == 404
        assert (
            client.post("/api/v1/demo/e2e", json={"probability": 0.99}).status_code
            == 405
        )
        assert client.get("/api/v1/appointments/-1/risk").status_code == 422


def test_demo_unavailable_safe_503(settings: Settings, tmp_path: Path) -> None:
    missing = replace(settings, model=tmp_path / "PRIVATE_MISSING.joblib")
    with TestClient(demo_app.create_demo_app(missing)) as client:
        response = client.get("/api/v1/demo/e2e")
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "DEMO_UNAVAILABLE"
        assert "PRIVATE_MISSING" not in response.text
        assert client.get("/health").json()["status"] == "degraded"


def test_bundled_asset_integrity() -> None:
    assets = ROOT / "src/mhrs_noshow/demo/assets"
    manifest = json.loads((assets / "manifest.json").read_text(encoding="utf-8"))
    for name, expected in manifest["files"].items():
        assert hashlib.sha256((assets / name).read_bytes()).hexdigest() == expected


def test_exported_examples_obey_existing_contracts(demo: DemoResponse) -> None:
    examples = ROOT / "integration/examples"
    exported = DemoResponse.model_validate_json(
        (examples / "e2e.response.json").read_text(encoding="utf-8")
    )
    assert exported == demo
    assert (
        json.loads((ROOT / "integration/openapi.json").read_text(encoding="utf-8"))
        == create_app().openapi()
    )
