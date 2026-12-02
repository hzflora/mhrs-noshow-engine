"""Politika seçimi, zamansal kalibrasyon ve tek test kapısı regresyonları."""

import json
import shutil
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest

from mhrs_noshow.data.repository import training_data
from mhrs_noshow.training.assessment import (
    Protocol,
    accept_calibration,
    bin_table,
    checked_arrays,
    choose_threshold,
    cluster_brier_gain,
    digest,
    finalize_test,
    logit,
    metrics_at,
    prepare_validation,
    rate_summary,
    temporal_folds,
    threshold_table,
    top_risk_table,
)
from mhrs_noshow.training.model import train


def test_threshold_counts_and_tie_rule() -> None:
    table = threshold_table([1, 0, 1, 0], [0.10, 0.30, 0.50, 0.90])
    assert len(table) == 41
    assert table["esik"].iloc[0] == 0.1 and table["esik"].iloc[-1] == 0.5
    at_30 = table.loc[table["esik"].eq(0.3)].iloc[0]
    assert (at_30.TP, at_30.FP, at_30.FN, at_30.TN) == (1, 2, 1, 0)
    assert at_30.precision == pytest.approx(1 / 3)
    assert at_30.recall == 0.5
    assert at_30.f1 == 0.4
    tied = pd.DataFrame(
        {"f1": [0.5, 0.5, 0.5], "precision": [0.3, 0.4, 0.4], "esik": [0.1, 0.2, 0.3]}
    )
    assert choose_threshold(tied) == 0.3
    assert metrics_at([1, 0, 1, 0], [0.1, 0.3, 0.5, 0.9], 0.3)["confusion_matrix"] == [
        [0, 2],
        [1, 1],
    ]


@pytest.mark.parametrize(
    "target,probability",
    [
        ([], []),
        ([0, 1], [0.2]),
        ([2], [0.3]),
        ([0], [float("nan")]),
        ([0], [1.1]),
        ([1], [-0.1]),
    ],
)
def test_invalid_metric_inputs(target: list, probability: list) -> None:
    with pytest.raises(ValueError):
        checked_arrays(target, probability)


def test_calibration_bins_and_empty_risk_group() -> None:
    table = bin_table([0, 1, 1, 0], [0, 0.3, 0.65, 1], [0, 0.3, 0.65, 1])
    assert list(table["n"]) == [1, 1, 2]
    assert list(table["gelmedi"]) == [0, 1, 1]
    empty = bin_table([0, 1], [0.1, 0.2], [0, 0.3, 0.65, 1])
    assert empty.iloc[1]["n"] == 0 and pd.isna(empty.iloc[1]["oran"])
    assert rate_summary([])["oran"] is None
    assert rate_summary([0, 1])["alt95"] < 0.5 < rate_summary([0, 1])["ust95"]


def test_top_risk_lift_and_deterministic_ties() -> None:
    y = np.array([1, 1, 0, 1, 0, 0, 1, 0, 0, 0])
    p = np.linspace(0.9, 0.1, 10)
    result = top_risk_table(y, p, np.arange(10))
    assert list(result["n"]) == [1, 2, 3]
    assert result.iloc[0]["lift"] == 2.5
    assert result.iloc[2]["lift"] == pytest.approx((2 / 3) / 0.4)
    tied = top_risk_table([0, 1], [0.5, 0.5], [2, 1])
    assert tied.iloc[0]["gelmedi"] == 1
    with pytest.raises(ValueError):
        top_risk_table([0, 1], [0.5, 0.5], [1, 1])


def test_sigmoid_monotonic_and_conservative_acceptance() -> None:
    probability = np.array([0, 0.1, 0.3, 0.9, 1])
    assert np.isfinite(logit(probability)).all()
    assert (np.diff(logit(probability).ravel()) > 0).all()
    target = np.tile([0, 1], 300)
    raw = np.full(len(target), 0.25)
    good = np.where(target, 0.8, 0.2)
    gain = {"kazanc": 0.2, "alt95": 0.1, "ust95": 0.3}
    accepted, _ = accept_calibration(Protocol(), target, target, raw, good, gain, 1)
    assert accepted
    for changed in (
        {"kazanc": 0.001, "alt95": -0.001, "ust95": 0.01},
        {"kazanc": 0.2, "alt95": -0.01, "ust95": 0.3},
    ):
        assert not accept_calibration(
            Protocol(), target, target, raw, good, changed, 1
        )[0]
    assert not accept_calibration(Protocol(), target[:10], target, raw, good, gain, 1)[
        0
    ]
    assert not accept_calibration(Protocol(), target, target, raw, good, gain, -1)[0]


def test_patient_bootstrap_is_paired_and_reproducible() -> None:
    target = np.array([0, 1, 1, 0])
    raw, calibrated = np.full(4, 0.5), np.array([0.1, 0.9, 0.8, 0.2])
    first = cluster_brier_gain(target, raw, calibrated, [1, 1, 2, 2], repeats=50)
    assert first == cluster_brier_gain(
        target, raw, calibrated, [1, 1, 2, 2], repeats=50
    )
    assert first["kazanc"] > 0 and first["alt95"] > 0


def test_temporal_calibration_never_uses_future(database: Path) -> None:
    frame, _ = training_data(database)
    seen = set()
    for fitted, holdout in temporal_folds(frame):
        assert fitted["randevu_zamani"].max() < holdout["tahmin_zamani"].min()
        assert set(fitted["randevu_id"]).isdisjoint(holdout["randevu_id"])
        assert seen.isdisjoint(holdout["randevu_id"])
        seen.update(holdout["randevu_id"])


def test_workflow_locks_test_and_preserves_originals(
    database: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "experiment"
    (root / "data").mkdir(parents=True)
    (root / "config").mkdir()
    shutil.copy2(database, root / "data/mhrs.db")
    project = Path(__file__).resolve().parents[1]
    shutil.copytree(project / "src", root / "src")
    shutil.copy2(project / "config/risk.toml", root / "config/risk.toml")
    original = train(
        root / "data/mhrs.db",
        root / "models/noshow.joblib",
        root / "reports/egitim.json",
    )
    hashes = {
        name: digest(root / name)
        for name in (
            "data/mhrs.db",
            "models/noshow.joblib",
            "reports/egitim.json",
            "config/risk.toml",
        )
    }
    lock = prepare_validation(
        root,
        Protocol(
            model_name=original["metadata"]["selected_model"], bootstrap_repeats=20
        ),
    )
    assert not lock["kalibrasyon"]["denendi"]  # Küçük fixture, sigmoid fit edilmez.
    assert not (root / "reports/degerlendirme/test_tahminler.csv").exists()
    assert lock["politika"]["overbooking_politika_esigi"] is None
    with pytest.raises(FileExistsError):
        prepare_validation(root)
    protected = root / "config/risk.toml"
    content = protected.read_bytes()
    protected.write_bytes(content + b"\n# degisiklik\n")
    with pytest.raises(ValueError, match="Kilit sonrası"):
        finalize_test(root)
    protected.write_bytes(content)
    from sklearn.pipeline import Pipeline

    calls = []
    original_predict = Pipeline.predict_proba

    def tracked(self: Pipeline, *args: object, **kwargs: object) -> np.ndarray:
        calls.append(1)
        return original_predict(self, *args, **kwargs)

    monkeypatch.setattr(Pipeline, "predict_proba", tracked)
    final = finalize_test(root)
    assert calls == [1]
    assert final["nihai_test_calistirma_adedi"] == 1
    with pytest.raises(FileExistsError):
        finalize_test(root)
    assert calls == [1]
    assert hashes == {name: digest(root / name) for name in hashes}
    receipt = json.loads(
        (root / "reports/degerlendirme/test_calistirma_kaydi.json").read_text(
            encoding="utf-8"
        )
    )
    assert receipt["test_tahmin_adedi"] == 1
    assert (
        joblib.load(root / "models/noshow.joblib")["metadata"] == original["metadata"]
    )
