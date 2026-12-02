"""Bağımsız model/çizelgeleme demosunu ve entegrasyon örneklerini dışa aktar."""

import argparse
import json
from pathlib import Path
from typing import Any

from mhrs_noshow.api.app import create_app
from mhrs_noshow.api.schemas import (
    CandidateReference,
    RecommendationRequest,
    SimulationRequest,
    aware,
)
from mhrs_noshow.api.service import ApiService
from mhrs_noshow.api.settings import Settings
from mhrs_noshow.demo.app import create_demo_app
from mhrs_noshow.demo.service import build_demo


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("reports/e2e"))
    parser.add_argument("--integration", type=Path, default=Path("integration"))
    args = parser.parse_args()
    service = ApiService(Settings.from_workspace())
    result = build_demo(service)
    payload = result.model_dump(mode="json")
    write_json(args.output / "demo.json", payload)
    examples = args.integration / "examples"
    write_json(examples / "e2e.response.json", payload)
    write_json(
        examples / "model-info.response.json",
        service.model_info().model_dump(mode="json"),
    )
    write_json(examples / "schedule.response.json", payload["reference_calendar"])
    write_json(
        examples / "risk-unknown.response.json", payload["reference_unknown_risk"]
    )
    write_json(
        examples / "risk-demo.response.json",
        payload["independent_model_flow"]["prediction"],
    )
    write_json(
        examples / "simulation.request.json",
        SimulationRequest(
            scenario_id="independent-day-v1", seed=42, repeats=100
        ).model_dump(mode="json"),
    )
    write_json(
        examples / "simulation.response.json", payload["independent_abc_simulation"]
    )
    calendar = result.reference_calendar
    with service.database() as connection:
        patient_id = connection.execute(
            "SELECT hasta_id FROM randevular WHERE randevu_id=?",
            (result.reference_unknown_risk.appointment_id,),
        ).fetchone()[0]
        branch_id = connection.execute(
            "SELECT brans_id FROM doktorlar WHERE doktor_id=?",
            (calendar.doctor_id,),
        ).fetchone()[0]
    body = RecommendationRequest(
        patient_id=patient_id,
        doctor_id=calendar.doctor_id,
        branch_id=branch_id,
        date=calendar.date,
        decision_time=aware(service.snapshot()),
        limit=3,
    )
    write_json(
        examples / "recommendation.request.json",
        body.model_dump(mode="json", exclude_none=True),
    )
    write_json(
        examples / "recommendation.response.json",
        service.recommend(body).model_dump(mode="json"),
    )
    with service.database() as connection:
        patient_ids = [
            row[0]
            for row in connection.execute(
                "SELECT hasta_id FROM hastalar ORDER BY hasta_id LIMIT 2"
            )
        ]
    batch = RecommendationRequest(
        candidates=[
            CandidateReference(request_id=f"G5_{index:02}", patient_id=patient)
            for index, patient in enumerate(patient_ids, 1)
        ],
        doctor_id=calendar.doctor_id,
        branch_id=branch_id,
        date=calendar.date,
        decision_time=aware(service.snapshot()),
    )
    write_json(
        examples / "batch.request.json",
        batch.model_dump(mode="json", exclude_none=True),
    )
    write_json(
        examples / "batch.response.json",
        service.recommend(batch).model_dump(mode="json"),
    )
    write_json(args.integration / "openapi.json", create_app().openapi())
    write_json(args.integration / "openapi-demo.json", create_demo_app().openapi())
    flow = result.independent_model_flow
    print(f"{result.fixture_id}: mevcut model p={flow.prediction.probability:.8f}")
    print(
        f"Öneri: {flow.risk_aware_recommendation.proposals[0].window.start.isoformat()}"
    )
    print(f"Kaynak risk: {result.reference_unknown_risk.status}; p=null")
    print("Üç ayrı kaynak etiketlendi; kayıt yazılmadı, otomatik onay yok.")


if __name__ == "__main__":
    main()
