"""Kilitli veri üretimi ve eğitim raporlarını okuyan salt okunur yardımcı.

Bu modül yalnızca proje içindeki kilitli JSON raporlarını okur
(`reports/veri_uretimi.json` ve `reports/egitim.json`). SQLite veritabanına
bağlanmaz, model yüklemez ve yeniden eğitim yapmaz.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class TrainingSummary:
    """Atakan'ın Veri Seti ve Model Eğitimi ekranı için kilitli rapor özeti."""

    synthetic_patients: int
    total_appointments: int
    usable_records: int
    status_distribution: dict[str, int]
    outer_train: int
    outer_test: int
    outer_gap: int
    inner_train: int
    inner_val: int
    inner_gap: int
    logreg_val_ap: float
    rf_val_ap: float
    selected_model: str
    selection_rule: str
    feature_count: int
    features: tuple[str, ...]
    data_snapshot_time: str
    schema_version: int
    report_model_version: str
    sources: tuple[str, ...]


def load_training_summary(root: Path | None = None) -> TrainingSummary:
    """`reports/veri_uretimi.json` ve `reports/egitim.json` dosyalarından özet oku."""
    base = root if root is not None else PROJECT_ROOT
    veri_path = base / "reports" / "veri_uretimi.json"
    egitim_path = base / "reports" / "egitim.json"

    veri: dict[str, Any] = json.loads(veri_path.read_text(encoding="utf-8"))
    egitim: dict[str, Any] = json.loads(egitim_path.read_text(encoding="utf-8"))

    quality = egitim["veri_kalitesi"]
    durum = quality["durum_dagilimi"]
    dis = egitim["dis_ayrim"]
    ic = egitim["ic_dogrulama_ayrimi"]
    val_metrics = egitim["dogrulama_metrikleri"]
    meta = egitim["metadata"]
    features = tuple(str(f) for f in quality["model_ozellikleri"])

    return TrainingSummary(
        synthetic_patients=int(veri["hasta"]),
        total_appointments=int(quality["toplam_randevu"]),
        usable_records=int(quality["egitim_adayi"]),
        status_distribution={
            "GELDI": int(durum["GELDI"]),
            "GELMEDI": int(durum["GELMEDI"]),
            "IPTAL": int(durum["IPTAL"]),
            "BEKLIYOR": int(durum["BEKLIYOR"]),
        },
        outer_train=int(dis["egitim"]),
        outer_test=int(dis["test"]),
        outer_gap=int(dis["boslukta_dislanan"]),
        inner_train=int(ic["egitim"]),
        inner_val=int(ic["test"]),
        inner_gap=int(ic["boslukta_dislanan"]),
        logreg_val_ap=float(val_metrics["LogisticRegression"]["pr_auc_ap"]),
        rf_val_ap=float(val_metrics["RandomForestClassifier"]["pr_auc_ap"]),
        selected_model=str(meta["selected_model"]),
        selection_rule=str(egitim["secim_kurali"]),
        feature_count=len(features),
        features=features,
        data_snapshot_time=str(veri["veri_ani"]),
        schema_version=int(veri["sema_surumu"]),
        report_model_version=str(meta["model_version"]),
        sources=(
            "reports/veri_uretimi.json",
            "reports/egitim.json",
            "reports/SONUCLAR.md",
        ),
    )
