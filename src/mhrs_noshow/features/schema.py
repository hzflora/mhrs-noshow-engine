"""Eğitim ve tahminde aynı açık izin listesini uygula."""

import numpy as np
import pandas as pd

NUMERIC_FEATURES = (
    "yas",
    "kronik_var",
    "bekleme_gun",
    "saat",
    "tatil_yakin",
    "mesafe_km",
    "onceki_randevu_sayisi",
    "onceki_gelmeme_sayisi",
    "onceki_iptal_sayisi",
)
CATEGORICAL_FEATURES = (
    "cinsiyet",
    "brans_id",
    "hastane_id",
    "haftanin_gunu",
    "kaynak",
)
FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES
EXCLUDED_FEATURES = (
    "randevu_id",
    "hasta_id",
    "durum",
    "hedef_gelmedi",
    "cifte_randevu",
    "hava",
    "sicaklik_c",
    "hatirlatma_gonderildi",
    "katilim_teyidi",
    "onay_zamani",
    "iptal_zamani",
    "iptal_kanali",
    "iptal_nedeni",
    "randevu_zamani",
    "olusturma_zamani",
    "tahmin_zamani",
)


def feature_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """İzin verilmeyen sütunları at; kodları sayısal büyüklük gibi yorumlama."""
    missing = set(FEATURES) - set(frame.columns)
    if missing:
        raise ValueError(f"Eksik model özellikleri: {sorted(missing)}")
    result = frame.loc[:, list(FEATURES)].copy()
    for column in NUMERIC_FEATURES:
        result[column] = pd.to_numeric(result[column], errors="raise")
        if np.isinf(result[column].dropna().to_numpy(dtype=float)).any():
            raise ValueError(f"Sonsuz özellik değeri: {column}")
    for column in CATEGORICAL_FEATURES:
        result[column] = result[column].map(
            lambda value: str(value) if pd.notna(value) else np.nan
        )
    return result
