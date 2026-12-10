"""AI Triyaj veri modelleri (dataclass şemaları)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class BransBilgisi:
    brans_id: int
    brans_adi: str
    ortalama_muayene_dk: int = 15
    yas_min: int | None = None
    yas_max: int | None = None
    cinsiyet_kisiti: str | None = None


@dataclass(frozen=True)
class BransOnerisi:
    brans_id: int
    brans_adi: str
    guven_skoru: float


@dataclass(frozen=True)
class DoktorOnerisi:
    doktor_id: int
    ad_soyad: str
    unvan: str
    hastane_id: int
    hastane_adi: str
    il: str
    ilce: str


@dataclass
class TriyajSonucu:
    metin: str
    aciliyet: str  # "RUTIN" | "ONCELIKLI" | "ACIL"
    aciliyet_puani: int  # 1-5 (Modül 5 yedek_liste uyumlu)
    acil_mi: bool
    acil_uyari: str | None
    onerilen_brans: BransOnerisi | None
    alternatif_brans: BransOnerisi | None
    guven_skoru: float
    karar_kaynagi: str  # "KURAL_ACIL" | "MODEL" | "MODEL_KISIT_FILTRELI"
    aciklama: str
    doktor_ozeti: str | None = None
    kisit_uyarilari: list[str] = field(default_factory=list)
    uygun_doktorlar: list[DoktorOnerisi] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
