# MHRS Modül 3 — Streamlit Canlı Demo Son Görevleri Doğrulama Raporu

Bu rapor, canlı değerlendirme için eklenen üç yeni işlevin (seçilebilir sentetik
hasta tahmini, `%70` üzeri riskte deneysel yedek kontenjan taslağı ve kilitli
değerlendirme raporlarından Accuracy/F1 performans grafiği) teknik doğrulamasını
belgeler.

---

## 1. Oluşturulan ve Değiştirilen Dosyalar

| Dosya | İşlem | Amaç |
|---|---|---|
| `src/mhrs_noshow/demo/cases.py` | Oluşturuldu | Bağımsız sentetik demo vakaları (`independent-cases-v1`), `BONUS_BACKUP_THRESHOLD = 0.70` kuralı, mevcut `standby_options`/`eligibility` entegrasyonu ve kilitli performans raporu okuyucusu |
| `src/mhrs_noshow/demo/app.py` | Güncellendi | Yalnız opt-in `create_demo_app` içine `GET /api/v1/demo/cases`, `GET /api/v1/demo/cases/{case_id}` ve `GET /api/v1/demo/model-performance` eklendi; `/api/v1/demo/e2e` korundu |
| `ui/api_client.py` | Güncellendi | `get_demo_cases`, `get_demo_case`, `get_demo_model_performance` HTTP istemci metotları eklendi |
| `ui/streamlit_app.py` | Güncellendi | Bölüm 3'e seçilebilir sentetik hasta (Zeynep), Bölüm 5'e `>%70` yedek kontenjan taslağı (Ebrar), Bölüm 7'ye kilitli Accuracy/F1 Model Performansı sekmesi (Bedirhan) eklendi |
| `tests/test_demo_bonus.py` | Oluşturuldu | Seçilebilir vakalar, `0.6999`/`0.7000`/`0.7001`/`null` sınır testleri, çakışma/onay/değişmezlik testleri, performans ve Streamlit AppTest doğrulamaları |
| `docs/STREAMLIT_DEMO.md` | Güncellendi | 7 adımlı canlı sunum rehberi güncellendi |
| `reports/STREAMLIT_BONUS_DOGRULAMA.md` | Oluşturuldu | Bu doğrulama raporu |

> **Korunan çekirdek dosyalar:** Normal API (`src/mhrs_noshow/api/`), tahmin
> (`src/mhrs_noshow/prediction/`), eğitim (`src/mhrs_noshow/training/`),
> çizelgeleme motoru (`src/mhrs_noshow/scheduling/`), `config/risk.toml`,
> `config/scheduling.toml`, `requirements-lock.txt`, `reports/SONUCLAR.md`,
> `reports/MODEL_DEGERLENDIRME.md`, `models/noshow.joblib` ve `data/mhrs.db`
> değiştirilmedi.

---

## 2. Seçilebilir Sentetik Demo Hasta / Randevu Senaryoları (Zeynep Berra Ürün)

Tüm vakalar `independent-cases-v1` bağımsız sentetik SQLite fixture'ında
(`user_version=102`, `integrity_check=ok`, `foreign_key_check=[]`) ve mevcut
kayıtlı `LogisticRegression` pipeline'ı (`0.1.0-7c1e26a92974`) ile gerçek
`predict_proba` kullanılarak hesaplanmıştır. Kaynak kohorttan hiçbir satır
kopyalanmamıştır.

| Vaka ID | Hasta / Randevu / Doktor | Randevu Zamanı (`+03:00`) | Gerçek Model Olasılığı | API Risk Etiketi | Bonus Kuralı Durumu |
|---|---|---|---:|---|---|
| `case-9001-dusuk` | `#9001` / `#9001` / Dr. `#901` | `2030-01-07 09:00` | `0.24041587` (`%24.04`) | `dusuk` | `EŞİK AŞILMADI — YEDEK TASLAĞI OLUŞTURULMADI` |
| `case-9002-cok-dusuk` | `#9002` / `#9002` / Dr. `#901` | `2030-01-07 08:15` | `0.14106978` (`%14.11`) | `dusuk` | `EŞİK AŞILMADI — YEDEK TASLAĞI OLUŞTURULMADI` |
| `case-9010-orta` | `#9010` / `#9010` / Dr. `#902` | `2030-01-07 09:00` | `0.54347744` (`%54.35`) | `orta` | `EŞİK AŞILMADI — YEDEK TASLAĞI OLUŞTURULMADI` |
| `case-9021-yuksek-bonus` | `#9021` / `#9021` / Dr. `#903` | `2030-01-07 09:00` | `0.87668820` (`%87.67`) | `yuksek` | `EŞİK AŞILDI — YEDEK TASLAĞI OLUŞTURULDU` |
| `case-9030-bilinmiyor` | `#9030` / `#9030` / Dr. `#901` | `2030-01-08 09:00` | `null` (bilinmiyor) | `null` | `RİSK BİLİNMİYOR — KURAL DEĞERLENDİRİLEMEDİ` |

---

## 3. Yüksek Riskli Fixture ve %70 Bonus Yedek Taslağı Kanıtı (Ebrar Yapıcı)

- **Eşik sabiti:** `BONUS_BACKUP_THRESHOLD = 0.70` (kesin koşul: `probability > 0.70`).
  - `0.6999` → `False` (tetiklenmez)
  - `0.7000` → `False` (tetiklenmez)
  - `0.7001` → `True` (tetiklenir)
  - `None` → `None` (`RİSK BİLİNMİYOR — KURAL DEĞERLENDİRİLEMEDİ`)
- **Yüksek riskli sentetik vaka (`case-9021-yuksek-bonus`):**
  - Bağımsız sentetik özellikler (14 özellik, `v_noshow_ozellikleri` şemasına uygun):
    `yas=24`, `kronik_var=0`, `bekleme_gun=50`, `saat=9`, `tatil_yakin=0`,
    `mesafe_km=42.0`, `onceki_randevu_sayisi=7`, `onceki_gelmeme_sayisi=6`,
    `onceki_iptal_sayisi=0`, `cinsiyet='E'`, `brans_id='1'`, `hastane_id='901'`,
    `haftanin_gunu='1'`, `kaynak='NORMAL'`.
  - Gerçek `LogisticRegression` olasılığı: **`0.8766882025745171` (`%87.67`)**,
    API risk etiketi: **`yuksek`**.
  - Bu senaryo yalnızca bonus kuralını göstermek için tasarlanmış sentetik bir
    örnektir; model başarısı veya klinik performans kanıtı değildir.
- **Mevcut çizelgeleme motoru (`standby_options` + `eligibility`) çıktısı:**
  - Doktor `#903` takvimi `09:00–10:00` arasında 4 aktif randevuyla (`#9021..#9024`)
    %100 doludur; boş normal slot yoktur.
  - Çakışma kontrolü 1 (`YEDEK-9051` / Hasta `#9051`): Aynı saatte Doktor `#904`
    üzerinde aktif randevusu bulunduğu için `eligibility()` tarafından
    **`HASTA_CAKISMASI`** koduyla reddedildi.
  - Çakışma kontrolü 2 (`YEDEK-9050` / Hasta `#9050`): Mesai, branş, yaş ve hasta
    çakışma kontrollerinden geçti (`rejection_codes=[]`). Yedek adayının gerçek
    model olasılığı ayrı geçici DB'de hesaplandı.
  - Üretilen deneysel taslak (`YEDEK_SIMULASYON`):
    - Önerilen zaman aralığı: `2030-01-07 09:00 – 09:15 (+03:00)`
    - `both_show`: `0.1094` (`%10.94`), `joint_upper`: `0.1233 <= 0.20`
    - `expected_cost`: `5.58 puan`, `cost_difference`: `-7.57 puan < 0`
    - Güvenlik bayrakları: `simulation_only=true`, `requires_human_approval=true`,
      `automatically_approved=false`. Kaynak SQLite veritabanına yazma yapılmaz.

---

## 4. Model Performansı — Accuracy / F1 Grafiği (Bedirhan Çetin)

- **Veri kaynakları (yalnız okuma, yeniden eğitim/test yapılmadı):**
  - Birincil: `reports/degerlendirme/nihai_sonuc.json` (`reports/MODEL_DEGERLENDIRME.md`)
  - İkincil: `reports/egitim.json` (`reports/SONUCLAR.md`)
- **Kilitli Nihai Test Metrikleri (`n = 814`, değerlendirme eşiği = `0.19`):**
  - Confusion Matrix `[[TN, FP], [FN, TP]]`: `[[564, 111], [75, 64]]`
  - Accuracy: `(564 + 64) / 814 = 0.77149877` (**`%77.15`**)
  - F1-Score: `0.40764331` (**`%40.76`**)
  - Precision: `0.36571429` (`%36.57`), Recall: `0.46043165` (`%46.04`)
  - ROC-AUC: `0.70087930`, PR-AUC / AP: `0.33847113`, Brier Score: `0.13149626`
- **Model Sürümü Karşılaştırması:**
  - Kilitli rapor model sürümü: `0.1.0-b256ccce5fd0`
  - Çalışan API model sürümü: `0.1.0-7c1e26a92974`
  - `model_versions_match = false` → Arayüzde belirgin **Tarihsel / Kilitli
    Değerlendirme Uyarısı** gösterilir; iki sürüm ayrı etiketlenir ve aynı
    artifact olarak sunulmaz.
- **Eşik Notu:** `0.19` sınıflama eşiği yalnız performans değerlendirmesi için
  kullanılmıştır; operasyonel veya klinik karar kuralı değildir.

---

## 5. Test, Gerçek HTTP ve SHA-256 Bütünlük Sonuçları

- **Pytest (yeni + mevcut UI testleri):** `pytest tests/test_ui.py tests/test_demo_bonus.py -v` → **`16 passed`** (`9` UI testi + `7` yeni bonus/vaka/performans testi).
- **Ruff lint & format:** `ruff check src scripts tests ui` → `All checks passed!`; `ruff format --check src scripts tests ui` → `62 files already formatted`.
- **Derleme & bağımlılıklar:** `compileall` → `0` hata; `pip check` → `No broken requirements found.`
- **Canlı HTTP Denemesi (`http://127.0.0.1:8000`):**
  - `GET /api/v1/demo/cases` → `200` (`5` vaka)
  - `GET /api/v1/demo/cases/case-9021-yuksek-bonus` → `200` (`p=0.87668820`, `YEDEK_SIMULASYON`)
  - `GET /api/v1/demo/cases/case-9030-bilinmiyor` → `200` (`status=risk_unknown`, `probability=null`)
  - `GET /api/v1/demo/cases/olmayan-999` → `404` (`DEMO_CASE_NOT_FOUND`)
  - `GET /api/v1/demo/model-performance` → `200` (`accuracy=%77.15`, `f1=%40.76`, `model_versions_match=false`)
- **SHA-256 Bütünlük Karşılaştırması (işlem öncesi = işlem sonrası):**
  - `models/noshow.joblib`: `1BC489F1F004AEB17D5EC7F79C774E3ADEC18BEC57398A0F06C00507F3D71DC1`
  - `data/mhrs.db`: `C1AD07FD23364D720343203C9DF501AE8FD4A63483AB6122BDE77E204048B0AD`

---

## 6. Bilinen Sınırlamalar

1. Bu ortamda yalnızca Python `3.14.0rc3` sanal ortamı bulunduğundan (`py --list`
   Python 3.12 bildirmedi) mevcut yerel `models/noshow.joblib` sürümü
   (`0.1.0-7c1e26a92974`) ile tarihsel kilitli rapor sürümü (`0.1.0-b256ccce5fd0`)
   farklıdır; bu fark arayüzde ve raporda açıkça belirtilmiş, yeniden eğitim
   yapılmamıştır.
2. Tüm yeni demo vakaları ve `>%70` yedek taslağı yalnızca simülasyon/gösterim
   içindir; gerçek MHRS bağlantısı, gerçek hasta verisi, randevu yazma veya
   otomatik onay yoktur.
3. Git commit veya push yapılmamıştır.
