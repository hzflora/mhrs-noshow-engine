"""Seçilebilir demo vakaları, %70 yedek taslağı ve model performans testleri."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from mhrs_noshow.api.app import create_app
from mhrs_noshow.api.service import ApiService
from mhrs_noshow.api.settings import Settings
from mhrs_noshow.demo.app import create_demo_app
from mhrs_noshow.demo.cases import (
    BONUS_BACKUP_THRESHOLD,
    STATUS_CREATED,
    STATUS_NOT_TRIGGERED,
    STATUS_RISK_UNKNOWN,
    build_demo_cases,
    exceeds_bonus_backup_threshold,
    load_locked_performance,
)
from ui.api_client import ApiResult, MhrsApiClient

ROOT = Path(__file__).resolve().parents[1]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_bonus_threshold_strict_boundaries() -> None:
    """Kesin sınır: yalnız probability > 0.70 tetiklenir."""
    assert BONUS_BACKUP_THRESHOLD == 0.70
    assert exceeds_bonus_backup_threshold(0.6999) is False
    assert exceeds_bonus_backup_threshold(0.7000) is False
    assert exceeds_bonus_backup_threshold(0.7001) is True
    assert exceeds_bonus_backup_threshold(None) is None


def test_normal_api_factory_does_not_expose_demo_bonus_routes() -> None:
    """Yeni demo uç noktaları normal API factory'sinde bulunmamalı."""
    with TestClient(create_app()) as client:
        assert client.get("/api/v1/demo/cases").status_code == 404
        assert client.get("/api/v1/demo/cases/case-9001-dusuk").status_code == 404
        assert client.get("/api/v1/demo/model-performance").status_code == 404


def test_selectable_cases_bonus_rule_and_immutability() -> None:
    """Gerçek model tahmini, %70 yedek taslağı, çakışma ve kaynak değişmezliği."""
    db_path = ROOT / "data" / "mhrs.db"
    model_path = ROOT / "models" / "noshow.joblib"
    assert db_path.is_file() and model_path.is_file()

    db_before = _sha256(db_path)
    model_before = _sha256(model_path)

    svc = ApiService(Settings.from_workspace())
    run1 = build_demo_cases(svc)
    run2 = build_demo_cases(svc)

    # Deterministiklik
    assert list(run1.keys()) == list(run2.keys())
    for cid in run1:
        assert run1[cid].model_dump(mode="json") == run2[cid].model_dump(mode="json")

    # 1) Temel 9001 örneği (düşük risk, eşik aşılmadı)
    c9001 = run1["case-9001-dusuk"]
    assert c9001.prediction.status == "known"
    assert c9001.prediction.probability is not None
    assert 0.20 < c9001.prediction.probability < 0.30
    assert c9001.prediction.risk_level == "dusuk"
    assert c9001.bonus_backup.triggered is False
    assert c9001.bonus_backup.status_label == STATUS_NOT_TRIGGERED
    assert c9001.bonus_backup.proposal is None

    # 2) Orta risk örneği (eşik aşılmadı)
    c9010 = run1["case-9010-orta"]
    assert c9010.prediction.status == "known"
    assert c9010.prediction.probability is not None
    assert 0.30 <= c9010.prediction.probability < 0.65
    assert c9010.prediction.risk_level == "orta"
    assert c9010.bonus_backup.triggered is False
    assert c9010.bonus_backup.status_label == STATUS_NOT_TRIGGERED

    # 3) Yüksek risk (>%70) gerçek model tahmini + yedek taslağı + çakışma kontrolü
    c9021 = run1["case-9021-yuksek-bonus"]
    assert c9021.prediction.status == "known"
    assert c9021.prediction.probability is not None
    assert c9021.prediction.probability > BONUS_BACKUP_THRESHOLD
    assert c9021.prediction.risk_level == "yuksek"

    bonus = c9021.bonus_backup
    assert bonus.triggered is True
    assert bonus.status_label == STATUS_CREATED
    assert bonus.simulation_only is True
    assert bonus.requires_human_approval is True
    assert bonus.automatically_approved is False
    assert bonus.proposal is not None
    assert bonus.proposal.kind == "YEDEK_SIMULASYON"
    assert bonus.proposal.requires_human_approval is True
    assert bonus.proposal.automatically_approved is False
    assert bonus.proposal.simulation_only is True
    assert bonus.proposal.pair_analysis is not None
    assert bonus.proposal.pair_analysis.joint_upper <= 0.20 + 1e-12
    assert bonus.proposal.pair_analysis.cost_difference < 0

    checks_by_id = {ch.candidate_request_id: ch for ch in bonus.conflict_checks}
    assert checks_by_id["YEDEK-9051"].eligible is False
    assert "HASTA_CAKISMASI" in checks_by_id["YEDEK-9051"].rejection_codes
    assert checks_by_id["YEDEK-9050"].eligible is True
    assert checks_by_id["YEDEK-9050"].rejection_codes == []

    # 4) Bilinmeyen riskte null semantiği korunur
    c9030 = run1["case-9030-bilinmiyor"]
    assert c9030.prediction.status == "risk_unknown"
    assert c9030.prediction.probability is None
    assert c9030.prediction.risk_level is None
    assert c9030.prediction.reason_code == "PREDICTION_WINDOW_NOT_REACHED"
    assert c9030.bonus_backup.triggered is False
    assert c9030.bonus_backup.status_label == STATUS_RISK_UNKNOWN
    assert c9030.bonus_backup.proposal is None

    # Kaynak SQLite ve model dosyaları değişmemeli
    assert _sha256(db_path) == db_before
    assert _sha256(model_path) == model_before


def test_demo_app_http_routes_and_invalid_case_id() -> None:
    """Opt-in demo factory'deki yeni yollar, 404 hata zarfı ve e2e uyumluluğu."""
    with TestClient(create_demo_app()) as client:
        # Mevcut /api/v1/demo/e2e geriye dönük uyumlu
        e2e = client.get("/api/v1/demo/e2e")
        assert e2e.status_code == 200
        assert (
            e2e.json()["independent_model_flow"]["prediction"]["appointment_id"] == 9001
        )

        # Yeni vaka listesi
        cases_res = client.get("/api/v1/demo/cases")
        assert cases_res.status_code == 200
        cases_data = cases_res.json()
        assert cases_data["demo_only"] is True
        assert cases_data["bonus_threshold"] == 0.70
        assert len(cases_data["cases"]) == 5

        # Yüksek riskli vaka detayı
        high_res = client.get("/api/v1/demo/cases/case-9021-yuksek-bonus")
        assert high_res.status_code == 200
        high_data = high_res.json()
        assert high_data["prediction"]["probability"] > 0.70
        assert high_data["bonus_backup"]["status_label"] == STATUS_CREATED

        # Geçersiz case_id -> 404 + standart hata zarfı
        bad_res = client.get("/api/v1/demo/cases/olmayan-vaka-999")
        assert bad_res.status_code == 404
        assert bad_res.json()["error"]["code"] == "DEMO_CASE_NOT_FOUND"

        # Kilitli model performans uç noktası
        perf_res = client.get("/api/v1/demo/model-performance")
        assert perf_res.status_code == 200
        perf = perf_res.json()
        assert perf["test_count"] == 814
        assert perf["confusion_matrix"] == [[564, 111], [75, 64]]
        assert perf["accuracy"] == pytest.approx((564 + 64) / 814)
        assert perf["f1"] == pytest.approx(0.40764331210191085)
        assert perf["evaluation_threshold"] == 0.19
        assert (
            "operasyonel veya klinik karar kuralı değildir"
            in (perf["threshold_disclaimer"])
        )


def test_locked_performance_matches_reports_and_flags_version_mismatch() -> None:
    """Performans ekranı yalnızca kilitli raporları okur ve sürüm farkını bildirir."""
    nihai = json.loads(
        (ROOT / "reports" / "degerlendirme" / "nihai_sonuc.json").read_text(
            encoding="utf-8"
        )
    )
    svc = ApiService(Settings.from_workspace())
    perf = load_locked_performance(svc)

    assert perf.f1 == pytest.approx(nihai["test_metrikleri"]["f1"])
    assert perf.precision == pytest.approx(nihai["test_metrikleri"]["precision"])
    assert perf.recall == pytest.approx(nihai["test_metrikleri"]["recall"])
    assert perf.roc_auc == pytest.approx(nihai["test_metrikleri"]["roc_auc"])
    assert perf.pr_auc_ap == pytest.approx(nihai["test_metrikleri"]["pr_auc_ap"])
    assert perf.brier_score == pytest.approx(nihai["test_metrikleri"]["brier_score"])

    cm = perf.confusion_matrix
    assert (cm[0][0] + cm[1][1]) / perf.test_count == pytest.approx(perf.accuracy)
    assert perf.report_model_version == "0.1.0-b256ccce5fd0"
    if perf.active_model_version != perf.report_model_version:
        assert perf.model_versions_match is False


def test_api_client_new_demo_methods(monkeypatch: pytest.MonkeyPatch) -> None:
    """ui/api_client.py yeni demo metotlarının doğru HTTP yollarını çağırması."""
    called: list[str] = []

    class _Resp:
        def __init__(self, body: dict[str, Any]) -> None:
            self._raw = json.dumps(body).encode("utf-8")

        def getcode(self) -> int:
            return 200

        def read(self) -> bytes:
            return self._raw

        def __enter__(self) -> _Resp:
            return self

        def __exit__(self, *args: object) -> None:
            return None

    def fake_open(self: MhrsApiClient, request: Any, timeout: float = 0.0) -> _Resp:
        called.append(request.full_url)
        return _Resp({"ok": True})

    monkeypatch.setattr(MhrsApiClient, "_open", fake_open)
    client = MhrsApiClient("http://127.0.0.1:8000")
    client.get_demo_cases()
    client.get_demo_case("case-9021-yuksek-bonus")
    client.get_demo_model_performance()

    assert called == [
        "http://127.0.0.1:8000/api/v1/demo/cases",
        "http://127.0.0.1:8000/api/v1/demo/cases/case-9021-yuksek-bonus",
        "http://127.0.0.1:8000/api/v1/demo/model-performance",
    ]


def test_streamlit_performance_version_mismatch_warning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Streamlit Performans sekmesi sürüm farkı uyarısını ve 0.19 notunu gösterir."""
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    health = {
        "status": "ok",
        "service": "mhrs-noshow",
        "system_time": "2026-12-09T12:00:00+03:00",
        "data_snapshot_time": "2026-11-06T09:00:00+03:00",
        "timezone": "Europe/Istanbul",
        "model_loaded": True,
        "database_ready": True,
        "simulation_only": True,
    }
    model_info = json.loads(
        (ROOT / "integration" / "examples" / "model-info.response.json").read_text(
            encoding="utf-8"
        )
    )
    schedule = json.loads(
        (ROOT / "integration" / "examples" / "schedule.response.json").read_text(
            encoding="utf-8"
        )
    )
    risk = json.loads(
        (ROOT / "integration" / "examples" / "risk-unknown.response.json").read_text(
            encoding="utf-8"
        )
    )
    cases = {
        "demo_only": True,
        "fixture_id": "independent-cases-v1",
        "bonus_threshold": 0.70,
        "cases": [],
    }
    perf = {
        "demo_only": True,
        "evaluation_source": "reports/degerlendirme/nihai_sonuc.json",
        "secondary_source": "reports/egitim.json",
        "model_name": "LogisticRegression",
        "report_model_version": "0.1.0-b256ccce5fd0",
        "active_model_version": "0.1.0-7c1e26a92974",
        "model_versions_match": False,
        "evaluation_threshold": 0.19,
        "test_count": 814,
        "confusion_matrix": [[564, 111], [75, 64]],
        "accuracy": (564 + 64) / 814,
        "precision": 0.365714,
        "recall": 0.460432,
        "f1": 0.407643,
        "roc_auc": 0.700879,
        "pr_auc_ap": 0.338471,
        "brier_score": 0.131496,
        "threshold_disclaimer": (
            "Bu değerler mevcut kilitli model değerlendirme raporundan alınmıştır. "
            "0.19 sınıflama eşiği yalnız performans değerlendirmesi için "
            "kullanılmıştır; operasyonel veya klinik karar kuralı değildir."
        ),
    }

    monkeypatch.setattr(
        MhrsApiClient,
        "get_health",
        lambda self: ApiResult(200, health, f"{self.base_url}/health"),
    )
    monkeypatch.setattr(
        MhrsApiClient,
        "get_model_info",
        lambda self: ApiResult(200, model_info, f"{self.base_url}/api/v1/model/info"),
    )
    monkeypatch.setattr(
        MhrsApiClient,
        "get_doctor_schedule",
        lambda self, d, dt: ApiResult(200, schedule, f"{self.base_url}/sched"),
    )
    monkeypatch.setattr(
        MhrsApiClient,
        "get_appointment_risk",
        lambda self, aid: ApiResult(200, risk, f"{self.base_url}/risk"),
    )
    monkeypatch.setattr(
        MhrsApiClient,
        "get_demo_cases",
        lambda self: ApiResult(200, cases, f"{self.base_url}/api/v1/demo/cases"),
    )
    monkeypatch.setattr(
        MhrsApiClient,
        "get_demo_model_performance",
        lambda self: ApiResult(
            200, perf, f"{self.base_url}/api/v1/demo/model-performance"
        ),
    )

    at = AppTest.from_file(str(ROOT / "ui" / "streamlit_app.py"))
    at.run(timeout=20)
    assert not at.exception
    at.button(key="btn_refresh_perf").click().run(timeout=20)
    assert not at.exception
    markdown_text = "\n".join(m.value for m in at.markdown)
    assert "Tarihsel / Kilitli Değerlendirme Uyarısı" in markdown_text
    assert (
        "0.19 sınıflama eşiği yalnız performans değerlendirmesi için" in markdown_text
    )
    metric_vals = [m.value for m in at.metric]
    assert "%77.15" in metric_vals
    assert "%40.76" in metric_vals
