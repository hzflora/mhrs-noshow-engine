"""Beş ekip üyesi sunum arayüzü, veri tutarlılığı ve Sunum Modu testleri."""

from __future__ import annotations

import ast
import json
from pathlib import Path
from typing import Any

import pytest

from ui.api_client import ApiResult, MhrsApiClient
from ui.presentation import DEMO_API_ENDPOINTS, PRESENTATION_SECTIONS
from ui.training_summary import load_training_summary

ROOT = Path(__file__).resolve().parents[1]


def test_training_summary_numbers_and_sums_are_exact() -> None:
    """Atakan'ın KPI, durum dağılımı, ayrım ve model AP değerleri tutarlı olmalı."""
    summary = load_training_summary(ROOT)

    assert summary.synthetic_patients == 1000
    assert summary.total_appointments == 5696
    assert summary.usable_records == 4066

    # Randevu durumu dağılımı toplamı = 5.696
    assert summary.status_distribution == {
        "GELDI": 3936,
        "GELMEDI": 691,
        "IPTAL": 888,
        "BEKLIYOR": 181,
    }
    assert sum(summary.status_distribution.values()) == 5696

    # Zaman bazlı dış ayrım toplamı = 4.066
    assert (summary.outer_train, summary.outer_test, summary.outer_gap) == (
        3231,
        814,
        21,
    )
    assert summary.outer_train + summary.outer_test + summary.outer_gap == 4066

    # İç doğrulama ayrımı toplamı = 3.231
    assert (summary.inner_train, summary.inner_val, summary.inner_gap) == (
        2553,
        647,
        31,
    )
    assert summary.inner_train + summary.inner_val + summary.inner_gap == 3231

    # Model karşılaştırması (LogisticRegression seçildi)
    assert summary.selected_model == "LogisticRegression"
    assert round(summary.logreg_val_ap, 6) == 0.321824
    assert round(summary.rf_val_ap, 6) == 0.311616
    assert summary.logreg_val_ap > summary.rf_val_ap
    assert summary.feature_count == 14


def test_five_presentation_sections_and_endpoint_catalog() -> None:
    assert len(PRESENTATION_SECTIONS) == 5
    presenters = [s.presenter for s in PRESENTATION_SECTIONS]
    assert presenters == [
        "Atakan Mergen",
        "Zeynep Berra Ürün",
        "Duru Rençber",
        "Ebrar Yapıcı",
        "Bedirhan Çetin",
    ]
    paths = {path for _, path, _ in DEMO_API_ENDPOINTS}
    assert "/health" in paths
    assert "/api/v1/model/info" in paths
    assert "/api/v1/demo/cases" in paths
    assert "/api/v1/demo/cases/{case_id}" in paths
    assert "/api/v1/demo/model-performance" in paths


def test_new_ui_modules_keep_architecture_boundary() -> None:
    forbidden = ("sqlite3", "joblib", "sklearn", "mhrs_noshow")
    for path in (
        ROOT / "ui" / "training_summary.py",
        ROOT / "ui" / "presentation.py",
    ):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith(forbidden)
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith(forbidden)


def _patch_full_mock_api(monkeypatch: pytest.MonkeyPatch) -> None:
    health = {
        "status": "ok",
        "service": "mhrs-noshow",
        "system_time": "2026-12-09T15:00:00+03:00",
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
    cases_list = {
        "demo_only": True,
        "fixture_id": "independent-cases-v1",
        "bonus_threshold": 0.70,
        "cases": [
            {
                "case_id": "case-9001-dusuk",
                "label": "Hasta #9001 — Düşük",
                "description": "Düşük risk",
                "patient_id": 9001,
                "appointment_id": 9001,
                "doctor_id": 901,
                "appointment_time": "2030-01-07T09:00:00+03:00",
                "prediction_time": "2030-01-06T09:00:00+03:00",
                "status": "known",
                "probability": 0.24041587,
                "risk_level": "dusuk",
                "bonus_status_label": "EŞİK AŞILMADI — YEDEK TASLAĞI OLUŞTURULMADI",
            },
            {
                "case_id": "case-9002-cok-dusuk",
                "label": "Hasta #9002 — Çok Düşük",
                "description": "Çok düşük risk",
                "patient_id": 9002,
                "appointment_id": 9002,
                "doctor_id": 901,
                "appointment_time": "2030-01-07T08:15:00+03:00",
                "prediction_time": "2030-01-06T08:15:00+03:00",
                "status": "known",
                "probability": 0.14106978,
                "risk_level": "dusuk",
                "bonus_status_label": "EŞİK AŞILMADI — YEDEK TASLAĞI OLUŞTURULMADI",
            },
            {
                "case_id": "case-9010-orta",
                "label": "Hasta #9010 — Orta",
                "description": "Orta risk",
                "patient_id": 9010,
                "appointment_id": 9010,
                "doctor_id": 902,
                "appointment_time": "2030-01-07T09:00:00+03:00",
                "prediction_time": "2030-01-06T09:00:00+03:00",
                "status": "known",
                "probability": 0.54347744,
                "risk_level": "orta",
                "bonus_status_label": "EŞİK AŞILMADI — YEDEK TASLAĞI OLUŞTURULMADI",
            },
            {
                "case_id": "case-9021-yuksek-bonus",
                "label": "Hasta #9021 — Yüksek (>%70)",
                "description": "Yüksek risk bonus",
                "patient_id": 9021,
                "appointment_id": 9021,
                "doctor_id": 903,
                "appointment_time": "2030-01-07T09:00:00+03:00",
                "prediction_time": "2030-01-06T09:00:00+03:00",
                "status": "known",
                "probability": 0.8766882,
                "risk_level": "yuksek",
                "bonus_status_label": "EŞİK AŞILDI — YEDEK TASLAĞI OLUŞTURULDU",
            },
            {
                "case_id": "case-9030-bilinmiyor",
                "label": "Hasta #9030 — Bilinmiyor",
                "description": "24 saat kuralı",
                "patient_id": 9030,
                "appointment_id": 9030,
                "doctor_id": 901,
                "appointment_time": "2030-01-08T09:00:00+03:00",
                "prediction_time": "2030-01-07T09:00:00+03:00",
                "status": "risk_unknown",
                "probability": None,
                "risk_level": None,
                "bonus_status_label": "RİSK BİLİNMİYOR — KURAL DEĞERLENDİRİLEMEDİ",
            },
        ],
    }

    def fake_case_detail(self: MhrsApiClient, case_id: str) -> ApiResult:
        if case_id == "case-9030-bilinmiyor":
            data: dict[str, Any] = {
                "case_id": case_id,
                "label": "Hasta #9030 — Bilinmiyor",
                "description": "24 saat penceresine ulaşılmadı.",
                "patient_id": 9030,
                "doctor_id": 901,
                "appointment_time": "2030-01-08T09:00:00+03:00",
                "prediction": {
                    "appointment_id": 9030,
                    "prediction_time": "2030-01-07T09:00:00+03:00",
                    "status": "risk_unknown",
                    "probability": None,
                    "risk_level": None,
                    "model_version": "0.1.0-7c1e26a92974",
                    "reason_code": "PREDICTION_WINDOW_NOT_REACHED",
                    "reason": "24 saat önceki tahmin anına henüz ulaşılmadı.",
                    "provenance": {
                        "source": "bilinmiyor",
                        "data_source": "bagimsiz_fixture",
                    },
                },
                "feature_values": {},
                "bonus_backup": {
                    "threshold": 0.70,
                    "primary_appointment_id": 9030,
                    "primary_probability": None,
                    "triggered": False,
                    "status_label": "RİSK BİLİNMİYOR — KURAL DEĞERLENDİRİLEMEDİ",
                    "proposal": None,
                    "conflict_checks": [],
                    "reason": "Risk bilinmiyor.",
                },
            }
        else:
            data = {
                "case_id": case_id,
                "label": "Hasta #9021 — Yüksek (>%70)",
                "description": "Yüksek risk bonus senaryosu.",
                "patient_id": 9021,
                "doctor_id": 903,
                "appointment_time": "2030-01-07T09:00:00+03:00",
                "prediction": {
                    "appointment_id": 9021,
                    "prediction_time": "2030-01-06T09:00:00+03:00",
                    "status": "known",
                    "probability": 0.8766882,
                    "risk_level": "yuksek",
                    "model_version": "0.1.0-7c1e26a92974",
                    "reason_code": "PREDICTION_AVAILABLE",
                    "reason": "Mevcut modelin 24 saatlik sözleşmesiyle hesaplandı.",
                    "provenance": {
                        "source": "model",
                        "data_source": "bagimsiz_fixture",
                    },
                },
                "feature_values": {"yas": 24},
                "bonus_backup": {
                    "threshold": 0.70,
                    "primary_appointment_id": 9021,
                    "primary_probability": 0.8766882,
                    "triggered": True,
                    "status_label": "EŞİK AŞILDI — YEDEK TASLAĞI OLUŞTURULDU",
                    "backup_patient_id": 9050,
                    "backup_request_id": "YEDEK-9050",
                    "backup_model_probability": 0.1125,
                    "proposal": {
                        "request_id": "YEDEK-9050",
                        "doctor_id": 903,
                        "window": {
                            "start": "2030-01-07T09:00:00+03:00",
                            "end": "2030-01-07T09:15:00+03:00",
                        },
                        "kind": "YEDEK_SIMULASYON",
                        "reason": "İnsan onayı gerekli; otomatik onay verilmedi.",
                        "pair_analysis": {
                            "both_show": 0.1094,
                            "joint_upper": 0.1233,
                            "expected_cost": 5.58,
                            "cost_difference": -7.57,
                        },
                        "requires_human_approval": True,
                        "automatically_approved": False,
                        "simulation_only": True,
                    },
                    "conflict_checks": [
                        {
                            "candidate_request_id": "YEDEK-9051",
                            "patient_id": 9051,
                            "eligible": False,
                            "rejection_codes": ["HASTA_CAKISMASI"],
                            "note": "Hasta çakışması nedeniyle reddedildi.",
                        },
                        {
                            "candidate_request_id": "YEDEK-9050",
                            "patient_id": 9050,
                            "eligible": True,
                            "rejection_codes": [],
                            "note": "Kontrollerden geçti.",
                        },
                    ],
                    "reason": "Eşik aşıldı.",
                },
            }
        return ApiResult(
            200,
            data,
            f"{self.base_url}/api/v1/demo/cases/{case_id}",
            elapsed_ms=14.2,
        )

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
        lambda self: ApiResult(200, health, f"{self.base_url}/health", elapsed_ms=3.1),
    )
    monkeypatch.setattr(
        MhrsApiClient,
        "get_model_info",
        lambda self: ApiResult(
            200, model_info, f"{self.base_url}/api/v1/model/info", elapsed_ms=4.0
        ),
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
        lambda self: ApiResult(
            200, cases_list, f"{self.base_url}/api/v1/demo/cases", elapsed_ms=5.2
        ),
    )
    monkeypatch.setattr(MhrsApiClient, "get_demo_case", fake_case_detail)
    monkeypatch.setattr(
        MhrsApiClient,
        "get_demo_model_performance",
        lambda self: ApiResult(
            200, perf, f"{self.base_url}/api/v1/demo/model-performance", elapsed_ms=2.8
        ),
    )


def test_all_five_sections_interactive_flows_and_presentation_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """5 bölüm (Atakan, Zeynep, Duru, Ebrar, Bedirhan) ve Sunum Modu uçtan uca."""
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    _patch_full_mock_api(monkeypatch)

    at = AppTest.from_file(str(ROOT / "ui" / "streamlit_app.py"))
    at.run(timeout=20)
    assert not at.exception
    assert not at.error

    # Bölüm 1 (Atakan): 1.000 hasta, 5.696 randevu, 4.066 kayıt
    metrics_text = [m.value for m in at.metric]
    assert "1.000 hasta" in metrics_text
    assert "5.696 adet" in metrics_text
    assert "4.066 kayıt" in metrics_text

    # Bölüm 2 (Zeynep): 5 vaka yüklenebilir ve case-9030-bilinmiyor null kalır
    at.button(key="btn_load_demo_cases_tab3").click().run(timeout=20)
    assert len(at.selectbox(key="demo_case_selector").options) == 5
    at.selectbox(key="demo_case_selector").select("case-9030-bilinmiyor").run(
        timeout=20
    )
    at.button(key="btn_fetch_selected_case").click().run(timeout=20)
    md_after_zeynep = "\n".join(m.value for m in at.markdown)
    assert "Bilinmiyor (null)" in md_after_zeynep

    # Bölüm 3 (Duru): canlı HTTP isteği ve ölçülen süre (14.2 ms)
    at.button(key="btn_duru_send_http").click().run(timeout=20)
    duru_metrics = [m.value for m in at.metric]
    assert "HTTP 200" in duru_metrics
    assert "14.2 ms" in duru_metrics

    # Bölüm 4 (Ebrar): YEDEK-9051 HASTA_CAKISMASI ve YEDEK-9050 YEDEK_SIMULASYON
    at.button(key="btn_eval_bonus_backup").click().run(timeout=20)
    md_after_ebrar = "\n".join(m.value for m in at.markdown)
    assert "YEDEK-9051" in md_after_ebrar
    assert "HASTA_CAKISMASI" in md_after_ebrar
    assert "YEDEK-9050" in md_after_ebrar
    assert "YEDEK_SIMULASYON" in md_after_ebrar
    assert "requires_human_approval=true" in md_after_ebrar
    assert "automatically_approved=false" in md_after_ebrar

    # Bölüm 5 (Bedirhan): Accuracy %77.15, F1 %40.76, sürüm uyarısı ve eşik ayrımı
    at.button(key="btn_refresh_perf").click().run(timeout=20)
    md_after_bedirhan = "\n".join(m.value for m in at.markdown)
    assert "Tarihsel / Kilitli Değerlendirme Uyarısı" in md_after_bedirhan
    assert "0.19" in md_after_bedirhan
    assert "ROC-AUC" in md_after_bedirhan

    # Sunum Modu: açılıp Sonraki Bölüm ile ilerleyebilmeli
    at.toggle(key="presentation_mode").set_value(True).run(timeout=20)
    assert not at.exception
    assert "Atakan Mergen" in "\n".join(m.value for m in at.markdown)
    at.button(key="btn_pres_next").click().run(timeout=20)
    assert not at.exception
    assert "Zeynep Berra Ürün" in "\n".join(m.value for m in at.markdown)
