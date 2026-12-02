"""Planlama bittikten sonra ortak rastgele sayılarla günü gerçekleştirme."""

import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import numpy as np

from mhrs_noshow.scheduling.domain import Booking, Plan, Window, usable_risk
from mhrs_noshow.scheduling.engine import conflicts
from mhrs_noshow.scheduling.overbooking import Costs

DEFAULT_COSTS = Costs()


@dataclass(frozen=True)
class Realization:
    attends: bool
    service_minutes: float

    def __post_init__(self) -> None:
        if (
            type(self.attends) is not bool
            or not math.isfinite(self.service_minutes)
            or self.service_minutes <= 0
        ):
            raise ValueError(
                "Gerçekleşme boolean ve pozitif sonlu hizmet süresi gerektirir."
            )


def participant_key(booking: Booking) -> str:
    """Aynı aday farklı stratejide normal/yedek olsa da aynı rastgele çekilişi alır."""
    if booking.origin in ("normal_oneri", "yedek_senaryo"):
        return "aday:" + booking.booking_id.split(":", 1)[1]
    return "mevcut:" + booking.booking_id


def own_bookings(plan: Plan) -> tuple[Booking, ...]:
    return tuple(
        b
        for b in plan.state.bookings
        if b.doctor_id == plan.state.calendar.doctor_id and not b.cancelled
    )


def service_start(
    start: datetime, minutes: float, pauses: tuple[Window, ...]
) -> datetime:
    """Hizmet bölünmez; molaya taşacaksa mola sonuna ertelenir."""
    for pause in sorted(pauses, key=lambda p: p.start):
        if start < pause.end and start + timedelta(minutes=minutes) > pause.start:
            start = pause.end
    return start


def regular_overlap(window: Window, hours: Window, pauses: tuple[Window, ...]) -> float:
    start, end = max(window.start, hours.start), min(window.end, hours.end)
    if end <= start:
        return 0.0
    total = (end - start).total_seconds() / 60
    for pause in pauses:
        overlap_start, overlap_end = max(start, pause.start), min(end, pause.end)
        if overlap_end > overlap_start:
            total -= (overlap_end - overlap_start).total_seconds() / 60
    return total


def simulate_day(
    plan: Plan,
    outcomes: dict[str, Realization],
    capacity: int = 1,
    costs: Costs = DEFAULT_COSTS,
) -> dict[str, float]:
    """Sonuçlar yalnız tamamlanmış plan üzerinde kullanılır; DB etiketi okunmaz."""
    if type(capacity) is not int or capacity < 1:
        raise ValueError("Paralel sanal kaynak sayısı pozitif tam sayı olmalı.")
    calendar = plan.state.calendar
    if not calendar.working or not calendar.active or calendar.closure_reason:
        raise ValueError("Çalışmayan doktor günü gerçekleştirilemez.")
    bookings = own_bookings(plan)
    if any(participant_key(b) not in outcomes for b in bookings):
        raise ValueError("Gerçekleştirme girdisinde eksik katılım var.")
    attending = [b for b in bookings if outcomes[participant_key(b)].attends]
    attending.sort(key=lambda b: (b.window.start, b.extra, b.booking_id))
    ready = [calendar.hours.start] * capacity
    busy, waits, queue_events = 0.0, [], 0
    for booking in attending:
        draw = outcomes[participant_key(booking)]
        server = min(range(capacity), key=lambda index: (ready[index], index))
        if ready[server] > booking.window.start:
            queue_events += 1
        begin = service_start(
            max(ready[server], booking.window.start, calendar.hours.start),
            draw.service_minutes,
            calendar.breaks,
        )
        end = begin + timedelta(minutes=draw.service_minutes)
        busy += regular_overlap(Window(begin, end), calendar.hours, calendar.breaks)
        waits.append((begin - booking.window.start).total_seconds() / 60)
        ready[server] = end
    available = capacity * calendar.working_minutes
    if available <= 0:
        raise ValueError("Pozitif çalışma kapasitesi yok.")
    idle = max(0.0, available - busy)
    overtime = sum(
        max(0.0, (end - calendar.hours.end).total_seconds() / 60) for end in ready
    )
    simultaneous = sum(
        left.window.start == right.window.start
        for index, left in enumerate(attending)
        for right in attending[index + 1 :]
    )
    cost = (
        queue_events * costs.collision_event
        + idle * costs.idle_minute
        + sum(waits) * costs.waiting_minute
        + overtime * costs.overtime_minute
    )
    return {
        "kapasite_kullanim_orani": busy / available,
        "bos_doktor_dk": idle,
        "cakisma_sayisi": float(queue_events),
        "cakisma_orani": queue_events / len(attending) if attending else 0.0,
        "fazla_mesai_dk": overtime,
        "ortalama_bekleme_dk": float(np.mean(waits)) if waits else 0.0,
        "toplam_bekleme_dk": float(sum(waits)),
        "katilan_hasta": float(len(attending)),
        "yedek_oneri_sayisi": float(
            sum(p.kind == "YEDEK_SIMULASYON" for p in plan.proposals)
        ),
        "atanamayan_talep": float(len(plan.unassigned)),
        "planli_cakisma_cifti": float(len(conflicts(bookings))),
        "ayni_saat_cift_gelme": float(simultaneous),
        "demo_maliyet": cost,
    }


def monte_carlo(
    plans: tuple[Plan, ...],
    repeats: int = 1000,
    seed: int = 42,
    capacity: int = 1,
    common_shock: float = 0.0,
    service_scale: float = 1.0,
    costs: Costs = DEFAULT_COSTS,
) -> dict[str, Any]:
    """Marjinalleri koruyan ortak şok ve stratejiler arasında eşlenik çekilişler."""
    if type(repeats) is not int or repeats < 2 or type(seed) is not int or seed < 0:
        raise ValueError("Tekrar en az 2 ve seed negatif olmayan tam sayı olmalı.")
    if not math.isfinite(common_shock) or not 0 <= common_shock <= 1:
        raise ValueError("Ortak şok payı 0..1 olmalı.")
    if not math.isfinite(service_scale) or service_scale <= 0:
        raise ValueError("Hizmet çarpanı pozitif sonlu olmalı.")
    if not plans or len({plan.strategy for plan in plans}) != len(plans):
        raise ValueError("Strateji adları dolu ve tekil olmalı.")
    universe = sorted(
        {participant_key(b) for plan in plans for b in own_bookings(plan)}
    )
    for plan in plans:
        for b in own_bookings(plan):
            if (
                usable_risk(b.risk, b.window.start, plan.state.as_of).probability
                is None
            ):
                raise ValueError(
                    "Bilinmeyen/geçersiz riskle Monte Carlo yapılmadı; "
                    "senaryo girdisi gerekli."
                )
    indices = {key: index for index, key in enumerate(universe)}
    rng = np.random.default_rng(seed)
    rows: dict[str, list[dict[str, float]]] = {plan.strategy: [] for plan in plans}
    for _ in range(repeats):
        individual = rng.random(len(universe))
        common, use_common = rng.random(), rng.random() < common_shock
        arrival_draws = np.full(len(universe), common) if use_common else individual
        service_draws = rng.random(len(universe))
        for plan in plans:
            outcomes = {}
            for booking in own_bookings(plan):
                key = participant_key(booking)
                index = indices[key]
                factor = (
                    0.8
                    if service_draws[index] < 0.25
                    else (1.0 if service_draws[index] < 0.75 else 1.4)
                )
                outcomes[key] = Realization(
                    bool(arrival_draws[index] < 1 - booking.risk.probability),
                    booking.window.minutes * factor * service_scale,
                )
            rows[plan.strategy].append(simulate_day(plan, outcomes, capacity, costs))
    arrays = {
        name: {
            metric: np.array([row[metric] for row in values]) for metric in values[0]
        }
        for name, values in rows.items()
    }
    summaries, differences = [], []
    base = plans[0].strategy
    for strategy, metrics in arrays.items():
        for metric, values in metrics.items():
            standard_error = float(values.std(ddof=1) / np.sqrt(repeats))
            summaries.append(
                {
                    "strateji": strategy,
                    "metrik": metric,
                    "ortalama": float(values.mean()),
                    "mc_standart_hata": standard_error,
                    "gun_p05": float(np.quantile(values, 0.05)),
                    "gun_p95": float(np.quantile(values, 0.95)),
                }
            )
            if strategy != base:
                delta = values - arrays[base][metric]
                half = float(1.96 * delta.std(ddof=1) / np.sqrt(repeats))
                differences.append(
                    {
                        "strateji": f"{strategy}-{base}",
                        "metrik": metric,
                        "ortalama_fark": float(delta.mean()),
                        "mc_alt95": float(delta.mean() - half),
                        "mc_ust95": float(delta.mean() + half),
                    }
                )
    return {
        "repeats": repeats,
        "seed": seed,
        "capacity": capacity,
        "common_shock": common_shock,
        "service_scale": service_scale,
        "probability_source": sorted(
            {b.risk.source for plan in plans for b in own_bookings(plan)}
        ),
        "summaries": summaries,
        "differences": differences,
        "scope": (
            "Model varsayımlarına bağlı sentetik stres testi; "
            "ileri dönem başarısı değildir."
        ),
    }
