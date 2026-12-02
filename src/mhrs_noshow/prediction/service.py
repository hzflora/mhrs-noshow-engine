"""Randevu kimliğinden özellik okuyan, veri tabanına yazmayan servis."""

import math
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

from mhrs_noshow.data.repository import (
    SCHEMA_VERSION,
    audited_frame,
    connect,
    snapshot_time,
)
from mhrs_noshow.features.schema import FEATURES, feature_frame


@dataclass(frozen=True)
class RiskBands:
    """Klinik doğrulaması olmayan demo risk etiketleri."""

    low_threshold: float = 0.30
    high_threshold: float = 0.65
    low_label: str = "dusuk"
    medium_label: str = "orta"
    high_label: str = "yuksek"

    def __post_init__(self) -> None:
        if not 0 <= self.low_threshold < self.high_threshold <= 1:
            raise ValueError("Risk eşikleri 0 <= alt < üst <= 1 olmalı.")
        labels = (self.low_label, self.medium_label, self.high_label)
        if any(not label.strip() for label in labels) or len(set(labels)) != 3:
            raise ValueError("Risk etiketleri boş olmamalı ve farklı olmalı.")

    @classmethod
    def from_toml(cls, path: Path) -> "RiskBands":
        """Risk ayarlarını TOML'den yükle."""
        with path.open("rb") as stream:
            return cls(**tomllib.load(stream))

    def classify(self, probability: float) -> str:
        """Alt sınır orta, üst sınır yüksek risk sınıfına dahildir."""
        if not math.isfinite(probability) or not 0 <= probability <= 1:
            raise ValueError("Olasılık sonlu ve 0..1 aralığında olmalı.")
        if probability < self.low_threshold:
            return self.low_label
        if probability < self.high_threshold:
            return self.medium_label
        return self.high_label


class PredictionService:
    """Yalnız güvenilen yerel joblib dosyasını yükle; hasta ID'si modele girmez."""

    def __init__(
        self,
        database: Path,
        model_path: Path,
        risk_bands: RiskBands | None = None,
    ) -> None:
        self.database = database
        artifact = joblib.load(model_path)
        self.pipeline = artifact["pipeline"]
        self.metadata = artifact["metadata"]
        self.risk_bands = risk_bands or RiskBands()
        if (
            self.metadata["schema_version"] != SCHEMA_VERSION
            or self.metadata["features"] != list(FEATURES)
            or self.metadata["prediction_horizon_hours"] != 24
        ):
            raise ValueError("Model özellik/şema/ufuk sözleşmesi uyumsuz.")

    def predict(
        self,
        appointment_id: int,
        *,
        frozen_simulation: bool = False,
    ) -> dict[str, Any]:
        """24 saatlik tahmin; açık simülasyonda veri anını dondurarak ileri oynat."""
        with connect(self.database) as connection:
            snapshot = snapshot_time(connection)
            frame, _ = audited_frame(connection, appointment_id)
        if frame.empty:
            raise ValueError("Randevu bulunamadı veya iptal edilmiş.")
        row = frame.iloc[0]
        if row["durum"] != "BEKLIYOR" or row["randevu_zamani"] <= snapshot:
            raise ValueError("Yalnız gelecekteki BEKLIYOR randevuları tahmin edilir.")
        if row["cifte_randevu"] != 0:
            raise ValueError("Başlangıç modeli çifte randevuları desteklemez.")
        if row["tahmin_zamani"] > snapshot and not frozen_simulation:
            raise ValueError("Randevunun 24 saat önceki tahmin anına henüz ulaşılmadı.")
        if row["olusturma_zamani"] > row["tahmin_zamani"]:
            raise ValueError("Randevu 24 saat önceki tahmin anında mevcut değildi.")
        if (
            pd.Timestamp(self.metadata["training_last_appointment"])
            >= row["tahmin_zamani"]
        ):
            raise ValueError("Model eğitimi bu randevunun tahmin anından önce bitmeli.")
        probability = float(self.pipeline.predict_proba(feature_frame(frame))[0, 1])
        return {
            "randevu_id": int(appointment_id),
            "probability": probability,
            "risk_level": self.risk_bands.classify(probability),
            "model_version": self.metadata["model_version"],
        }
