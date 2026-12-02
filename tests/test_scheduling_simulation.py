"""Analitik olasılıklar, gerçekleşme sonuçları ve eşlenik deterministik stres."""

from dataclasses import replace
from datetime import datetime, timedelta

import pytest

from mhrs_noshow.scheduling.domain import (
    Booking,
    DayState,
    DoctorDay,
    Plan,
    Risk,
    Window,
)
from mhrs_noshow.scheduling.engine import Policy
from mhrs_noshow.scheduling.fixtures import independent_day, sensitivity, strategies
from mhrs_noshow.scheduling.overbooking import Costs, pair_analysis
from mhrs_noshow.scheduling.simulation import Realization, monte_carlo, simulate_day


def test_pair_independence_and_costs() -> None:
    now = datetime(2030, 1, 6, 8)
    primary, backup = Risk(0.8, "senaryo", now), Risk(0.1, "senaryo", now)
    result = pair_analysis(primary, backup, 15)
    assert result["both_show"] == pytest.approx(0.18)
    assert result["exactly_one"] == pytest.approx(0.74)
    assert result["neither_show"] == pytest.approx(0.08)
    assert result["expected_cost"] == pytest.approx(7.95)
    assert result["baseline_cost"] == 12
    assert result["automatically_approved"] is False
    assert pair_analysis(primary, Risk(), 15)["both_show"] is None
    assert (
        pair_analysis(primary, backup, 15, capacity=2)["capacity_collision_probability"]
        == 0
    )


@pytest.mark.parametrize("primary", [0, 0.2, 0.8, 1])
@pytest.mark.parametrize("backup", [0, 0.1, 0.7, 1])
def test_frechet_bounds_and_normalization(primary: float, backup: float) -> None:
    now = datetime(2030, 1, 6, 8)
    for dependence in (-1, -0.5, 0, 0.5, 1):
        result = pair_analysis(
            Risk(primary, "senaryo", now),
            Risk(backup, "senaryo", now),
            15,
            dependence=dependence,
        )
        assert (
            result["joint_lower"] - 1e-12
            <= result["both_show"]
            <= result["joint_upper"] + 1e-12
        )
        assert result["both_show"] + result["exactly_one"] + result[
            "neither_show"
        ] == pytest.approx(1)
        assert (
            min(result["both_show"], result["exactly_one"], result["neither_show"]) >= 0
        )


@pytest.mark.parametrize(
    "attends,served,clashes,wait,overtime",
    [
        ((True, True), 2, 1, 15, 15),
        ((True, False), 1, 0, 0, 0),
        ((False, True), 1, 0, 0, 0),
        ((False, False), 0, 0, 0, 0),
    ],
)
def test_both_one_neither_arrive(
    attends: tuple, served: int, clashes: int, wait: int, overtime: int
) -> None:
    start = datetime(2030, 1, 7, 8)
    as_of = start - timedelta(days=1)
    window = Window(start, start + timedelta(minutes=15))
    calendar = DoctorDay(1, 1, 1, window, (), 15, 1)
    bookings = (
        Booking("1", "P1", 1, window, as_of),
        Booking("2", "P2", 1, window, as_of, extra=True),
    )
    plan = Plan("C", DayState(calendar, bookings, as_of), (), ())
    outcomes = {
        f"mevcut:{index + 1}": Realization(value, 15)
        for index, value in enumerate(attends)
    }
    metrics = simulate_day(plan, outcomes)
    assert metrics["katilan_hasta"] == served
    assert metrics["cakisma_sayisi"] == clashes
    assert metrics["toplam_bekleme_dk"] == wait
    assert metrics["fazla_mesai_dk"] == overtime
    assert metrics["kapasite_kullanim_orani"] == int(served > 0)
    assert metrics["bos_doktor_dk"] == (15 if not served else 0)


def test_service_does_not_consume_break() -> None:
    start = datetime(2030, 1, 7, 8)
    as_of = start - timedelta(days=1)
    calendar = DoctorDay(
        1,
        1,
        1,
        Window(start, start + timedelta(hours=2)),
        (Window(start + timedelta(hours=1), start + timedelta(hours=1, minutes=15)),),
        15,
        7,
    )
    window = Window(start + timedelta(minutes=45), start + timedelta(hours=1))
    booking = Booking("1", "P1", 1, window, as_of)
    plan = Plan("A", DayState(calendar, (booking,), as_of), (), ())
    metrics = simulate_day(plan, {"mevcut:1": Realization(True, 30)})
    assert metrics["toplam_bekleme_dk"] == 30
    assert metrics["bos_doktor_dk"] == 75


def test_monte_carlo_deterministic_and_no_unknown_imputation() -> None:
    state, requests = independent_day()
    plans = strategies(state, requests, Policy())
    first = monte_carlo(plans, repeats=25, seed=42)
    assert first == monte_carlo(plans, repeats=25, seed=42)
    assert first["probability_source"] == ["senaryo"]
    assert len(first["differences"]) > 0
    assert all(
        0 <= row["ortalama"] <= 1
        for row in first["summaries"]
        if row["metrik"] == "kapasite_kullanim_orani"
    )
    bad = replace(
        plans[0],
        state=replace(
            state, bookings=tuple(replace(b, risk=Risk()) for b in state.bookings)
        ),
    )
    with pytest.raises(ValueError, match="Bilinmeyen"):
        monte_carlo((bad,), repeats=2)
    assert len(sensitivity(Costs())) == 54


@pytest.mark.parametrize(
    "options",
    [
        {"repeats": 1},
        {"seed": -1},
        {"capacity": 0},
        {"common_shock": 1.1},
        {"common_shock": float("nan")},
        {"service_scale": 0},
    ],
)
def test_invalid_monte_carlo_options(options: dict) -> None:
    state, requests = independent_day()
    with pytest.raises(ValueError):
        monte_carlo(strategies(state, requests, Policy()), **{"repeats": 2, **options})


def test_invalid_costs_and_dependency() -> None:
    with pytest.raises(ValueError):
        Costs(collision_event=-1)
    with pytest.raises(ValueError):
        Costs(waiting_minute=float("nan"))
    now = datetime(2030, 1, 6, 8)
    with pytest.raises(ValueError):
        pair_analysis(
            Risk(0.5, "senaryo", now), Risk(0.5, "senaryo", now), 15, dependence=2
        )
