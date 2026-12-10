"""Seçilebilir bağımsız sentetik demo vakaları, %70 yedek taslağı ve performans özeti.

Bu modül yalnızca opt-in demo factory (`create_demo_app`) tarafından kullanılır.
Normal API iş kurallarını, eğitilmiş modeli veya kaynak SQLite veritabanını
değiştirmez. Tüm olasılıklar mevcut LogisticRegression pipeline'ından gerçek
tahminle hesaplanır; hiçbir olasılık elle yazılmaz.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Literal

from mhrs_noshow.api.schemas import (
    PairResponse,
    ProposalResponse,
    Provenance,
    RiskResponse,
    Schema,
    TimeWindow,
    aware,
)
from mhrs_noshow.api.service import ApiService
from mhrs_noshow.api.settings import Settings
from mhrs_noshow.data.repository import audited_frame, connect
from mhrs_noshow.demo.service import fixture_provenance
from mhrs_noshow.features.schema import FEATURES, feature_frame
from mhrs_noshow.scheduling.domain import Request, Risk
from mhrs_noshow.scheduling.engine import Policy, eligibility, standby_options
from mhrs_noshow.scheduling.repository import load_patient

CASES_FIXTURE_ID = "independent-cases-v1"
BONUS_BACKUP_THRESHOLD = 0.70
CASES_SNAPSHOT = datetime(2030, 1, 6, 9, 0)
CASES_DAY = date(2030, 1, 7)

STATUS_CREATED = "EŞİK AŞILDI — YEDEK TASLAĞI OLUŞTURULDU"
STATUS_NO_CANDIDATE = "EŞİK AŞILDI — UYGUN YEDEK ADAYI BULUNAMADI"
STATUS_NOT_TRIGGERED = "EŞİK AŞILMADI — YEDEK TASLAĞI OLUŞTURULMADI"
STATUS_RISK_UNKNOWN = "RİSK BİLİNMİYOR — KURAL DEĞERLENDİRİLEMEDİ"


def exceeds_bonus_backup_threshold(probability: float | None) -> bool | None:
    """Kesin %70 bonus kuralı: yalnız `probability > 0.70` olduğunda True."""
    if probability is None:
        return None
    return float(probability) > BONUS_BACKUP_THRESHOLD


class ConflictCheckItem(Schema):
    candidate_request_id: str
    patient_id: int
    eligible: bool
    rejection_codes: list[str]
    note: str


class BonusBackupEvaluation(Schema):
    threshold: float = BONUS_BACKUP_THRESHOLD
    primary_appointment_id: int
    primary_probability: float | None
    triggered: bool
    status_label: Literal[
        "EŞİK AŞILDI — YEDEK TASLAĞI OLUŞTURULDU",
        "EŞİK AŞILDI — UYGUN YEDEK ADAYI BULUNAMADI",
        "EŞİK AŞILMADI — YEDEK TASLAĞI OLUŞTURULMADI",
        "RİSK BİLİNMİYOR — KURAL DEĞERLENDİRİLEMEDİ",
    ]
    backup_patient_id: int | None = None
    backup_request_id: str | None = None
    backup_model_probability: float | None = None
    proposal: ProposalResponse | None = None
    conflict_checks: list[ConflictCheckItem] = []
    reason: str
    simulation_only: Literal[True] = True
    requires_human_approval: Literal[True] = True
    automatically_approved: Literal[False] = False


class DemoCaseSummary(Schema):
    case_id: str
    label: str
    description: str
    patient_id: int
    appointment_id: int
    doctor_id: int
    appointment_time: datetime
    prediction_time: datetime
    status: Literal["known", "risk_unknown"]
    probability: float | None
    risk_level: str | None
    bonus_status_label: str
    fixture_id: Literal["independent-cases-v1"] = CASES_FIXTURE_ID


class DemoCaseListResponse(Schema):
    demo_only: Literal[True] = True
    fixture_id: Literal["independent-cases-v1"] = CASES_FIXTURE_ID
    bonus_threshold: float = BONUS_BACKUP_THRESHOLD
    cases: list[DemoCaseSummary]


class DemoCaseDetailResponse(Schema):
    demo_only: Literal[True] = True
    fixture_id: Literal["independent-cases-v1"] = CASES_FIXTURE_ID
    case_id: str
    label: str
    description: str
    patient_id: int
    doctor_id: int
    appointment_time: datetime
    prediction: RiskResponse
    feature_values: dict[str, str | int | float | None]
    bonus_backup: BonusBackupEvaluation
    provenance: Provenance
    simulation_only: Literal[True] = True
    requires_human_approval: Literal[True] = True
    automatically_approved: Literal[False] = False


class DemoPerformanceResponse(Schema):
    demo_only: Literal[True] = True
    evaluation_source: str
    secondary_source: str
    model_name: str
    report_model_version: str
    active_model_version: str | None
    model_versions_match: bool
    evaluation_threshold: float
    test_count: int
    confusion_matrix: list[list[int]]
    accuracy: float
    precision: float
    recall: float
    f1: float
    roc_auc: float
    pr_auc_ap: float
    brier_score: float
    threshold_disclaimer: str


_CASE_SPECS: tuple[dict[str, Any], ...] = (
    {
        "case_id": "case-9001-dusuk",
        "label": "Hasta #9001 / Randevu #9001 — Temel E2E Örneği (Düşük Risk)",
        "description": (
            "Mevcut bağımsız E2E demo hastası (2030-01-07 09:00). "
            "Gerçek LogisticRegression tahmini ile düşük risk bandında kalır."
        ),
        "patient_id": 9001,
        "appointment_id": 9001,
        "doctor_id": 901,
        "appointment_time": datetime(2030, 1, 7, 9, 0),
        "has_full_clinic": False,
    },
    {
        "case_id": "case-9002-cok-dusuk",
        "label": "Hasta #9002 / Randevu #9002 — Düzenli Katılım Profili (Düşük Risk)",
        "description": (
            "Kronik hastalığı bulunan ve geçmiş gelmeme kaydı olmayan "
            "sentetik hasta (2030-01-07 08:15)."
        ),
        "patient_id": 9002,
        "appointment_id": 9002,
        "doctor_id": 901,
        "appointment_time": datetime(2030, 1, 7, 8, 15),
        "has_full_clinic": False,
    },
    {
        "case_id": "case-9010-orta",
        "label": "Hasta #9010 / Randevu #9010 — Orta Risk Profili",
        "description": (
            "35 gün bekleme süresi, 22 km mesafe ve geçmiş gelmeme geçmişiyle "
            "orta risk bandındaki bağımsız sentetik hasta (2030-01-07 09:00)."
        ),
        "patient_id": 9010,
        "appointment_id": 9010,
        "doctor_id": 902,
        "appointment_time": datetime(2030, 1, 7, 9, 0),
        "has_full_clinic": False,
    },
    {
        "case_id": "case-9021-yuksek-bonus",
        "label": (
            "Hasta #9021 / Randevu #9021 — Yüksek Risk (>%70 Bonus Yedek Senaryosu)"
        ),
        "description": (
            "50 gün bekleme, 42 km mesafe ve geçmiş 6 gelmeme kaydı ile "
            "mevcut modelden gerçek >%70 tahmin alan ve dolu sentetik klinikte "
            "deneysel yedek taslağını tetikleyen sentetik senaryo (2030-01-07 09:00)."
        ),
        "patient_id": 9021,
        "appointment_id": 9021,
        "doctor_id": 903,
        "appointment_time": datetime(2030, 1, 7, 9, 0),
        "has_full_clinic": True,
    },
    {
        "case_id": "case-9030-bilinmiyor",
        "label": "Hasta #9030 / Randevu #9030 — Bilinmeyen Risk (24 Saat Kuralı)",
        "description": (
            "2030-01-08 09:00 tarihli randevu; 2030-01-06 09:00 veri anında "
            "24 saatlik tahmin penceresine henüz ulaşılmadığı için "
            "probability=null döner."
        ),
        "patient_id": 9030,
        "appointment_id": 9030,
        "doctor_id": 901,
        "appointment_time": datetime(2030, 1, 8, 9, 0),
        "has_full_clinic": False,
    },
)


def create_cases_fixture(path: Path) -> None:
    """Seçilebilir demo vakaları ve dolu klinik yedek senaryosu için bağımsız DB."""
    with path.open("xb"):
        pass
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.executescript(
            Path(__file__).with_name("schema_v102.sql").read_text(encoding="utf-8")
        )
        connection.execute(
            "INSERT INTO veri_bilgisi VALUES (1, ?, 42)",
            (CASES_SNAPSHOT.isoformat(sep=" "),),
        )
        connection.execute(
            "INSERT INTO branslar VALUES (1, 'Demo Dahiliye', 15, 18, NULL, NULL)"
        )
        connection.execute(
            "INSERT INTO hastaneler VALUES "
            "(901, 'Bağımsız Demo Hastanesi', 'DEVLET', 'Ankara', 'Demo', 39.9, 32.8)"
        )
        connection.executemany(
            "INSERT INTO doktorlar VALUES (?, 'Sentetik', 'Demo', "
            "'Uzm. Dr.', 1, 901, 1)",
            [(901,), (902,), (903,), (904,)],
        )
        # Bağımsız sentetik hastalar (kaynak kohorttan hiçbir kayıt alınmaz)
        connection.executemany(
            "INSERT INTO hastalar VALUES (?, 'Sentetik', 'Demo', ?, ?, NULL, "
            "'Ankara', 'Demo', 39.9, 32.8, ?, 'WEB', '2029-01-01')",
            [
                (9001, "E", "1994-06-10", None),
                (9002, "K", "1975-02-12", "Diyabet"),
                (9003, "E", "2000-03-20", None),
                (9010, "E", "2000-08-15", None),
                (9021, "E", "2005-05-10", None),
                (9022, "K", "1982-03-14", None),
                (9023, "E", "1978-11-20", "Hipertansiyon"),
                (9024, "K", "1990-07-04", None),
                (9030, "K", "1988-09-12", None),
                (9050, "K", "1974-04-18", "Diyabet"),  # Uygun yedek adayı
                (9051, "E", "1986-01-25", None),  # 09:00'da çakışan aday
            ],
        )

        # Doktor 901, 902, 904: normal 08:00-16:00 takvim
        normal_days = [
            "2029-10-10",
            "2029-10-20",
            "2029-11-05",
            "2029-11-15",
            "2029-12-01",
            "2029-12-10",
            "2029-12-20",
            "2030-01-03",
            "2030-01-04",
            CASES_DAY.isoformat(),
            "2030-01-08",
        ]
        connection.executemany(
            "INSERT INTO doktor_takvimi VALUES "
            "(?, ?, '08:00', '16:00', '12:00', '13:00', 15, 28, 1)",
            [(doc, day) for doc in (901, 902, 904) for day in normal_days],
        )
        # Doktor 903: Bonus >%70 senaryosu için 09:00-10:00 (4 slot, %100 dolu klinik)
        connection.execute(
            "INSERT INTO doktor_takvimi VALUES "
            "(903, ?, '09:00', '10:00', NULL, NULL, 15, 4, 1)",
            (CASES_DAY.isoformat(),),
        )

        # Geçmiş olaylar (tümü 2030-01-06 09:00 veri anından kesin önce)
        history_rows = [
            # Hasta 9001 geçmişi (mevcut E2E fixture ile birebir aynı)
            (
                8801,
                9001,
                901,
                "2029-12-20 10:00:00",
                "2030-01-03 08:00:00",
                "GELDI",
                None,
                None,
                7.5,
            ),
            (
                8802,
                9001,
                901,
                "2029-12-20 10:00:00",
                "2030-01-04 08:00:00",
                "GELMEDI",
                None,
                None,
                7.5,
            ),
            (
                8803,
                9001,
                901,
                "2029-12-20 10:00:00",
                "2030-01-04 08:15:00",
                "IPTAL",
                "2030-01-02 10:00:00",
                "WEB",
                7.5,
            ),
            # Hasta 9010 geçmişi (3 GELMEDI + 1 GELDI + 1 IPTAL)
            (
                8810,
                9010,
                901,
                "2029-10-01 09:00:00",
                "2029-10-10 09:00:00",
                "GELDI",
                None,
                None,
                22.0,
            ),
            (
                8811,
                9010,
                901,
                "2029-10-12 09:00:00",
                "2029-10-20 09:00:00",
                "GELMEDI",
                None,
                None,
                22.0,
            ),
            (
                8812,
                9010,
                901,
                "2029-10-25 09:00:00",
                "2029-11-05 09:00:00",
                "GELMEDI",
                None,
                None,
                22.0,
            ),
            (
                8813,
                9010,
                901,
                "2029-11-08 09:00:00",
                "2029-11-15 09:00:00",
                "GELMEDI",
                None,
                None,
                22.0,
            ),
            (
                8814,
                9010,
                901,
                "2029-11-20 09:00:00",
                "2029-12-01 09:00:00",
                "IPTAL",
                "2029-11-25 09:00:00",
                "WEB",
                22.0,
            ),
            # Hasta 9021 geçmişi (6 GELMEDI + 1 GELDI = 7 önceki randevu)
            (
                8821,
                9021,
                901,
                "2029-10-01 08:00:00",
                "2029-10-10 10:00:00",
                "GELDI",
                None,
                None,
                42.0,
            ),
            (
                8822,
                9021,
                901,
                "2029-10-11 08:00:00",
                "2029-10-20 10:00:00",
                "GELMEDI",
                None,
                None,
                42.0,
            ),
            (
                8823,
                9021,
                901,
                "2029-10-21 08:00:00",
                "2029-11-05 10:00:00",
                "GELMEDI",
                None,
                None,
                42.0,
            ),
            (
                8824,
                9021,
                901,
                "2029-11-06 08:00:00",
                "2029-11-15 10:00:00",
                "GELMEDI",
                None,
                None,
                42.0,
            ),
            (
                8825,
                9021,
                901,
                "2029-11-16 08:00:00",
                "2029-12-01 10:00:00",
                "GELMEDI",
                None,
                None,
                42.0,
            ),
            (
                8826,
                9021,
                901,
                "2029-12-02 08:00:00",
                "2029-12-10 10:00:00",
                "GELMEDI",
                None,
                None,
                42.0,
            ),
            (
                8827,
                9021,
                901,
                "2029-12-11 08:00:00",
                "2029-12-20 10:00:00",
                "GELMEDI",
                None,
                None,
                42.0,
            ),
        ]

        active_rows = [
            # Vaka 1: 9001 (temel E2E, p ≈ 0.2404)
            (
                9001,
                9001,
                901,
                "2029-12-20 10:00:00",
                "2030-01-07 09:00:00",
                "BEKLIYOR",
                None,
                None,
                7.5,
            ),
            # Vaka 2: 9002 (düşük risk, p ≈ 0.1411)
            (
                9002,
                9002,
                901,
                "2029-12-20 10:00:00",
                "2030-01-07 08:15:00",
                "BEKLIYOR",
                None,
                None,
                7.5,
            ),
            # Vaka 3: 9010 (orta risk, p ≈ 0.5395)
            (
                9010,
                9010,
                902,
                "2029-12-03 09:00:00",
                "2030-01-07 09:00:00",
                "BEKLIYOR",
                None,
                None,
                22.0,
            ),
            # Vaka 4: Doktor 903 tam dolu klinik (09:00, 09:15, 09:30, 09:45)
            (
                9021,
                9021,
                903,
                "2029-11-18 09:00:00",
                "2030-01-07 09:00:00",
                "BEKLIYOR",
                None,
                None,
                42.0,
            ),
            (
                9022,
                9022,
                903,
                "2029-12-28 09:00:00",
                "2030-01-07 09:15:00",
                "BEKLIYOR",
                None,
                None,
                5.0,
            ),
            (
                9023,
                9023,
                903,
                "2029-12-28 09:00:00",
                "2030-01-07 09:30:00",
                "BEKLIYOR",
                None,
                None,
                6.0,
            ),
            (
                9024,
                9024,
                903,
                "2029-12-28 09:00:00",
                "2030-01-07 09:45:00",
                "BEKLIYOR",
                None,
                None,
                8.0,
            ),
            # Vaka 5: 9030 (2030-01-08 -> 24 saat penceresine henüz ulaşılmadı)
            (
                9030,
                9030,
                901,
                "2029-12-25 09:00:00",
                "2030-01-08 09:00:00",
                "BEKLIYOR",
                None,
                None,
                10.0,
            ),
            # Çakışan yedek adayı 9051'in aynı saatte (09:00) başka doktorda randevusu
            (
                9051,
                9051,
                904,
                "2029-12-25 09:00:00",
                "2030-01-07 09:00:00",
                "BEKLIYOR",
                None,
                None,
                9.0,
            ),
        ]

        connection.executemany(
            "INSERT INTO randevular (randevu_id, hasta_id, doktor_id, brans_id, "
            "hastane_id, olusturma_zamani, randevu_zamani, durum, iptal_zamani, "
            "iptal_kanali, kaynak, mesafe_km) "
            "VALUES (?, ?, ?, 1, 901, ?, ?, ?, ?, ?, 'NORMAL', ?)",
            [*history_rows, *active_rows],
        )

        if connection.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise ValueError("Demo vakaları SQLite bütünlük kontrolü başarısız.")
        if connection.execute("PRAGMA foreign_key_check").fetchall():
            raise ValueError("Demo vakaları SQLite yabancı anahtar kontrolü başarısız.")
        if connection.execute("PRAGMA user_version").fetchone() != (102,):
            raise ValueError("Demo vakaları şeması v1.2 olmalı.")


def _backup_candidate_model_risk(
    settings: Settings,
    target_start: datetime,
) -> tuple[float, Risk]:
    """Yedek adayının (Hasta #9050) gerçek model olasılığını ayrı geçici DB'de ölç."""
    with TemporaryDirectory(prefix="mhrs-backup-risk-") as tmpdir:
        db = Path(tmpdir) / "backup_eval.db"
        with db.open("xb"):
            pass
        with closing(sqlite3.connect(db)) as conn, conn:
            conn.executescript(
                Path(__file__).with_name("schema_v102.sql").read_text(encoding="utf-8")
            )
            conn.execute(
                "INSERT INTO veri_bilgisi VALUES (1, ?, 42)",
                (CASES_SNAPSHOT.isoformat(sep=" "),),
            )
            conn.execute(
                "INSERT INTO branslar VALUES (1, 'Demo Dahiliye', 15, 18, NULL, NULL)"
            )
            conn.execute(
                "INSERT INTO hastaneler VALUES "
                "(901, 'Bağımsız Demo Hastanesi', 'DEVLET', 'Ankara', 'Demo', "
                "39.9, 32.8)"
            )
            conn.execute(
                "INSERT INTO doktorlar VALUES (903, 'Sentetik', 'Demo', "
                "'Uzm. Dr.', 1, 901, 1)"
            )
            conn.execute(
                "INSERT INTO hastalar VALUES (9050, 'Sentetik', 'Yedek', 'K', "
                "'1974-04-18', NULL, 'Ankara', 'Demo', 39.9, 32.8, 'Diyabet', "
                "'WEB', '2029-01-01')"
            )
            conn.execute(
                "INSERT INTO doktor_takvimi VALUES "
                "(903, ?, '09:00', '10:00', NULL, NULL, 15, 4, 1)",
                (CASES_DAY.isoformat(),),
            )
            conn.execute(
                "INSERT INTO randevular (randevu_id, hasta_id, doktor_id, brans_id, "
                "hastane_id, olusturma_zamani, randevu_zamani, durum, kaynak, "
                "mesafe_km) VALUES (9950, 9050, 903, 1, 901, '2030-01-02 09:00:00', "
                "?, 'BEKLIYOR', 'NORMAL', 4.5)",
                (target_start.isoformat(sep=" "),),
            )
        eval_service = ApiService(replace(settings, database=db))
        risk_resp = eval_service.risk(9950)
        if risk_resp.status != "known" or risk_resp.probability is None:
            raise ValueError("Yedek adayı için gerçek model olasılığı üretilemedi.")
        return (
            float(risk_resp.probability),
            Risk(
                probability=float(risk_resp.probability),
                source="model",
                known_at=risk_resp.prediction_time.replace(tzinfo=None),
                valid_for_start=target_start,
                model_version=risk_resp.model_version,
                reason="Yedek adayının mevcut LogisticRegression tahmini.",
            ),
        )


def _evaluate_bonus_backup(
    database: Path,
    case_service: ApiService,
    settings: Settings,
    spec: dict[str, Any],
    prediction: RiskResponse,
) -> BonusBackupEvaluation:
    """Mevcut `standby_options` ve `eligibility` ile %70 yedek kuralını değerlendir."""
    appointment_id = int(spec["appointment_id"])
    probability = prediction.probability
    triggered = exceeds_bonus_backup_threshold(probability)

    if triggered is None:
        return BonusBackupEvaluation(
            primary_appointment_id=appointment_id,
            primary_probability=None,
            triggered=False,
            status_label=STATUS_RISK_UNKNOWN,
            reason=(
                "Birincil randevunun riski bilinmiyor (probability=null); "
                "%70 yedek kuralı değerlendirilemedi ve olasılık uydurulmadı."
            ),
        )

    if not triggered:
        return BonusBackupEvaluation(
            primary_appointment_id=appointment_id,
            primary_probability=probability,
            triggered=False,
            status_label=STATUS_NOT_TRIGGERED,
            reason=(
                f"Gerçek model olasılığı ({probability:.4f}) > "
                f"{BONUS_BACKUP_THRESHOLD:.2f} eşiğini aşmadığından deneysel "
                "yedek taslağı oluşturulmadı."
            ),
        )

    # Eşik aşıldı (probability > 0.70): mevcut çizelgeleme motorunu çağır.
    doctor_id = int(spec["doctor_id"])
    target_start: datetime = spec["appointment_time"]
    state = case_service.state(doctor_id, target_start.date(), enrich=True)
    primary_booking = next(
        (b for b in state.bookings if b.booking_id == str(appointment_id)),
        None,
    )
    if primary_booking is None:
        return BonusBackupEvaluation(
            primary_appointment_id=appointment_id,
            primary_probability=probability,
            triggered=True,
            status_label=STATUS_NO_CANDIDATE,
            reason="Birincil randevu sentetik takvimde bulunamadı.",
        )

    conflict_checks: list[ConflictCheckItem] = []

    # 1) Çakışan aday (#9051): mevcut `eligibility` ile hasta çakışması kanıtı
    patient_conflict = load_patient(database, "9051")
    req_conflict = Request("YEDEK-9051", patient_conflict, 1)
    rej_conflict = list(eligibility(state, req_conflict, primary_booking.window))
    conflict_checks.append(
        ConflictCheckItem(
            candidate_request_id="YEDEK-9051",
            patient_id=9051,
            eligible=len(rej_conflict) == 0,
            rejection_codes=rej_conflict,
            note=(
                "Hasta #9051 aynı saatte başka doktorda randevulu olduğu için "
                "çakışma denetiminde reddedildi."
                if rej_conflict
                else "Uygun."
            ),
        )
    )

    # 2) Uygun yedek adayı (#9050): gerçek model riski + mevcut `standby_options`
    backup_prob, backup_risk = _backup_candidate_model_risk(settings, target_start)
    patient_ok = load_patient(database, "9050")
    req_ok = Request("YEDEK-9050", patient_ok, 1, risk=backup_risk)
    rej_ok = list(eligibility(state, req_ok, primary_booking.window))
    conflict_checks.append(
        ConflictCheckItem(
            candidate_request_id="YEDEK-9050",
            patient_id=9050,
            eligible=len(rej_ok) == 0,
            rejection_codes=rej_ok,
            note=(
                "Mesai, branş, yaş ve hasta çakışma kontrollerinden geçti."
                if not rej_ok
                else "Uygunluk kontrollerinden geçemedi."
            ),
        )
    )

    policy = Policy(allow_standby_proposals=True)
    standby_list = standby_options(state, req_ok, policy)
    matched = next(
        (p for p in standby_list if p.primary_booking_id == str(appointment_id)),
        None,
    )
    if matched is None:
        return BonusBackupEvaluation(
            primary_appointment_id=appointment_id,
            primary_probability=probability,
            triggered=True,
            status_label=STATUS_NO_CANDIDATE,
            conflict_checks=conflict_checks,
            reason=(
                "Eşik aşıldı ancak birlikte gelme sınırı, demo maliyeti veya "
                "kapasite kısıtlarını sağlayan uygun yedek adayı bulunamadı."
            ),
        )

    analysis = matched.analysis or {}
    pair_resp = PairResponse(
        both_show=float(analysis["both_show"]),
        exactly_one=float(analysis["exactly_one"]),
        neither_show=float(analysis["neither_show"]),
        joint_upper=float(analysis["joint_upper"]),
        expected_cost=float(analysis["expected_cost"]),
        cost_difference=float(analysis["cost_difference"]),
        independence_assumed=bool(analysis["independence_assumed"]),
    )
    proposal_resp = ProposalResponse(
        request_id=matched.request_id,
        doctor_id=matched.doctor_id,
        window=TimeWindow(
            start=aware(matched.window.start),
            end=aware(matched.window.end),
        ),
        kind="YEDEK_SIMULASYON",
        reason=" ".join(matched.reasons),
        provenance=Provenance(
            source="model",
            data_source="bagimsiz_fixture",
            data_time=aware(CASES_SNAPSHOT),
            decision_time=aware(CASES_SNAPSHOT),
            model_version=prediction.model_version,
        ),
        pressure=None,
        pair_analysis=pair_resp,
    )
    return BonusBackupEvaluation(
        primary_appointment_id=appointment_id,
        primary_probability=probability,
        triggered=True,
        status_label=STATUS_CREATED,
        backup_patient_id=9050,
        backup_request_id=matched.request_id,
        backup_model_probability=backup_prob,
        proposal=proposal_resp,
        conflict_checks=conflict_checks,
        reason=(
            f"Gerçek model olasılığı ({probability:.4f}) > "
            f"{BONUS_BACKUP_THRESHOLD:.2f} eşiğini aştı. Mevcut çizelgeleme "
            "motoru (`standby_options`) dolu sentetik klinikte çakışmasız ve "
            "birlikte gelme sınırına uygun deneysel yedek taslağı üretti."
        ),
    )


def build_demo_cases(service: ApiService) -> dict[str, DemoCaseDetailResponse]:
    """Tüm seçilebilir bağımsız demo vakalarını mevcut modelle bir kez hesapla."""
    service.require_model()
    details: dict[str, DemoCaseDetailResponse] = {}
    with TemporaryDirectory(prefix="mhrs-demo-cases-") as directory:
        database = Path(directory) / "cases.db"
        create_cases_fixture(database)
        case_service = ApiService(replace(service.settings, database=database))
        expected_features = list(FEATURES)

        for spec in _CASE_SPECS:
            appointment_id = int(spec["appointment_id"])
            with connect(database) as conn:
                frame, _ = audited_frame(conn, appointment_id)
            feat_df = feature_frame(frame)
            if list(feat_df.columns) != expected_features:
                raise ValueError("Demo vaka özellikleri eğitim şemasıyla uyuşmuyor.")
            prediction = RiskResponse.model_validate(
                fixture_provenance(case_service.risk(appointment_id))
            )
            bonus = _evaluate_bonus_backup(
                database, case_service, service.settings, spec, prediction
            )
            prov = Provenance(
                source=prediction.provenance.source,
                data_source="bagimsiz_fixture",
                data_time=aware(CASES_SNAPSHOT),
                decision_time=aware(CASES_SNAPSHOT),
                model_version=prediction.model_version,
            )
            details[spec["case_id"]] = DemoCaseDetailResponse(
                case_id=spec["case_id"],
                label=spec["label"],
                description=spec["description"],
                patient_id=int(spec["patient_id"]),
                doctor_id=int(spec["doctor_id"]),
                appointment_time=aware(spec["appointment_time"]),
                prediction=prediction,
                feature_values=feat_df.iloc[0].to_dict(),
                bonus_backup=bonus,
                provenance=prov,
            )
    return details


def summarize_demo_cases(
    details: dict[str, DemoCaseDetailResponse],
) -> DemoCaseListResponse:
    """Vaka sözlüğünden özet liste yanıtı üret."""
    summaries = [
        DemoCaseSummary(
            case_id=item.case_id,
            label=item.label,
            description=item.description,
            patient_id=item.patient_id,
            appointment_id=item.prediction.appointment_id,
            doctor_id=item.doctor_id,
            appointment_time=item.appointment_time,
            prediction_time=item.prediction.prediction_time,
            status=item.prediction.status,
            probability=item.prediction.probability,
            risk_level=item.prediction.risk_level,
            bonus_status_label=item.bonus_backup.status_label,
        )
        for item in details.values()
    ]
    return DemoCaseListResponse(cases=summaries)


def load_locked_performance(service: ApiService) -> DemoPerformanceResponse:
    """Yalnız kilitli değerlendirme raporlarını oku; yeniden eğitim/test yapma."""
    root = Path(__file__).resolve().parents[3]
    nihai_path = root / "reports" / "degerlendirme" / "nihai_sonuc.json"
    egitim_path = root / "reports" / "egitim.json"

    nihai = json.loads(nihai_path.read_text(encoding="utf-8"))
    egitim = json.loads(egitim_path.read_text(encoding="utf-8"))

    tm = nihai["test_metrikleri"]
    cm = tm["confusion_matrix"]
    tn, fp = int(cm[0][0]), int(cm[0][1])
    fn, tp = int(cm[1][0]), int(cm[1][1])
    total = tn + fp + fn + tp
    accuracy = (tn + tp) / total if total > 0 else 0.0

    report_version = str(egitim["metadata"]["model_version"])
    model_name = str(egitim["metadata"]["selected_model"])
    active_version: str | None = None
    try:
        active_version = service.model_info().model_version
    except Exception:
        active_version = None

    return DemoPerformanceResponse(
        evaluation_source=(
            "reports/degerlendirme/nihai_sonuc.json (reports/MODEL_DEGERLENDIRME.md)"
        ),
        secondary_source="reports/egitim.json (reports/SONUCLAR.md)",
        model_name=model_name,
        report_model_version=report_version,
        active_model_version=active_version,
        model_versions_match=(
            active_version is not None and active_version == report_version
        ),
        evaluation_threshold=float(tm["siniflama_esigi"]),
        test_count=total,
        confusion_matrix=[[tn, fp], [fn, tp]],
        accuracy=accuracy,
        precision=float(tm["precision"]),
        recall=float(tm["recall"]),
        f1=float(tm["f1"]),
        roc_auc=float(tm["roc_auc"]),
        pr_auc_ap=float(tm["pr_auc_ap"]),
        brier_score=float(tm["brier_score"]),
        threshold_disclaimer=(
            "Bu değerler mevcut kilitli model değerlendirme raporundan alınmıştır. "
            "0.19 sınıflama eşiği yalnız performans değerlendirmesi için "
            "kullanılmıştır; operasyonel veya klinik karar kuralı değildir."
        ),
    )
