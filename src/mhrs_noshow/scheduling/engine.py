"""Aralık denetimi, basit komşu yükü sezgiseli ve onaysız yedek taslakları."""

import math
import tomllib
from dataclasses import dataclass, field, replace
from datetime import timedelta
from pathlib import Path

from mhrs_noshow.scheduling.domain import (
    Booking,
    DayState,
    DoctorDay,
    Plan,
    Proposal,
    Request,
    Window,
    usable_risk,
)
from mhrs_noshow.scheduling.overbooking import Costs, pair_analysis


@dataclass(frozen=True)
class Policy:
    neighbor_minutes: int = 30
    allow_standby_proposals: bool = False
    max_standby_per_day: int = 2
    max_joint_show: float = 0.20
    dependence: float = 0.0
    costs: Costs = field(default_factory=Costs)

    def __post_init__(self) -> None:
        if type(self.neighbor_minutes) is not int or self.neighbor_minutes < 0:
            raise ValueError("Komşu pencere negatif olmayan tam sayı olmalı.")
        if type(self.max_standby_per_day) is not int or self.max_standby_per_day < 0:
            raise ValueError("Yedek üst sınırı negatif olmayan tam sayı olmalı.")
        if type(self.allow_standby_proposals) is not bool:
            raise ValueError("Yedek taslağı izni boolean olmalı.")
        if not math.isfinite(self.max_joint_show) or not 0 <= self.max_joint_show <= 1:
            raise ValueError("Birlikte gelme sınırı 0..1 olmalı.")
        if not math.isfinite(self.dependence) or not -1 <= self.dependence <= 1:
            raise ValueError("Bağımlılık parametresi -1..1 olmalı.")

    @classmethod
    def from_toml(cls, path: Path) -> "Policy":
        with path.open("rb") as stream:
            values = tomllib.load(stream)
        return cls(**{**values, "costs": Costs(**values.get("costs", {}))})


def slots(calendar: DoctorDay) -> tuple[Window, ...]:
    """Izgara mesai başlangıcına bağlıdır; mola sonrası yeniden başlamaz."""
    if not calendar.active or not calendar.working or calendar.closure_reason:
        return ()
    start, result = calendar.hours.start, []
    delta = timedelta(minutes=calendar.slot_minutes)
    while start + delta <= calendar.hours.end:
        window = Window(start, start + delta)
        if not any(window.overlaps(pause) for pause in calendar.breaks):
            result.append(window)
        start += delta
    return tuple(result)


def conflicts(bookings: tuple[Booking, ...]) -> list[dict[str, object]]:
    """İptaller hariç, tam süre aralığında doktor ve hasta çakışmalarını bul."""
    active = [booking for booking in bookings if not booking.cancelled]
    result = []
    for index, left in enumerate(active):
        for right in active[index + 1 :]:
            if not left.window.overlaps(right.window):
                continue
            kinds = []
            if left.doctor_id == right.doctor_id:
                kinds.append("DOKTOR")
            if left.patient_id == right.patient_id:
                kinds.append("HASTA")
            if kinds:
                result.append(
                    {
                        "left": left.booking_id,
                        "right": right.booking_id,
                        "kinds": kinds,
                        "marked_extra": left.extra or right.extra,
                    }
                )
    return result


def capacity_status(state: DayState) -> dict[str, object]:
    """Slot doluluğu ile gerçek hizmet kullanımını birbirine karıştırma."""
    windows = slots(state.calendar)
    own = [b for b in state.bookings if b.doctor_id == state.calendar.doctor_id]
    active = [b for b in own if not b.cancelled]
    occupied = sum(any(b.window.overlaps(window) for b in active) for window in windows)
    return {
        "slot_minutes_source": "doktor_takvimi.slot_dk",
        "inferred_service_duration": True,
        "calculated_slots": len(windows),
        "declared_slots": state.calendar.declared_slots,
        "declared_capacity_matches": len(windows) == state.calendar.declared_slots,
        "active_bookings": len(active),
        "cancelled_bookings": len(own) - len(active),
        "occupied_slots": occupied,
        "free_slots": len(windows) - occupied,
        "scheduled_occupancy": occupied / len(windows) if windows else None,
        "existing_conflicts": conflicts(tuple(active)),
        "off_grid_or_outside": [
            b.booking_id
            for b in active
            if b.window.start not in {w.start for w in windows}
            or b.window.end > state.calendar.hours.end
            or any(b.window.overlaps(pause) for pause in state.calendar.breaks)
        ],
    }


def eligibility(state: DayState, request: Request, window: Window) -> tuple[str, ...]:
    """Normal ve yedek senaryoların ortak klinik olmayan uygunluk kısıtları."""
    calendar, patient = state.calendar, request.patient
    reasons = []
    if not calendar.working or not calendar.active or calendar.closure_reason:
        reasons.append("DOKTOR_CALISMIYOR")
    if window.start <= state.as_of:
        reasons.append("TAHMIN_ANINDAN_SONRA_DEGIL")
    if not calendar.hours.start <= window.start < window.end <= calendar.hours.end:
        reasons.append("MESAI_DISI")
    if any(window.overlaps(pause) for pause in calendar.breaks):
        reasons.append("MOLA")
    grid_seconds = calendar.slot_minutes * 60
    if (window.start - calendar.hours.start).total_seconds() % grid_seconds:
        reasons.append("SLOT_IZGARASI")
    if request.branch_id != calendar.branch_id:
        reasons.append("BRANS_UYUSMAZLIGI")
    age = (
        window.start.year
        - patient.birth_date.year
        - (
            (window.start.month, window.start.day)
            < (patient.birth_date.month, patient.birth_date.day)
        )
    )
    if (
        age < 0
        or (calendar.age_min is not None and age < calendar.age_min)
        or (calendar.age_max is not None and age > calendar.age_max)
    ):
        reasons.append("YAS_UYGUN_DEGIL")
    if calendar.required_sex is not None and patient.sex != calendar.required_sex:
        reasons.append("CINSIYET_UYGUN_DEGIL")
    if patient.registered_at > state.as_of.date():
        reasons.append("HASTA_KAYDI_HENUZ_YOK")
    if (
        request.allowed_window
        and not request.allowed_window.start
        <= window.start
        < window.end
        <= request.allowed_window.end
    ):
        reasons.append("HASTA_ZAMAN_TERCIHI")
    if any(
        not b.cancelled
        and b.patient_id == patient.patient_id
        and b.window.overlaps(window)
        for b in state.bookings
    ):
        reasons.append("HASTA_CAKISMASI")
    return tuple(reasons)


def slot_rejections(
    state: DayState, request: Request, window: Window
) -> tuple[str, ...]:
    """Normal randevuda hekim çakışması istisnasız yasaktır."""
    reasons = list(eligibility(state, request, window))
    if window.minutes != (request.duration_minutes or state.calendar.slot_minutes):
        reasons.append("SURE_UYUSMAZLIGI")
    if any(
        not b.cancelled
        and b.doctor_id == state.calendar.doctor_id
        and b.window.overlaps(window)
        for b in state.bookings
    ):
        reasons.append("DOLU_SLOT")
    return tuple(reasons)


def alternatives(
    state: DayState,
    request: Request,
    risk_aware: bool = True,
    policy: Policy = Policy(),
) -> tuple[Proposal, ...]:
    """Birbirine alternatif seçenekler; topluca atama değildir."""
    candidates = []
    duration = request.duration_minutes or state.calendar.slot_minutes
    for slot in slots(state.calendar):
        window = Window(slot.start, slot.start + timedelta(minutes=duration))
        if slot_rejections(state, request, window):
            continue
        neighbors = [
            b
            for b in state.bookings
            if not b.cancelled
            and b.doctor_id == state.calendar.doctor_id
            and b.window.start < window.end + timedelta(minutes=policy.neighbor_minutes)
            and b.window.end > window.start - timedelta(minutes=policy.neighbor_minutes)
        ]
        risks = [usable_risk(b.risk, b.window.start, state.as_of) for b in neighbors]
        known = all(risk.probability is not None for risk in risks)
        pressure = (
            sum(1 - risk.probability for risk in risks if risk.probability is not None)
            if known
            else None
        )
        candidates.append(
            Proposal(
                request.request_id,
                request.patient.patient_id,
                state.calendar.doctor_id,
                window,
                "NORMAL",
                ("Mesai/mola, branş, hasta ve doktor çakışması kontrol edildi.",),
                pressure,
            )
        )
    complete = all(candidate.pressure is not None for candidate in candidates)
    if risk_aware and complete:
        candidates.sort(
            key=lambda candidate: (candidate.pressure, candidate.window.start)
        )
        reason = (
            "Komşu randevuların beklenen katılım yükü düşük olan boş saat önce; "
            "küresel optimum değildir."
        )
    else:
        candidates.sort(key=lambda candidate: candidate.window.start)
        reason = "Risk eksik veya klasik strateji; olasılık uydurmadan ilk uygun saat."
    return tuple(
        replace(candidate, reasons=(*candidate.reasons, reason))
        for candidate in candidates
    )


def standby_options(
    state: DayState, request: Request, policy: Policy = Policy()
) -> tuple[Proposal, ...]:
    """Yalnız dolu kapasitede, bilinen risklerle, insan onayına sunulan taslaklar."""
    if not policy.allow_standby_proposals or alternatives(
        state, request, False, policy
    ):
        return ()
    options = []
    for primary in state.bookings:
        if (
            primary.cancelled
            or primary.extra
            or primary.doctor_id != state.calendar.doctor_id
        ):
            continue
        window = primary.window
        duration = request.duration_minutes or state.calendar.slot_minutes
        if (
            window.minutes != duration
            or window not in slots(state.calendar)
            or eligibility(state, request, window)
        ):
            continue
        overlapping = [
            b
            for b in state.bookings
            if not b.cancelled
            and b.doctor_id == primary.doctor_id
            and b.window.overlaps(window)
        ]
        if len(overlapping) != 1:
            continue
        analysis = pair_analysis(
            usable_risk(primary.risk, window.start, state.as_of),
            usable_risk(request.risk, window.start, state.as_of),
            duration,
            policy.costs,
            dependence=policy.dependence,
        )
        if not analysis["known"]:
            continue
        if (
            float(analysis["joint_upper"]) > policy.max_joint_show + 1e-12
            or float(analysis["cost_difference"]) >= 0
        ):
            continue
        options.append(
            Proposal(
                request.request_id,
                request.patient.patient_id,
                primary.doctor_id,
                window,
                "YEDEK_SIMULASYON",
                (
                    "Yalnız deneysel taslak; mevcut randevu değiştirilmedi.",
                    "En kötü birlikte gelme sınırı ve demo maliyeti kontrol edildi.",
                    "İnsan onayı gerekli; otomatik onay verilmedi.",
                ),
                primary_booking_id=primary.booking_id,
                analysis=analysis,
            )
        )
    options.sort(
        key=lambda proposal: (
            float(proposal.analysis["expected_cost"]),
            proposal.window.start,
        )
    )
    return tuple(options)


def build_plan(
    state: DayState,
    requests: tuple[Request, ...],
    strategy: str,
    policy: Policy = Policy(),
) -> Plan:
    """Girdi sırasını (grup 5 önceliğini) koruyarak bellekte senaryo oluştur."""
    if strategy not in ("A", "B", "C"):
        raise ValueError("Strateji A, B veya C olmalı.")
    if len({r.request_id for r in requests}) != len(requests) or len(
        {r.patient.patient_id for r in requests}
    ) != len(requests):
        raise ValueError("Tekrarlanan talep/hasta adayına izin verilmez.")
    planned, proposals, remaining = state, [], []
    for request in requests:
        options = alternatives(planned, request, strategy != "A", policy)
        if options:
            proposal = options[0]
            booking = Booking(
                f"oneri:{request.request_id}",
                request.patient.patient_id,
                proposal.doctor_id,
                proposal.window,
                state.as_of,
                risk=usable_risk(request.risk, proposal.window.start, state.as_of),
                origin="normal_oneri",
            )
            planned = replace(planned, bookings=(*planned.bookings, booking))
            proposals.append(proposal)
        else:
            remaining.append(request)
    unassigned, standby_count = [], 0
    for request in remaining:
        options = (
            standby_options(planned, request, policy)
            if strategy == "C" and standby_count < policy.max_standby_per_day
            else ()
        )
        if not options:
            unassigned.append(
                f"{request.request_id}: uygun normal saat/yetkili yedek taslağı yok."
            )
            continue
        proposal = options[0]
        booking = Booking(
            f"yedek:{request.request_id}",
            request.patient.patient_id,
            proposal.doctor_id,
            proposal.window,
            state.as_of,
            extra=True,
            risk=usable_risk(request.risk, proposal.window.start, state.as_of),
            origin="yedek_senaryo",
        )
        planned = replace(planned, bookings=(*planned.bookings, booking))
        proposals.append(proposal)
        standby_count += 1
    return Plan(strategy, planned, tuple(proposals), tuple(unassigned))
