"""Sade pipeline'lar, doğrulama ile seçim ve ayrılmış test ölçümleri."""

import hashlib
import json
import platform
from importlib.metadata import version
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    auc,
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from mhrs_noshow.data.repository import SCHEMA_VERSION, SOURCE_SHA, training_data
from mhrs_noshow.features.schema import (
    CATEGORICAL_FEATURES,
    FEATURES,
    NUMERIC_FEATURES,
    feature_frame,
)
from mhrs_noshow.training.split import chronological_split

SEED = 42
MODEL_NAMES = ("LogisticRegression", "RandomForestClassifier")


def build_pipeline(name: str) -> Pipeline:
    """Ön işleme yalnız fit verilen eğitim bölümünden öğrenilir."""
    if name not in MODEL_NAMES:
        raise ValueError(f"Bilinmeyen model: {name}")
    numeric_steps: list[tuple[str, Any]] = [
        ("imputer", SimpleImputer(strategy="median", keep_empty_features=True)),
    ]
    if name == "LogisticRegression":
        numeric_steps.append(("scaler", StandardScaler()))
    categorical = Pipeline(
        [
            (
                "imputer",
                SimpleImputer(strategy="most_frequent", keep_empty_features=True),
            ),
            ("encoder", OneHotEncoder(handle_unknown="ignore")),
        ]
    )
    preprocessing = ColumnTransformer(
        [
            ("numeric", Pipeline(numeric_steps), list(NUMERIC_FEATURES)),
            ("categorical", categorical, list(CATEGORICAL_FEATURES)),
        ],
        remainder="drop",
    )
    estimator = (
        LogisticRegression(max_iter=2000, random_state=SEED)
        if name == "LogisticRegression"
        else RandomForestClassifier(
            n_estimators=250,
            min_samples_leaf=10,
            max_depth=12,
            random_state=SEED,
            n_jobs=1,
        )
    )
    return Pipeline([("preprocessing", preprocessing), ("model", estimator)])


def evaluate(target: pd.Series, probability: np.ndarray) -> dict[str, Any]:
    """PR-AUC'yi AP ve trapez alanı olarak açıkça raporla."""
    predicted = (probability >= 0.50).astype(int)
    precision, recall, _ = precision_recall_curve(target, probability)
    return {
        "roc_auc": float(roc_auc_score(target, probability)),
        "pr_auc_ap": float(average_precision_score(target, probability)),
        "pr_auc_trapezoid": float(auc(recall, precision)),
        "precision": float(precision_score(target, predicted, zero_division=0)),
        "recall": float(recall_score(target, predicted, zero_division=0)),
        "f1": float(f1_score(target, predicted, zero_division=0)),
        "brier_score": float(brier_score_loss(target, probability)),
        "confusion_matrix": confusion_matrix(target, predicted, labels=[0, 1]).tolist(),
        "siniflama_esigi": 0.50,
    }


def write_json(path: Path, content: dict[str, Any]) -> None:
    """Raporu UTF-8, taşınabilir ve NaN içermeyen JSON olarak yaz."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(content, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def train(database: Path, model_path: Path, report_path: Path) -> dict[str, Any]:
    """İç kronolojik doğrulamayla seç; iki modeli dış testte karşılaştır."""
    frame, quality = training_data(database)
    outer_train, test, split = chronological_split(frame)
    inner_train, validation, inner_split = chronological_split(outer_train)
    validation_metrics = {}
    for name in MODEL_NAMES:
        pipeline = build_pipeline(name)
        pipeline.fit(feature_frame(inner_train), inner_train["hedef_gelmedi"])
        probability = pipeline.predict_proba(feature_frame(validation))[:, 1]
        validation_metrics[name] = evaluate(validation["hedef_gelmedi"], probability)
    selected_name = max(
        MODEL_NAMES, key=lambda name: validation_metrics[name]["pr_auc_ap"]
    )
    test_metrics, fitted = {}, {}
    for name in MODEL_NAMES:
        pipeline = build_pipeline(name)
        pipeline.fit(feature_frame(outer_train), outer_train["hedef_gelmedi"])
        probability = pipeline.predict_proba(feature_frame(test))[:, 1]
        test_metrics[name] = evaluate(test["hedef_gelmedi"], probability)
        fitted[name] = pipeline
    fingerprint = hashlib.sha256(database.read_bytes()).hexdigest()
    identity = f"{fingerprint}:{selected_name}:{SEED}:0.1.0"
    model_version = "0.1.0-" + hashlib.sha256(identity.encode()).hexdigest()[:12]
    metadata = {
        "model_version": model_version,
        "selected_model": selected_name,
        "schema_version": SCHEMA_VERSION,
        "source_commit": SOURCE_SHA,
        "features": list(FEATURES),
        "seed": SEED,
        "database_sha256": fingerprint,
        "prediction_horizon_hours": 24,
        "training_last_appointment": split["egitim_bitis"],
        "python": platform.python_version(),
        "dependencies": {
            name: version(name)
            for name in ("pandas", "scikit-learn", "joblib", "faker")
        },
    }
    report = {
        "metadata": metadata,
        "veri_kalitesi": quality,
        "dis_ayrim": split,
        "ic_dogrulama_ayrimi": inner_split,
        "secim_kurali": (
            "İç doğrulamada en yüksek PR-AUC (AP); eşitlikte LogisticRegression"
        ),
        "dogrulama_metrikleri": validation_metrics,
        "test_metrikleri": test_metrics,
        "test_pozitif_orani": float(test["hedef_gelmedi"].mean()),
        "test_sabit_olasilik_brier": float(
            brier_score_loss(
                test["hedef_gelmedi"],
                np.full(len(test), outer_train["hedef_gelmedi"].mean()),
            )
        ),
        "matris_duzeni": "[[TN, FP], [FN, TP]]; pozitif=GELMEDI",
    }
    model_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"pipeline": fitted[selected_name], "metadata": metadata}, model_path)
    write_json(report_path, report)
    return report
