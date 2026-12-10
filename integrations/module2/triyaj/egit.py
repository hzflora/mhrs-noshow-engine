"""Model eğitim ve değerlendirme CLI aracı.

Kullanım:
    python -m triyaj.egit
    python -m triyaj.egit --db cikti/mhrs.db --cikti cikti/triyaj_model.joblib
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd
from sklearn.metrics import accuracy_score, f1_score, recall_score
from sklearn.model_selection import GroupKFold

from triyaj.kurallar import acil_durum_kontrol
from triyaj.model import SklearnTriyajModeli, VARSAYILAN_MODEL_YOLU
from triyaj.veri import (
    VARSAYILAN_DB,
    branslari_yukle,
    egitim_test_ayir,
    ek_ornekler_df,
    triyaj_verisini_yukle,
)

VARSAYILAN_RAPOR_YOLU = Path(__file__).resolve().parent.parent / "cikti" / "triyaj_rapor.json"


def degerlendir_kalip_bazli(df: pd.DataFrame, tohum: int = 42) -> dict:
    """veri_sozlugu.md kuralına uygun kalip_no bazlı sızıntısız değerlendirme."""
    egitim_df, test_df = egitim_test_ayir(df, test_orani=0.2, tohum=tohum)

    model = SklearnTriyajModeli().egit(egitim_df)

    gercek_aciliyet = test_df["aciliyet"].tolist()
    tahmin_aciliyet_saf = []
    tahmin_aciliyet_hibrit = []

    gercek_brans = []
    tahmin_brans_top1 = []
    top2_isabet = 0
    alt_uyumlu_isabet = 0

    for _, row in test_df.iterrows():
        metin = str(row["metin"])
        t = model.tahmin_et(metin)
        tahmin_aciliyet_saf.append(t.aciliyet)

        kural_acil, _ = acil_durum_kontrol(metin)
        hibrit_acil = "ACIL" if (kural_acil or t.aciliyet == "ACIL") else t.aciliyet
        tahmin_aciliyet_hibrit.append(hibrit_acil)

        if pd.notna(row["brans_adi"]) and str(row["brans_adi"]).strip():
            gercek = str(row["brans_adi"]).strip()
            alt = str(row["alternatif_brans_adi"]).strip() if pd.notna(row["alternatif_brans_adi"]) else None
            gercek_brans.append(gercek)
            top1 = t.brans_siralamasi[0][0]
            top2 = [b for b, _ in t.brans_siralamasi[:2]]
            tahmin_brans_top1.append(top1)
            if gercek in top2:
                top2_isabet += 1
            if top1 == gercek or (alt and top1 == alt):
                alt_uyumlu_isabet += 1

    # 5-katlı GroupKFold (kalip_no bazlı) çapraz doğrulama
    gkf = GroupKFold(n_splits=5)
    cv_brans_f1 = []
    cv_acil_recall = []
    for tr_idx, va_idx in gkf.split(df, df["aciliyet"], groups=df["kalip_no"]):
        m = SklearnTriyajModeli().egit(df.iloc[tr_idx])
        va = df.iloc[va_idx]
        y_true_a, y_pred_a = [], []
        y_true_b, y_pred_b = [], []
        for _, r in va.iterrows():
            t = m.tahmin_et(str(r["metin"]))
            k_acil, _ = acil_durum_kontrol(str(r["metin"]))
            y_true_a.append(str(r["aciliyet"]))
            y_pred_a.append("ACIL" if (k_acil or t.aciliyet == "ACIL") else t.aciliyet)
            if pd.notna(r["brans_adi"]) and str(r["brans_adi"]).strip():
                y_true_b.append(str(r["brans_adi"]).strip())
                y_pred_b.append(t.brans_siralamasi[0][0])
        cv_brans_f1.append(f1_score(y_true_b, y_pred_b, average="macro", zero_division=0))
        acil_true = [1 if x == "ACIL" else 0 for x in y_true_a]
        acil_pred = [1 if x == "ACIL" else 0 for x in y_pred_a]
        if sum(acil_true) > 0:
            cv_acil_recall.append(recall_score(acil_true, acil_pred, zero_division=0))

    acil_gercek_bin = [1 if x == "ACIL" else 0 for x in gercek_aciliyet]
    acil_saf_bin = [1 if x == "ACIL" else 0 for x in tahmin_aciliyet_saf]
    acil_hibrit_bin = [1 if x == "ACIL" else 0 for x in tahmin_aciliyet_hibrit]

    return {
        "toplam_satir": int(len(df)),
        "benzersiz_kalip_sayisi": int(df["kalip_no"].nunique()),
        "holdout_egitim_satir": int(len(egitim_df)),
        "holdout_test_satir": int(len(test_df)),
        "holdout_aciliyet_accuracy_saf": round(float(accuracy_score(gercek_aciliyet, tahmin_aciliyet_saf)), 4),
        "holdout_aciliyet_accuracy_hibrit": round(float(accuracy_score(gercek_aciliyet, tahmin_aciliyet_hibrit)), 4),
        "holdout_acil_recall_saf": round(float(recall_score(acil_gercek_bin, acil_saf_bin, zero_division=0)), 4),
        "holdout_acil_recall_hibrit": round(float(recall_score(acil_gercek_bin, acil_hibrit_bin, zero_division=0)), 4),
        "holdout_brans_accuracy": round(float(accuracy_score(gercek_brans, tahmin_brans_top1)), 4),
        "holdout_brans_macro_f1": round(
            float(f1_score(gercek_brans, tahmin_brans_top1, average="macro", zero_division=0)), 4
        ),
        "holdout_brans_top2_accuracy": round(float(top2_isabet / max(len(gercek_brans), 1)), 4),
        "holdout_brans_alternatif_uyumlu_accuracy": round(float(alt_uyumlu_isabet / max(len(gercek_brans), 1)), 4),
        "cv5_kalip_bazli_brans_macro_f1_ort": round(float(sum(cv_brans_f1) / len(cv_brans_f1)), 4),
        "cv5_kalip_bazli_acil_recall_hibrit_ort": round(
            float(sum(cv_acil_recall) / max(len(cv_acil_recall), 1)), 4
        ),
    }


def egit_ve_kaydet(
    db_yolu: Path | None = None,
    model_yolu: Path = VARSAYILAN_MODEL_YOLU,
    rapor_yolu: Path = VARSAYILAN_RAPOR_YOLU,
    ek_ornek_kullan: bool = True,
) -> dict:
    df = triyaj_verisini_yukle(db_yolu=db_yolu)
    branslar = branslari_yukle(db_yolu=db_yolu)

    # 1) Değerlendirme yalnızca 1. grubun orijinal verisi üzerinde (kalip_no sızıntısız) yapılır.
    rapor = degerlendir_kalip_bazli(df)

    # 2) Final üretim modeli tüm veri + günlük Türkçe ek örneklerle eğitilir.
    egitim_tam = pd.concat([df, ek_ornekler_df(branslar)], ignore_index=True) if ek_ornek_kullan else df
    model = SklearnTriyajModeli().egit(egitim_tam)
    model.kaydet(model_yolu)

    rapor["uretim_egitim_satir"] = int(len(egitim_tam))
    rapor["ek_ornek_dahil"] = ek_ornek_kullan
    rapor["model_yolu"] = str(model_yolu)

    rapor_yolu.parent.mkdir(parents=True, exist_ok=True)
    rapor_yolu.write_text(json.dumps(rapor, ensure_ascii=False, indent=2), encoding="utf-8")
    return rapor


def main() -> None:
    for akis in (sys.stdout, sys.stderr):
        if hasattr(akis, "reconfigure"):
            akis.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="MHRS Modül 2 (AI Triyaj) model eğitimi ve değerlendirmesi")
    parser.add_argument("--db", type=Path, default=VARSAYILAN_DB, help="SQLite veritabanı yolu")
    parser.add_argument("--cikti", type=Path, default=VARSAYILAN_MODEL_YOLU, help="Kaydedilecek model yolu")
    parser.add_argument("--rapor", type=Path, default=VARSAYILAN_RAPOR_YOLU, help="Kaydedilecek JSON rapor yolu")
    parser.add_argument("--ek-orneksiz", action="store_true", help="Günlük Türkçe ek örnekleri dahil etme")
    args = parser.parse_args()

    rapor = egit_ve_kaydet(
        db_yolu=args.db,
        model_yolu=args.cikti,
        rapor_yolu=args.rapor,
        ek_ornek_kullan=not args.ek_orneksiz,
    )
    print(json.dumps(rapor, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
