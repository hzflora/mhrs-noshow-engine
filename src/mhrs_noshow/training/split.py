"""Aynı zamanı bölmeyen, tahmin ufkunu koruyan kronolojik ayrım."""

import pandas as pd


def chronological_split(
    frame: pd.DataFrame,
    test_fraction: float = 0.20,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, object]]:
    """İlk test tahmininde bilinmeyen eğitim sonuçlarını 24 saat ayıkla."""
    if not 0 < test_fraction < 1:
        raise ValueError("test_fraction 0 ile 1 arasında olmalı.")
    ordered = frame.sort_values(["randevu_zamani", "randevu_id"])
    if len(ordered) < 10 or ordered["randevu_zamani"].nunique() < 3:
        raise ValueError("Kronolojik ayrım için yeterli farklı zaman yok.")
    index = min(len(ordered) - 1, max(1, int(len(ordered) * (1 - test_fraction))))
    boundary = ordered.iloc[index]["randevu_zamani"]
    test = ordered.loc[ordered["randevu_zamani"] >= boundary].copy()
    train_end = boundary - pd.Timedelta(hours=24)
    train = ordered.loc[ordered["randevu_zamani"] < train_end].copy()
    if train.empty or test.empty:
        raise ValueError("24 saatlik boşluktan sonra ayrımın bir tarafı boş.")
    for name, part in (("eğitim", train), ("değerlendirme", test)):
        if set(part["hedef_gelmedi"].unique()) != {0, 1}:
            raise ValueError(f"{name} bölümünde iki hedef sınıfı bulunmalı.")
    metadata: dict[str, object] = {
        "egitim": len(train),
        "test": len(test),
        "boslukta_dislanan": len(ordered) - len(train) - len(test),
        "egitim_baslangic": str(train["randevu_zamani"].min()),
        "egitim_bitis": str(train["randevu_zamani"].max()),
        "test_baslangic": str(test["randevu_zamani"].min()),
        "test_bitis": str(test["randevu_zamani"].max()),
        "test_orani": len(test) / len(ordered),
    }
    return train, test, metadata
