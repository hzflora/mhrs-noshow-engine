"""Sonuç etiketleri taşımayan, değişmez planlama veri sözleşmeleri."""

import math
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Literal


def local_time(value: datetime) -> None:
    """Şemanın Europe/Istanbul yerel, saat dilimsiz zaman sözleşmesini zorla."""
    if value.tzinfo is not None:
        raise ValueError("Zamanlar Europe/Istanbul yerel ve saat dilimsiz olmalı.")


@dataclass(frozen=True)
class Window:
    start: datetime
    end: datetime

    def __post_init__(self) -> None:
        local_time(self.start)
        local_time(self.end)
        if self.end <= self.start:
            raise ValueError("Zaman aralığının sonu başlangıcından sonra olmalı.")

    @property
    def minutes(self) -> float:
        return (self.end - self.start).total_seconds() / 60

    def overlaps(self, other: "Window") -> bool:
        """Yarı açık [başlangıç, bitiş); bitişik randevular çakışmaz."""
        return self.start < other.end and other.start < self.end


@dataclass(frozen=True)
class Risk:
    probability: float | None = None
    source: Literal["model", "senaryo", "bilinmiyor"] = "bilinmiyor"
    known_at: datetime | None = None
    valid_for_start: datetime | None = None
    model_version: str | None = None
    reason: str = "Tahmin mevcut değil."

    def __post_init__(self) -> None:
        if self.source not in ("model", "senaryo", "bilinmiyor"):
            raise ValueError("Risk kaynağı model, senaryo veya bilinmiyor olmalı.")
        if self.source == "bilinmiyor":
            if self.probability is not None:
                raise ValueError("Bilinmeyen risk sayısal olasılık taşıyamaz.")
        elif (
            self.probability is None
            or not math.isfinite(self.probability)
            or not 0 <= self.probability <= 1
        ):
            raise ValueError("Bilinen risk sonlu ve 0..1 arasında olmalı.")
        if self.source != "bilinmiyor" and self.known_at is None:
            raise ValueError("Bilinen riskin bilgi zamanı gerekli.")
        if self.known_at is not None:
            local_time(self.known_at)
        if self.valid_for_start is not None:
            local_time(self.valid_for_start)
        if self.source == "model" and (
            not self.model_version or self.valid_for_start is None
        ):
            raise ValueError("Model riski sürüm ve geçerli randevu zamanı gerektirir.")


def usable_risk(risk: Risk, start: datetime, as_of: datetime) -> Risk:
    """Gelecek bilgi ve başka saate ait model skorunu yeniden kullanma."""
    if risk.source == "bilinmiyor":
        return risk
    if risk.known_at is None or risk.known_at > as_of:
        return Risk(reason="Risk bilgisi karar anında henüz bilinmiyor.")
    if risk.source == "model" and (
        risk.valid_for_start != start
        or risk.known_at != start - timedelta(hours=24)
        or not start - timedelta(hours=24) <= as_of < start
    ):
        return Risk(reason="Model skoru bu saat için 24 saat sözleşmesine uymuyor.")
    return risk


@dataclass(frozen=True)
class DoctorDay:
    doctor_id: int
    branch_id: int
    hospital_id: int
    hours: Window
    breaks: tuple[Window, ...]
    slot_minutes: int
    declared_slots: int
    working: bool = True
    active: bool = True
    age_min: int | None = None
    age_max: int | None = None
    required_sex: str | None = None
    closure_reason: str | None = None

    def __post_init__(self) -> None:
        if min(self.doctor_id, self.branch_id, self.hospital_id) < 1:
            raise ValueError("Doktor, branş ve hastane kimliği pozitif olmalı.")
        if type(self.slot_minutes) is not int or self.slot_minutes <= 0:
            raise ValueError("slot_minutes pozitif tam sayı olmalı.")
        if self.declared_slots < 0 or self.hours.start.date() != self.hours.end.date():
            raise ValueError("Günlük kapasite veya mesai tarihi geçersiz.")
        if self.required_sex not in (None, "K", "E"):
            raise ValueError("Branş cinsiyet kısıtı geçersiz.")
        if any(age is not None and age < 0 for age in (self.age_min, self.age_max)):
            raise ValueError("Branş yaş sınırları negatif olamaz.")
        if (
            self.age_min is not None
            and self.age_max is not None
            and self.age_min > self.age_max
        ):
            raise ValueError("Branş yaş alt sınırı üst sınırı aşamaz.")
        for index, pause in enumerate(self.breaks):
            if not self.hours.start <= pause.start < pause.end <= self.hours.end:
                raise ValueError("Mola mesai içinde olmalı.")
            if any(pause.overlaps(other) for other in self.breaks[:index]):
                raise ValueError("Molalar çakışamaz.")

    @property
    def working_minutes(self) -> float:
        return self.hours.minutes - sum(pause.minutes for pause in self.breaks)


@dataclass(frozen=True)
class Patient:
    patient_id: str
    birth_date: date
    sex: Literal["K", "E"]
    registered_at: date

    def __post_init__(self) -> None:
        if not self.patient_id or self.sex not in ("K", "E"):
            raise ValueError("Hasta kimliği veya cinsiyeti geçersiz.")
        if self.registered_at < self.birth_date:
            raise ValueError("Hasta kaydı doğumdan önce olamaz.")


@dataclass(frozen=True)
class Booking:
    booking_id: str
    patient_id: str
    doctor_id: int
    window: Window
    created_at: datetime
    cancelled: bool = False
    extra: bool = False
    risk: Risk = field(default_factory=Risk)
    origin: Literal["veritabani", "fixture", "normal_oneri", "yedek_senaryo"] = (
        "fixture"
    )

    def __post_init__(self) -> None:
        local_time(self.created_at)
        if not self.booking_id or not self.patient_id or self.doctor_id <= 0:
            raise ValueError("Randevu/hasta/doktor kimliği geçersiz.")
        if self.created_at > self.window.start:
            raise ValueError("Randevu başlangıçtan sonra oluşturulamaz.")


@dataclass(frozen=True)
class DayState:
    calendar: DoctorDay
    bookings: tuple[Booking, ...]
    as_of: datetime
    issues: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        local_time(self.as_of)
        if self.calendar.hours.start.date() < self.as_of.date():
            raise ValueError("Sonuç içeren geçmiş günler planlama girdisi olamaz.")
        if len({b.booking_id for b in self.bookings}) != len(self.bookings):
            raise ValueError("Randevu kimlikleri tekil olmalı.")
        if any(b.created_at > self.as_of for b in self.bookings):
            raise ValueError("Karar anından sonra oluşturulmuş kayıt var.")


@dataclass(frozen=True)
class Request:
    request_id: str
    patient: Patient
    branch_id: int
    risk: Risk = field(default_factory=Risk)
    duration_minutes: int | None = None
    allowed_window: Window | None = None

    def __post_init__(self) -> None:
        if not self.request_id or self.branch_id <= 0:
            raise ValueError("Talep kimliği ve branş gerekli.")
        if self.duration_minutes is not None and (
            type(self.duration_minutes) is not int or self.duration_minutes <= 0
        ):
            raise ValueError("Talep süresi pozitif tam sayı olmalı.")


@dataclass(frozen=True)
class Proposal:
    request_id: str
    patient_id: str
    doctor_id: int
    window: Window
    kind: Literal["NORMAL", "YEDEK_SIMULASYON"]
    reasons: tuple[str, ...]
    pressure: float | None = None
    primary_booking_id: str | None = None
    analysis: dict[str, object] | None = None

    @property
    def requires_human_approval(self) -> bool:
        return True

    @property
    def automatically_approved(self) -> bool:
        return False


@dataclass(frozen=True)
class Plan:
    strategy: str
    state: DayState
    proposals: tuple[Proposal, ...]
    unassigned: tuple[str, ...]
