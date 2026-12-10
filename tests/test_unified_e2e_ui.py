"""Modül 2 + Modül 3 birleşik Streamlit akışı ve HTTP istemci testleri."""

from __future__ import annotations

import ast
import io
import json
import urllib.error
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from ui.api_client import ApiResult, MhrsApiClient
from ui.triyaj_client import (
    DEFAULT_TRIYAJ_API_BASE_URL,
    MhrsTriyajClient,
    TriyajApiResult,
    TriyajClientError,
    resolve_triyaj_api_base_url,
)

ROOT = Path(__file__).resolve().parents[1]


class _FakeResp:
    def __init__(self, payload: Any, status: int = 200) -> None:
        self._raw = json.dumps(payload).encode("utf-8")
        self._status = status

    def getcode(self) -> int:
        return self._status

    def read(self) -> bytes:
        return self._raw

    def __enter__(self) -> _FakeResp:
        return self

    def __exit__(self, *args: object) -> None:
        return None


def test_triyaj_client_url_and_endpoints(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MHRS_TRIYAJ_API_BASE_URL", raising=False)
    assert resolve_triyaj_api_base_url() == DEFAULT_TRIYAJ_API_BASE_URL

    monkeypatch.setenv("MHRS_TRIYAJ_API_BASE_URL", "http://mhrs-module2-api:8001/")
    assert resolve_triyaj_api_base_url() == "http://mhrs-module2-api:8001"

    recorded: list[tuple[str, str, bytes | None]] = []

    def fake_open(
        self: MhrsTriyajClient, request: Any, timeout: float = 0.0
    ) -> _FakeResp:
        recorded.append((request.get_method(), request.full_url, request.data))
        return _FakeResp({"durum": "ok"})

    monkeypatch.setattr(MhrsTriyajClient, "_open", fake_open)
    client = MhrsTriyajClient("http://mhrs-module2-api:8001")
    client.get_health()
    client.get_patients(limit=15)
    client.analyze_complaint("Boğaz ağrısı ve ateş", hasta_id=556)

    assert recorded[0][0:2] == ("GET", "http://mhrs-module2-api:8001/saglik")
    assert recorded[1][0:2] == (
        "GET",
        "http://mhrs-module2-api:8001/triyaj/hastalar?limit=15",
    )
    assert recorded[2][0:2] == ("POST", "http://mhrs-module2-api:8001/triyaj/analiz")
    body = json.loads(recorded[2][2].decode("utf-8"))
    assert body["hasta_id"] == 556
    assert body["doktor_onerisi_getir"] is True


def test_triyaj_client_hides_internal_paths_on_503(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    err_body = json.dumps(
        {"detail": "Eğitilmiş triyaj modeli bulunamadı: /app/cikti/triyaj_model.joblib"}
    ).encode("utf-8")

    def fake_open(self: MhrsTriyajClient, request: Any, timeout: float = 0.0) -> Any:
        raise urllib.error.HTTPError(
            request.full_url,
            503,
            "Service Unavailable",
            hdrs=None,  # type: ignore[arg-type]
            fp=io.BytesIO(err_body),
        )

    monkeypatch.setattr(MhrsTriyajClient, "_open", fake_open)
    client = MhrsTriyajClient("http://127.0.0.1:8001")
    with pytest.raises(TriyajClientError) as exc_info:
        client.analyze_complaint("Baş ağrısı var")

    assert exc_info.value.status_code == 503
    assert "/app/cikti" not in exc_info.value.message
    assert "eğitilmemiş" in exc_info.value.message


def test_module3_client_scheduling_recommendations_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: list[bytes] = []

    def fake_open(self: MhrsApiClient, request: Any, timeout: float = 0.0) -> _FakeResp:
        assert request.full_url.endswith("/api/v1/scheduling/recommendations")
        captured.append(request.data)
        return _FakeResp({"mode": "alternatives", "proposals": []})

    monkeypatch.setattr(MhrsApiClient, "_open", fake_open)
    client = MhrsApiClient("http://mhrs-module3-api:8000")
    client.get_scheduling_recommendations(
        patient_id=556,
        doctor_id=15,
        branch_id=9,
        schedule_date=date(2026, 11, 9),
        decision_time="2026-11-06T09:00:00+03:00",
        risk_aware=True,
        limit=5,
    )
    payload = json.loads(captured[0].decode("utf-8"))
    assert payload == {
        "patient_id": 556,
        "doctor_id": 15,
        "branch_id": 9,
        "date": "2026-11-09",
        "decision_time": "2026-11-06T09:00:00+03:00",
        "risk_aware": True,
        "limit": 5,
    }


def test_new_e2e_ui_modules_keep_architecture_boundary() -> None:
    forbidden = ("sqlite3", "joblib", "sklearn", "mhrs_noshow", "triyaj")
    for path in (ROOT / "ui" / "triyaj_client.py", ROOT / "ui" / "e2e_flow.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith(forbidden)
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith(forbidden)


def test_unified_flow_stops_on_acil_without_calling_module3(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    rec_called = {"count": 0}
    health = {
        "status": "ok",
        "service": "mhrs-noshow",
        "system_time": "2026-12-10T12:00:00+03:00",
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
    acil_resp = {
        "metin": "Şiddetli göğüs ağrısı ve nefes darlığı",
        "aciliyet": "ACIL",
        "aciliyet_puani": 5,
        "acil_mi": True,
        "acil_uyari": "112 Acil Yardım'ı arayın.",
        "onerilen_brans": None,
        "alternatif_brans": None,
        "guven_skoru": 1.0,
        "karar_kaynagi": "KURAL_ACIL",
        "aciklama": "Acil kural tetiklendi.",
        "doktor_ozeti": "Acil göğüs ağrısı.",
        "kisit_uyarilari": [],
        "uygun_doktorlar": [],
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

    def fail_if_called(self: MhrsApiClient, **kwargs: Any) -> ApiResult:
        rec_called["count"] += 1
        return ApiResult(200, {"proposals": []}, f"{self.base_url}/rec")

    monkeypatch.setattr(MhrsApiClient, "get_scheduling_recommendations", fail_if_called)
    monkeypatch.setattr(
        MhrsTriyajClient,
        "analyze_complaint",
        lambda self, *a, **kw: TriyajApiResult(200, acil_resp, f"{self.base_url}/a"),
    )

    at = AppTest.from_file(str(ROOT / "ui" / "streamlit_app.py"))
    at.run(timeout=20)
    # Triyaj form submit button
    submit_btns = [b for b in at.button if b.label == "Triyaj Analizi Yap"]
    assert submit_btns
    submit_btns[0].click().run(timeout=20)

    assert not at.exception
    md = "\n".join(m.value for m in at.markdown)
    assert "ACİL DURUM — RANDEVU PLANLAMA DURDURULDU" in md
    assert rec_called["count"] == 0
