"""Mevcut eğitim/test verisinden türetilmeyen bağımsız sentetik senaryolar."""

import math
from dataclasses import replace
from datetime import date, datetime, timedelta

from mhrs_noshow.scheduling.domain import (
    Booking,
    DayState,
    DoctorDay,
    Patient,
    Request,
    Risk,
    Window,
)
from mhrs_noshow.scheduling.engine import Policy, build_plan, slots
from mhrs_noshow.scheduling.overbooking import Costs, pair_analysis


def independent_day(risk_offset: float = 0.0) -> tuple[DayState, tuple[Request, ...]]:
    """28 slot, 23 aktif kayıt, 1 iptal ve dışarıdan sıralı 8 aday."""
    if not math.isfinite(risk_offset) or not -1 <= risk_offset <= 1:
        raise ValueError("Senaryo risk farkı sonlu ve -1..1 olmalı.")
    start = datetime(2030, 1, 7, 8)
    as_of = start - timedelta(days=1)
    calendar = DoctorDay(
        1,
        1,
        1,
        Window(start, start + timedelta(hours=8)),
        (Window(start + timedelta(hours=4), start + timedelta(hours=5)),),
        15,
        28,
    )

    def risk(probability: float) -> Risk:
        return Risk(
            min(0.99, max(0.01, probability + risk_offset)),
            "senaryo",
            as_of,
            reason="Bağımsız fixture varsayımı; saat değişse de sabit marjinal risk.",
        )

    free = {2, 5, 10, 19, 25}
    pattern = (0.15, 0.80, 0.25, 0.55, 0.10, 0.80, 0.30)
    bookings = tuple(
        Booking(
            f"F{index:02}",
            f"P{index:02}",
            1,
            slot,
            as_of - timedelta(days=10),
            risk=risk(pattern[index % len(pattern)]),
        )
        for index, slot in enumerate(slots(calendar))
        if index not in free
    )
    cancelled = Booking(
        "F_IPTAL",
        "P_IPTAL",
        1,
        slots(calendar)[2],
        as_of - timedelta(days=10),
        cancelled=True,
    )
    requests = tuple(
        Request(
            f"Q{index + 1:02}",
            Patient(f"C{index + 1:02}", date(1990, 1, 1), "K", date(2029, 1, 1)),
            1,
            risk(probability),
        )
        for index, probability in enumerate(
            (0.10, 0.20, 0.40, 0.10, 0.15, 0.05, 0.10, 0.20)
        )
    )
    return DayState(calendar, (*bookings, cancelled), as_of), requests


def strategies(state: DayState, requests: tuple[Request, ...], policy: Policy) -> tuple:
    """C yalnız deneysel karşılaştırmada taslakları açar; onay hiçbirinde yok."""
    return tuple(
        build_plan(
            state,
            requests,
            name,
            replace(policy, allow_standby_proposals=True) if name == "C" else policy,
        )
        for name in ("A", "B", "C")
    )


def sensitivity(costs: Costs) -> list[dict[str, object]]:
    """Risk, ortak bağımlılık ve sanal kaynak sayısı için sabit 54 kombinasyon."""
    rows = []
    for primary in (0.20, 0.50, 0.80):
        for backup in (0.10, 0.40, 0.70):
            for dependence in (-1.0, 0.0, 1.0):
                for capacity in (1, 2):
                    at = datetime(2030, 1, 6, 8)
                    result = pair_analysis(
                        Risk(primary, "senaryo", at),
                        Risk(backup, "senaryo", at),
                        15,
                        costs,
                        capacity,
                        dependence,
                    )
                    rows.append(
                        {"primary_no_show": primary, "backup_no_show": backup, **result}
                    )
    return rows
