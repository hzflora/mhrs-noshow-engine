"""Makine öğrenmesi / NLP katmanı: değiştirilebilir Triyaj modeli arayüzü ve scikit-learn uygulaması."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline

from triyaj.kurallar import metin_ascii, metin_norm

VARSAYILAN_MODEL_YOLU = Path(__file__).resolve().parent.parent / "cikti" / "triyaj_model.joblib"

# Genel Türkçe tıbbi semptom / anatomi kök sözlüğü (ASCII-katlanmış).
# Modelin yalnızca 107 sentetik kalıbı ezberlemesini önleyip görülmemiş cümlelere genellemesini sağlar.
_BRANS_SEMPTOM_KOKLERI: dict[str, tuple[str, ...]] = {
    "Dahiliye": (
        "halsiz", "yorul", "mide", "siskinlik", "reflu", "eksiyor", "istah", "atesim",
        "kilo ver", "kan tahlil", "kansiz", "demir eksik", "bulanti", "ishal", "karnimin ust",
    ),
    "Kardiyoloji": (
        "kalp", "kalbim", "carpinti", "gogus", "gogsum", "tansiyon", "efor", "merdiven",
        "bacaklarim sis", "ensem agri", "gozlerimde kararma",
    ),
    "Çocuk Sağlığı ve Hastalıkları": (
        "cocugum", "bebegim", "oglum", "kizim", "asi takvim", "asisi", "pisik",
        "kilo almi", "istahsiz",
    ),
    "Kadın Hastalıkları ve Doğum": (
        "adet", "regl", "hamile", "gebelik", "gebe", "kasiklarimda", "akinti", "smear",
        "kanamam oldu",
    ),
    "Genel Cerrahi": (
        "kasigimda sislik", "makat", "hemoroid", "safra", "ameliyat", "gobegimin cevresi",
        "memede", "kitle",
    ),
    "Ortopedi ve Travmatoloji": (
        "dizim", "diz kapag", "ayak bileg", "burktum", "omzum", "kolumu kaldir",
        "topugum", "dustukten", "dustum", "bilegim sisti", "belimden bacag", "kirik",
    ),
    "Göz Hastalıkları": (
        "goz", "gozum", "gozlerim", "gozluk", "uzagi", "bulanik gor", "siyah nokta",
        "goz tansiyon", "sulan",
    ),
    "Kulak Burun Boğaz": (
        "kulagim", "kulak", "uguldu", "cinlama", "bogazim", "bademcik", "yutkun",
        "burnum", "burun", "sinuzit", "sesim", "kisik", "az duy",
    ),
    "Dermatoloji": (
        "cildim", "cilt", "deri", "kasinti", "kizarik", "sivilce", "saclarim", "sac dokul",
        "ben buyu", "tirnak", "mantar", "egzama", "dokuntu",
    ),
    "Nöroloji": (
        "bas agri", "basim catl", "migren", "titreme", "unutkan", "karincalan",
        "uyusma", "denge kayb", "bas donme",
    ),
    "Üroloji": (
        "idrar", "bogrum", "bobrek", "tuvalete kalk", "prostat",
    ),
    "Göğüs Hastalıkları": (
        "oksuru", "nefes dar", "hirilti", "astim", "horlu", "balgam", "sigara",
    ),
    "Psikiyatri": (
        "keyif alam", "uyuyam", "uyku", "kaygi", "panik", "takinti", "stres",
        "depresyon", "mutsuz", "ilac kontrolum",
    ),
    "Fiziksel Tıp ve Rehabilitasyon": (
        "boynum", "bel fitig", "boyun fitig", "fizik tedavi", "eklem", "sertles",
        "felc sonrasi", "rehabilitasyon", "kas agri", "sirt kas",
    ),
    "Endokrinoloji": (
        "sekerim", "seker hastalig", "diyabet", "tiroid", "guatr", "hormon",
        "kilo ali", "usuyor", "cok su ici",
    ),
    "Çocuk Cerrahisi": (
        "sunnet", "inmemis testis", "gobeginde fitik", "kasiginda sislik", "kasik fitig",
    ),
    "ACIL_SINYAL": (
        "sol kol", "uyustu", "ezici", "soguk ter", "morardi", "konusmam bozul",
        "yuzum", "kaydi", "hareket ettireme", "kanamam durmuyor", "kan kustum",
        "siyah diski", "bayildim", "yuksekten dustum", "dayanilmaz", "sertlesti",
        "dilim sisti", "nobet gecir", "tepki vermiyor", "asiri doz", "kendime zarar",
        "kimyasal", "fiskiriyor", "elektrik carpti", "siddetli kanama",
    ),
}

_SINIF_SIRASI = tuple(_BRANS_SEMPTOM_KOKLERI.keys())


class TibbiSemptomVektorleyici(BaseEstimator, TransformerMixin):
    """Metindeki tıbbi semptom köklerini branş bazlı yoğun öznitelik vektörüne dönüştürür."""

    def fit(self, X, y=None):
        return self

    def transform(self, X):
        matris = np.zeros((len(X), len(_SINIF_SIRASI)), dtype=float)
        for i, metin in enumerate(X):
            folded = metin_ascii(str(metin))
            for j, sinif in enumerate(_SINIF_SIRASI):
                eslesme = sum(1 for kok in _BRANS_SEMPTOM_KOKLERI[sinif] if kok in folded)
                if eslesme > 0:
                    matris[i, j] = float(eslesme)
        # Satır bazlı L2 normalizasyonu
        normlar = np.linalg.norm(matris, axis=1, keepdims=True)
        normlar[normlar == 0.0] = 1.0
        return matris / normlar


@dataclass(frozen=True)
class ModelTahmini:
    aciliyet: str
    aciliyet_olasiliklari: dict[str, float]
    brans_siralamasi: list[tuple[str, float]]  # [(brans_adi, olasilik), ...] azalan sırada


def _on_isle(metin: str) -> str:
    """Hem Türkçe karakterli hem ASCII-katlanmış metni birleştirerek yazım hatalarına dayanıklılık sağlar."""
    tr = metin_norm(metin)
    asc = metin_ascii(metin)
    return tr if tr == asc else f"{tr} {asc}"


class TemelTriyajModeli(ABC):
    """İleride BERTurk / LLM modeliyle değiştirilebilecek soyut model arayüzü."""

    @abstractmethod
    def egit(self, df: pd.DataFrame) -> "TemelTriyajModeli":
        ...

    @abstractmethod
    def tahmin_et(self, metin: str) -> ModelTahmini:
        ...

    @abstractmethod
    def kaydet(self, yol: Path | str) -> None:
        ...

    @classmethod
    @abstractmethod
    def yukle(cls, yol: Path | str) -> "TemelTriyajModeli":
        ...


def _vektorlestirici_olustur() -> FeatureUnion:
    """Kelime n-gram + karakter n-gram + Türkçe tıbbi semptom sözlüğü birleşimi."""
    return FeatureUnion(
        transformer_list=[
            (
                "kelime",
                TfidfVectorizer(
                    preprocessor=_on_isle,
                    ngram_range=(1, 3),
                    sublinear_tf=True,
                    min_df=1,
                    max_features=20000,
                ),
            ),
            (
                "karakter",
                TfidfVectorizer(
                    preprocessor=_on_isle,
                    analyzer="char_wb",
                    ngram_range=(3, 5),
                    sublinear_tf=True,
                    min_df=2,
                    max_features=35000,
                ),
            ),
            ("tibbi_sozluk", TibbiSemptomVektorleyici()),
        ],
        transformer_weights={"kelime": 1.0, "karakter": 0.8, "tibbi_sozluk": 2.5},
    )


class SklearnTriyajModeli(TemelTriyajModeli):
    """İki başlıklı Hibrit TF-IDF + Tıbbi Semptom Sözlüğü + LogisticRegression triyaj modeli."""

    def __init__(self, c_aciliyet: float = 3.0, c_brans: float = 4.0) -> None:
        self.c_aciliyet = c_aciliyet
        self.c_brans = c_brans
        self.aciliyet_hatti: Pipeline | None = None
        self.brans_hatti: Pipeline | None = None

    def egit(self, df: pd.DataFrame) -> "SklearnTriyajModeli":
        metinler = df["metin"].astype(str).tolist()
        aciliyetler = df["aciliyet"].astype(str).tolist()

        self.aciliyet_hatti = Pipeline(
            [
                ("ozellik", _vektorlestirici_olustur()),
                (
                    "siniflandirici",
                    LogisticRegression(
                        C=self.c_aciliyet,
                        class_weight="balanced",
                        max_iter=1000,
                        random_state=42,
                    ),
                ),
            ]
        )
        self.aciliyet_hatti.fit(metinler, aciliyetler)

        # Branş modeli yalnızca ACIL olmayan (brans_adi dolu) kayıtlarda eğitilir.
        poliklinik_df = df[df["brans_adi"].notna() & (df["brans_adi"].astype(str).str.strip() != "")]
        self.brans_hatti = Pipeline(
            [
                ("ozellik", _vektorlestirici_olustur()),
                (
                    "siniflandirici",
                    LogisticRegression(
                        C=self.c_brans,
                        class_weight="balanced",
                        max_iter=1000,
                        random_state=42,
                    ),
                ),
            ]
        )
        self.brans_hatti.fit(
            poliklinik_df["metin"].astype(str).tolist(),
            poliklinik_df["brans_adi"].astype(str).tolist(),
        )
        return self

    def tahmin_et(self, metin: str) -> ModelTahmini:
        if self.aciliyet_hatti is None or self.brans_hatti is None:
            raise RuntimeError("Model henüz eğitilmedi veya yüklenmedi.")

        acil_siniflar = list(self.aciliyet_hatti.classes_)
        acil_olasilik = self.aciliyet_hatti.predict_proba([metin])[0]
        aciliyet_harita = {str(s): float(p) for s, p in zip(acil_siniflar, acil_olasilik)}
        en_iyi_aciliyet = max(aciliyet_harita.items(), key=lambda x: x[1])[0]

        brans_siniflar = list(self.brans_hatti.classes_)
        brans_olasilik = self.brans_hatti.predict_proba([metin])[0]
        sirali_brans = sorted(
            ((str(s), float(p)) for s, p in zip(brans_siniflar, brans_olasilik)),
            key=lambda x: x[1],
            reverse=True,
        )

        return ModelTahmini(
            aciliyet=en_iyi_aciliyet,
            aciliyet_olasiliklari=aciliyet_harita,
            brans_siralamasi=sirali_brans,
        )

    def kaydet(self, yol: Path | str = VARSAYILAN_MODEL_YOLU) -> None:
        hedef = Path(yol)
        hedef.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(
            {
                "surum": "1.1",
                "c_aciliyet": self.c_aciliyet,
                "c_brans": self.c_brans,
                "aciliyet_hatti": self.aciliyet_hatti,
                "brans_hatti": self.brans_hatti,
            },
            hedef,
        )

    @classmethod
    def yukle(cls, yol: Path | str = VARSAYILAN_MODEL_YOLU) -> "SklearnTriyajModeli":
        veri = joblib.load(Path(yol))
        model = cls(c_aciliyet=veri["c_aciliyet"], c_brans=veri["c_brans"])
        model.aciliyet_hatti = veri["aciliyet_hatti"]
        model.brans_hatti = veri["brans_hatti"]
        return model
