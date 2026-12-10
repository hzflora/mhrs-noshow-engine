"""Bonus 1: Uzun hasta şikayetini doktora 2 cümlede özetleyen klinik özetleyici modülü.

Harici bir API anahtarına ihtiyaç duymadan Türkçe klinik ifade çıkarımı + ekstraktif
skorlama ile kesin olarak 2 cümlelik hekim özeti üretir. `TemelOzetleyici` soyut sınıfı
sayesinde istenirse harici bir LLM sağlayıcısı ile de değiştirilebilir.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
import re
from dataclasses import dataclass

from triyaj.kurallar import metin_ascii

# (regex_deseni, doktora_sunulacak_klinik_ifade)
_SEMPTOM_SOZLUGU: list[tuple[str, str]] = [
    (r"gogus\w*\s+(?:agris\w*|siki\w*|bask\w*|yanm\w*)|gogsum\w*\s+(?:siki\w*|agri\w*|bask\w*)", "göğüs ağrısı/sıkışması"),
    (r"sol\s+kol\w*\s+(?:uyus\w*|agri\w*|karinc\w*)", "sol kolda uyuşma/ağrı"),
    (r"nefes\s+darlig\w*|nefes\s+alam\w*|soluk\s+al\w*\s+zor", "nefes darlığı"),
    (r"dudak\w*\s+morar\w*|morarm\w*", "siyanoz (morarma)"),
    (r"goz\w*\s+karar\w*", "göz kararması"),
    (r"bayil\w*|bilinc\w*\s+(?:kayb\w*|kapan\w*)", "senkop/bilinç değişikliği"),
    (r"carpint\w*|kalb\w*\s+(?:hizli|duzensiz|kut\s+kut)", "çarpıntı"),
    (r"tansiyon\w*", "tansiyon şikayeti"),
    (r"bas\s+agris\w*|basim\s+(?:agri\w*|zonk\w*|catl\w*)|migren", "baş ağrısı"),
    (r"bas\s+don\w*|basim\s+don\w*|denge\s+kayb\w*", "baş dönmesi"),
    (r"uyusm\w*|karincalan\w*|guc\s+kayb\w*|yuz\w*\s+kaym\w*", "nörolojik uyuşma/güç kaybı"),
    (r"ates\w*|usume|titreme", "ateş/üşüme"),
    (r"oksur\w*|balgam\w*|hirilt\w*", "öksürük/solunum yakınması"),
    (r"bogaz\w*\s+(?:agris\w*|yanm\w*|sis\w*)|yutkun\w*", "boğaz ağrısı/yutkunma güçlüğü"),
    (r"burun\w*\s+(?:tika\w*|akint\w*|kanam\w*)|burnum\w*\s+(?:tika\w*|ak\w*)|sinuzit", "burun tıkanıklığı/akıntısı"),
    (r"kulak\w*\s+(?:agris\w*|cinl\w*|tika\w*|akint\w*)|kulagim\w*", "kulak ağrısı/çınlama"),
    (r"goz\w*\s+(?:kizar\w*|yanm\w*|batm\w*|bulan\w*|sulan\w*|agris\w*)|bulanik\s+gor\w*", "göz kızarıklığı/görme yakınması"),
    (r"karin\w*\s+(?:agris\w*|kram\w*|sis\w*)|karnim\w*", "karın ağrısı/şişkinlik"),
    (r"mide\w*\s+(?:agris\w*|yanm\w*|bulant\w*|eksim\w*)|bulant\w*|kusm\w*|reflu", "mide yakınması/bulantı"),
    (r"ishal\w*|kabiz\w*", "bağırsak düzeni değişikliği"),
    (r"idrar\w*\s+(?:yanm\w*|sik\w*|kan\w*|tutam\w*|zor\w*)", "üriner sistem yakınması"),
    (r"bel\w*\s+agris\w*|boyun\w*\s+agris\w*|sirt\w*\s+agris\w*", "bel/boyun/sırt ağrısı"),
    (r"diz\w*\s+(?:agris\w*|sis\w*|kitlen\w*)|eklem\w*\s+(?:agris\w*|sis\w*)|ayak\s+bileg\w*|burkul\w*|kirik", "kas-iskelet/eklem ağrısı"),
    (r"kasint\w*|dokunt\w*|kizarikl\w*|egzama|sivilce|akne|ben\s+buyu\w*|sac\s+dokul\w*", "dermatolojik lezyon/kaşıntı"),
    (r"adet\w*\s+(?:duzensiz\w*|gecik\w*|agris\w*)|gebelik|hamile\w*|kasik\w*\s+agris\w*", "jinekolojik/kasık yakınması"),
    (r"kan\s+seker\w*|seker\w*\s+(?:dus\w*|yuksel\w*)|tiroit|guatr|kilo\s+(?:al\w*|ver\w*)", "endokrin/metabolik yakınma"),
    (r"uykusuz\w*|uyuyam\w*|kaygi\w*|panik|stres|depres\w*|mutsuz\w*|bunalt\w*", "uyku/duygudurum ve kaygı yakınması"),
    (r"halsiz\w*|yorgun\w*|bitkin\w*|istahsiz\w*", "halsizlik/yorgunluk"),
    (r"kanam\w*|kan\s+gel\w*|kan\s+kus\w*", "kanama bulgusu"),
]

_SURE_DESENLERI_ORIJINAL: list[str] = [
    r"\b(?:son\s+)?\d+\s*(?:gündür|gundur|günden\s+beri|gunden\s+beri|haftadır|haftadir|haftadan\s+beri|aydır|aydir|aydan\s+beri|saattir|saatten\s+beri|yıldır|yildir)\b",
    r"\b(?:bir|iki|üç|uc|dört|dort|beş|bes|altı|alti|yedi)\s*(?:gündür|gundur|haftadır|haftadir|aydır|aydir|saattir)\b",
    r"\b(?:dünden\s+beri|dunden\s+beri|sabahtan\s+beri|dün\s+geceden\s+beri|dun\s+geceden\s+beri|uzun\s+süredir|uzun\s+suredir|son\s+günlerde|son\s+gunlerde|son\s+zamanlarda|haftalardır|haftalardir|günlerdir|gunlerdir)\b",
]

_TETIKLEYICI_DESENLERI: list[tuple[str, str]] = [
    (r"merdiven\s+cikarken|yururken|efor\w*", "eforla artan"),
    (r"gece\w*|yatarken", "özellikle geceleri belirginleşen"),
    (r"sabah\w*\s+kalk\w*|sabahlari", "sabahları belirginleşen"),
    (r"yemek\w*\s+sonra\w*", "yemek sonrası artan"),
    (r"aniden|birden\s*bire", "ani başlangıçlı"),
    (r"siddetli|dayanilmaz|cok\s+kotu", "şiddetli seyreden"),
    (r"surekli|gecmiyor|devam\s+ediyor|artiyor|giderek\s+art\w*", "devamlı/ilerleyici"),
]

_ACILIYET_ETIKET = {
    "ACIL": "acil",
    "ONCELIKLI": "öncelikli",
    "RUTIN": "rutin",
}


@dataclass(frozen=True)
class OzetSonucu:
    """Doktor özeti çıktısı."""

    ozet: str
    cumle_sayisi: int
    tespit_edilen_bulgular: list[str]
    sure_bilgisi: str | None = None


class TemelOzetleyici(ABC):
    """Farklı özetleme motorlarına (yerel NLP / harici LLM) açık temel arayüz."""

    @abstractmethod
    def ozetle(
        self,
        metin: str,
        yas: int | None = None,
        cinsiyet: str | None = None,
        aciliyet: str | None = None,
        onerilen_brans: str | None = None,
        alternatif_brans: str | None = None,
        acil_mi: bool = False,
    ) -> OzetSonucu:
        raise NotImplementedError


def _cumlelere_bol(metin: str) -> list[str]:
    parcalar = [p.strip() for p in re.split(r"[.!?]+", metin) if p.strip()]
    return parcalar


def _sure_cikar(orijinal_metin: str) -> str | None:
    for desen in _SURE_DESENLERI_ORIJINAL:
        eslesme = re.search(desen, orijinal_metin, flags=re.IGNORECASE)
        if eslesme:
            return eslesme.group(0).strip(" ,.;:").lower()
    return None


def _tetikleyici_cikar(norm_metin: str) -> list[str]:
    bulunanlar: list[str] = []
    for desen, etiket in _TETIKLEYICI_DESENLERI:
        if re.search(desen, norm_metin) and etiket not in bulunanlar:
            bulunanlar.append(etiket)
    return bulunanlar[:2]


def _semptomlari_cikar(norm_metin: str) -> list[str]:
    bulunanlar: list[str] = []
    for desen, etiket in _SEMPTOM_SOZLUGU:
        if re.search(desen, norm_metin) and etiket not in bulunanlar:
            bulunanlar.append(etiket)
    return bulunanlar[:4]


def _en_bilgi_yuklu_ifade(metin: str, maks_karakter: int = 110) -> str:
    cumleler = _cumlelere_bol(metin)
    if not cumleler:
        return metin.strip()[:maks_karakter]
    # İlk cümle genelde ana yakınmayı taşır; en bilgilendirici olanı seç
    secilen = max(cumleler, key=lambda c: min(len(c), maks_karakter))
    temiz = re.sub(r"\s+", " ", secilen).strip(" ,.;:")
    if len(temiz) > maks_karakter:
        temiz = temiz[: maks_karakter - 1].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return temiz


def _hasta_oneki(yas: int | None, cinsiyet: str | None) -> str:
    cins = None
    if cinsiyet:
        c = cinsiyet.strip().upper()
        if c in ("K", "KADIN"):
            cins = "kadın"
        elif c in ("E", "ERKEK"):
            cins = "erkek"

    if yas is not None and cins:
        return f"{yas} yaş {cins} hasta"
    if yas is not None:
        return f"{yas} yaş hasta"
    if cins:
        return f"{cins.capitalize()} hasta"
    return "Hasta"


def _listeyi_turkce_birlestir(ogeler: list[str]) -> str:
    if not ogeler:
        return ""
    if len(ogeler) == 1:
        return ogeler[0]
    return ", ".join(ogeler[:-1]) + f" ve {ogeler[-1]}"


class DoktorOzetleyici(TemelOzetleyici):
    """Hasta şikayetini hekim değerlendirmesi için kesin 2 cümlede özetler."""

    def ozetle(
        self,
        metin: str,
        yas: int | None = None,
        cinsiyet: str | None = None,
        aciliyet: str | None = None,
        onerilen_brans: str | None = None,
        alternatif_brans: str | None = None,
        acil_mi: bool = False,
    ) -> OzetSonucu:
        temiz = re.sub(r"\s+", " ", (metin or "").strip())
        if len(temiz) < 3:
            raise ValueError("Özetlenecek şikayet metni en az 3 karakter olmalıdır.")

        norm = metin_ascii(temiz)
        onek = _hasta_oneki(yas, cinsiyet)
        sure = _sure_cikar(temiz)
        tetikleyiciler = _tetikleyici_cikar(norm)
        semptomlar = _semptomlari_cikar(norm)

        # 1. Cümle: Klinik anamnez özeti
        parcalar: list[str] = [onek]
        if sure:
            parcalar.append(f"{sure} devam eden")
        if tetikleyiciler:
            parcalar.append(", ".join(tetikleyiciler))

        if semptomlar:
            semptom_str = _listeyi_turkce_birlestir(semptomlar)
            cumle_1 = f"{' '.join(parcalar)} {semptom_str} yakınmalarıyla başvurmaktadır."
        else:
            oz_ifade = _en_bilgi_yuklu_ifade(temiz)
            cumle_1 = f"{onek}, \"{oz_ifade}\" yakınmasıyla başvurmaktadır."

        # 2. Cümle: Hekime yönelik ön değerlendirme ve yönlendirme özeti
        if acil_mi or aciliyet == "ACIL":
            cumle_2 = (
                "Klinik tablo yüksek riskli acil bulgular içerdiğinden hastanın "
                "bekletilmeden Acil Servis değerlendirmesine yönlendirilmesi önerilmektedir."
            )
        elif onerilen_brans:
            aciliyet_tr = _ACILIYET_ETIKET.get(aciliyet or "RUTIN", "rutin")
            if alternatif_brans:
                cumle_2 = (
                    f"Ön değerlendirmede {onerilen_brans} polikliniğine {aciliyet_tr} yönlendirme "
                    f"(alternatif: {alternatif_brans}) uygun görülmüştür."
                )
            else:
                cumle_2 = (
                    f"Ön değerlendirmede {onerilen_brans} polikliniğine {aciliyet_tr} "
                    f"yönlendirme ve ileri muayene uygun görülmüştür."
                )
        else:
            cumle_2 = (
                "Semptomların başlangıç seyri ve eşlik eden bulgular dikkate alınarak "
                "ilgili poliklinik muayenesi ile ayırıcı tanı önerilmektedir."
            )

        ozet = f"{cumle_1} {cumle_2}"
        return OzetSonucu(
            ozet=ozet,
            cumle_sayisi=2,
            tespit_edilen_bulgular=semptomlar,
            sure_bilgisi=sure,
        )


def sikayeti_ozetle(
    metin: str,
    yas: int | None = None,
    cinsiyet: str | None = None,
    aciliyet: str | None = None,
    onerilen_brans: str | None = None,
    alternatif_brans: str | None = None,
    acil_mi: bool = False,
) -> str:
    """Kısa yardımcı fonksiyon: şikayet metnini hekime 2 cümlede özetler."""
    return DoktorOzetleyici().ozetle(
        metin=metin,
        yas=yas,
        cinsiyet=cinsiyet,
        aciliyet=aciliyet,
        onerilen_brans=onerilen_brans,
        alternatif_brans=alternatif_brans,
        acil_mi=acil_mi,
    ).ozet
