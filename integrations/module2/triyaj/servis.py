"""Triyaj iş mantığı (Servis katmanı): Kural kalkanı + AI model + MHRS veritabanı entegrasyonu."""

from __future__ import annotations

from pathlib import Path

from triyaj.kurallar import (
    ACIL_UYARI_MESAJI,
    acil_durum_kontrol,
    aciliyet_puani_hesapla,
    uygun_branslari_filtrele,
)
from triyaj.model import SklearnTriyajModeli, TemelTriyajModeli, VARSAYILAN_MODEL_YOLU
from triyaj.ozetleyici import DoktorOzetleyici, TemelOzetleyici
from triyaj.semalar import BransBilgisi, BransOnerisi, TriyajSonucu
from triyaj.veri import (
    VARSAYILAN_DB,
    branslari_yukle,
    hasta_baglami_getir,
    uygun_doktorlari_getir,
)


class TriyajServisi:
    """Hastanın şikayetini analiz edip acil uyarısı veya doğru poliklinik yönlendirmesi üretir."""

    def __init__(
        self,
        model: TemelTriyajModeli | None = None,
        branslar: dict[str, BransBilgisi] | None = None,
        db_yolu: Path | None = None,
        model_yolu: Path | None = None,
        alternatif_esik: float = 0.12,
        acil_model_esigi: float = 0.60,
        ozetleyici: TemelOzetleyici | None = None,
    ) -> None:
        self.db_yolu = db_yolu or VARSAYILAN_DB
        self.branslar = branslar if branslar is not None else branslari_yukle(self.db_yolu)
        self.alternatif_esik = alternatif_esik
        self.acil_model_esigi = acil_model_esigi
        self.ozetleyici: TemelOzetleyici = ozetleyici or DoktorOzetleyici()

        if model is not None:
            self.model: TemelTriyajModeli = model
        else:
            hedef_model = model_yolu or VARSAYILAN_MODEL_YOLU
            if not hedef_model.exists():
                raise FileNotFoundError(
                    f"Eğitilmiş triyaj modeli bulunamadı: {hedef_model}. "
                    "Önce `python -m triyaj.egit` komutunu çalıştırın."
                )
            self.model = SklearnTriyajModeli.yukle(hedef_model)

    def analiz_et(
        self,
        metin: str,
        yas: int | None = None,
        cinsiyet: str | None = None,
        hasta_id: int | None = None,
        il: str | None = None,
        doktor_onerisi_getir: bool = True,
    ) -> TriyajSonucu:
        temiz_metin = (metin or "").strip()
        if len(temiz_metin) < 3:
            raise ValueError("Şikayet metni en az 3 karakter olmalıdır.")

        # hasta_id verildiyse mhrs.db'den eksik yaş/cinsiyet/il bağlamını tamamla.
        if hasta_id is not None:
            baglam = hasta_baglami_getir(hasta_id, db_yolu=self.db_yolu)
            if baglam:
                if yas is None:
                    yas = baglam["yas"]
                if cinsiyet is None:
                    cinsiyet = baglam["cinsiyet"]
                if il is None:
                    il = baglam["il"]

        # 1) Güvenlik Katmanı: Kural tabanlı kesin ACİL kontrolü
        kural_acil, acil_sebep = acil_durum_kontrol(temiz_metin)
        if kural_acil:
            doktor_ozeti = self.ozetleyici.ozetle(
                metin=temiz_metin,
                yas=yas,
                cinsiyet=cinsiyet,
                aciliyet="ACIL",
                acil_mi=True,
            ).ozet
            return TriyajSonucu(
                metin=temiz_metin,
                aciliyet="ACIL",
                aciliyet_puani=5,
                acil_mi=True,
                acil_uyari=ACIL_UYARI_MESAJI,
                onerilen_brans=None,
                alternatif_brans=None,
                guven_skoru=1.0,
                karar_kaynagi="KURAL_ACIL",
                aciklama=f"Acil durum güvenlik kuralı tetiklendi: {acil_sebep}.",
                doktor_ozeti=doktor_ozeti,
            )

        # 2) AI Model Tahmini (Aciliyet + Branş olasılıkları)
        tahmin = self.model.tahmin_et(temiz_metin)
        acil_olasilik = tahmin.aciliyet_olasiliklari.get("ACIL", 0.0)

        if tahmin.aciliyet == "ACIL" or acil_olasilik >= self.acil_model_esigi:
            doktor_ozeti = self.ozetleyici.ozetle(
                metin=temiz_metin,
                yas=yas,
                cinsiyet=cinsiyet,
                aciliyet="ACIL",
                acil_mi=True,
            ).ozet
            return TriyajSonucu(
                metin=temiz_metin,
                aciliyet="ACIL",
                aciliyet_puani=5,
                acil_mi=True,
                acil_uyari=ACIL_UYARI_MESAJI,
                onerilen_brans=None,
                alternatif_brans=None,
                guven_skoru=round(acil_olasilik, 4),
                karar_kaynagi="MODEL",
                aciklama="Yapay zekâ modeli şikayeti yüksek aciliyetli (ACİL) olarak sınıflandırdı.",
                doktor_ozeti=doktor_ozeti,
            )

        # 3) Demografik Kısıt Filtreleme (branslar.yas_min / yas_max / cinsiyet_kisiti)
        uygun_branslar, kisit_uyarilari = uygun_branslari_filtrele(
            tahmin.brans_siralamasi,
            self.branslar,
            yas=yas,
            cinsiyet=cinsiyet,
        )
        if not uygun_branslar:
            # Hiçbir branş kalmadıysa kısıtsız ilk adaya dön (güvenli yedek)
            ilk_ad, ilk_skor = tahmin.brans_siralamasi[0]
            uygun_branslar = [(self.branslar[ilk_ad], ilk_skor)]

        ana_bilgi, ana_skor = uygun_branslar[0]
        onerilen = BransOnerisi(
            brans_id=ana_bilgi.brans_id,
            brans_adi=ana_bilgi.brans_adi,
            guven_skoru=round(ana_skor, 4),
        )

        alternatif: BransOnerisi | None = None
        if len(uygun_branslar) > 1:
            alt_bilgi, alt_skor = uygun_branslar[1]
            # İkinci branş anlamlı bir olasılığa sahipse alternatif olarak öner.
            if alt_skor >= self.alternatif_esik or (ana_skor - alt_skor) <= 0.15:
                alternatif = BransOnerisi(
                    brans_id=alt_bilgi.brans_id,
                    brans_adi=alt_bilgi.brans_adi,
                    guven_skoru=round(alt_skor, 4),
                )

        karar_kaynagi = "MODEL_KISIT_FILTRELI" if kisit_uyarilari else "MODEL"
        aciliyet_puani = aciliyet_puani_hesapla(tahmin.aciliyet, ana_skor)

        doktorlar = (
            uygun_doktorlari_getir(ana_bilgi.brans_id, il=il, limit=5, db_yolu=self.db_yolu)
            if doktor_onerisi_getir
            else []
        )

        aciklama = f"Şikayetiniz '{ana_bilgi.brans_adi}' polikliniği ile eşleşti (öncelik: {tahmin.aciliyet})."
        if alternatif:
            aciklama += f" Belirsizlik durumunda alternatif olarak '{alternatif.brans_adi}' değerlendirilebilir."

        doktor_ozeti = self.ozetleyici.ozetle(
            metin=temiz_metin,
            yas=yas,
            cinsiyet=cinsiyet,
            aciliyet=tahmin.aciliyet,
            onerilen_brans=ana_bilgi.brans_adi,
            alternatif_brans=alternatif.brans_adi if alternatif else None,
            acil_mi=False,
        ).ozet

        return TriyajSonucu(
            metin=temiz_metin,
            aciliyet=tahmin.aciliyet,
            aciliyet_puani=aciliyet_puani,
            acil_mi=False,
            acil_uyari=None,
            onerilen_brans=onerilen,
            alternatif_brans=alternatif,
            guven_skoru=round(ana_skor, 4),
            karar_kaynagi=karar_kaynagi,
            aciklama=aciklama,
            doktor_ozeti=doktor_ozeti,
            kisit_uyarilari=kisit_uyarilari,
            uygun_doktorlar=doktorlar,
        )
