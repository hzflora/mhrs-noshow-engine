"""Streamlit demo arayüzü (ui/) birim ve mimari testleri.

Streamlit isteğe bağlı bağımlılık olduğundan çekirdek istemci/biçimlendirici
testleri Streamlit kurulu olmasa bile çalışır; Streamlit AppTest testleri ise
yalnızca Streamlit yüklüyse çalıştırılır.
"""

from __future__ import annotations

import ast
import io
import json
import urllib.error
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from ui.api_client import (
    DEFAULT_API_BASE_URL,
    ApiClientError,
    ApiResult,
    MhrsApiClient,
    resolve_api_base_url,
)
from ui.formatters import (
    compute_appointment_time_from_prediction,
    extract_simulation_rows,
    format_probability_pct,
    format_probability_raw,
    format_rejection_code,
    format_risk_label,
)

ROOT = Path(__file__).resolve().parents[1]


class _FakeHttpResponse:
    def __init__(self, payload: dict[str, Any], status: int = 200) -> None:
        self._raw = json.dumps(payload).encode("utf-8")
        self._status = status

    def getcode(self) -> int:
        return self._status

    def read(self) -> bytes:
        return self._raw

    def __enter__(self) -> _FakeHttpResponse:
        return self

    def __exit__(self, *args: object) -> None:
        return None


def test_resolve_api_base_url_env_and_override(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("MHRS_API_BASE_URL", raising=False)
    assert resolve_api_base_url() == DEFAULT_API_BASE_URL

    monkeypatch.setenv("MHRS_API_BASE_URL", "http://127.0.0.1:9001/")
    assert resolve_api_base_url() == "http://127.0.0.1:9001"
    assert resolve_api_base_url("http://127.0.0.1:8123/") == "http://127.0.0.1:8123"


def test_api_client_endpoints_and_payloads(monkeypatch: pytest.MonkeyPatch) -> None:
    recorded: list[tuple[str, str, bytes | None, float]] = []

    def fake_open(
        self: MhrsApiClient, request: Any, timeout: float = 0.0
    ) -> _FakeHttpResponse:
        recorded.append((request.get_method(), request.full_url, request.data, timeout))
        return _FakeHttpResponse({"status": "ok"})

    monkeypatch.setattr(MhrsApiClient, "_open", fake_open)
    client = MhrsApiClient(
        "http://127.0.0.1:8000", timeout=7.0, simulation_timeout=45.0
    )

    res_health = client.get_health()
    assert res_health.status_code == 200
    assert res_health.data == {"status": "ok"}

    client.get_model_info()
    client.get_doctor_schedule(15, date(2026, 11, 9))
    client.get_appointment_risk(5512)
    client.get_e2e_demo()
    client.run_simulation_compare(repeats=500, seed=42)

    assert [item[0] for item in recorded] == ["GET", "GET", "GET", "GET", "GET", "POST"]
    assert recorded[0][1] == "http://127.0.0.1:8000/health"
    assert recorded[1][1] == "http://127.0.0.1:8000/api/v1/model/info"
    assert (
        recorded[2][1]
        == "http://127.0.0.1:8000/api/v1/doctors/15/schedule?date=2026-11-09"
    )
    assert recorded[3][1] == "http://127.0.0.1:8000/api/v1/appointments/5512/risk"
    assert recorded[4][1] == "http://127.0.0.1:8000/api/v1/demo/e2e"
    assert recorded[5][1] == "http://127.0.0.1:8000/api/v1/simulations/compare"
    assert recorded[5][3] == 45.0

    sim_payload = json.loads(recorded[5][2].decode("utf-8"))
    assert sim_payload == {
        "scenario_id": "independent-day-v1",
        "seed": 42,
        "repeats": 500,
        "risk_offset": 0.0,
        "capacity": 1,
        "common_shock": 0.0,
        "service_scale": 1.0,
    }


def test_api_client_parses_http_error_envelope(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    error_body = json.dumps(
        {
            "error": {
                "code": "APPOINTMENT_NOT_FOUND",
                "message": "Randevu bulunamadı.",
                "details": [],
            }
        }
    ).encode("utf-8")

    def fake_open(self: MhrsApiClient, request: Any, timeout: float = 0.0) -> Any:
        raise urllib.error.HTTPError(
            request.full_url,
            404,
            "Not Found",
            hdrs=None,  # type: ignore[arg-type]
            fp=io.BytesIO(error_body),
        )

    monkeypatch.setattr(MhrsApiClient, "_open", fake_open)
    client = MhrsApiClient("http://127.0.0.1:8000")

    with pytest.raises(ApiClientError) as exc_info:
        client.get_appointment_risk(999999)

    err = exc_info.value
    assert err.status_code == 404
    assert err.error_code == "APPOINTMENT_NOT_FOUND"
    assert err.message == "Randevu bulunamadı."
    assert not err.is_connection_error


def test_api_client_handles_connection_and_timeout_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def raise_url_error(self: MhrsApiClient, request: Any, timeout: float = 0.0) -> Any:
        raise urllib.error.URLError("Connection refused")

    monkeypatch.setattr(MhrsApiClient, "_open", raise_url_error)
    client = MhrsApiClient("http://127.0.0.1:8000")
    with pytest.raises(ApiClientError) as exc_info:
        client.get_health()
    assert exc_info.value.is_connection_error
    assert not exc_info.value.is_timeout

    def raise_timeout(self: MhrsApiClient, request: Any, timeout: float = 0.0) -> Any:
        raise TimeoutError("timed out")

    monkeypatch.setattr(MhrsApiClient, "_open", raise_timeout)
    with pytest.raises(ApiClientError) as exc_info2:
        client.get_health()
    assert exc_info2.value.is_connection_error
    assert exc_info2.value.is_timeout


def test_formatters_never_turn_null_risk_into_zero() -> None:
    assert format_probability_pct(None) == "Bilinmiyor (null)"
    assert "0" not in format_probability_pct(None)
    assert format_probability_raw(None) == "null (bilinmiyor)"
    assert format_risk_label(None) == "Bilinmiyor (null)"

    assert format_probability_pct(0.24041586) == "%24.04"
    assert format_risk_label("dusuk") == "Düşük (dusuk)"
    assert format_risk_label("ozel_etiket") == "ozel_etiket"
    assert (
        compute_appointment_time_from_prediction("2030-01-06T09:00:00+03:00", 24)
        == "2030-01-07T09:00:00+03:00"
    )
    assert "Hasta çakışması" in format_rejection_code("HASTA_CAKISMASI")
    assert "Doktor slotu dolu" in format_rejection_code("DOLU_SLOT")


def test_extract_simulation_rows_units_and_scaling() -> None:
    metrics = [
        {
            "strateji": "A",
            "metrik": "kapasite_kullanim_orani",
            "ortalama": 0.6675,
            "mc_standart_hata": 0.01,
            "gun_p05": 0.5,
            "gun_p95": 0.8,
        },
        {
            "strateji": "C",
            "metrik": "demo_maliyet",
            "ortalama": 272.175,
            "mc_standart_hata": 8.7,
            "gun_p05": 167.7,
            "gun_p95": 415.7,
        },
    ]
    rows = extract_simulation_rows(metrics)
    by_code = {row["metrik_kodu"]: row for row in rows}
    assert len(rows) == 8
    assert by_code["kapasite_kullanim_orani"]["Birim"] == "%"
    assert by_code["kapasite_kullanim_orani"]["A"] == pytest.approx(66.75)
    assert by_code["demo_maliyet"]["Birim"] == "puan"
    assert "TL" not in by_code["demo_maliyet"]["Birim"]
    assert by_code["demo_maliyet"]["C"] == pytest.approx(272.175)


def test_ui_layer_has_no_direct_db_model_or_engine_imports() -> None:
    """UI katmanı SQLite, joblib veya çekirdek motor modüllerini içe aktarmamalı."""
    forbidden_prefixes = (
        "sqlite3",
        "joblib",
        "sklearn",
        "mhrs_noshow",
    )
    for path in (
        ROOT / "ui" / "api_client.py",
        ROOT / "ui" / "formatters.py",
        ROOT / "ui" / "streamlit_app.py",
    ):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith(forbidden_prefixes), (
                        f"{path.name} yasak modülü içe aktarıyor: {alias.name}"
                    )
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith(forbidden_prefixes), (
                    f"{path.name} yasak modülden içe aktarıyor: {node.module}"
                )


def test_streamlit_app_handles_api_outage_without_fake_data(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    def fail_open(self: MhrsApiClient, request: Any, timeout: float = 0.0) -> Any:
        raise urllib.error.URLError("Connection refused")

    monkeypatch.setattr(MhrsApiClient, "_open", fail_open)

    at = AppTest.from_file(str(ROOT / "ui" / "streamlit_app.py"))
    at.run(timeout=20)
    assert not at.exception
    error_messages = [e.value for e in at.error]
    assert any("FastAPI servisine bağlanılamadı" in msg for msg in error_messages)
    # Sahte olasılık veya sabit demo çıktısı gösterilmemeli
    all_markdown = "\n".join(m.value for m in at.markdown)
    assert "0.24041586" not in all_markdown


def test_streamlit_app_renders_mocked_http_responses(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    health_payload = {
        "status": "ok",
        "service": "mhrs-noshow",
        "system_time": "2026-12-09T12:00:00+03:00",
        "data_snapshot_time": "2026-11-06T09:00:00+03:00",
        "timezone": "Europe/Istanbul",
        "model_loaded": True,
        "database_ready": True,
        "simulation_only": True,
    }
    model_info_payload = json.loads(
        (ROOT / "integration" / "examples" / "model-info.response.json").read_text(
            encoding="utf-8"
        )
    )
    schedule_payload = json.loads(
        (ROOT / "integration" / "examples" / "schedule.response.json").read_text(
            encoding="utf-8"
        )
    )
    risk_payload = json.loads(
        (ROOT / "integration" / "examples" / "risk-unknown.response.json").read_text(
            encoding="utf-8"
        )
    )

    def fake_get_health(self: MhrsApiClient) -> ApiResult:
        return ApiResult(200, health_payload, f"{self.base_url}/health")

    def fake_get_model_info(self: MhrsApiClient) -> ApiResult:
        return ApiResult(200, model_info_payload, f"{self.base_url}/api/v1/model/info")

    def fake_get_schedule(
        self: MhrsApiClient, doctor_id: int, schedule_date: date | str
    ) -> ApiResult:
        return ApiResult(
            200,
            schedule_payload,
            f"{self.base_url}/api/v1/doctors/{doctor_id}/schedule?date={schedule_date}",
        )

    def fake_get_risk(self: MhrsApiClient, appointment_id: int) -> ApiResult:
        return ApiResult(
            200,
            risk_payload,
            f"{self.base_url}/api/v1/appointments/{appointment_id}/risk",
        )

    monkeypatch.setattr(MhrsApiClient, "get_health", fake_get_health)
    monkeypatch.setattr(MhrsApiClient, "get_model_info", fake_get_model_info)
    monkeypatch.setattr(MhrsApiClient, "get_doctor_schedule", fake_get_schedule)
    monkeypatch.setattr(MhrsApiClient, "get_appointment_risk", fake_get_risk)

    at = AppTest.from_file(str(ROOT / "ui" / "streamlit_app.py"))
    at.run(timeout=20)
    assert not at.exception
    assert not at.error
    metric_values = [m.value for m in at.metric]
    assert "Bağlı (ok)" in metric_values
    assert "Yüklü" in metric_values
    assert "14" in metric_values
