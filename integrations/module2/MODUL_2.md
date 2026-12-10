# MHRS Akıllı Otomasyon — Modül 2: Akıllı Semptom Analizi ve Poliklinik Yönlendirme (AI Triyaj)

Bu belge, **Yapay Zekâ Destekli Otomasyon Sistemleri** dersi kapsamında **2. Grup** tarafından geliştirilen **Akıllı Semptom Analizi ve Poliklinik Yönlendirme (AI Triyaj)** modülünün kapsamını, 1. Grup ([`Xaena53/mhrs-veri`](https://github.com/Xaena53/mhrs-veri) · [Modül 1 README](docs/MODUL_1_README.md)) altyapısıyla entegrasyonunu, yapılan ek geliştirmeleri, doğrulama sonuçlarını ve çalıştırma adımlarını özetler.

---

## 1. Ekip Üyeleri

1. Beytullah Erden
2. Muhammed Fatih Karaca
3. Onur Vatansever
4. Semih Arda Işık
5. Zeynep Esin Kurtuluş
6. Irmak Uğurlu
7. Aysima Berçin

---

## 2. Görev Tanımı ve Temel Amaç

Hastanın kendi günlük cümleleriyle yazdığı şikayeti analiz ederek:

* **Doğru polikliniğe yönlendirmek** (yanlış branştan randevu alınmasını ve zaman kaybını önlemek),
* **Hayati risk taşıyan acil durumları tespit edip** randevu bekletmeden doğrudan *"Lütfen randevu beklemeyin, en yakın Acil Servise gidin!"* uyarısı vermek.

### Ödevdeki Somut Senaryoların Doğrulanması

| Hasta Şikayeti | Beklenen Davranış | Modül 2 Çıktısı |
|---|---|---|
| *"Gözlerimde kararma var, merdiven çıkarken göğsüm sıkışıyor"* | Kardiyoloji branşına yönlendirme | **Kardiyoloji** (`ONCELIKLI`, Öncelik: `4/5`, Güven: `%99+`, uygun aktif hekimler listeli) |
| *"Sol kolum uyuştu, şiddetli göğüs ağrım var"* | Acil durum tespiti ve Acil Servis uyarısı | **ACİL (`112`)** — *"Lütfen randevu beklemeyin, en yakın Acil Servise gidin!"* (branş `NULL`, randevu verilmez) |

---

## 3. 1. Grup Altyapısıyla (`mhrs-veri` v1.2) Tam Uyum

Bu modül, 1. Grubun hazırladığı `schema/`, `uretici/`, `docs/` ve `tests/` klasörlerine **hiç dokunmadan** doğrudan ortak SQLite veritabanı (`cikti/mhrs.db`) üzerine inşa edilmiştir:

* **Veri Kaynağı:** Eğitim ve değerlendirme doğrudan `v_triyaj_veri` görünümünden (veritabanı yoksa `cikti/ornek_gorunum/v_triyaj_veri.csv` yedeğinden) okunur.
* **16 Sabit Branş:** `branslar` tablosundaki sabit `brans_id` ve `brans_adi` değerleri kullanılır.
* **Veri Sızıntısı Kuralı (`kalip_no`):** `docs/veri_sozlugu.md` dokümanındaki uyarı gereği eğitim/test ayrımı satır bazlı rastgele değil, **`kalip_no` üzerinden `GroupShuffleSplit` ve 5-katlı `GroupKFold`** ile yapılmıştır.
* **Yaş ve Cinsiyet Kısıtları:** `branslar` tablosundaki `yas_min`, `yas_max` ve `cinsiyet_kisiti` kuralları yönlendirme aşamasında aktif olarak uygulanır (ör. 8 yaşındaki hasta Dahiliye yerine Çocuk Sağlığı ve Hastalıkları'na yönlendirilir; erkek hastaya alternatif branş olarak Kadın Hastalıkları ve Doğum önerilmez).
* **Zaman Referansı:** Kayıtlı hasta yaşı `date('now')` yerine şema kuralına uygun olarak `veri_bilgisi.veri_ani` üzerinden hesaplanır.
* **Diğer Modüllerle Uyum:** Çıktıda yer alan `aciliyet` (`RUTIN`, `ONCELIKLI`, `ACIL`) ve `aciliyet_puani` (`1–5`), Modül 4 (Chatbot), Modül 5 (Yedek Liste) ve Modül 6 (Dashboard/API) sözleşmeleriyle birebir uyumludur.
* **Temel Test Bütünlüğü:** 1. Grubun 106 birim ve bütünlük testinin tamamı (`106/106 OK`) bozulmadan geçmektedir.

---

## 4. Ödev Kapsamında Tamamlananlar ve Ek Geliştirmeler

### A) Temel Ödev Gereksinimleri
* 16 poliklinik branşı + `ACIL` sınıfı için Türkçe şikayet analizi ve öncelik (`RUTIN` / `ONCELIKLI` / `ACIL`) tahmini.
* Acil durumlarda poliklinik randevusu açmadan doğrudan Acil Servis (`112`) yönlendirmesi.
* Belirsiz şikayetlerde ana branşın yanında **alternatif poliklinik** önerisi.
* `kalip_no` bazlı sızıntısız eğitim ve değerlendirme hattı (`triyaj/egit.py`).

### B) Ödeve Ek Olarak Yapılan Mühendislik ve Ürün Geliştirmeleri
1. **Hibrit Model Mimarisi (`triyaj/model.py`):**
   * `v_triyaj_veri` içindeki 2.178 satır 107 kök kalıptan türediği için saf kelime TF-IDF modeli görülmemiş kalıplarda düşük genelleme gösteriyordu.
   * Bu sorunu çözmek için **Kelime N-gram + Karakter N-gram (yazım hatası ve eklemeli Türkçe için) + Türkçe Tıbbi Semptom Sözlüğü (`TibbiSemptomVektorleyici`)** birleşimi kuruldu.
   * Ayrıca soyut `TemelTriyajModeli` arayüzü sayesinde ileride tek sınıf değiştirerek BERTurk veya LLM modeli sisteme takılabilir.
2. **Bağlamsal Acil Durum Güvenlik Kalkanı (`triyaj/kurallar.py`):**
   * Hayati risk taşıyan ifadeler (kalp krizi, inme/felç, siyanoz, aşırı kanama, nöbet, zehirlenme, kendine zarar verme) kural tabanlı güvenlik katmanıyla garanti altına alındı.
   * *"Burnum sürekli tıkalı, nefes alamıyorum"* (KBB — Rutin) ile *"Nefes alamıyorum, dudaklarım morardı"* (ACİL) arasındaki kritik bağlam farkı doğru ayrıştırıldı.
3. **Veritabanı Entegrasyonu (`triyaj/veri.py`, `triyaj/servis.py`):**
   * `hasta_id` verildiğinde `hastalar` tablosundan yaş, cinsiyet, il ve kronik hastalık bağlamı otomatik çekilir.
   * Acil olmayan yönlendirmelerde `doktorlar` ve `hastaneler` tablolarından önerilen branşın **aktif hekim ve hastane listesi** döndürülür.
4. **REST API ve Swagger Dokümantasyonu (`triyaj/api.py`):**
   * Diğer grupların (Chatbot, Yedek Liste, Dashboard) doğrudan entegre olabilmesi için FastAPI servisi geliştirildi (`POST /triyaj/analiz`, `POST /triyaj/ozetle`, `GET /triyaj/branslar`, `GET /triyaj/hastalar`, `GET /triyaj/poliklinikler`, `GET /saglik`).
5. **Doktora 2 Cümlede Klinik Özetleyici — Bonus 1 (`triyaj/ozetleyici.py`):**
   * Uzun ve çok cümleli hasta şikayetlerinden süre, tetikleyici ve klinik semptomları çıkararak hekime kesin olarak **2 cümlelik** yapılandırılmış **Hekim Özeti** üretir (`DoktorOzetleyici`, `sikayeti_ozetle`, `POST /triyaj/ozetle`).
   * Tüm `TriyajSonucu` yanıtlarına, web arayüzü kartlarına ve Streamlit arayüzüne entegre edilmiştir.
6. **40 Örnek Şikayet ile Yönlendirme Doğruluk Testi Tablosu — Bonus 2 (`triyaj/dogruluk_testi.py`):**
   * 16 poliklinik branşını, 8 acil kırmızı bayrak vakasını, bağlamsal istisnaları ve yaş/cinsiyet kısıtlarını kapsayan **40 örnek şikayet** üzerinden otomatik değerlendirme yapar ve [DOGRULUK_TEST_TABLOSU.md](DOGRULUK_TEST_TABLOSU.md) ile CSV çıktısını üretir.
7. **Kurumsal Web Arayüzü (`triyaj/web/index.html`) ve Streamlit Arayüzü (`triyaj/arayuz.py`):**
   * FastAPI üzerinden doğrudan sunulan, sıfır ek frontend bağımlılığına sahip kurumsal danışma arayüzü ve alternatif Streamlit arayüzü geliştirildi:
     * 3 parçalı daraltılabilir yan menü (marka, genişletilebilir menü, altta custom yukarı açılan `Hasta Bilgisi` seçici ve `Yeni Görüşme`).
     * Sohbet başlamadan önce merkezde başlık, yatay kaydırılabilir `999px` semptom badge slider'ı ve arama kutusu; ilk mesajla birlikte akıcı sohbet düzenine geçiş.
     * Her yanıtta **Hekim Özeti** ve aranabilir **Poliklinik Rehberi** (16 branşın kısıtları ve aktif hekim sayıları).
8. **Otomatik Test Paketi (`tests_triyaj/test_triyaj.py`):**
   * Ödev senaryoları, `kalip_no` sızıntı testi, bağlamsal acil ayrımı, yaş/cinsiyet kısıt filtreleri, 2 cümlelik hekim özeti, 40 örnekli doğruluk testi, `mhrs.db` entegrasyonu ve FastAPI uç noktalarını doğrulayan **12 otomatik test** eklendi.

---

## 5. Doğrulama ve Başarı Metrikleri

Değerlendirme, 1. Grubun orijinal `v_triyaj_veri` verisi (2.178 satır, 107 benzersiz `kalip_no`) üzerinde **yalnızca `kalip_no` bazlı sızıntısız bölme** ile yapılmıştır:

| Metrik | Sonuç |
|---|---|
| Holdout **ACİL Yakalama Oranı (Recall — Hibrit)** | **%100,0** (`1.0000`) |
| 5-Katlı `GroupKFold` **ACİL Recall (Hibrit)** | **%100,0** (`1.0000`) |
| 5-Katlı `GroupKFold` **Branş Macro-F1** | **%85,6** (`0.8557`) |
| Holdout **Branş Top-2 Doğruluğu** | **%99,8** (`0.9978`) |
| Holdout **Alternatif Branş Uyumlu Doğruluk** | **%78,4** (`0.7841`) |
| Holdout **Branş Top-1 Doğruluğu** | **%72,9** (`0.7291`) |
| 40 Örnekli Doğruluk Testi ([DOGRULUK_TEST_TABLOSU.md](DOGRULUK_TEST_TABLOSU.md)) | **%90,0 Top-1** (`36/40`) · **%100,0 ACİL Recall** (`8/8`) |
| 1. Grup Altyapı Testleri (`tests/`) | **106 / 106 OK** |
| 2. Grup Triyaj Testleri (`tests_triyaj/`) | **12 / 12 OK** |

---

## 6. Proje Klasör Yapısı

```text
├── schema/, uretici/, docs/, cikti/, tests/   # 1. Grup ortak veri altyapısı (dokunulmadı)
├── triyaj/                                    # Modül 2 — AI Triyaj paketi
│   ├── semalar.py                             # Veri modelleri (dataclass)
│   ├── veri.py                                # SQLite/CSV erişimi, kalip_no bölme, doktor/hasta sorguları
│   ├── kurallar.py                            # Türkçe normalizasyon, Acil kalkanı, yaş/cinsiyet kısıtları
│   ├── model.py                               # Hibrit TF-IDF + Tıbbi Semptom Sözlüğü sınıflandırıcısı
│   ├── ozetleyici.py                          # Bonus 1: Uzun şikayeti doktora 2 cümlede özetleyen modül
│   ├── dogruluk_testi.py                      # Bonus 2: 40 örnek şikayet ile doğruluk testi üreteci
│   ├── servis.py                              # Kural + Model + Özetleyici + DB orkestrasyonu (TriyajServisi)
│   ├── egit.py                                # Sızıntısız değerlendirme ve model eğitim CLI aracı
│   ├── api.py                                 # FastAPI REST API + Web arayüzü sunucusu
│   ├── arayuz.py                              # Alternatif Streamlit arayüzü
│   └── web/
│       └── index.html                         # Kurumsal Web Danışma Arayüzü
├── tests_triyaj/
│   └── test_triyaj.py                         # Modül 2 birim ve API testleri (12 test)
├── requirements-triyaj.txt                    # Modül 2 Python bağımlılıkları
├── DOGRULUK_TEST_TABLOSU.md                   # 40 örnek şikayet doğruluk testi tablosu
└── MODUL_2.md                                 # Modül 2 proje dokümantasyonu
```

---

## 7. Kurulum ve Çalıştırma

### 1) Sanal Ortam ve Bağımlılıklar
```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements-triyaj.txt
```

### 2) Ortak Veritabanının Oluşturulması (1. Grup Pipeline)
```powershell
.\.venv\Scripts\python.exe uretici/uret.py --hasta 500 --ay 6 --tohum 42 --cikti cikti/csv
.\.venv\Scripts\python.exe schema/kurulum.py --csv cikti/csv --db cikti/mhrs.db
```

### 3) Triyaj Modelinin Eğitilmesi ve Değerlendirilmesi
```powershell
.\.venv\Scripts\python.exe -m triyaj.egit
```
*(Model `cikti/triyaj_model.joblib`, değerlendirme raporu `cikti/triyaj_rapor.json` konumuna kaydedilir.)*

### 4) Testlerin ve 40 Örnekli Doğruluk Tablosunun Çalıştırılması
```powershell
.\.venv\Scripts\python.exe -m unittest discover tests -v
.\.venv\Scripts\python.exe -m unittest discover tests_triyaj -v
.\.venv\Scripts\python.exe -m triyaj.dogruluk_testi
```

### 5) Uygulamanın Başlatılması (Web Arayüzü + REST API)
```powershell
.\.venv\Scripts\uvicorn.exe triyaj.api:app --host 127.0.0.1 --port 8000
```
* **Kurumsal Web Arayüzü:** `http://127.0.0.1:8000`
* **Swagger API Dokümantasyonu:** `http://127.0.0.1:8000/docs`

---

## 8. Örnek REST API Kullanımı

**İstek (`POST /triyaj/analiz`):**
```json
{
  "metin": "Gözlerimde kararma var, merdiven çıkarken göğsüm sıkışıyor",
  "yas": 50,
  "cinsiyet": "E",
  "il": "Eskişehir"
}
```

**Yanıt (`200 OK`):**
```json
{
  "metin": "Gözlerimde kararma var, merdiven çıkarken göğsüm sıkışıyor",
  "aciliyet": "ONCELIKLI",
  "aciliyet_puani": 4,
  "acil_mi": false,
  "acil_uyari": null,
  "onerilen_brans": {
    "brans_id": 2,
    "brans_adi": "Kardiyoloji",
    "guven_skoru": 0.991
  },
  "alternatif_brans": null,
  "guven_skoru": 0.991,
  "karar_kaynagi": "MODEL",
  "kisit_uyarilari": [],
  "uygun_doktorlar": [
    {
      "doktor_id": 8,
      "ad_soyad": "İrfan Şafak",
      "unvan": "Uzm. Dr.",
      "hastane_id": 2,
      "hastane_adi": "Tepebaşı Eğitim ve Araştırma Hastanesi (sentetik)",
      "il": "Eskişehir",
      "ilce": "Tepebaşı"
    }
  ]
}
```
