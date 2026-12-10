# MHRS Modül 3 — Tüm Ekip Canlı Sunum Arayüzü Denetim ve Doğrulama Raporu

## 1. İlk Denetimde Mevcut Bulunan Ekranlar

Düzenleme öncesinde `ui/streamlit_app.py` 7 teknik sekmeden oluşuyordu:

1. `1. Genel` (`/health`, `/api/v1/model/info`)
2. `2. Takvim` (Sentetik SQLite Doktor Takvimi, Dr. `#15`)
3. `3. Model` (Seçilebilir 5 sentetik hasta + klasik E2E `#9001`)
4. `4. Bilinmeyen Risk` (Normal SQLite `#5512` `risk_unknown` örneği)
5. `5. Çizelgeleme` (`>%70` Bonus Yedek Kontenjan + E2E A/B)
6. `6. A/B/C` (A/B/C Monte Carlo Simülasyonu)
7. `7. Performans` (Kilitli Accuracy/F1 grafiği ve sürüm uyarısı)

## 2. Eksik Bulunan Ekranlar ve Yapılan İyileştirmeler

| Ekip Üyesi | İlk Denetim Durumu | Yapılan İyileştirme |
|---|---|---|
| **Atakan Mergen** | Veri hazırlama, durum dağılımı, zaman bazlı ayrım ve LogisticRegression vs RandomForest AP karşılaştırma ekranı **yoktu**. | `ui/training_summary.py` eklendi; **Bölüm 1 — Veri Seti ve Model Eğitimi** oluşturuldu (`1.000`, `5.696`, `4.066` KPI'ları, durum dağılımı bar grafiği, `3.231/814/21` ve iç `2.553/647/31` ayrımı, AP karşılaştırma grafiği, 14 özellik). Doktor Takvimi alt detay olarak korundu. |
| **Zeynep Berra Ürün** | 5 seçilebilir sentetik vaka vardı ancak sunum rehberi ve tek bakışta sunucu akışı yoktu. | **Bölüm 2 — Hasta Risk Tahmini** altında 5 vaka, büyük olasılık kartı (`%87.67`), API risk etiketi ve `null` koruması netleştirildi; Bilinmeyen Risk (`#5512`) ve E2E (`#9001`) alt alan olarak korundu. |
| **Duru Rençber** | Yalnız `/health` ve `/model/info` vardı; canlı HTTP akış diyagramı, ölçülen yanıt süresi (`ms`) ve istek/yanıt JSON önizlemesi **yoktu**. | `ui/api_client.py` içine gerçek `elapsed_ms` ölçümü eklendi; **Bölüm 3 — Streamlit / FastAPI Entegrasyonu** altında canlı HTTP tetikleyici, mimari veri akışı diyagramı, ölçülen `HTTP 200` + `ms`, istek/yanıt JSON önizlemesi ve endpoint kataloğu eklendi. |
| **Ebrar Yapıcı** | `%70` yedek kuralı çalışıyordu ancak `YEDEK-9051` vs `YEDEK-9050` yan yana vurgu kartları, aynı-saat ayrım uyarısı ve `0.6999/0.7000/0.7001/null` sınır tablosu eksikti. | **Bölüm 4 — Deneysel Yedek Kontenjan** içine yan yana aday karşılaştırma kartları, açık aynı-saat simülasyon uyarısı ve sınır davranışı detay tablosu eklendi. E2E A/B ve A/B/C Simülasyonu alt alan olarak korundu. |
| **Bedirhan Çetin** | Performans grafiği vardı ancak Accuracy/F1 büyük vurgu kartları ve `0.19` eşiğine bağlı / eşikten bağımsız metrik ayrımı yeterince belirgin değildi. | **Bölüm 5 — Model Performansı** içine büyük Accuracy/F1 hero kartları, kısa Türkçe açıklamalar ve açık eşik ayrımı kutusu eklendi; model sürümü uyarısı korundu. |
| **Ortak Navigasyon** | 7 teknik sekme 5 ekip üyesinin sunum sırasıyla eşleşmiyordu ve Sunum Modu yoktu. | 5 ana sunum sekmesi + her bölüm başında Sunan/Amaç/İşlem/Sonuç rehberi + kenar çubuğunda **Sunum Modu (5 Dakikalık Akış)** (`← Önceki Bölüm` / `Sonraki Bölüm →` + konuşmacı notu) eklendi. |

## 3. Her Ekip Üyesinin Kullanacağı Ekran ve Adımlar

1. **Atakan Mergen (`1. Veri & Eğitim (Atakan)`):** Kilitli rapor KPI'larını, randevu durum dağılımı grafiğini, `3.231 / 814 / 21` ayrımını ve `LogisticRegression (0.321824)` vs `RandomForest (0.311616)` seçim grafiğini gösterir.
2. **Zeynep Berra Ürün (`2. Risk Tahmini (Zeynep)`):** **Sentetik Vakaları Yükle** → vaka seç (`case-9021-yuksek-bonus`, `case-9001-dusuk`, `case-9030-bilinmiyor`) → **Tahmini Getir** ile gerçek API tahminini ve `null` davranışını gösterir.
3. **Duru Rençber (`3. API Entegrasyonu (Duru)`):** `/health` ve `/model/info` durumunu gösterip **Canlı HTTP İsteği Gönder** butonuna basarak mimari akış diyagramını, gerçek `HTTP 200` / `ms` ölçümünü ve istek/yanıt JSON önizlemesini kanıtlar.
4. **Ebrar Yapıcı (`4. Yedek Kontenjan (Ebrar)`):** **Yedek Senaryolarını Yükle** → `case-9021-yuksek-bonus` → **Yedek Kuralını Değerlendir** ile `YEDEK-9051` (`HASTA_CAKISMASI`) vs `YEDEK-9050` (`YEDEK_SIMULASYON`, `09:00–09:15`, insan onayı zorunlu) karşılaştırmasını gösterir.
5. **Bedirhan Çetin (`5. Performans (Bedirhan)`):** **Performans Raporunu Getir** ile Accuracy (`%77.15`), F1 (`%40.76`), `[[564, 111], [75, 64]]`, `0.19` eşik ayrımı ve sürüm uyarısını sunar.

## 4. Kullanılan API Endpoint'leri

- `GET /health`
- `GET /api/v1/model/info`
- `GET /api/v1/doctors/{doctor_id}/schedule?date=YYYY-MM-DD`
- `GET /api/v1/appointments/{appointment_id}/risk`
- `GET /api/v1/demo/cases` *(opt-in demo factory)*
- `GET /api/v1/demo/cases/{case_id}` *(opt-in demo factory)*
- `GET /api/v1/demo/e2e` *(opt-in demo factory)*
- `GET /api/v1/demo/model-performance` *(opt-in demo factory)*
- `POST /api/v1/simulations/compare`

## 5. Doğrulanan Sayısal Veriler

- **Veri ve Eğitim (`reports/veri_uretimi.json`, `reports/egitim.json`):**
  - Sentetik hasta: `1.000` · Toplam randevu: `5.696` (`3.936 + 691 + 888 + 181 = 5.696`) · Kullanılabilir: `4.066`
  - Dış ayrım: `3.231 + 814 + 21 = 4.066` · İç ayrım: `2.553 + 647 + 31 = 3.231`
  - İç doğrulama AP: `LogisticRegression = 0.321824` > `RandomForest = 0.311616` · Özellik sayısı: `14`
- **Seçilebilir Vakalar (`GET /api/v1/demo/cases`):**
  - `case-9001-dusuk`: `%24.04` (`dusuk`), `case-9002-cok-dusuk`: `%14.11` (`dusuk`), `case-9010-orta`: `%54.35` (`orta`), `case-9021-yuksek-bonus`: `%87.67` (`yuksek`), `case-9030-bilinmiyor`: `null` (`risk_unknown`).
- **%70 Yedek Kontenjan (`case-9021-yuksek-bonus`):**
  - `YEDEK-9051` reddedildi (`HASTA_CAKISMASI`), `YEDEK-9050` kabul edildi (`YEDEK_SIMULASYON`, `09:00–09:15`, `both_show=%10.94`, `joint_upper=%12.33`, `cost_difference=-7.57 puan`, `simulation_only=true`, `requires_human_approval=true`, `automatically_approved=false`).
- **Kilitli Model Performansı (`reports/degerlendirme/nihai_sonuc.json`, `n=814`):**
  - Accuracy: `%77.15`, F1: `%40.76`, Precision: `%36.57`, Recall: `%46.04`, ROC-AUC: `0.7009`, AP: `0.3385`, Brier: `0.1315`, Confusion Matrix: `[[564, 111], [75, 64]]`.
  - Rapor sürümü `0.1.0-b256ccce5fd0` vs. çalışan API sürümü `0.1.0-7c1e26a92974`.

## 6. Test ve Kalite Sonuçları

- `pytest tests/test_ui.py tests/test_demo_bonus.py tests/test_presentation_ui.py -v`: **20 passed** (`9` temel UI + `7` bonus/vaka/performans + `4` tüm ekip sunum & Sunum Modu testi).
- `ruff check src scripts tests ui`: **All checks passed!**
- `ruff format --check src scripts tests ui`: **65 files already formatted**.
- `compileall -q src scripts tests ui`: **0 hata**.
- **SHA-256 Bütünlük (değişmedi):**
  - `models/noshow.joblib`: `1BC489F1F004AEB17D5EC7F79C774E3ADEC18BEC57398A0F06C00507F3D71DC1`
  - `data/mhrs.db`: `C1AD07FD23364D720343203C9DF501AE8FD4A63483AB6122BDE77E204048B0AD`

## 7. Değiştirilen ve Oluşturulan Dosyalar

- `ui/training_summary.py` *(yeni)*
- `ui/presentation.py` *(yeni)*
- `ui/api_client.py` *(gerçek `elapsed_ms` ölçümü eklendi)*
- `ui/streamlit_app.py` *(5 ekip üyesi bölümü, Sunum Modu ve korunan alt görünümler)*
- `tests/test_presentation_ui.py` *(yeni)*
- `docs/STREAMLIT_DEMO.md` *(güncellendi)*
- `reports/STREAMLIT_FULL_DEMO_REVIEW.md` *(yeni)*

## 8. Bilinen Kısıtlamalar

1. Kilitli rapor model sürümü (`0.1.0-b256ccce5fd0`, Python 3.12) ile yerel çalışan model sürümü (`0.1.0-7c1e26a92974`, Python 3.14) farklıdır; arayüzde bu fark açık uyarı olarak gösterilir ve yeniden eğitim yapılmaz.
2. Tüm veriler sentetik/simülasyon amaçlıdır; gerçek MHRS bağlantısı, gerçek hasta verisi, randevu oluşturma veya otomatik onay yoktur.
3. Git commit veya push yapılmamıştır.
