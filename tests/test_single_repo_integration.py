"""Tek depo Modül 2 + Modül 3 entegrasyonu ve şikâyet handoff testleri."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ui.api_client import ApiResult, MhrsApiClient
from ui.triyaj_client import MhrsTriyajClient, TriyajApiResult

ROOT = Path(__file__).resolve().parents[1]
MODULE2_DIR = ROOT / "integrations" / "module2"


def test_compose_has_no_external_sibling_repo_dependency() -> None:
    compose_text = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    assert "mhrs-ai-triyaj" not in compose_text
    assert "MHRS_MODULE2_DIR" not in compose_text
    assert "../" not in compose_text
    assert "context: ./integrations/module2" in compose_text
    assert "mhrs-module3-init:" in compose_text
    assert "mhrs-module2-init:" in compose_text
    assert "127.0.0.1:8501:8001" in compose_text
    assert "127.0.0.1:8502:8501" in compose_text


def test_vendored_module2_structure_is_complete_and_clean() -> None:
    required = [
        "UPSTREAM.md",
        "Dockerfile",
        ".dockerignore",
        "requirements.lock",
        "init_module2.py",
        "triyaj/__init__.py",
        "triyaj/api.py",
        "triyaj/egit.py",
        "triyaj/servis.py",
        "triyaj/kurallar.py",
        "triyaj/model.py",
        "triyaj/web/index.html",
        "schema/schema.sql",
        "schema/kurulum.py",
        "uretici/uret.py",
    ]
    for rel in required:
        assert (MODULE2_DIR / rel).is_file(), f"Eksik Modül 2 dosyası: {rel}"

    upstream_text = (MODULE2_DIR / "UPSTREAM.md").read_text(encoding="utf-8")
    assert "8d0241fd79eaa98ee9f5e7cfd4562ae4a8bda6a7" in upstream_text

    # Üretilmiş ikili artefaktlar (model/DB) Git deposuna dahil edilmemeli
    forbidden_binaries = list(MODULE2_DIR.rglob("*.joblib")) + list(
        MODULE2_DIR.rglob("*.db")
    )
    assert forbidden_binaries == []
    # Alt-git (.git) ve eski bootstrap_module2.ps1 bulunmamalı
    assert not (MODULE2_DIR / ".git").exists()
    assert not (ROOT / "scripts" / "bootstrap_module2.ps1").exists()


def test_handoff_preserves_original_complaint_text_verbatim(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    original_text = "Belimden sağ bacağıma vuran uyuşma ve ağrı var."
    health = {
        "status": "ok",
        "service": "mhrs-noshow",
        "system_time": "2026-12-10T13:30:00+03:00",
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
    risk = json.loads(
        (ROOT / "integration" / "examples" / "risk-unknown.response.json").read_text(
            encoding="utf-8"
        )
    )
    handoff_payload = {
        "sikayet_metni": original_text,
        "hasta_id": 556,
        "brans_id": 6,
        "brans_adi": "Ortopedi ve Travmatoloji",
        "aciliyet": "RUTIN",
        "aciliyet_puani": 2,
        "acil_mi": False,
        "guven_skoru": 0.99,
        "doktor_ozeti": "Bel ağrısı ve bacağa yayılım.",
        "uygun_doktorlar": [
            {
                "doktor_id": 12,
                "unvan": "Uzm. Dr.",
                "ad_soyad": "Sıylıhan Yıldırım",
                "hastane_adi": "Eskişehir Şehir Hastanesi",
            }
        ],
        "kisit_uyarilari": [],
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
        "get_appointment_risk",
        lambda self, aid: ApiResult(200, risk, f"{self.base_url}/risk"),
    )
    monkeypatch.setattr(
        MhrsApiClient,
        "get_doctor_schedule_dates",
        lambda self, did: ApiResult(
            200,
            {
                "doctor_id": did,
                "branch_id": 6,
                "active": True,
                "data_snapshot_time": "2026-11-06T09:00:00+03:00",
                "dates": [
                    {
                        "date": "2026-11-11",
                        "working": True,
                        "active": True,
                        "total_slots": 20,
                        "slot_minutes": 15,
                        "holiday_closed": False,
                        "bookable": True,
                    }
                ],
            },
            f"{self.base_url}/api/v1/doctors/{did}/schedule-dates",
        ),
    )
    monkeypatch.setattr(
        MhrsTriyajClient,
        "consume_handoff",
        lambda self, tok: TriyajApiResult(
            200, handoff_payload, f"{self.base_url}/triyaj/handoff/{tok}"
        ),
    )

    at = AppTest.from_file(str(ROOT / "ui" / "streamlit_app.py"))
    at.query_params["handoff"] = "valid-single-use-token"
    at.run(timeout=20)
    assert not at.exception
    assert at.session_state["unified_complaint"] == original_text
    success_text = "\n".join(s.value for s in at.success)
    assert original_text in success_text
    assert at.selectbox(key="unified_doctor_selector").value == 12


def test_ci_workflow_installs_and_caches_ui_requirements() -> None:
    ci_text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    lock_install = "python -m pip install -r requirements-lock.txt"
    ui_install = "python -m pip install -r requirements-ui.txt"
    editable_install = "python -m pip install --no-deps -e ."
    pytest_cmd = "python -m pytest -q -W error"

    assert "cache-dependency-path:" in ci_text
    assert "requirements-lock.txt" in ci_text
    assert "requirements-ui.txt" in ci_text
    assert lock_install in ci_text
    assert ui_install in ci_text
    assert editable_install in ci_text
    assert pytest_cmd in ci_text

    lock_pos = ci_text.index(lock_install)
    ui_pos = ci_text.index(ui_install)
    editable_pos = ci_text.index(editable_install)
    pytest_pos = ci_text.index(pytest_cmd)
    assert lock_pos < ui_pos < editable_pos < pytest_pos
