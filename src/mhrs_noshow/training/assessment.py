"""Çalışan modeli değiştirmeden doğrulamada kilitlenen tek test değerlendirmesi."""

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss

from mhrs_noshow.data.repository import training_data
from mhrs_noshow.features.schema import (
    CATEGORICAL_FEATURES,
    NUMERIC_FEATURES,
    feature_frame,
)
from mhrs_noshow.prediction.service import RiskBands
from mhrs_noshow.training.model import SEED, build_pipeline, evaluate, write_json
from mhrs_noshow.training.split import chronological_split

THRESHOLDS = tuple(round(value / 100, 2) for value in range(10, 51))


@dataclass(frozen=True)
class Protocol:
    """Sonuçlara bakmadan sabitlenen, klinik anlam taşımayan deney kuralları."""

    model_name: str = "LogisticRegression"
    min_calibration_rows: int = 500
    min_calibration_class: int = 50
    min_selection_class: int = 50
    min_brier_gain: float = 0.002
    min_relative_brier_gain: float = 0.05
    bootstrap_repeats: int = 2000
    seed: int = SEED


def digest(path: Path) -> str:
    """Dosyanın değişmediğini doğrulamak için SHA-256."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def checked_arrays(
    target: Any,
    probability: Any,
) -> tuple[np.ndarray, np.ndarray]:
    """Metriklere geçersiz/boş veya boyutu farklı veri sokma."""
    y = np.asarray(target)
    p = np.asarray(probability, dtype=float)
    if y.ndim != 1 or p.shape != y.shape or not len(y):
        raise ValueError("Hedef ve olasılık aynı uzunlukta, dolu vektörler olmalı.")
    if not np.isin(y, [0, 1]).all() or not np.isfinite(p).all():
        raise ValueError("Hedef 0/1, olasılık sonlu olmalı.")
    if not ((p >= 0) & (p <= 1)).all():
        raise ValueError("Olasılık 0..1 aralığında olmalı.")
    return y.astype(int), p


def rate_summary(target: Any) -> dict[str, Any]:
    """Oran ve Wilson %95 aralığı; boş grup bilinmiyor olarak kalır."""
    y = np.asarray(target, dtype=int)
    n, positives = len(y), int(y.sum())
    if not n:
        return {"n": 0, "gelmedi": 0, "oran": None, "alt95": None, "ust95": None}
    rate, z = positives / n, 1.959963984540054
    denominator = 1 + z**2 / n
    center = (rate + z**2 / (2 * n)) / denominator
    half = z * np.sqrt(rate * (1 - rate) / n + z**2 / (4 * n**2)) / denominator
    return {
        "n": n,
        "gelmedi": positives,
        "oran": rate,
        "alt95": float(max(0, center - half)),
        "ust95": float(min(1, center + half)),
    }


def threshold_table(target: Any, probability: Any) -> pd.DataFrame:
    """0.10..0.50, 0.01 adım; eşitlik pozitif sınıfa girer."""
    y, p = checked_arrays(target, probability)
    rows = []
    for threshold in THRESHOLDS:
        positive = p >= threshold
        tp = int(((y == 1) & positive).sum())
        fp = int(((y == 0) & positive).sum())
        fn = int(((y == 1) & ~positive).sum())
        tn = int(((y == 0) & ~positive).sum())
        rows.append(
            {
                "esik": threshold,
                "precision": tp / (tp + fp) if tp + fp else 0.0,
                "recall": tp / (tp + fn) if tp + fn else 0.0,
                "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0.0,
                "FP": fp,
                "FN": fn,
                "TP": tp,
                "TN": tn,
            }
        )
    return pd.DataFrame(rows)


def choose_threshold(table: pd.DataFrame) -> float:
    """En yüksek F1; eşitlikte precision, sonra yüksek eşik. Maliyet bilinmiyor."""
    ordered = table.sort_values(["f1", "precision", "esik"], ascending=False)
    return float(ordered.iloc[0]["esik"])


def metrics_at(target: Any, probability: Any, threshold: float) -> dict[str, Any]:
    """Tek, önceden seçilmiş eşik için metrikler; testte tarama yapılmaz."""
    y, p = checked_arrays(target, probability)
    result = evaluate(pd.Series(y), p)
    positive = p >= threshold
    tp = int(((y == 1) & positive).sum())
    fp = int(((y == 0) & positive).sum())
    fn = int(((y == 1) & ~positive).sum())
    tn = int(((y == 0) & ~positive).sum())
    result.update(
        precision=tp / (tp + fp) if tp + fp else 0.0,
        recall=tp / (tp + fn) if tp + fn else 0.0,
        f1=2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0.0,
        confusion_matrix=[[tn, fp], [fn, tp]],
        siniflama_esigi=threshold,
        log_loss=float(log_loss(y, p, labels=[0, 1])),
        ortalama_olasilik=float(p.mean()),
        gozlenen_oran=float(y.mean()),
    )
    return result


def bin_table(target: Any, probability: Any, edges: Any) -> pd.DataFrame:
    """Kalibrasyon/risk dilimleri, destek sayısı ve gözlenen oran aralığı."""
    y, p = checked_arrays(target, probability)
    edges = np.asarray(edges, dtype=float)
    if edges[0] != 0 or edges[-1] != 1 or not (np.diff(edges) > 0).all():
        raise ValueError("Dilim sınırları artan ve 0..1'i kapsayan değerler olmalı.")
    membership = np.searchsorted(edges[1:-1], p, side="right")
    rows = []
    for index, (lower, upper) in enumerate(zip(edges[:-1], edges[1:], strict=True)):
        mask = membership == index
        rows.append(
            {
                "dilim": index + 1,
                "alt": lower,
                "ust": upper,
                **rate_summary(y[mask]),
                "ortalama_olasilik": float(p[mask].mean()) if mask.any() else None,
            }
        )
    return pd.DataFrame(rows)


def top_risk_table(target: Any, probability: Any, appointment_ids: Any) -> pd.DataFrame:
    """Kümülatif üst risk grupları; bağlarda ID artan, büyüklük ceil(n*q)."""
    y, p = checked_arrays(target, probability)
    ids = np.asarray(appointment_ids)
    if ids.shape != y.shape or len(np.unique(ids)) != len(ids):
        raise ValueError("Sıralama için tekil randevu kimlikleri gerekli.")
    order = np.lexsort((ids, -p))
    base_rate = float(y.mean())
    rows = []
    for share in (0.10, 0.20, 0.30):
        count = int(np.ceil(len(y) * share))
        selected = y[order[:count]]
        rate = float(selected.mean())
        rows.append(
            {
                "ust_pay": share,
                **rate_summary(selected),
                "temel_oran": base_rate,
                "lift": rate / base_rate if base_rate else None,
                "gelmeyen_yakalama_orani": float(selected.sum() / y.sum())
                if y.sum()
                else None,
            }
        )
    return pd.DataFrame(rows)


def temporal_folds(frame: pd.DataFrame) -> list[tuple[pd.DataFrame, pd.DataFrame]]:
    """İlk %40 başlangıç; sonraki üç %20 blok yalnız geçmişten tahmin edilir."""
    ordered = frame.sort_values(["randevu_zamani", "randevu_id"])
    boundaries = [
        ordered.iloc[min(len(ordered) - 1, int(len(ordered) * share))]["randevu_zamani"]
        for share in (0.4, 0.6, 0.8)
    ]
    folds = []
    for index, start in enumerate(boundaries):
        end = boundaries[index + 1] if index < 2 else None
        holdout = ordered.loc[ordered["randevu_zamani"] >= start]
        if end is not None:
            holdout = holdout.loc[holdout["randevu_zamani"] < end]
        fitted = ordered.loc[ordered["randevu_zamani"] < start - pd.Timedelta(hours=24)]
        if fitted.empty or holdout.empty or fitted["hedef_gelmedi"].nunique() != 2:
            raise ValueError("Zamansal kalibrasyon katı yetersiz.")
        folds.append((fitted.copy(), holdout.copy()))
    return folds


def logit(probability: Any) -> np.ndarray:
    """Sayısal kararlılık için sabit kırpma; ayarlanan hiperparametre değildir."""
    p = np.clip(np.asarray(probability, dtype=float), 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p)).reshape(-1, 1)


def cluster_brier_gain(
    target: Any,
    raw: Any,
    calibrated: Any,
    patient_ids: Any,
    repeats: int = 2000,
    seed: int = SEED,
) -> dict[str, float]:
    """Eşlenik hasta kümesi bootstrap; zaman bağımlılığı için tam güvence değildir."""
    y, raw = checked_arrays(target, raw)
    _, calibrated = checked_arrays(y, calibrated)
    ids = np.asarray(patient_ids)
    if ids.shape != y.shape or repeats < 2:
        raise ValueError("Hasta kümeleri veya bootstrap tekrar sayısı geçersiz.")
    _, inverse = np.unique(ids, return_inverse=True)
    improvement = (y - raw) ** 2 - (y - calibrated) ** 2
    totals = np.bincount(inverse, weights=improvement)
    sizes = np.bincount(inverse)
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, len(sizes), size=(repeats, len(sizes)))
    gains = totals[draws].sum(axis=1) / sizes[draws].sum(axis=1)
    low, high = np.quantile(gains, [0.025, 0.975])
    return {
        "kazanc": float(improvement.mean()),
        "alt95": float(low),
        "ust95": float(high),
    }


def accept_calibration(
    protocol: Protocol,
    calibration_target: Any,
    selection_target: Any,
    raw: Any,
    calibrated: Any,
    gain: dict[str, float],
    slope: float,
) -> tuple[bool, dict[str, bool]]:
    """Küçük örneklem veya belirsiz iyileşmede mevcut olasılığı koru."""
    y = np.asarray(calibration_target, dtype=int)
    selection = np.asarray(selection_target, dtype=int)
    raw_brier = float(brier_score_loss(selection, raw))
    checks = {
        "kalibrasyon_satiri_yeterli": len(y) >= protocol.min_calibration_rows,
        "kalibrasyon_siniflari_yeterli": min(int(y.sum()), int((1 - y).sum()))
        >= protocol.min_calibration_class,
        "secim_siniflari_yeterli": min(int(selection.sum()), int((1 - selection).sum()))
        >= protocol.min_selection_class,
        "pozitif_egim": slope > 0,
        "mutlak_brier_kazanci": gain["kazanc"] >= protocol.min_brier_gain,
        "goreli_brier_kazanci": gain["kazanc"]
        >= protocol.min_relative_brier_gain * raw_brier,
        "bootstrap_alt_sinir_pozitif": gain["alt95"] > 0,
        "log_loss_kotulesmedi": log_loss(selection, calibrated)
        <= log_loss(selection, raw),
    }
    return bool(all(checks.values())), {
        key: bool(value) for key, value in checks.items()
    }


def period_summary(frame: pd.DataFrame, name: str) -> dict[str, Any]:
    """Dönem oranlarını sayılar ve belirsizlikle sun."""
    return {
        "donem": name,
        **rate_summary(frame["hedef_gelmedi"]),
        "baslangic": str(frame["randevu_zamani"].min()),
        "bitis": str(frame["randevu_zamani"].max()),
    }


def covariate_drift(reference: pd.DataFrame, current: pd.DataFrame) -> pd.DataFrame:
    """Sayısallarda standart ortalama farkı; kategoriklerde toplam varyasyon."""
    rows = []
    for column in NUMERIC_FEATURES:
        standard = float(reference[column].std(ddof=0))
        difference = float(current[column].mean() - reference[column].mean())
        rows.append(
            {
                "ozellik": column,
                "olcum": "standart_ortalama_farki",
                "deger": difference / standard if standard else None,
                "egitim_ortalama": float(reference[column].mean()),
                "donem_ortalama": float(current[column].mean()),
            }
        )
    for column in CATEGORICAL_FEATURES:
        left = (
            reference[column].fillna("EKSIK").astype(str).value_counts(normalize=True)
        )
        right = current[column].fillna("EKSIK").astype(str).value_counts(normalize=True)
        categories = left.index.union(right.index)
        distance = (
            left.reindex(categories, fill_value=0)
            - right.reindex(categories, fill_value=0)
        ).abs().sum() / 2
        rows.append(
            {"ozellik": column, "olcum": "toplam_varyasyon", "deger": float(distance)}
        )
    return pd.DataFrame(rows)


def save_csv(directory: Path, name: str, table: pd.DataFrame) -> None:
    """Türkçe başlıkları koruyan tablo çıktısı."""
    directory.mkdir(parents=True, exist_ok=True)
    table.to_csv(
        directory / f"{name}.csv", index=False, encoding="utf-8", float_format="%.10g"
    )


def protected_inputs(root: Path) -> dict[str, str]:
    """Kilit sonrası veri/model/politika kodunun değişmesini engelle."""
    names = [
        "data/mhrs.db",
        "models/noshow.joblib",
        "reports/egitim.json",
        "config/risk.toml",
        "src/mhrs_noshow/training/assessment.py",
        "src/mhrs_noshow/training/model.py",
        "src/mhrs_noshow/training/split.py",
        "src/mhrs_noshow/data/repository.py",
        "src/mhrs_noshow/features/schema.py",
    ]
    return {name: digest(root / name) for name in names}


def prepare_validation(root: Path, protocol: Protocol | None = None) -> dict[str, Any]:
    """Test metriği hesaplamadan seçim yap ve politikayı diske kilitle."""
    protocol = protocol or Protocol()
    directory = root / "reports/degerlendirme"
    lock_path = directory / "politika_kilidi.json"
    if lock_path.exists():
        raise FileExistsError("Politika zaten kilitli; seçim tekrar çalıştırılmadı.")
    write_json(directory / "protokol.json", asdict(protocol))
    original_hashes = protected_inputs(root)
    frame, quality = training_data(root / "data/mhrs.db")
    outer, test, outer_split = chronological_split(frame)
    inner, validation, inner_split = chronological_split(outer)
    previous = json.loads((root / "reports/egitim.json").read_text(encoding="utf-8"))
    if (
        previous["dis_ayrim"] != outer_split
        or previous["ic_dogrulama_ayrimi"] != inner_split
    ):
        raise ValueError("Önceki kronolojik ayrımlar değişmiş.")
    artifact = joblib.load(root / "models/noshow.joblib")
    if artifact["metadata"]["selected_model"] != protocol.model_name:
        raise ValueError("Mevcut model bu protokolün sabit modeliyle uyuşmuyor.")
    oof_rows, fold_reports = [], []
    for number, (fitted, holdout) in enumerate(temporal_folds(inner), start=1):
        model = build_pipeline(protocol.model_name)
        model.fit(feature_frame(fitted), fitted["hedef_gelmedi"])
        probabilities = model.predict_proba(feature_frame(holdout))[:, 1]
        block = holdout[
            ["randevu_id", "hasta_id", "randevu_zamani", "hedef_gelmedi"]
        ].copy()
        block["probability"] = probabilities
        oof_rows.append(block)
        fold_reports.append(
            {
                "kat": number,
                "egitim": period_summary(fitted, "kat_egitim"),
                "kalibrasyon": period_summary(holdout, "kat_kalibrasyon"),
                "zaman_guvenli": bool(
                    fitted["randevu_zamani"].max() < holdout["tahmin_zamani"].min()
                ),
            }
        )
    oof = pd.concat(oof_rows, ignore_index=True)
    if oof["randevu_id"].duplicated().any() or not set(oof["randevu_id"]).isdisjoint(
        validation["randevu_id"]
    ):
        raise ValueError("Kalibrasyon ve seçim kayıtları ayrık değil.")
    base = build_pipeline(protocol.model_name)
    base.fit(feature_frame(inner), inner["hedef_gelmedi"])
    raw = base.predict_proba(feature_frame(validation))[:, 1]
    raw_metrics = metrics_at(validation["hedef_gelmedi"], raw, 0.50)
    expected_ap = previous["dogrulama_metrikleri"][protocol.model_name]["pr_auc_ap"]
    if not np.isclose(raw_metrics["pr_auc_ap"], expected_ap, atol=1e-12):
        raise ValueError("Önceki doğrulama tahminleri yeniden üretilemedi.")
    sufficient = (
        len(oof) >= protocol.min_calibration_rows
        and min(int(oof["hedef_gelmedi"].sum()), int(oof["hedef_gelmedi"].eq(0).sum()))
        >= protocol.min_calibration_class
    )
    accepted, checks, calibrator = False, {}, None
    calibrated, calibration_report = (
        None,
        {"denendi": False, "neden": "Yetersiz kalibrasyon sınıf desteği"},
    )
    if sufficient:
        calibrator = LogisticRegression(
            C=1.0, max_iter=2000, random_state=protocol.seed
        )
        calibrator.fit(logit(oof["probability"]), oof["hedef_gelmedi"])
        calibrated = calibrator.predict_proba(logit(raw))[:, 1]
        gain = cluster_brier_gain(
            validation["hedef_gelmedi"],
            raw,
            calibrated,
            validation["hasta_id"],
            protocol.bootstrap_repeats,
            protocol.seed,
        )
        accepted, checks = accept_calibration(
            protocol,
            oof["hedef_gelmedi"],
            validation["hedef_gelmedi"],
            raw,
            calibrated,
            gain,
            float(calibrator.coef_[0, 0]),
        )
        calibration_report = {
            "denendi": True,
            "kabul": accepted,
            "kontroller": checks,
            "brier_kazanci_hasta_bootstrap": gain,
            "sigmoid_egim": float(calibrator.coef_[0, 0]),
            "sigmoid_sabit": float(calibrator.intercept_[0]),
            "dogrulama_metrikleri": metrics_at(
                validation["hedef_gelmedi"], calibrated, 0.50
            ),
            "oof_uyum_brier_ham": float(
                brier_score_loss(oof["hedef_gelmedi"], oof["probability"])
            ),
            "oof_uyum_brier_sigmoid": float(
                brier_score_loss(
                    oof["hedef_gelmedi"],
                    calibrator.predict_proba(logit(oof["probability"]))[:, 1],
                )
            ),
        }
    selected = calibrated if accepted else raw
    table = threshold_table(validation["hedef_gelmedi"], selected)
    threshold = choose_threshold(table)
    risk = RiskBands.from_toml(root / "config/risk.toml")
    for name, probability in (("ham", raw), ("sigmoid", calibrated)):
        if probability is None:
            continue
        save_csv(
            directory,
            f"dogrulama_esikler_{name}",
            threshold_table(validation["hedef_gelmedi"], probability),
        )
        save_csv(
            directory,
            f"dogrulama_kalibrasyon_{name}",
            bin_table(validation["hedef_gelmedi"], probability, np.linspace(0, 1, 11)),
        )
    save_csv(
        directory,
        "dogrulama_risk_gruplari",
        bin_table(
            validation["hedef_gelmedi"],
            selected,
            [0, risk.low_threshold, risk.high_threshold, 1],
        ),
    )
    save_csv(
        directory,
        "dogrulama_ust_risk",
        top_risk_table(validation["hedef_gelmedi"], selected, validation["randevu_id"]),
    )
    prediction_table = validation[
        ["randevu_id", "randevu_zamani", "hedef_gelmedi"]
    ].copy()
    prediction_table["ham"] = raw
    if calibrated is not None:
        prediction_table["sigmoid"] = calibrated
    save_csv(directory, "dogrulama_tahminler", prediction_table)
    save_csv(directory, "kalibrasyon_oof", oof.drop(columns="hasta_id"))
    save_csv(directory, "dogrulama_ozellik_kaymasi", covariate_drift(inner, validation))
    calibration_path = root / "models/degerlendirme_sigmoid.joblib"
    joblib.dump(calibrator, calibration_path)
    policy = {
        "yaklasim": "sigmoid" if accepted else "ham",
        "siniflama_esigi": threshold,
        "siniflama_kurali": (
            "Doğrulamada en yüksek F1, eşitlikte precision ve yüksek eşik"
        ),
        "risk_esikleri": asdict(risk),
        "overbooking_politika_esigi": None,
        "calisan_sistem_degistirildi": False,
    }
    result = {
        "protokol": asdict(protocol),
        "politika": policy,
        "katlar": fold_reports,
        "dis_ayrim": outer_split,
        "ic_ayrim": inner_split,
        "kalibrasyon_destegi": rate_summary(oof["hedef_gelmedi"]),
        "kalibrasyon": calibration_report,
        "ham_dogrulama": raw_metrics,
        "secilen_dogrulama": metrics_at(
            validation["hedef_gelmedi"], selected, threshold
        ),
        "donemler": [
            period_summary(inner, "egitim"),
            period_summary(validation, "dogrulama"),
        ],
        "veri_kalitesi": quality,
        "test_kayit_kimlik_sha256": hashlib.sha256(
            test["randevu_id"].to_numpy().tobytes()
        ).hexdigest(),
        "korunan_dosyalar": original_hashes,
        "kalibrator_sha256": digest(calibration_path),
        "son_test_henuz_degerlendirilmedi": True,
    }
    if protected_inputs(root) != original_hashes:
        raise ValueError("Seçim sırasında korunan dosya değişti.")
    write_json(lock_path, result)
    return result


def finalize_test(root: Path) -> dict[str, Any]:
    """Kilitli tek yaklaşım/eşik; test tahmini yalnız bu noktada bir kez üretilir."""
    directory = root / "reports/degerlendirme"
    lock = json.loads((directory / "politika_kilidi.json").read_text(encoding="utf-8"))
    receipt = directory / "test_calistirma_kaydi.json"
    if receipt.exists():
        raise FileExistsError(
            "Nihai test zaten başlatılmış; yeniden değerlendirme engellendi."
        )
    if protected_inputs(root) != lock["korunan_dosyalar"]:
        raise ValueError("Kilit sonrası veri/model/kod/risk ayarları değişmiş.")
    calibration_path = root / "models/degerlendirme_sigmoid.joblib"
    if digest(calibration_path) != lock["kalibrator_sha256"]:
        raise ValueError("Kilit sonrası kalibratör değişmiş.")
    frame, _ = training_data(root / "data/mhrs.db")
    outer, test, outer_split = chronological_split(frame)
    inner, validation, _ = chronological_split(outer)
    if (
        hashlib.sha256(test["randevu_id"].to_numpy().tobytes()).hexdigest()
        != lock["test_kayit_kimlik_sha256"]
    ):
        raise ValueError("Test üyeliği değişmiş.")
    policy = lock["politika"]
    # x modu ikinci çalıştırmanın ilk kaydı ezmesini de engeller.
    with receipt.open("x", encoding="utf-8") as stream:
        json.dump(
            {
                "durum": "baslatildi",
                "politika_kilidi_sha256": digest(directory / "politika_kilidi.json"),
            },
            stream,
        )
    artifact = joblib.load(root / "models/noshow.joblib")
    probability = artifact["pipeline"].predict_proba(feature_frame(test))[:, 1]
    if policy["yaklasim"] == "sigmoid":
        calibrator = joblib.load(calibration_path)
        probability = calibrator.predict_proba(logit(probability))[:, 1]
    predictions = test[["randevu_id", "randevu_zamani", "hedef_gelmedi"]].copy()
    predictions["probability"] = probability
    save_csv(directory, "test_tahminler", predictions)
    target = test["hedef_gelmedi"]
    risk = policy["risk_esikleri"]
    test_metrics = metrics_at(target, probability, policy["siniflama_esigi"])
    save_csv(
        directory,
        "test_kalibrasyon",
        bin_table(target, probability, np.linspace(0, 1, 11)),
    )
    save_csv(
        directory,
        "test_risk_gruplari",
        bin_table(
            target, probability, [0, risk["low_threshold"], risk["high_threshold"], 1]
        ),
    )
    save_csv(
        directory,
        "test_ust_risk",
        top_risk_table(target, probability, test["randevu_id"]),
    )
    save_csv(directory, "test_ozellik_kaymasi", covariate_drift(inner, test))
    periods = pd.DataFrame(
        [
            period_summary(inner, "egitim"),
            period_summary(validation, "dogrulama"),
            period_summary(test, "test"),
            period_summary(outer, "dis_egitim_birlesik"),
        ]
    )
    save_csv(directory, "donemler", periods)
    months = []
    for name, part in (("egitim", inner), ("dogrulama", validation), ("test", test)):
        for month, block in part.groupby(part["randevu_zamani"].dt.to_period("M")):
            months.append(
                {
                    "donem": name,
                    "ay": str(month),
                    **rate_summary(block["hedef_gelmedi"]),
                }
            )
    save_csv(directory, "aylik_oranlar", pd.DataFrame(months))
    if (
        protected_inputs(root) != lock["korunan_dosyalar"]
        or outer_split != lock["dis_ayrim"]
    ):
        raise ValueError("Nihai test sırasında korunan dosya/ayrım değişti.")
    result = {
        "kilit": lock,
        "test_metrikleri": test_metrics,
        "donemler": periods.to_dict("records"),
        "test_sabit_egitim_orani_brier": float(
            brier_score_loss(target, np.full(len(test), outer["hedef_gelmedi"].mean()))
        ),
        "nihai_test_calistirma_adedi": 1,
        "korunan_dosyalar_degismedi": True,
    }
    write_json(directory / "nihai_sonuc.json", result)
    write_json(
        receipt,
        {
            "durum": "tamamlandi",
            "test_tahmin_adedi": 1,
            "politika_kilidi_sha256": digest(directory / "politika_kilidi.json"),
        },
    )
    return result
