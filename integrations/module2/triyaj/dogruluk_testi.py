"""Bonus 2: 40 örnek şikayet ile yönlendirme doğruluk testi ve tablo üreteci.

Çalıştırma:
    python -m triyaj.dogruluk_testi

Çıktılar:
    - cikti/dogruluk_test_tablosu.md   (Markdown doğruluk testi tablosu + özet metrikler)
    - cikti/dogruluk_test_tablosu.csv  (CSV ham değerlendirme tablosu)
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from triyaj.servis import TriyajServisi

PROJE_KOKU = Path(__file__).resolve().parent.parent
VARSAYILAN_MD_YOLU = PROJE_KOKU / "cikti" / "dogruluk_test_tablosu.md"
VARSAYILAN_CSV_YOLU = PROJE_KOKU / "cikti" / "dogruluk_test_tablosu.csv"


@dataclass(frozen=True)
class TestOrnegi:
    no: int
    kategori: str  # "Acil" | "Poliklinik" | "Demografik" | "Bağlam"
    metin: str
    beklenen: str  # "ACIL" veya branslar.brans_adi
    yas: int | None = None
    cinsiyet: str | None = None


# 16 poliklinik + ACİL + bağlamsal ve demografik sınır vakalarını kapsayan 40 örnek şikayet
ORNEK_SIKAYETLER: tuple[TestOrnegi, ...] = (
    # --- ACİL (8 örnek) ---
    TestOrnegi(1, "Acil", "Sol kolum uyuştu, şiddetli göğüs ağrım var", "ACIL", 54, "E"),
    TestOrnegi(2, "Acil", "Nefes alamıyorum, dudaklarım morardı", "ACIL", 62, "K"),
    TestOrnegi(3, "Acil", "Aniden konuşmam bozuldu, yüzümün bir tarafı kaydı", "ACIL", 68, "E"),
    TestOrnegi(4, "Acil", "Bayıldım, kendime geldiğimde göğsümde baskı hissi vardı", "ACIL", 58, "E"),
    TestOrnegi(5, "Acil", "Çok şiddetli baş ağrısı başladı, gözlerim bulanıyor ve kusuyorum", "ACIL", 47, "K"),
    TestOrnegi(6, "Acil", "Ağzımdan kan geldi, başım dönüyor ve soğuk terliyorum", "ACIL", 51, "E"),
    TestOrnegi(7, "Acil", "Yüksekten düştüm, bacağımı hareket ettiremiyorum ve çok kanıyor", "ACIL", 29, "E"),
    TestOrnegi(8, "Acil", "Arı soktu, boğazım şişiyor ve nefes almakta zorlanıyorum", "ACIL", 33, "K"),

    # --- KARDİYOLOJİ (2 örnek) ---
    TestOrnegi(9, "Poliklinik", "Gözlerimde kararma var, merdiven çıkarken göğsüm sıkışıyor", "Kardiyoloji", 48, "E"),
    TestOrnegi(10, "Poliklinik", "Son 2 haftadır kalbimde çarpıntı oluyor, tansiyonum sürekli yüksek çıkıyor", "Kardiyoloji", 55, "K"),

    # --- DAHİLİYE (2 örnek) ---
    TestOrnegi(11, "Poliklinik", "Bir haftadır sürekli halsizim, iştahsızım ve çabuk yoruluyorum", "Dahiliye", 36, "K"),
    TestOrnegi(12, "Poliklinik", "Yemeklerden sonra midemde yanma, ekşime ve hazımsızlık oluyor", "Dahiliye", 42, "E"),

    # --- GÖĞÜS HASTALIKLARI (2 örnek) ---
    TestOrnegi(13, "Poliklinik", "Üç haftadır geçmeyen öksürüğüm, balgamım ve geceleri hırıltım var", "Göğüs Hastalıkları", 44, "E"),
    TestOrnegi(14, "Poliklinik", "Tozlu ortamlarda nefesim daralıyor, göğsümden ıslık sesi geliyor", "Göğüs Hastalıkları", 31, "K"),

    # --- KULAK BURUN BOĞAZ (2 örnek, biri bağlam tuzağı) ---
    TestOrnegi(15, "Bağlam", "Burnum sürekli tıkalı, nefes alamıyorum", "Kulak Burun Boğaz", 30, "E"),
    TestOrnegi(16, "Poliklinik", "İki gündür kulağımda şiddetli ağrı, çınlama ve yutkunurken boğaz yanması var", "Kulak Burun Boğaz", 27, "K"),

    # --- GÖZ HASTALIKLARI (2 örnek) ---
    TestOrnegi(17, "Poliklinik", "Gözlerim kızarıyor, yanma, sulanma ve batma hissi var", "Göz Hastalıkları", 34, "K"),
    TestOrnegi(18, "Poliklinik", "Son aylarda uzağı bulanık görüyorum, ekrana bakarken gözüm yoruluyor", "Göz Hastalıkları", 24, "E"),

    # --- NÖROLOJİ (2 örnek) ---
    TestOrnegi(19, "Poliklinik", "Haftada birkaç kez tek taraflı zonklayıcı baş ağrısı ve ışığa hassasiyet yaşıyorum", "Nöroloji", 35, "K"),
    TestOrnegi(20, "Poliklinik", "Son günlerde baş dönmesi, unutkanlık ve ellerimde titreme başladı", "Nöroloji", 61, "E"),

    # --- ORTOPEDİ VE TRAVMATOLOJİ (2 örnek) ---
    TestOrnegi(21, "Poliklinik", "Halı sahada ayak bileğim burkuldu, üzerine basamıyorum ve şişti", "Ortopedi ve Travmatoloji", 26, "E"),
    TestOrnegi(22, "Poliklinik", "Merdiven inerken dizimden ses geliyor, diz eklemimde ağrı ve kilitlenme var", "Ortopedi ve Travmatoloji", 52, "K"),

    # --- FİZİKSEL TIP VE REHABİLİTASYON (2 örnek) ---
    TestOrnegi(23, "Poliklinik", "Belimden bacağıma vuran fıtık ağrısı ve sabahları eklem tutulması yaşıyorum", "Fiziksel Tıp ve Rehabilitasyon", 46, "E"),
    TestOrnegi(24, "Poliklinik", "Masa başında çalışmaktan boynum tutuldu, omuz ve sırt kaslarımda sürekli sertlik var", "Fiziksel Tıp ve Rehabilitasyon", 32, "K"),

    # --- DERMATOLOJİ (2 örnek) ---
    TestOrnegi(25, "Poliklinik", "Cildimde kaşıntılı kırmızı döküntüler ve pullanma çıktı", "Dermatoloji", 28, "K"),
    TestOrnegi(26, "Poliklinik", "Yüzümde geçmeyen sivilceler var, ayrıca son aylarda saçım çok dökülüyor", "Dermatoloji", 21, "K"),

    # --- ÜROLOJİ (2 örnek, biri cinsiyet kısıtlı) ---
    TestOrnegi(27, "Poliklinik", "İdrar yaparken yanma oluyor, sık idrara çıkıyorum ve böğrüm ağrıyor", "Üroloji", 39, "E"),
    TestOrnegi(28, "Demografik", "İdrarımı tutmakta zorlanıyorum, geceleri sık tuvalete kalkıyorum", "Üroloji", 58, "E"),

    # --- KADIN HASTALIKLARI VE DOĞUM (2 örnek) ---
    TestOrnegi(29, "Poliklinik", "Adet düzenim bozuldu, şiddetli kasık ağrısı ve ara kanamam var", "Kadın Hastalıkları ve Doğum", 29, "K"),
    TestOrnegi(30, "Poliklinik", "Hamilelik şüphem var, adetim 10 gün gecikti ve sabah bulantılarım oluyor", "Kadın Hastalıkları ve Doğum", 26, "K"),

    # --- GENEL CERRAHİ (2 örnek) ---
    TestOrnegi(31, "Poliklinik", "Kasık bölgemde öksürünce belirginleşen şişlik ve fıtık ağrısı var", "Genel Cerrahi", 49, "E"),
    TestOrnegi(32, "Poliklinik", "Tuvalete çıkarken makatta ağrı, yanma ve hemoroid şişliği hissediyorum", "Genel Cerrahi", 41, "E"),

    # --- ENDOKRİNOLOJİ (2 örnek) ---
    TestOrnegi(33, "Poliklinik", "Kan şekerim yüksek çıktı, ağzım kuruyor ve çok su içiyorum", "Endokrinoloji", 50, "K"),
    TestOrnegi(34, "Poliklinik", "Tiroit bezimde büyüme var, diyet yapmama rağmen hızla kilo alıyorum", "Endokrinoloji", 37, "K"),

    # --- PSİKİYATRİ (2 örnek) ---
    TestOrnegi(35, "Poliklinik", "Haftalardır uyuyamıyorum, sürekli kaygı, huzursuzluk ve panik hissi yaşıyorum", "Psikiyatri", 30, "K"),
    TestOrnegi(36, "Poliklinik", "Son aylarda hiçbir şeyden keyif alamıyorum, yoğun mutsuzluk ve iç sıkıntım var", "Psikiyatri", 28, "E"),

    # --- ÇOCUK SAĞLIĞI VE HASTALIKLARI (2 örnek, biri demografik kısıtlı) ---
    TestOrnegi(37, "Poliklinik", "Çocuğumun 2 gündür ateşi düşmüyor, öksürüyor ve iştahı yok", "Çocuk Sağlığı ve Hastalıkları", 6, "E"),
    TestOrnegi(38, "Demografik", "Sürekli halsizim, başım ağrıyor ve çabuk yoruluyorum", "Çocuk Sağlığı ve Hastalıkları", 9, "K"),

    # --- ÇOCUK CERRAHİSİ (2 örnek) ---
    TestOrnegi(39, "Poliklinik", "Oğlumun kasık bölgesinde ağlayınca çıkan şişlik var, sünnet için de görüşmek istiyoruz", "Çocuk Cerrahisi", 4, "E"),
    TestOrnegi(40, "Poliklinik", "Bebeğimin göbek fıtığı büyüdü ve karnında şişlik oluyor", "Çocuk Cerrahisi", 2, "E"),
)


def dogruluk_testi_calistir(
    servis: TriyajServisi | None = None,
    ornekler: tuple[TestOrnegi, ...] = ORNEK_SIKAYETLER,
) -> dict[str, Any]:
    """Örnek şikayetleri TriyajServisi üzerinden değerlendirir ve özet metrikleri döndürür."""
    aktif_servis = servis or TriyajServisi()
    satirlar: list[dict[str, Any]] = []

    dogru_top1 = 0
    dogru_alt_dahil = 0
    acil_toplam = 0
    acil_dogru = 0
    poliklinik_toplam = 0
    poliklinik_dogru = 0
    demografik_toplam = 0
    demografik_dogru = 0

    for ornek in ornekler:
        sonuc = aktif_servis.analiz_et(
            metin=ornek.metin,
            yas=ornek.yas,
            cinsiyet=ornek.cinsiyet,
            doktor_onerisi_getir=False,
        )
        tahmin_etiket = "ACIL" if sonuc.acil_mi else (
            sonuc.onerilen_brans.brans_adi if sonuc.onerilen_brans else "-"
        )
        alternatif_etiket = (
            sonuc.alternatif_brans.brans_adi if sonuc.alternatif_brans else "-"
        )

        tam_dogru = tahmin_etiket == ornek.beklenen
        alt_uyumlu = tam_dogru or (
            not sonuc.acil_mi and alternatif_etiket == ornek.beklenen
        )

        if tam_dogru:
            dogru_top1 += 1
        if alt_uyumlu:
            dogru_alt_dahil += 1

        if ornek.beklenen == "ACIL":
            acil_toplam += 1
            if tam_dogru:
                acil_dogru += 1
        else:
            poliklinik_toplam += 1
            if tam_dogru:
                poliklinik_dogru += 1

        if ornek.kategori == "Demografik":
            demografik_toplam += 1
            if tam_dogru:
                demografik_dogru += 1

        profil = "-"
        if ornek.yas is not None or ornek.cinsiyet:
            parca = []
            if ornek.yas is not None:
                parca.append(f"{ornek.yas} yaş")
            if ornek.cinsiyet:
                parca.append(ornek.cinsiyet)
            profil = ", ".join(parca)

        satirlar.append(
            {
                "no": ornek.no,
                "kategori": ornek.kategori,
                "profil": profil,
                "metin": ornek.metin,
                "beklenen": ornek.beklenen,
                "tahmin": tahmin_etiket,
                "alternatif": alternatif_etiket,
                "aciliyet": sonuc.aciliyet,
                "guven_yuzde": round(sonuc.guven_skoru * 100, 1),
                "dogru": tam_dogru,
                "alt_uyumlu": alt_uyumlu,
                "durum": "Doğru" if tam_dogru else ("Alternatifte Doğru" if alt_uyumlu else "Hatalı"),
            }
        )

    toplam = len(ornekler)
    return {
        "toplam_ornek": toplam,
        "dogru_sayisi": dogru_top1,
        "genel_dogruluk": round(dogru_top1 / toplam, 4) if toplam else 0.0,
        "alternatif_dahil_dogruluk": round(dogru_alt_dahil / toplam, 4) if toplam else 0.0,
        "acil_toplam": acil_toplam,
        "acil_dogru": acil_dogru,
        "acil_recall": round(acil_dogru / acil_toplam, 4) if acil_toplam else 0.0,
        "poliklinik_toplam": poliklinik_toplam,
        "poliklinik_dogru": poliklinik_dogru,
        "poliklinik_dogruluk": round(poliklinik_dogru / poliklinik_toplam, 4) if poliklinik_toplam else 0.0,
        "demografik_toplam": demografik_toplam,
        "demografik_dogru": demografik_dogru,
        "satirlar": satirlar,
    }


def tablolari_kaydet(
    rapor: dict[str, Any],
    md_yolu: Path = VARSAYILAN_MD_YOLU,
    csv_yolu: Path = VARSAYILAN_CSV_YOLU,
) -> tuple[Path, Path]:
    """Doğruluk testi sonuçlarını Markdown ve CSV olarak kaydeder."""
    md_yolu.parent.mkdir(parents=True, exist_ok=True)
    csv_yolu.parent.mkdir(parents=True, exist_ok=True)

    # 1) CSV çıktısı
    alanlar = [
        "no",
        "kategori",
        "profil",
        "metin",
        "beklenen",
        "tahmin",
        "alternatif",
        "aciliyet",
        "guven_yuzde",
        "durum",
    ]
    with csv_yolu.open("w", encoding="utf-8-sig", newline="") as f:
        yazici = csv.DictWriter(f, fieldnames=alanlar)
        yazici.writeheader()
        for s in rapor["satirlar"]:
            yazici.writerow({k: s[k] for k in alanlar})

    # 2) Markdown tablo çıktısı
    satir_listesi = [
        "# Yönlendirme Doğruluk Testi Tablosu (40 Örnek Şikayet)",
        "",
        "Bu tablo, `python -m triyaj.dogruluk_testi` komutu ile 16 poliklinik branşı, acil kırmızı bayrak vakaları, bağlamsal istisnalar ve yaş/cinsiyet kısıtlarını kapsayan **40 örnek şikayet** üzerinden otomatik üretilmiştir.",
        "",
        "## Özet Metrikler",
        "",
        "| Metrik | Sonuç |",
        "| :--- | :---: |",
        f"| Toplam Test Şikayeti | **{rapor['toplam_ornek']}** |",
        f"| Genel Doğruluk (Top-1) | **%{rapor['genel_dogruluk'] * 100:.1f}** ({rapor['dogru_sayisi']} / {rapor['toplam_ornek']}) |",
        f"| Alternatif Dahil Doğruluk | **%{rapor['alternatif_dahil_dogruluk'] * 100:.1f}** |",
        f"| Acil Yakalama Oranı (Recall) | **%{rapor['acil_recall'] * 100:.1f}** ({rapor['acil_dogru']} / {rapor['acil_toplam']}) |",
        f"| Poliklinik Yönlendirme Doğruluğu | **%{rapor['poliklinik_dogruluk'] * 100:.1f}** ({rapor['poliklinik_dogru']} / {rapor['poliklinik_toplam']}) |",
        f"| Demografik Kısıt Uyumu | **{rapor['demografik_dogru']} / {rapor['demografik_toplam']}** |",
        "",
        "## Örnek Bazlı Değerlendirme Tablosu",
        "",
        "| # | Kategori | Profil | Şikayet Metni | Beklenen | Tahmin | Aciliyet | Güven | Sonuç |",
        "| :-: | :--- | :--- | :--- | :--- | :--- | :-: | :-: | :-: |",
    ]

    for s in rapor["satirlar"]:
        metin_temiz = str(s["metin"]).replace("|", "/")
        satir_listesi.append(
            f"| {s['no']} | {s['kategori']} | {s['profil']} | {metin_temiz} | "
            f"{s['beklenen']} | {s['tahmin']} | {s['aciliyet']} | %{s['guven_yuzde']:.1f} | {s['durum']} |"
        )

    md_yolu.write_text("\n".join(satir_listesi) + "\n", encoding="utf-8")
    return md_yolu, csv_yolu


def main() -> None:
    rapor = dogruluk_testi_calistir()
    md_yolu, csv_yolu = tablolari_kaydet(rapor)
    print(f"Toplam örnek           : {rapor['toplam_ornek']}")
    print(f"Genel doğruluk (Top-1) : %{rapor['genel_dogruluk'] * 100:.1f} ({rapor['dogru_sayisi']}/{rapor['toplam_ornek']})")
    print(f"Alternatif dahil       : %{rapor['alternatif_dahil_dogruluk'] * 100:.1f}")
    print(f"ACİL Recall            : %{rapor['acil_recall'] * 100:.1f} ({rapor['acil_dogru']}/{rapor['acil_toplam']})")
    print(f"Poliklinik doğruluk    : %{rapor['poliklinik_dogruluk'] * 100:.1f} ({rapor['poliklinik_dogru']}/{rapor['poliklinik_toplam']})")
    print(f"Markdown tablo         : {md_yolu}")
    print(f"CSV tablo              : {csv_yolu}")


if __name__ == "__main__":
    main()
