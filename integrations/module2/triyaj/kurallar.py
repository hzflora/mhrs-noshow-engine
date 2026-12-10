"""Kural katmanı: Türkçe metin normalizasyonu, acil durum güvenlik kalkanı ve branş kısıtları."""

from __future__ import annotations

import re
import unicodedata

from triyaj.semalar import BransBilgisi

ACIL_UYARI_MESAJI = "Lütfen randevu beklemeyin, en yakın Acil Servise gidin!"

# Türkçe küçük harf dönüşümü (Python'un varsayılan lower()'ı İ/I için hatalıdır).
_TR_LOWER_MAP = str.maketrans({"İ": "i", "I": "ı", "Ğ": "ğ", "Ü": "ü", "Ş": "ş", "Ö": "ö", "Ç": "ç"})
_ASCII_FOLD_MAP = str.maketrans({"ı": "i", "ğ": "g", "ü": "u", "ş": "s", "ö": "o", "ç": "c"})


def metin_norm(metin: str) -> str:
    """Türkçe duyarlı küçük harfe çevirir, noktalama ve fazla boşlukları temizler."""
    s = unicodedata.normalize("NFC", metin or "").strip()
    s = s.translate(_TR_LOWER_MAP).lower()
    s = re.sub(r"[^\w\sçğıöşü]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def metin_ascii(metin: str) -> str:
    """Yazım hatası / klavye farklarına (gogsume vs göğsüme) dayanıklı ASCII katlanmış biçim."""
    return metin_norm(metin).translate(_ASCII_FOLD_MAP)


# Tek başına kesin ACİL sayılan ifadeler (ASCII katlanmış regex).
_TEKIL_ACIL_KURALLARI: list[tuple[str, str]] = [
    (r"\b(intihar|kendime zarar|olmek istiyorum)\b", "Kendine zarar verme riski"),
    (r"\basiri doz(da)? ilac\b|\b(cok fazla|fazla) ilac ictim\b|\bzehirlendim\b", "İlaç zehirlenmesi / aşırı doz"),
    (r"\bkan kustum\b|\bkan kusuyor\b|\bsiyah diski\b", "Üst gastrointestinal kanama belirtisi"),
    (r"\bkanamam durmuyor\b|\bkan fiskiriyor\b|\bsiddetli kanama\b", "Kontrolsüz / şiddetli kanama"),
    (r"\bkonusmam bozuldu\b|\byuzum(un)? bir tarafi kaydi\b|\byuzum kaydi\b", "İnme (felç) belirtisi"),
    (r"\b(kolumu|bacagimi).{0,25}hareket ettireme\b|\bfelc gecir\b", "Ani motor kayıp / inme belirtisi"),
    (r"\bnobet geciriyor\b|\bsara krizi\b|\btepki vermiyor\b|\bbilinci kapali\b", "Nöbet veya bilinç kaybı"),
    (r"\bgozume kimyasal\b|\bgozume asit\b|\bgozume camasir suyu\b", "Kimyasal göz yaralanması"),
    (r"\belektrik carpti\b", "Elektrik çarpması"),
    (r"\bhayatimin en siddetli bas agrisi\b", "Ani şiddetli baş ağrısı (subaraknoid kanama riski)"),
    (r"\bbayildim\b|\bbayildi\b|\bkendime gelmekte zorlaniyorum\b", "Senkop / bayılma"),
    (r"\byuksekten dustum\b", "Yüksekten düşme travması"),
    (r"\b(yuzum|dilim|bogazim).{0,20}(sisti|sisiyor|sismeye)\b", "Anafilaksi / hava yolu ödemi riski"),
]

# Birlikte geçtiğinde ACİL sayılan bağlamsal kurallar (yanlış pozitifleri önler).
_KOMBINASYON_ACIL_KURALLARI: list[tuple[str, str, str, str | None]] = [
    # (pattern_a, pattern_b, sebep, haric_pattern)
    (
        r"\bgogus\b|\bgogsum\b|\bkalbim\b",
        r"\bsol kol\b|\buyustu\b|\buyusma\b|\bezici\b|\bsoguk.{0,10}ter\b|\bsiddetli\b",
        "Akut koroner sendrom / kalp krizi belirtisi",
        None,
    ),
    (
        r"\bnefes alamiyorum\b|\bnefes almakta zorlan\b|\bboguluyorum\b",
        r"\bmorardi\b|\bdudak\b|\bbebegim\b|\bcocugum\b|\bsisti\b|\bsisiyor\b|\bgogus\b|\bsiddetli\b",
        "Akut solunum yetmezliği / siyanoz",
        r"\bburnum.{0,15}tikali\b",
    ),
    (
        r"\bkarnimda\b|\bkarin agrisi\b",
        r"\bdayanilmaz\b|\bsertlesti\b|\btas gibi\b",
        "Akut batın belirtisi",
        None,
    ),
    (
        r"\bhamileyim\b|\bgebe\b",
        r"\bkanama\b|\bsiddetli agri\b|\bsuyum geldi\b",
        "Obstetrik acil durum",
        None,
    ),
    (
        r"\b(dustum|kaza|carptim)\b",
        r"\bbasimi carptim\b|\bkusuyorum\b|\bbilinc\b",
        "Kafa travması belirtisi",
        None,
    ),
]


def acil_durum_kontrol(metin: str) -> tuple[bool, str | None]:
    """Hayati risk taşıyan semptomları kural tabanlı güvenlik kalkanı ile yakalar."""
    folded = metin_ascii(metin)
    if not folded:
        return False, None

    for pattern, sebep in _TEKIL_ACIL_KURALLARI:
        if re.search(pattern, folded):
            return True, sebep

    for pat_a, pat_b, sebep, haric in _KOMBINASYON_ACIL_KURALLARI:
        if haric and re.search(haric, folded):
            continue
        if re.search(pat_a, folded) and re.search(pat_b, folded):
            return True, sebep

    return False, None


def brans_kisit_uygun_mu(
    brans: BransBilgisi,
    yas: int | None = None,
    cinsiyet: str | None = None,
) -> tuple[bool, str | None]:
    """branslar tablosundaki yas_min, yas_max ve cinsiyet_kisiti kurallarını denetler."""
    if cinsiyet is not None:
        c = cinsiyet.strip().upper()
        if c in ("KADIN", "K"):
            c = "K"
        elif c in ("ERKEK", "E"):
            c = "E"
        if brans.cinsiyet_kisiti and c != brans.cinsiyet_kisiti:
            return False, f"{brans.brans_adi} yalnızca '{brans.cinsiyet_kisiti}' cinsiyeti için uygundur."

    if yas is not None:
        if brans.yas_min is not None and yas < brans.yas_min:
            return False, f"{brans.brans_adi} en az {brans.yas_min} yaş gerektirir (hasta yaşı: {yas})."
        if brans.yas_max is not None and yas > brans.yas_max:
            return False, f"{brans.brans_adi} en fazla {brans.yas_max} yaş içindir (hasta yaşı: {yas})."

    return True, None


def uygun_branslari_filtrele(
    sirali_branslar: list[tuple[str, float]],
    brans_haritasi: dict[str, BransBilgisi],
    yas: int | None = None,
    cinsiyet: str | None = None,
) -> tuple[list[tuple[BransBilgisi, float]], list[str]]:
    """Olasılık sırasındaki branşları yaş ve cinsiyet kısıtlarına göre süzer.

    Çocuk hasta (yas < 18) yetişkin dahili/cerrahi bir branşa düşerse
    Çocuk Sağlığı ve Hastalıkları / Çocuk Cerrahisi yönlendirmesini korur.
    """
    uygunlar: list[tuple[BransBilgisi, float]] = []
    uyarilar: list[str] = []

    for ad, skor in sirali_branslar:
        bilgi = brans_haritasi.get(ad)
        if not bilgi:
            continue
        ok, sebep = brans_kisit_uygun_mu(bilgi, yas=yas, cinsiyet=cinsiyet)
        if ok:
            uygunlar.append((bilgi, skor))
        elif sebep and len(uyarilar) < 3 and skor >= 0.08:
            uyarilar.append(sebep)

    # Çocuk hasta için ilk aday elendiyse, uygun çocuk branşını öne al.
    if yas is not None and yas < 18 and uyarilar:
        ilk_ad = sirali_branslar[0][0] if sirali_branslar else ""
        if ilk_ad == "Genel Cerrahi" and "Çocuk Cerrahisi" in brans_haritasi:
            cocuk = brans_haritasi["Çocuk Cerrahisi"]
            uygunlar = [(cocuk, max(0.5, sirali_branslar[0][1]))] + [
                x for x in uygunlar if x[0].brans_id != cocuk.brans_id
            ]
        elif ilk_ad in {
            "Dahiliye",
            "Kardiyoloji",
            "Nöroloji",
            "Göğüs Hastalıkları",
            "Endokrinoloji",
            "Psikiyatri",
        } and "Çocuk Sağlığı ve Hastalıkları" in brans_haritasi:
            cocuk = brans_haritasi["Çocuk Sağlığı ve Hastalıkları"]
            uygunlar = [(cocuk, max(0.5, sirali_branslar[0][1]))] + [
                x for x in uygunlar if x[0].brans_id != cocuk.brans_id
            ]

    return uygunlar, uyarilar


def aciliyet_puani_hesapla(aciliyet: str, guven_skoru: float) -> int:
    """Modül 5 (yedek_liste.aciliyet_puani: 1-5) ile uyumlu öncelik puanı üretir."""
    if aciliyet == "ACIL":
        return 5
    if aciliyet == "ONCELIKLI":
        return 4 if guven_skoru >= 0.65 else 3
    return 2 if guven_skoru < 0.5 else 1
