"""Doğrulama kararını kilitle, tek final testi çalıştır, kayıtlı raporu üret."""

import argparse
import json
from pathlib import Path

from mhrs_noshow.training.assessment import finalize_test, prepare_validation
from mhrs_noshow.training.assessment_report import render_report


def main() -> None:
    """Birbirinden ayrılmış üç adımı açıkça çalıştır."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--stage", required=True, choices=["dogrulama", "test", "rapor"]
    )
    arguments = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    if arguments.stage == "dogrulama":
        result = prepare_validation(root)
        print(
            json.dumps(
                {"politika": result["politika"], "kalibrasyon": result["kalibrasyon"]},
                ensure_ascii=False,
                indent=2,
            )
        )
    elif arguments.stage == "test":
        result = finalize_test(root)
        print(json.dumps(result["test_metrikleri"], ensure_ascii=False, indent=2))
    else:
        print(render_report(root))


if __name__ == "__main__":
    main()
