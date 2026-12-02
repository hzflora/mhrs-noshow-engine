"""Bir günlük salt okunur takvim ve bağımsız A/B/C stres senaryosu demosu."""

import argparse
from datetime import date
from pathlib import Path

from mhrs_noshow.scheduling.report import run_demo


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("data/mhrs.db"))
    parser.add_argument("--model", type=Path, default=Path("models/noshow.joblib"))
    parser.add_argument("--config", type=Path, default=Path("config/scheduling.toml"))
    parser.add_argument("--output", type=Path, default=Path("reports/cizelgeleme"))
    parser.add_argument("--doktor-id", type=int)
    parser.add_argument("--tarih", type=date.fromisoformat)
    parser.add_argument("--tekrar", type=int, default=1000)
    parser.add_argument("--tohum", type=int, default=42)
    arguments = parser.parse_args()
    report = run_demo(
        Path.cwd(),
        arguments.db,
        arguments.model,
        arguments.config,
        arguments.output,
        arguments.doktor_id,
        arguments.tarih,
        arguments.tekrar,
        arguments.tohum,
    )
    print(f"Simülasyon raporu: {report}")
    print(
        "Yalnız simülasyon ve insan onayı gerektiren taslaklar; "
        "DB/model değiştirilmedi."
    )


if __name__ == "__main__":
    main()
