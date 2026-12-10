"""Veri erişim katmanı: mhrs.db (SQLite) ve CSV kaynaklarından okuma + kalip_no bazlı bölme."""

from __future__ import annotations

import csv
import datetime as dt
import sqlite3
from contextlib import closing
from pathlib import Path

import pandas as pd
from sklearn.model_selection import GroupShuffleSplit

from triyaj.semalar import BransBilgisi, DoktorOnerisi

PROJE_KOKU = Path(__file__).resolve().parent.parent
VARSAYILAN_DB = PROJE_KOKU / "cikti" / "mhrs.db"
ORNEK_TRIYAJ_CSV = PROJE_KOKU / "cikti" / "ornek_gorunum" / "v_triyaj_veri.csv"
REFERANS_BRANSLAR_CSV = PROJE_KOKU / "schema" / "referans" / "branslar.csv"


def _int_veya_none(deger) -> int | None:
    if deger is None or deger == "" or pd.isna(deger):
        return None
    return int(deger)


def _str_veya_none(deger) -> str | None:
    if deger is None or deger == "" or pd.isna(deger):
        return None
    return str(deger).strip() or None


def branslari_yukle(db_yolu: Path | None = None) -> dict[str, BransBilgisi]:
    """16 sabit branşı mhrs.db'den (yoksa schema/referans/branslar.csv'den) okur."""
    hedef_db = db_yolu or VARSAYILAN_DB
    branslar: dict[str, BransBilgisi] = {}

    if hedef_db.exists():
        with closing(sqlite3.connect(hedef_db)) as con:
            con.execute("PRAGMA foreign_keys = ON;")
            con.row_factory = sqlite3.Row
            satirlar = con.execute(
                "SELECT brans_id, brans_adi, ortalama_muayene_dk, yas_min, yas_max, cinsiyet_kisiti "
                "FROM branslar ORDER BY brans_id"
            ).fetchall()
            for r in satirlar:
                b = BransBilgisi(
                    brans_id=int(r["brans_id"]),
                    brans_adi=str(r["brans_adi"]),
                    ortalama_muayene_dk=int(r["ortalama_muayene_dk"]),
                    yas_min=_int_veya_none(r["yas_min"]),
                    yas_max=_int_veya_none(r["yas_max"]),
                    cinsiyet_kisiti=_str_veya_none(r["cinsiyet_kisiti"]),
                )
                branslar[b.brans_adi] = b
        return branslar

    with REFERANS_BRANSLAR_CSV.open("r", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            b = BransBilgisi(
                brans_id=int(r["brans_id"]),
                brans_adi=r["brans_adi"].strip(),
                ortalama_muayene_dk=int(r["ortalama_muayene_dk"]),
                yas_min=_int_veya_none(r["yas_min"]),
                yas_max=_int_veya_none(r["yas_max"]),
                cinsiyet_kisiti=_str_veya_none(r["cinsiyet_kisiti"]),
            )
            branslar[b.brans_adi] = b
    return branslar


def triyaj_verisini_yukle(db_yolu: Path | None = None, csv_yolu: Path | None = None) -> pd.DataFrame:
    """v_triyaj_veri görünümünü SQLite'tan (yoksa örnek CSV'den) DataFrame olarak yükler."""
    hedef_db = db_yolu or VARSAYILAN_DB
    if csv_yolu is not None:
        df = pd.read_csv(csv_yolu, encoding="utf-8")
    elif hedef_db.exists():
        with closing(sqlite3.connect(hedef_db)) as con:
            con.execute("PRAGMA foreign_keys = ON;")
            df = pd.read_sql_query("SELECT * FROM v_triyaj_veri ORDER BY sikayet_id", con)
    else:
        df = pd.read_csv(ORNEK_TRIYAJ_CSV, encoding="utf-8")

    df["metin"] = df["metin"].astype(str).str.strip()
    df["aciliyet"] = df["aciliyet"].astype(str).str.strip()
    if "kalip_no" not in df.columns or df["kalip_no"].isna().any():
        df["kalip_no"] = df.index + 1
    df["kalip_no"] = df["kalip_no"].astype(int)
    return df


def egitim_test_ayir(
    df: pd.DataFrame,
    test_orani: float = 0.2,
    tohum: int = 42,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """veri_sozlugu.md kuralı gereği kalip_no üzerinden sızıntısız GroupShuffleSplit uygular."""
    splitter = GroupShuffleSplit(n_splits=1, test_size=test_orani, random_state=tohum)
    egitim_idx, test_idx = next(splitter.split(df, df["aciliyet"], groups=df["kalip_no"]))
    return df.iloc[egitim_idx].reset_index(drop=True), df.iloc[test_idx].reset_index(drop=True)


def hasta_baglami_getir(hasta_id: int, db_yolu: Path | None = None) -> dict | None:
    """mhrs.db içindeki hastalar tablosundan yaş, cinsiyet, il ve kronik hastalık bilgisini okur.

    Yaş hesabı veri_sozlugu.md gereği date('now') yerine veri_bilgisi.veri_ani üzerinden yapılır.
    """
    hedef_db = db_yolu or VARSAYILAN_DB
    if not hedef_db.exists():
        return None

    with closing(sqlite3.connect(hedef_db)) as con:
        con.execute("PRAGMA foreign_keys = ON;")
        con.row_factory = sqlite3.Row
        row = con.execute(
            """
            SELECT h.hasta_id, h.ad, h.soyad, h.cinsiyet, h.dogum_tarihi, h.il, h.ilce,
                   h.kronik_hastalik,
                   (SELECT veri_ani FROM veri_bilgisi WHERE tek = 1) AS veri_ani
            FROM hastalar h
            WHERE h.hasta_id = ?
            """,
            (hasta_id,),
        ).fetchone()
        if not row:
            return None

    ref_tarih = dt.date.fromisoformat(str(row["veri_ani"])[:10]) if row["veri_ani"] else dt.date.today()
    dogum = dt.date.fromisoformat(str(row["dogum_tarihi"]))
    yas = ref_tarih.year - dogum.year - ((ref_tarih.month, ref_tarih.day) < (dogum.month, dogum.day))
    return {
        "hasta_id": int(row["hasta_id"]),
        "ad_soyad": f"{row['ad']} {row['soyad']}",
        "yas": yas,
        "cinsiyet": str(row["cinsiyet"]),
        "il": str(row["il"]),
        "ilce": str(row["ilce"]),
        "kronik_hastalik": _str_veya_none(row["kronik_hastalik"]),
    }


def uygun_doktorlari_getir(
    brans_id: int,
    il: str | None = None,
    limit: int = 5,
    db_yolu: Path | None = None,
) -> list[DoktorOnerisi]:
    """Önerilen branş için mhrs.db'deki aktif doktor ve hastaneleri döndürür."""
    hedef_db = db_yolu or VARSAYILAN_DB
    if not hedef_db.exists():
        return []

    sorgu = """
        SELECT d.doktor_id, d.ad, d.soyad, d.unvan,
               hs.hastane_id, hs.hastane_adi, hs.il, hs.ilce
        FROM doktorlar d
        JOIN hastaneler hs ON hs.hastane_id = d.hastane_id
        WHERE d.brans_id = ? AND d.aktif = 1
    """
    params: list = [brans_id]
    if il:
        sorgu += " AND lower(hs.il) = lower(?)"
        params.append(il.strip())
    sorgu += " ORDER BY hs.hastane_id, d.doktor_id LIMIT ?"
    params.append(limit)

    with closing(sqlite3.connect(hedef_db)) as con:
        con.execute("PRAGMA foreign_keys = ON;")
        con.row_factory = sqlite3.Row
        satirlar = con.execute(sorgu, params).fetchall()

    return [
        DoktorOnerisi(
            doktor_id=int(r["doktor_id"]),
            ad_soyad=f"{r['ad']} {r['soyad']}",
            unvan=str(r["unvan"]),
            hastane_id=int(r["hastane_id"]),
            hastane_adi=str(r["hastane_adi"]),
            il=str(r["il"]),
            ilce=str(r["ilce"]),
        )
        for r in satirlar
    ]


def brans_ozetlerini_getir(db_yolu: Path | None = None) -> list[dict]:
    """16 polikliniği yaş/cinsiyet kısıtları ve aktif hekim sayılarıyla birlikte döndürür."""
    hedef_db = db_yolu or VARSAYILAN_DB
    branslar = branslari_yukle(hedef_db)
    doktor_sayilari: dict[int, int] = {}

    if hedef_db.exists():
        with closing(sqlite3.connect(hedef_db)) as con:
            con.execute("PRAGMA foreign_keys = ON;")
            for brans_id, adet in con.execute(
                "SELECT brans_id, COUNT(*) FROM doktorlar WHERE aktif = 1 GROUP BY brans_id"
            ).fetchall():
                doktor_sayilari[int(brans_id)] = int(adet)

    ozet = []
    for b in sorted(branslar.values(), key=lambda x: x.brans_id):
        if b.yas_min is not None and b.yas_max is not None:
            yas_araligi = f"{b.yas_min}–{b.yas_max} yaş"
        elif b.yas_min is not None:
            yas_araligi = f"{b.yas_min}+ yaş"
        elif b.yas_max is not None:
            yas_araligi = f"0–{b.yas_max} yaş"
        else:
            yas_araligi = "Tüm yaşlar"

        cinsiyet = {"K": "Kadın", "E": "Erkek"}.get(b.cinsiyet_kisiti or "", "Tümü")
        ozet.append(
            {
                "brans_id": b.brans_id,
                "Poliklinik": b.brans_adi,
                "Ortalama Muayene (dk)": b.ortalama_muayene_dk,
                "Yaş Kısıtı": yas_araligi,
                "Cinsiyet": cinsiyet,
                "Aktif Hekim": doktor_sayilari.get(b.brans_id, 0),
            }
        )
    return ozet


def ornek_hastalari_getir(limit: int = 25, db_yolu: Path | None = None) -> list[dict]:
    """Kayıtlı hasta seçimi için mhrs.db'den örnek hasta profilleri getirir."""
    hedef_db = db_yolu or VARSAYILAN_DB
    if not hedef_db.exists():
        return []

    with closing(sqlite3.connect(hedef_db)) as con:
        con.execute("PRAGMA foreign_keys = ON;")
        con.row_factory = sqlite3.Row
        veri_ani = con.execute("SELECT veri_ani FROM veri_bilgisi WHERE tek = 1").fetchone()
        ref_tarih = dt.date.fromisoformat(str(veri_ani["veri_ani"])[:10]) if veri_ani else dt.date.today()
        satirlar = con.execute(
            """
            SELECT hasta_id, ad, soyad, cinsiyet, dogum_tarihi, il, ilce, kronik_hastalik
            FROM hastalar
            ORDER BY hasta_id
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    sonuc = []
    for r in satirlar:
        dogum = dt.date.fromisoformat(str(r["dogum_tarihi"]))
        yas = ref_tarih.year - dogum.year - ((ref_tarih.month, ref_tarih.day) < (dogum.month, dogum.day))
        sonuc.append(
            {
                "hasta_id": int(r["hasta_id"]),
                "ad_soyad": f"{r['ad']} {r['soyad']}",
                "yas": yas,
                "cinsiyet": str(r["cinsiyet"]),
                "il": str(r["il"]),
                "ilce": str(r["ilce"]),
                "kronik_hastalik": _str_veya_none(r["kronik_hastalik"]),
            }
        )
    return sonuc


# Günlük Türkçe konuşma dili çeşitliliği için elle hazırlanmış ek eğitim örnekleri (kaynak='ELLE').
# Değerlendirme test setine (GroupShuffleSplit) sızmaz; yalnızca final üretim modelini güçlendirir.
EK_TRIYAJ_ORNEKLERI: list[tuple[str, str, str | None]] = [
    # (metin, aciliyet, brans_adi)
    ("kalbim küt küt atıyor, çarpıntı hissediyorum", "ONCELIKLI", "Kardiyoloji"),
    ("göğsümde sıkışma oluyor merdiven çıkınca", "ONCELIKLI", "Kardiyoloji"),
    ("tansiyonum 16 10 çıktı başım dönüyor", "ONCELIKLI", "Kardiyoloji"),
    ("midem ekşiyor, reflü şikayetim var", "RUTIN", "Dahiliye"),
    ("demir eksikliğim olabilir, çok yorgunum kan baktırmak istiyorum", "RUTIN", "Dahiliye"),
    ("karnım ağrıyor ishalim var", "RUTIN", "Dahiliye"),
    ("bebeğimin ateşi 39 derece oldu öksürüyor", "ONCELIKLI", "Çocuk Sağlığı ve Hastalıkları"),
    ("oğlumun kulağı ağrıyor ateşi var", "ONCELIKLI", "Çocuk Sağlığı ve Hastalıkları"),
    ("kızımın aşısı geldi kontrol yaptırmak istiyorum", "RUTIN", "Çocuk Sağlığı ve Hastalıkları"),
    ("regl dönemim gecikti, kasık ağrım var", "RUTIN", "Kadın Hastalıkları ve Doğum"),
    ("gebelik takibi için randevu istiyorum", "RUTIN", "Kadın Hastalıkları ve Doğum"),
    ("göğsümde elime sert bir kitle geldi", "ONCELIKLI", "Genel Cerrahi"),
    ("hemoroid şikayetim var, makatta kanama oluyor", "ONCELIKLI", "Genel Cerrahi"),
    ("diz kapağım ağrıyor, çömelip kalkamıyorum", "RUTIN", "Ortopedi ve Travmatoloji"),
    ("kolumun üstüne düştüm çok şişti ve morardı", "ONCELIKLI", "Ortopedi ve Travmatoloji"),
    ("bulanık görüyorum, gözümde batma var", "RUTIN", "Göz Hastalıkları"),
    ("göz numaram ilerledi sanırım uzağı seçemiyorum", "RUTIN", "Göz Hastalıkları"),
    ("boğazım şişti, bademciklerim ağrıyor", "RUTIN", "Kulak Burun Boğaz"),
    ("sinüzitim azdı, burnum tıkalı ve yüzüm ağrıyor", "RUTIN", "Kulak Burun Boğaz"),
    ("kulağım tıkandı ve çınlıyor", "RUTIN", "Kulak Burun Boğaz"),
    ("egzamam tekrarladı, ellerim çok kaşınıyor", "RUTIN", "Dermatoloji"),
    ("derimde kabarcıklar ve kızarıklık var", "RUTIN", "Dermatoloji"),
    ("başım çatlıyor, ışığa bakamıyorum migrenim tuttu", "ONCELIKLI", "Nöroloji"),
    ("elimde uyuşma ve güçsüzlük hissediyorum", "ONCELIKLI", "Nöroloji"),
    ("idrar yaparken çok yanıyor, böbrek tarafım ağrıyor", "ONCELIKLI", "Üroloji"),
    ("prostat kontrolü yaptırmak istiyorum", "RUTIN", "Üroloji"),
    ("öksürük ve balgam geçmiyor, hırıltı var", "ONCELIKLI", "Göğüs Hastalıkları"),
    ("nefesim daralıyor, astım spreyim yetmiyor", "ONCELIKLI", "Göğüs Hastalıkları"),
    ("çok stresliyim, geceleri uyku tutmuyor kaygılıyım", "RUTIN", "Psikiyatri"),
    ("depresyondayım gibi hissediyorum, mutsuzum", "RUTIN", "Psikiyatri"),
    ("bel ve boyun fıtığım var, egzersiz ve fizik tedavi istiyorum", "RUTIN", "Fiziksel Tıp ve Rehabilitasyon"),
    ("sırt kaslarım çok kasıldı hareket edemiyorum", "RUTIN", "Fiziksel Tıp ve Rehabilitasyon"),
    ("tiroid değerlerim yüksek çıktı, hormon baktırmak istiyorum", "RUTIN", "Endokrinoloji"),
    ("şeker hastalığım var, açlık şekerim 250 çıktı", "ONCELIKLI", "Endokrinoloji"),
    ("çocuğumun kasık fıtığı için ameliyat görüşmesi", "ONCELIKLI", "Çocuk Cerrahisi"),
    ("oğlumun sünneti için doktorla görüşmek istiyorum", "RUTIN", "Çocuk Cerrahisi"),
    ("sol kolum uyuştu, göğsümde şiddetli baskı var", "ACIL", None),
    ("nefes alamıyorum boğuluyorum dudaklarım morardı", "ACIL", None),
    ("birden yüzüm kaydı konuşamıyorum", "ACIL", None),
    ("kanamam durmuyor başım dönüyor bayılacağım", "ACIL", None),
]


def ek_ornekler_df(brans_haritasi: dict[str, BransBilgisi]) -> pd.DataFrame:
    """Ek günlük Türkçe örnekleri v_triyaj_veri şemasına uygun DataFrame'e çevirir."""
    satirlar = []
    for idx, (metin, aciliyet, brans_adi) in enumerate(EK_TRIYAJ_ORNEKLERI, start=1):
        brans_id = brans_haritasi[brans_adi].brans_id if brans_adi else None
        satirlar.append(
            {
                "sikayet_id": 100000 + idx,
                "metin": metin,
                "aciliyet": aciliyet,
                "brans_id": brans_id,
                "brans_adi": brans_adi,
                "alternatif_brans_id": None,
                "alternatif_brans_adi": None,
                "kaynak": "ELLE",
                "kalip_no": 10000 + idx,
            }
        )
    return pd.DataFrame(satirlar)
