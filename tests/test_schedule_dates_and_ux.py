"""Doktor takvimi schedule-dates, doktor filtreleme ve state temizliği testleri."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from mhrs_noshow.api.app import create_app
from mhrs_noshow.api.settings import Settings
from ui.api_client import ApiClientError, ApiResult, MhrsApiClient
from ui.e2e_flow import evaluate_recommended_doctors
from ui.triyaj_client import MhrsTriyajClient, TriyajApiResult, TriyajClientError

ROOT = Path(__file__).resolve().parents[1]


class _RealTestClientAdapter(MhrsApiClient):
    """Gerçek FastAPI + gerçek SQLite veritabanına bağlanan MhrsApiClient adaptörü."""

    def __init__(self, test_client: TestClient) -> None:
        super().__init__("http://testserver")
        self._tc = test_client

    def get_doctor_schedule_dates(self, doctor_id: int) -> ApiResult:
        resp = self._tc.get(f"/api/v1/doctors/{int(doctor_id)}/schedule-dates")
        data = resp.json()
        if resp.status_code >= 400:
            err = data.get("error", {}) if isinstance(data, dict) else {}
            raise ApiClientError(
                err.get("message", "Hata"),
                status_code=resp.status_code,
                error_code=err.get("code"),
            )
        return ApiResult(
            resp.status_code,
            data,
            f"{self.base_url}/api/v1/doctors/{doctor_id}/schedule-dates",
        )


def _find_doctor_without_future_schedule(db_path: Path) -> int | None:
    with closing(sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)) as c:
        snap_row = c.execute("SELECT date(veri_ani) FROM veri_bilgisi LIMIT 1")
        snap = snap_row.fetchone()[0]
        row = c.execute(
            """
            SELECT d.doktor_id
            FROM doktorlar d
            WHERE NOT EXISTS (
                SELECT 1 FROM doktor_takvimi dt
                WHERE dt.doktor_id = d.doktor_id AND dt.tarih >= ?
            )
            ORDER BY d.doktor_id
            LIMIT 1
            """,
            (snap,),
        ).fetchone()
    return int(row[0]) if row is not None else None


# 1 & 3 & 4: Gerçek SQLite ile takvimli + takvimsiz (geçmiş) doktor karışımı
def test_real_sqlite_mixed_scheduled_and_past_only_doctors() -> None:
    """Ortopedi (brans_id=6): Dr. 5 tüm günleri geçmiş, Dr. 12 gelecekte bookable."""
    with TestClient(create_app(Settings.from_workspace())) as tc:
        adapter = _RealTestClientAdapter(tc)
        doctors = [
            {"doktor_id": 5, "unvan": "Uzm. Dr.", "ad_soyad": "Açıkel Tarhan"},
            {"doktor_id": 12, "unvan": "Uzm. Dr.", "ad_soyad": "Sıylıhan Yıldırım"},
        ]
        available, unavailable, err = evaluate_recommended_doctors(
            doctors, branch_id=6, module3_client=adapter, cache={}
        )
        assert err is None
        assert [d["doctor_id"] for d in available] == [12]
        assert [d["doctor"]["doktor_id"] for d in unavailable] == [5]
        assert len(available[0]["bookable_dates"]) >= 1

        # Gerçek /schedule endpoint'i seçilen ilk bookable gün için HTTP 200 dönmeli
        first_day = available[0]["bookable_dates"][0]["date"]
        sched = tc.get("/api/v1/doctors/12/schedule", params={"date": first_day})
        assert sched.status_code == 200


# 2 & 3: Gerçek SQLite ile tüm önerilen doktorların takvimsiz / geçmiş olması
def test_real_sqlite_all_recommended_doctors_without_future_schedule() -> None:
    """KBB (brans_id=8): Dr. 14'ün tüm takvim kayıtları veri_ani (2026-11-06) öncesi."""
    with TestClient(create_app(Settings.from_workspace())) as tc:
        adapter = _RealTestClientAdapter(tc)
        resp = tc.get("/api/v1/doctors/14/schedule-dates")
        assert resp.status_code == 200
        assert resp.json()["dates"] == []

        doctors = [
            {"doktor_id": 14, "unvan": "Uzm. Dr.", "ad_soyad": "Yağızkurt Şensoy"}
        ]
        available, unavailable, err = evaluate_recommended_doctors(
            doctors, branch_id=8, module3_client=adapter, cache={}
        )
        assert err is None
        assert available == []
        assert len(unavailable) == 1


# 5: Yanlış doktor ID (404) ve yanlış branş eşleşmesi güvenli biçimde elenir
def test_real_sqlite_wrong_doctor_id_and_branch_mismatch_excluded() -> None:
    with TestClient(create_app(Settings.from_workspace())) as tc:
        resp_404 = tc.get("/api/v1/doctors/999999/schedule-dates")
        assert resp_404.status_code == 404
        assert resp_404.json()["error"]["code"] == "DOCTOR_NOT_FOUND"

        adapter = _RealTestClientAdapter(tc)
        # Dr. 999999 yok (404), Dr. 8 Kardiyoloji (brans=2) ama Ortopedi (6) istendi
        doctors = [
            {"doktor_id": 999999, "unvan": "Dr.", "ad_soyad": "Geçersiz"},
            {"doktor_id": 8, "unvan": "Uzm. Dr.", "ad_soyad": "İrfan Şafak"},
            {"doktor_id": 12, "unvan": "Uzm. Dr.", "ad_soyad": "Sıylıhan Yıldırım"},
        ]
        available, unavailable, err = evaluate_recommended_doctors(
            doctors, branch_id=6, module3_client=adapter, cache={}
        )
        assert err is None
        assert [d["doctor_id"] for d in available] == [12]
        assert len(unavailable) == 2


def test_schedule_dates_valid_doctor_excludes_past_and_supports_schedule() -> None:
    with TestClient(create_app(Settings.from_workspace())) as client:
        resp = client.get("/api/v1/doctors/15/schedule-dates")
        assert resp.status_code == 200
        body = resp.json()
        assert body["doctor_id"] == 15
        assert body["active"] is True
        snap_date = body["data_snapshot_time"][:10]
        dates = body["dates"]
        assert len(dates) > 0
        date_strs = [d["date"] for d in dates]
        assert date_strs == sorted(date_strs)
        assert all(ds >= snap_date for ds in date_strs)

        for d in dates:
            if not d["working"] or d["holiday_closed"] or d["total_slots"] <= 0:
                assert d["bookable"] is False

        bookable = [d for d in dates if d["bookable"]]
        assert len(bookable) > 0
        sched = client.get(
            "/api/v1/doctors/15/schedule", params={"date": bookable[0]["date"]}
        )
        assert sched.status_code == 200


def test_schedule_dates_doctor_without_calendar_returns_empty_list() -> None:
    settings = Settings.from_workspace()
    doc_id = _find_doctor_without_future_schedule(settings.database)
    if doc_id is None:
        pytest.skip("Veritabanında ileri tarihli takvimi olmayan doktor yok.")
    with TestClient(create_app(settings)) as client:
        resp = client.get(f"/api/v1/doctors/{doc_id}/schedule-dates")
        assert resp.status_code == 200
        assert resp.json()["dates"] == []


def _base_health_and_model(monkeypatch: pytest.MonkeyPatch) -> None:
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
    risk = json.loads(
        (ROOT / "integration" / "examples" / "risk-unknown.response.json").read_text(
            encoding="utf-8"
        )
    )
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


# 2 & 7: Tüm doktorlar takvimsiz / bookable=False -> exact mesaj, /schedule yok
def test_streamlit_navigation_and_no_schedule_call_when_no_bookable_doctor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    _base_health_and_model(monkeypatch)
    schedule_called_doctors: list[int] = []

    triyaj_ok = {
        "aciliyet": "RUTIN",
        "aciliyet_puani": 2,
        "acil_mi": False,
        "guven_skoru": 0.91,
        "onerilen_brans": {"brans_id": 8, "brans_adi": "Kulak Burun Boğaz"},
        "alternatif_brans": None,
        "doktor_ozeti": "3 gündür boğaz ağrısı.",
        "kisit_uyarilari": [],
        "uygun_doktorlar": [
            {
                "doktor_id": 77,
                "unvan": "Uzm. Dr.",
                "ad_soyad": "Örnek Hekim",
                "hastane_adi": "Şehir Hastanesi",
                "ilce": "Odunpazarı",
                "il": "Eskişehir",
            }
        ],
    }

    monkeypatch.setattr(
        MhrsApiClient,
        "get_doctor_schedule_dates",
        lambda self, did: ApiResult(
            200,
            {
                "doctor_id": did,
                "branch_id": 8,
                "active": True,
                "data_snapshot_time": "2026-11-06T09:00:00+03:00",
                "dates": [
                    {
                        "date": "2026-11-08",
                        "working": False,
                        "active": True,
                        "total_slots": 0,
                        "slot_minutes": 15,
                        "holiday_closed": False,
                        "bookable": False,
                    }
                ],
            },
            f"{self.base_url}/api/v1/doctors/{did}/schedule-dates",
        ),
    )

    def count_schedule_call(self: MhrsApiClient, did: int, dt: Any) -> ApiResult:
        schedule_called_doctors.append(int(did))
        return ApiResult(200, {}, f"{self.base_url}/schedule")

    monkeypatch.setattr(MhrsApiClient, "get_doctor_schedule", count_schedule_call)
    monkeypatch.setattr(
        MhrsTriyajClient,
        "analyze_complaint",
        lambda self, *a, **kw: TriyajApiResult(200, triyaj_ok, f"{self.base_url}/a"),
    )

    at = AppTest.from_file(str(ROOT / "ui" / "streamlit_app.py"))
    at.run(timeout=20)
    assert not at.exception

    header_md = "\n".join(m.value for m in at.markdown)
    assert "← Modül 2 — AI Triyaj'a dön" in header_md
    assert "http://127.0.0.1:8501" in header_md

    submit_btns = [b for b in at.button if b.label == "Triyaj Analizi Yap"]
    assert submit_btns
    submit_btns[0].click().run(timeout=20)
    assert not at.exception
    warnings = "\n".join(w.value for w in at.warning)
    assert (
        "Bu branş için demo verisinde planlanmış çalışma takvimi bulunan doktor yok."
        in warnings
    )
    assert 77 not in schedule_called_doctors


# 6 & 7: Doktor değişince eski tarih/takvim temizlenir; bookable=False gizlenir
def test_streamlit_doctor_switch_resets_date_and_hides_non_bookable_dates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    _base_health_and_model(monkeypatch)
    schedule_example = json.loads(
        (ROOT / "integration" / "examples" / "schedule.response.json").read_text(
            encoding="utf-8"
        )
    )
    triyaj_multi = {
        "aciliyet": "RUTIN",
        "aciliyet_puani": 2,
        "acil_mi": False,
        "guven_skoru": 0.95,
        "onerilen_brans": {"brans_id": 5, "brans_adi": "Genel Cerrahi"},
        "alternatif_brans": None,
        "doktor_ozeti": "Karın ağrısı.",
        "kisit_uyarilari": [],
        "uygun_doktorlar": [
            {
                "doktor_id": 101,
                "unvan": "Uzm. Dr.",
                "ad_soyad": "Birinci Hekim",
                "hastane_adi": "Hastane A",
            },
            {
                "doktor_id": 102,
                "unvan": "Uzm. Dr.",
                "ad_soyad": "İkinci Hekim",
                "hastane_adi": "Hastane B",
            },
            {
                "doktor_id": 103,
                "unvan": "Uzm. Dr.",
                "ad_soyad": "Takvimsiz Hekim",
                "hastane_adi": "Hastane C",
            },
        ],
    }

    dates_by_doc = {
        101: [
            {
                "date": "2026-11-08",
                "working": False,
                "active": True,
                "total_slots": 0,
                "slot_minutes": 15,
                "holiday_closed": False,
                "bookable": False,
            },
            {
                "date": "2026-11-11",
                "working": True,
                "active": True,
                "total_slots": 20,
                "slot_minutes": 15,
                "holiday_closed": False,
                "bookable": True,
            },
        ],
        102: [
            {
                "date": "2026-11-19",
                "working": True,
                "active": True,
                "total_slots": 16,
                "slot_minutes": 15,
                "holiday_closed": False,
                "bookable": True,
            },
        ],
        103: [],
    }

    monkeypatch.setattr(
        MhrsApiClient,
        "get_doctor_schedule_dates",
        lambda self, did: ApiResult(
            200,
            {
                "doctor_id": did,
                "branch_id": 5,
                "active": True,
                "data_snapshot_time": "2026-11-06T09:00:00+03:00",
                "dates": dates_by_doc[int(did)],
            },
            f"{self.base_url}/api/v1/doctors/{did}/schedule-dates",
        ),
    )
    monkeypatch.setattr(
        MhrsApiClient,
        "get_doctor_schedule",
        lambda self, did, dt: ApiResult(200, schedule_example, f"{self.base_url}/s"),
    )
    monkeypatch.setattr(
        MhrsTriyajClient,
        "analyze_complaint",
        lambda self, *a, **kw: TriyajApiResult(200, triyaj_multi, f"{self.base_url}/a"),
    )

    at = AppTest.from_file(str(ROOT / "ui" / "streamlit_app.py"))
    at.run(timeout=20)
    submit_btns = [b for b in at.button if b.label == "Triyaj Analizi Yap"]
    submit_btns[0].click().run(timeout=20)
    assert not at.exception

    # Takvimsiz doktor 103 elenmiş, yalnız Birinci ve İkinci Hekim seçilebilir olmalı
    doc_sel = at.selectbox(key="unified_doctor_selector")
    assert len(doc_sel.options) == 2
    assert any("Birinci Hekim" in opt for opt in doc_sel.options)
    assert any("İkinci Hekim" in opt for opt in doc_sel.options)
    assert not any("Takvimsiz Hekim" in opt for opt in doc_sel.options)
    assert doc_sel.value == 101

    # bookable=False olan 2026-11-08 gizlenmeli, yalnız 2026-11-11 sunulmalı
    date_sel = at.selectbox(key="unified_bookable_date_selector")
    assert len(date_sel.options) == 1
    assert "2026-11-11" in date_sel.options[0]
    assert not any("2026-11-08" in opt for opt in date_sel.options)
    assert date_sel.value == "2026-11-11"

    # Dr. 101 için takvimi getir, sonra Dr. 102'ye geç -> eski tarih/takvim silinmeli
    at.button(key="btn_unified_schedule").click().run(timeout=20)
    assert at.session_state["unified_sched_res"] is not None

    at.selectbox(key="unified_doctor_selector").select_index(1).run(timeout=20)
    assert not at.exception
    assert at.selectbox(key="unified_doctor_selector").value == 102
    new_date_sel = at.selectbox(key="unified_bookable_date_selector")
    assert len(new_date_sel.options) == 1
    assert "2026-11-19" in new_date_sel.options[0]
    assert new_date_sel.value == "2026-11-19"
    assert "unified_sched_res" not in at.session_state


# 8: ACİL durumunda schedule-dates, schedule ve recommendations hiç çalışmaz
def test_streamlit_acil_skips_schedule_dates_and_recommendations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    _base_health_and_model(monkeypatch)
    called = {"dates": 0, "rec": 0}

    acil_resp = {
        "aciliyet": "ACIL",
        "aciliyet_puani": 5,
        "acil_mi": True,
        "acil_uyari": "112 Acil Yardım'ı arayın.",
        "onerilen_brans": None,
        "alternatif_brans": None,
        "guven_skoru": 1.0,
        "doktor_ozeti": "Acil göğüs ağrısı.",
        "kisit_uyarilari": [],
        "uygun_doktorlar": [],
    }

    def fail_dates(self: MhrsApiClient, did: int) -> ApiResult:
        called["dates"] += 1
        return ApiResult(200, {}, f"{self.base_url}/d")

    def fail_rec(self: MhrsApiClient, **kw: Any) -> ApiResult:
        called["rec"] += 1
        return ApiResult(200, {}, f"{self.base_url}/r")

    monkeypatch.setattr(MhrsApiClient, "get_doctor_schedule_dates", fail_dates)
    monkeypatch.setattr(MhrsApiClient, "get_scheduling_recommendations", fail_rec)
    monkeypatch.setattr(
        MhrsTriyajClient,
        "analyze_complaint",
        lambda self, *a, **kw: TriyajApiResult(200, acil_resp, f"{self.base_url}/a"),
    )

    at = AppTest.from_file(str(ROOT / "ui" / "streamlit_app.py"))
    at.run(timeout=20)
    submit_btns = [b for b in at.button if b.label == "Triyaj Analizi Yap"]
    submit_btns[0].click().run(timeout=20)
    assert not at.exception
    assert called == {"dates": 0, "rec": 0}


def test_streamlit_expired_handoff_token_shows_safe_warning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    _base_health_and_model(monkeypatch)
    monkeypatch.setattr(
        MhrsTriyajClient,
        "consume_handoff",
        lambda self, tok: (_ for _ in ()).throw(
            TriyajClientError(
                "Aktarım bağlantısının süresi doldu.",
                status_code=410,
            )
        ),
    )

    at = AppTest.from_file(str(ROOT / "ui" / "streamlit_app.py"))
    at.query_params["handoff"] = "expired-token-123"
    at.run(timeout=20)
    assert not at.exception
    warnings = "\n".join(w.value for w in at.warning)
    assert "Aktarım bağlantısı geçersiz veya süresi dolmuş" in warnings
