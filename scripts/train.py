"""Modelleri eğit, karşılaştır, seçilen modeli ve raporu kaydet."""

import argparse
import json
from pathlib import Path

from mhrs_noshow.training.model import train


def main() -> None:
    """Yerel eğitim komutunun seçeneklerini işle."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("data/mhrs.db"))
    parser.add_argument("--model", type=Path, default=Path("models/noshow.joblib"))
    parser.add_argument("--report", type=Path, default=Path("reports/egitim.json"))
    arguments = parser.parse_args()
    report = train(arguments.db, arguments.model, arguments.report)
    print(
        json.dumps(
            {
                "secilen_model": report["metadata"]["selected_model"],
                "model_version": report["metadata"]["model_version"],
                "test_metrikleri": report["test_metrikleri"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
