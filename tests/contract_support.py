"""OpenAPI 3.1 tabanlı doğrulama ve gerçek grup kodu olmayan mock tüketiciler."""

import json
import math
from datetime import datetime
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
CHECKER = FormatChecker()


@CHECKER.checks("date-time", raises=(ValueError, TypeError))
def offset_datetime(value: Any) -> bool:
    if not isinstance(value, str):
        return True
    return (
        "T" in value
        and datetime.fromisoformat(value.replace("Z", "+00:00")).utcoffset() is not None
    )


class Contract:
    """Uygulama DTO'larını kullanmadan teslim edilmiş OpenAPI'den doğrula."""

    def __init__(self, demo: bool = False) -> None:
        name = "openapi-demo.json" if demo else "openapi.json"
        self.document = json.loads(
            (ROOT / "integration" / name).read_text(encoding="utf-8")
        )

    def validate(self, schema: dict, value: Any) -> None:
        full = {"components": self.document["components"], **schema}
        Draft202012Validator(full, format_checker=CHECKER).validate(value)

    def response(self, path: str, method: str, status: int, value: Any) -> None:
        operation = self.document["paths"][path][method.lower()]
        schema = operation["responses"][str(status)]["content"]["application/json"][
            "schema"
        ]
        self.validate(schema, value)

    def request(self, path: str, value: Any) -> None:
        schema = self.document["paths"][path]["post"]["requestBody"]["content"][
            "application/json"
        ]["schema"]
        self.validate(schema, value)


def group5_consume(request: dict, response: dict) -> None:
    """Mock: atanan/atanamayan kimlikler ve dış öncelik, gerçek Grup 5 değildir."""
    ordered = [candidate["request_id"] for candidate in request["candidates"]]
    assigned = [p["request_id"] for p in response["proposals"]]
    unassigned = response["unassigned_request_ids"]
    assert assigned == [item for item in ordered if item in assigned]
    assert unassigned == [item for item in ordered if item in unassigned]
    assert not set(assigned) & set(unassigned)
    assert set(assigned) | set(unassigned) == set(ordered)
    windows = [p["window"] for p in response["proposals"]]
    assert all(
        a["end"] <= b["start"] or b["end"] <= a["start"]
        for i, a in enumerate(windows)
        for b in windows[i + 1 :]
    )
    for proposal in response["proposals"]:
        assert proposal["kind"] == "NORMAL"
        assert (
            proposal["requires_human_approval"]
            and not proposal["automatically_approved"]
        )


def group6_risk(value: dict) -> None:
    """Mock: bilinmeyeni sayıya dönüştürmeyen dashboard tüketicisi."""
    if value["status"] == "risk_unknown":
        assert value["probability"] is None and value["risk_level"] is None
        assert value["provenance"]["source"] == "bilinmiyor"
    else:
        assert value["status"] == "known" and 0 <= value["probability"] <= 1
        assert value["provenance"]["source"] == "model"


def group6_simulation(value: dict) -> None:
    units = json.loads(
        (ROOT / "integration/metric-units.json").read_text(encoding="utf-8")
    )["metrics"]
    assert value["provenance"]["source"] == "senaryo"
    assert value["provenance"]["data_source"] == "bagimsiz_fixture"
    assert value["new_forward_holdout"] is False
    assert {p["strategy"] for p in value["planning"]} == {"A", "B", "C"}
    assert len(value["metrics"]) == 3 * len(units)
    for strategy in "ABC":
        assert {
            m["metrik"] for m in value["metrics"] if m["strateji"] == strategy
        } == set(units)
    for row in value["metrics"]:
        assert math.isfinite(row["ortalama"]) and row["ortalama"] >= 0
        assert row["gun_p05"] <= row["gun_p95"]
        if units[row["metrik"]] == "oran":
            assert 0 <= row["ortalama"] <= 1
    for plan in value["planning"]:
        for proposal in plan["proposals"]:
            assert (
                not proposal["automatically_approved"]
                and proposal["requires_human_approval"]
            )
