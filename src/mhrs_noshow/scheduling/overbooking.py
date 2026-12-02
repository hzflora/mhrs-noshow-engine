"""Çift katılım, bağımlılık sınırları ve demo maliyet duyarlılığı."""

import math
from dataclasses import asdict, dataclass

from mhrs_noshow.scheduling.domain import Risk


@dataclass(frozen=True)
class Costs:
    collision_event: float = 15.0
    idle_minute: float = 1.0
    waiting_minute: float = 0.5
    overtime_minute: float = 1.0

    def __post_init__(self) -> None:
        if any(
            not math.isfinite(value) or value < 0 for value in asdict(self).values()
        ):
            raise ValueError("Demo maliyetleri sonlu, negatif olmayan sayılar olmalı.")


def pair_analysis(
    primary: Risk,
    backup: Risk,
    slot_minutes: int,
    costs: Costs = Costs(),
    capacity: int = 1,
    dependence: float = 0.0,
) -> dict[str, object]:
    """Bağımsızlıktan Fréchet alt/üst sınırına doğrusal duyarlılık parametresi."""
    if (
        type(capacity) is not int
        or capacity < 1
        or type(slot_minutes) is not int
        or slot_minutes < 1
    ):
        raise ValueError("Kapasite ve slot süresi pozitif tam sayı olmalı.")
    if not math.isfinite(dependence) or not -1 <= dependence <= 1:
        raise ValueError("Bağımlılık parametresi -1..1 arasında olmalı.")
    common = {
        "sources": [primary.source, backup.source],
        "dependence": dependence,
        "independence_assumed": dependence == 0,
        "capacity": capacity,
        "requires_human_approval": True,
        "automatically_approved": False,
        "simulation_only": True,
        "costs_demo": asdict(costs),
    }
    if primary.probability is None or backup.probability is None:
        return {
            **common,
            "known": False,
            "both_show": None,
            "exactly_one": None,
            "neither_show": None,
            "expected_cost": None,
            "reason": "Eksik olasılık tamamlanmadı; senaryo değerlendirilemedi.",
        }
    a, b = 1 - primary.probability, 1 - backup.probability
    lower, upper, independent = max(0.0, a + b - 1), min(a, b), a * b
    joint = independent + abs(dependence) * (
        (upper if dependence >= 0 else lower) - independent
    )
    primary_only, backup_only = max(0.0, a - joint), max(0.0, b - joint)
    neither = max(0.0, 1 - a - b + joint)
    counts = (neither, primary_only + backup_only, joint)
    excess = sum(
        probability * max(0, count - capacity)
        for count, probability in enumerate(counts)
    )
    idle = (
        sum(
            probability * max(0, capacity - count)
            for count, probability in enumerate(counts)
        )
        * slot_minutes
    )
    collision = joint if capacity == 1 else 0.0
    wait = excess * slot_minutes
    overtime = excess * slot_minutes
    expected = (
        collision * costs.collision_event
        + idle * costs.idle_minute
        + wait * costs.waiting_minute
        + overtime * costs.overtime_minute
    )
    baseline_idle = (capacity - a) * slot_minutes
    return {
        **common,
        "known": True,
        "both_show": joint,
        "primary_only": primary_only,
        "backup_only": backup_only,
        "exactly_one": primary_only + backup_only,
        "neither_show": neither,
        "joint_lower": lower,
        "joint_upper": upper,
        "capacity_collision_probability": collision,
        "expected_idle_minutes": idle,
        "expected_wait_minutes": wait,
        "expected_overtime_minutes": overtime,
        "expected_cost": expected,
        "baseline_cost": baseline_idle * costs.idle_minute,
        "cost_difference": expected - baseline_idle * costs.idle_minute,
        "reason": (
            "Tek slot, slot süresi kadar hizmet; "
            "ortak hava/ulaşım/takvim bağımlılığı bilinmiyor."
        ),
    }
