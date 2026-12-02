"""Uygulama factory'sine enjekte edilen yerel kaynak yolları."""

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    database: Path
    model: Path
    risk_config: Path
    policy_config: Path
    evaluation_record: Path

    @classmethod
    def from_workspace(cls) -> "Settings":
        root = Path(__file__).resolve().parents[3]
        return cls(
            Path(os.getenv("MHRS_DATABASE_PATH", str(root / "data/mhrs.db"))),
            Path(os.getenv("MHRS_MODEL_PATH", str(root / "models/noshow.joblib"))),
            Path(os.getenv("MHRS_RISK_CONFIG_PATH", str(root / "config/risk.toml"))),
            Path(os.getenv("MHRS_POLICY_PATH", str(root / "config/scheduling.toml"))),
            Path(
                os.getenv(
                    "MHRS_EVALUATION_PATH",
                    str(root / "reports/degerlendirme/kalite_kontrolleri.json"),
                )
            ),
        )
