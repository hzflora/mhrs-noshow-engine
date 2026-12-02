"""Sert çizelgeleme kısıtları, olasılık kaynağı ve salt okunur şema erişimi."""

import hashlib
import sqlite3
from dataclasses import fields, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from mhrs_noshow.data.repository import connect
from mhrs_noshow.scheduling.domain import (
    Booking,
    Patient,
    Request,
    Risk,
    Window,
    usable_risk,
)
from mhrs_noshow.scheduling.engine import (
    Policy,
    alternatives,
    build_plan,
    capacity_status,
    conflicts,
    slot_rejections,
    slots,
    standby_options,
)
from mhrs_noshow.scheduling.fixtures import independent_day, strategies
from mhrs_noshow.scheduling.report import encode
from mhrs_noshow.scheduling.repository import (
    ModelRiskProvider,
    default_day,
    load_day,
    load_patient,
)


def test_working_hours_breaks_and_empty_slots() -> None:
    state, requests = independent_day()
    request = requests[0]
    start = state.calendar.hours.start
    assert len(slots(state.calendar)) == 28
    for window, reason in (
        (Window(start - timedelta(minutes=15), start), "MESAI_DISI"),
        (Window(start.replace(hour=12), start.replace(hour=12, minute=15)), "MOLA"),
        (Window(start, start + timedelta(minutes=15)), "DOLU_SLOT"),
        (
            Window(start + timedelta(minutes=1), start + timedelta(minutes=16)),
            "SLOT_IZGARASI",
        ),
    ):
        assert reason in slot_rejections(state, request, window)
    free = slots(state.calendar)[2]
    assert not slot_rejections(state, request, free)
    assert free.start in {
        proposal.window.start for proposal in alternatives(state, request)
    }
    assert any(b.cancelled and b.window == free for b in state.bookings)
    assert capacity_status(state)["free_slots"] == 5
    assert capacity_status(state)["declared_capacity_matches"]


def test_adjacent_intervals_and_same_patient_other_doctor() -> None:
    state, requests = independent_day()
    slot = slots(state.calendar)[2]
    other = Booking(
        "other",
        requests[0].patient.patient_id,
        2,
        Window(slot.start - timedelta(minutes=5), slot.end),
        state.as_of,
    )
    assert "HASTA_CAKISMASI" in slot_rejections(
        replace(state, bookings=(*state.bookings, other)), requests[0], slot
    )
    adjacent = replace(other, window=Window(slot.end, slot.end + timedelta(minutes=15)))
    assert not slot_rejections(
        replace(state, bookings=(*state.bookings, adjacent)), requests[0], slot
    )
    own = replace(other, patient_id="someone_else", doctor_id=1)
    assert "DOLU_SLOT" in slot_rejections(
        replace(state, bookings=(*state.bookings, own)), requests[0], slot
    )


@pytest.mark.parametrize(
    "change",
    [
        {"working": False},
        {"active": False},
        {"closure_reason": "Resmî tatil"},
    ],
)
def test_doctor_unavailable(change: dict) -> None:
    state, requests = independent_day()
    state = replace(state, calendar=replace(state.calendar, **change))
    assert slots(state.calendar) == ()
    assert alternatives(state, requests[0]) == ()
    assert "DOKTOR_CALISMIYOR" in slot_rejections(
        state,
        requests[0],
        Window(
            state.calendar.hours.start,
            state.calendar.hours.start + timedelta(minutes=15),
        ),
    )


def test_branch_age_sex_and_registration() -> None:
    state, requests = independent_day()
    free = slots(state.calendar)[2]
    assert "BRANS_UYUSMAZLIGI" in slot_rejections(
        state, replace(requests[0], branch_id=2), free
    )
    for calendar, reason in (
        (replace(state.calendar, age_max=17), "YAS_UYGUN_DEGIL"),
        (replace(state.calendar, required_sex="E"), "CINSIYET_UYGUN_DEGIL"),
    ):
        assert reason in slot_rejections(
            replace(state, calendar=calendar), requests[0], free
        )
    future = replace(requests[0].patient, registered_at=date(2031, 1, 1))
    assert "HASTA_KAYDI_HENUZ_YOK" in slot_rejections(
        state, replace(requests[0], patient=future), free
    )
    restricted = replace(
        requests[0], allowed_window=Window(free.end, state.calendar.hours.end)
    )
    assert "HASTA_ZAMAN_TERCIHI" in slot_rejections(state, restricted, free)
    assert "SURE_UYUSMAZLIGI" in slot_rejections(
        state, replace(requests[0], duration_minutes=30), free
    )


def test_no_normal_overlap_and_safe_default_policy() -> None:
    state, requests = independent_day()
    for name in ("A", "B", "C"):
        plan = build_plan(state, requests, name)
        assert len(plan.proposals) == 5
        assert all(p.kind == "NORMAL" for p in plan.proposals)
        assert not conflicts(tuple(b for b in plan.state.bookings if not b.cancelled))
        assert all(
            p.requires_human_approval and not p.automatically_approved
            for p in plan.proposals
        )
    assert not standby_options(state, requests[-1])
    with pytest.raises(ValueError):
        build_plan(state, (requests[0], requests[0]), "A")
    with pytest.raises(ValueError):
        build_plan(state, requests, "D")


def test_unknown_risk_falls_back_and_no_standby() -> None:
    state, requests = independent_day()
    state = replace(
        state, bookings=tuple(replace(b, risk=Risk()) for b in state.bookings)
    )
    raw = alternatives(state, requests[0], False)
    aware = alternatives(state, requests[0], True)
    assert [p.window for p in raw] == [p.window for p in aware]
    assert all(p.pressure is None for p in aware)
    plan = build_plan(state, requests, "C", Policy(allow_standby_proposals=True))
    assert not any(p.kind == "YEDEK_SIMULASYON" for p in plan.proposals)


def test_explicit_standby_is_separate_and_requires_approval() -> None:
    state, requests = independent_day()
    plans = strategies(state, requests, Policy())
    assert not conflicts(plans[0].state.bookings)
    assert not conflicts(plans[1].state.bookings)
    extras = [p for p in plans[2].proposals if p.kind == "YEDEK_SIMULASYON"]
    assert 0 < len(extras) <= 2
    for proposal in extras:
        assert proposal.analysis["joint_upper"] <= 0.20 + 1e-12
        assert proposal.analysis["cost_difference"] < 0
        assert encode(proposal)["automatically_approved"] is False
        assert encode(proposal)["requires_human_approval"] is True
    assert all(c["marked_extra"] for c in conflicts(plans[2].state.bookings))


def test_model_score_cannot_travel_in_time_or_to_another_slot() -> None:
    start = datetime(2030, 1, 7, 8)
    known_at = start - timedelta(hours=24)
    risk = Risk(0.2, "model", known_at, start, "test-v1")
    assert usable_risk(risk, start, known_at).source == "model"
    assert (
        usable_risk(risk, start, known_at - timedelta(seconds=1)).source == "bilinmiyor"
    )
    assert (
        usable_risk(risk, start + timedelta(minutes=15), known_at).probability is None
    )
    assert usable_risk(risk, start, start).probability is None
    assert usable_risk(Risk(0.2, "senaryo", start), start, known_at).probability is None
    assert not {"durum", "hedef_gelmedi", "attends", "outcome"} & {
        f.name for f in fields(Booking)
    }
    assert not {"attends", "outcome", "hedef_gelmedi"} & {
        f.name for f in fields(Request)
    }


def test_long_request_partial_end_and_future_booking_guard() -> None:
    state, requests = independent_day()
    start = state.calendar.hours.start
    calendar = replace(
        state.calendar,
        hours=Window(start, start + timedelta(minutes=50)),
        breaks=(),
        declared_slots=3,
    )
    state = replace(state, calendar=calendar, bookings=())
    assert len(slots(calendar)) == 3
    options = alternatives(state, replace(requests[0], duration_minutes=30))
    assert len(options) == 2
    assert all(
        option.window.minutes == 30 and option.window.end <= calendar.hours.end
        for option in options
    )
    with pytest.raises(ValueError, match="Karar anından sonra"):
        replace(
            state,
            bookings=(
                Booking(
                    "future",
                    "p",
                    1,
                    slots(calendar)[0],
                    state.as_of + timedelta(hours=1),
                ),
            ),
        )


def test_risk_ranking_uses_known_neighbor_pressure() -> None:
    state, requests = independent_day()
    options = alternatives(state, requests[0], True)
    pressures = [option.pressure for option in options]
    assert pressures == sorted(pressures)
    assert all(option.kind == "NORMAL" for option in options)
    first = state.bookings[0]
    other = replace(first, booking_id="other", doctor_id=2)
    assert "HASTA" in conflicts((first, other))[0]["kinds"]


@pytest.mark.parametrize(
    "factory",
    [
        lambda: Risk(0.5),
        lambda: Risk(-0.1, "senaryo", datetime(2030, 1, 1)),
        lambda: Risk(float("nan"), "senaryo", datetime(2030, 1, 1)),
        lambda: Risk(0.5, "senaryo"),
        lambda: Risk(0.5, "model", datetime(2030, 1, 1)),
        lambda: Policy(max_joint_show=-0.1),
        lambda: Policy(max_joint_show=float("nan")),
        lambda: Policy(neighbor_minutes=-1),
        lambda: Policy(max_standby_per_day=-1),
        lambda: Window(datetime(2030, 1, 1), datetime(2030, 1, 1)),
        lambda: Window(
            datetime(2030, 1, 1, tzinfo=UTC), datetime(2030, 1, 2, tzinfo=UTC)
        ),
        lambda: Patient("", date(2000, 1, 1), "K", date(2020, 1, 1)),
        lambda: independent_day(float("nan")),
    ],
)
def test_invalid_inputs(factory) -> None:
    with pytest.raises(ValueError):
        factory()


@pytest.fixture
def scheduling_db(tmp_path: Path) -> Path:
    """Gerçek sütun adlarıyla, açıkça bağımsız SQLite fixture'ı."""
    database = tmp_path / "schedule.db"
    with sqlite3.connect(database) as connection:
        connection.executescript("""
            PRAGMA user_version=102;
            CREATE TABLE veri_bilgisi(veri_ani TEXT);
            INSERT INTO veri_bilgisi VALUES('2026-11-06 09:00:00');
            CREATE TABLE branslar(brans_id INTEGER,yas_min INTEGER,
              yas_max INTEGER,cinsiyet_kisiti TEXT);
            INSERT INTO branslar VALUES(1,NULL,NULL,NULL);
            CREATE TABLE doktorlar(doktor_id INTEGER,brans_id INTEGER,
              hastane_id INTEGER,aktif INTEGER);
            INSERT INTO doktorlar VALUES(1,1,1,1),(2,1,1,1);
            CREATE TABLE doktor_takvimi(doktor_id INTEGER,tarih TEXT,
              baslangic_saat TEXT,bitis_saat TEXT,ogle_baslangic TEXT,
              ogle_bitis TEXT,slot_dk INTEGER,toplam_slot INTEGER,calisiyor INTEGER);
            INSERT INTO doktor_takvimi VALUES
              (1,'2026-11-09','08:00','16:00','12:00','13:00',15,28,1),
              (2,'2026-11-09','08:00','16:00','12:00','13:00',30,14,1);
            CREATE TABLE tatiller(tarih TEXT,tur TEXT);
            CREATE TABLE hastalar(hasta_id INTEGER,dogum_tarihi TEXT,
              cinsiyet TEXT,kayit_tarihi TEXT);
            INSERT INTO hastalar VALUES(1,'1990-01-01','K','2020-01-01');
            CREATE TABLE randevular(randevu_id INTEGER,hasta_id INTEGER,
              doktor_id INTEGER,randevu_zamani TEXT,olusturma_zamani TEXT,
              cifte_randevu INTEGER,iptal_zamani TEXT,durum TEXT);
            INSERT INTO randevular VALUES
              (1,1,1,'2026-11-09 09:00:00','2026-11-01 09:00:00',0,NULL,'BEKLIYOR'),
              (2,2,1,'2026-11-09 10:00:00','2026-11-01 09:00:00',0,
               '2026-11-05 09:00:00','IPTAL'),
              (3,3,1,'2026-11-09 10:30:00','2026-11-01 09:00:00',0,
               '2026-11-08 09:00:00','IPTAL'),
              (4,4,2,'2026-11-09 11:00:00','2026-11-01 09:00:00',0,NULL,'BEKLIYOR');
        """)
    return database


def test_sqlite_schema_cancellation_patient_conflict_and_immutability(
    scheduling_db: Path,
) -> None:
    before = hashlib.sha256(scheduling_db.read_bytes()).hexdigest()
    assert default_day(scheduling_db) == (1, date(2026, 11, 9))
    state = load_day(scheduling_db, 1, date(2026, 11, 9))
    assert state.bookings[1].cancelled
    assert not state.bookings[2].cancelled  # Henüz bilinmeyen gelecek iptal sızmaz.
    patient = load_patient(scheduling_db, "1")
    request = Request("r", replace(patient, patient_id="4"), 1)
    window = Window(datetime(2026, 11, 9, 11, 15), datetime(2026, 11, 9, 11, 30))
    assert "HASTA_CAKISMASI" in slot_rejections(state, request, window)
    assert next(b for b in state.bookings if b.doctor_id == 2).window.minutes == 30
    with connect(scheduling_db) as connection:
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            connection.execute("UPDATE doktorlar SET aktif=0")
    assert before == hashlib.sha256(scheduling_db.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="takvim"):
        load_day(scheduling_db, 99, date(2026, 11, 9))


def test_result_labels_do_not_affect_planning(scheduling_db: Path) -> None:
    before = load_day(scheduling_db, 1, date(2026, 11, 9))
    with sqlite3.connect(scheduling_db) as connection:
        connection.execute("UPDATE randevular SET durum='GELDI'")
    after = load_day(scheduling_db, 1, date(2026, 11, 9))
    assert before == after
    request = Request("r", Patient("9", date(1990, 1, 1), "K", date(2020, 1, 1)), 1)
    assert alternatives(before, request) == alternatives(after, request)
    with sqlite3.connect(scheduling_db) as connection:
        connection.execute("UPDATE doktor_takvimi SET slot_dk=NULL WHERE doktor_id=2")
    with pytest.raises(ValueError, match="varsayılmadı"):
        load_day(scheduling_db, 1, date(2026, 11, 9))


def test_holidays_and_arife(scheduling_db: Path) -> None:
    with sqlite3.connect(scheduling_db) as connection:
        connection.execute("INSERT INTO tatiller VALUES('2026-11-09','ARIFE')")
    state = load_day(scheduling_db, 1, date(2026, 11, 9))
    assert state.calendar.hours.end.hour == 13
    assert all(window.end.hour <= 13 for window in slots(state.calendar))
    with sqlite3.connect(scheduling_db) as connection:
        connection.execute("UPDATE tatiller SET tur='BAYRAM'")
    assert slots(load_day(scheduling_db, 1, date(2026, 11, 9)).calendar) == ()


def test_prediction_service_adapter_is_strict_and_unknown_is_preserved() -> None:
    state, _ = independent_day()
    calls = []

    class FakeService:
        def predict(self, appointment_id: int, **kwargs: object) -> dict:
            calls.append((appointment_id, kwargs))
            raise ValueError("24 saat önceki tahmin anına henüz ulaşılmadı.")

    first = next(b for b in state.bookings if not b.cancelled)
    state = replace(state, bookings=(replace(first, booking_id="1"),))
    provider = ModelRiskProvider.__new__(ModelRiskProvider)
    provider.service = FakeService()
    enriched = provider.enrich(state)
    assert calls == [(1, {})]  # frozen_simulation=True hiçbir zaman gönderilmez.
    assert enriched.bookings[0].risk.source == "bilinmiyor"
    assert enriched.bookings[0].risk.probability is None
    assert "24 saat" in enriched.bookings[0].risk.reason

    class KnownService:
        def predict(self, appointment_id: int) -> dict:
            return {"probability": 0.25, "model_version": "fixture-model-v1"}

    provider.service = KnownService()
    known = provider.enrich(state).bookings[0]
    assert known.risk.source == "model" and known.risk.probability == 0.25
    assert usable_risk(known.risk, known.window.start, state.as_of).source == "model"
