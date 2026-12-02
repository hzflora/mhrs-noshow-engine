"""Sızıntı, kronoloji ve diske yazılı modelin uçtan uca testi."""

import json
import sqlite3
from pathlib import Path

import joblib
import numpy as np
import pytest

from mhrs_noshow.data.repository import training_data
from mhrs_noshow.features.schema import EXCLUDED_FEATURES, FEATURES, feature_frame
from mhrs_noshow.prediction.service import PredictionService, RiskBands
from mhrs_noshow.training.model import MODEL_NAMES, build_pipeline, train
from mhrs_noshow.training.split import chronological_split


def test_features_ignore_leaks_and_ids(database: Path) -> None:
    frame, _ = training_data(database)
    before = feature_frame(frame)
    for column in EXCLUDED_FEATURES:
        frame[column] = "SIZINTI"
    assert before.equals(feature_frame(frame))
    assert list(before) == list(FEATURES)
    assert before["brans_id"].dtype == object
    with pytest.raises(ValueError, match="Eksik model"):
        feature_frame(frame.drop(columns="yas"))


def test_chronological_split_and_embargo(database: Path) -> None:
    frame, _ = training_data(database)
    train_frame, test_frame, report = chronological_split(
        frame.sample(frac=1, random_state=4)
    )
    assert train_frame["randevu_zamani"].max() < test_frame["tahmin_zamani"].min()
    assert set(train_frame["randevu_id"]).isdisjoint(test_frame["randevu_id"])
    assert 0.18 <= report["test_orani"] <= 0.25
    assert report["boslukta_dislanan"] > 0
    with pytest.raises(ValueError, match="iki hedef"):
        chronological_split(frame.assign(hedef_gelmedi=0))


@pytest.mark.parametrize("name", MODEL_NAMES)
def test_pipeline_missing_unseen_and_no_imputer_leak(database: Path, name: str) -> None:
    frame, _ = training_data(database)
    train_frame, test_frame, _ = chronological_split(frame)
    x_train = feature_frame(train_frame)
    pipeline = build_pipeline(name).fit(x_train, train_frame["hedef_gelmedi"])
    imputer = pipeline["preprocessing"].named_transformers_["numeric"]["imputer"]
    assert imputer.statistics_[5] == x_train["mesafe_km"].median()
    x_test = feature_frame(test_frame).assign(brans_id="BILINMEYEN", yas=np.nan)
    probability = pipeline.predict_proba(x_test)[:, 1]
    assert imputer.statistics_[5] == x_train["mesafe_km"].median()
    assert np.isfinite(probability).all()
    assert ((0 <= probability) & (probability <= 1)).all()


def test_end_to_end_training_and_prediction(database: Path, tmp_path: Path) -> None:
    model_path = tmp_path / "model.joblib"
    report_path = tmp_path / "rapor.json"
    report = train(database, model_path, report_path)
    assert report["metadata"]["selected_model"] == max(
        MODEL_NAMES, key=lambda name: report["dogrulama_metrikleri"][name]["pr_auc_ap"]
    )
    assert (
        json.loads(report_path.read_text(encoding="utf-8"))["metadata"]
        == report["metadata"]
    )
    for metrics in report["test_metrikleri"].values():
        for metric in (
            "roc_auc",
            "pr_auc_ap",
            "precision",
            "recall",
            "f1",
            "brier_score",
        ):
            assert 0 <= metrics[metric] <= 1
        assert sum(map(sum, metrics["confusion_matrix"])) == report["dis_ayrim"]["test"]
    service = PredictionService(database, model_path)
    result = service.predict(201)
    assert set(result) == {"randevu_id", "probability", "risk_level", "model_version"}
    assert result == PredictionService(database, model_path).predict(201)
    assert 0 <= result["probability"] <= 1
    assert 0 <= service.predict(202, frozen_simulation=True)["probability"] <= 1
    for appointment_id, message in (
        (1, "BEKLIYOR"),
        (202, "henüz"),
        (203, "iptal"),
        (999, "bulunamadı"),
    ):
        with pytest.raises(ValueError, match=message):
            service.predict(appointment_id)
    with sqlite3.connect(database) as connection:
        connection.execute("UPDATE randevular SET cifte_randevu=1 WHERE randevu_id=201")
    with pytest.raises(ValueError, match="çifte"):
        service.predict(201)
    with sqlite3.connect(database) as connection:
        connection.execute(
            "UPDATE randevular SET cifte_randevu=0, "
            "olusturma_zamani='2026-11-06 08:00:00' WHERE randevu_id=201"
        )
    with pytest.raises(ValueError, match="mevcut değildi"):
        service.predict(201)
    with sqlite3.connect(database) as connection:
        connection.execute(
            "UPDATE randevular SET olusturma_zamani='2026-10-30 10:00:00' "
            "WHERE randevu_id=201"
        )
    service.metadata["training_last_appointment"] = "2026-11-06 08:00:00"
    with pytest.raises(ValueError, match="eğitimi"):
        service.predict(201)
    artifact = joblib.load(model_path)
    artifact["metadata"]["schema_version"] = 999
    joblib.dump(artifact, model_path)
    with pytest.raises(ValueError, match="uyumsuz"):
        PredictionService(database, model_path)


def test_timestamp_ties_stay_together(database: Path) -> None:
    frame, _ = training_data(database)
    frame["randevu_zamani"] = frame["randevu_zamani"].dt.floor("D")
    train_frame, test_frame, _ = chronological_split(frame)
    assert set(train_frame["randevu_zamani"]).isdisjoint(test_frame["randevu_zamani"])


@pytest.mark.parametrize(
    "probability,label",
    [
        (0, "dusuk"),
        (0.2999, "dusuk"),
        (0.30, "orta"),
        (0.6499, "orta"),
        (0.65, "yuksek"),
        (1, "yuksek"),
    ],
)
def test_risk_boundaries(probability: float, label: str) -> None:
    assert RiskBands().classify(probability) == label


def test_config_and_invalid_risk(tmp_path: Path) -> None:
    path = tmp_path / "risk.toml"
    path.write_text(
        'low_threshold=0.2\nhigh_threshold=0.8\nlow_label="az"\n', encoding="utf-8"
    )
    assert RiskBands.from_toml(path).classify(0.1) == "az"
    with pytest.raises(ValueError):
        RiskBands(low_threshold=0.8, high_threshold=0.2)
    for probability in (-0.1, 1.1, float("nan")):
        with pytest.raises(ValueError):
            RiskBands().classify(probability)
