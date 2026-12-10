# MHRS Akıllı Otomasyon — Modül 3 Tüm Ekip Canlı Sunum Rehberi

Bu belge, **MHRS Modül 3 — Akıllı Randevu Çizelgeleme ve No-Show Tahmin Modeli**
için geliştirilen 5 bölümlü, tüm ekip üyelerine uygun Streamlit canlı demo
arayüzünün kurulumunu, başlatılmasını ve 5 dakikalık sunum akışını açıklar.

## İsteğe Bağlı Kurulum

Çekirdek kilit dosyası (`requirements-lock.txt`) değiştirilmeden:

```powershell
Set-Location <proje-koku>\mhrs-noshow-engine
.\.venv\Scripts\python.exe -m pip install -r requirements-ui.txt
```

## Başlatma Komutları (İki Ayrı Terminal, Yalnız Localhost)

```powershell
# Terminal 1 — FastAPI Bağımsız Demo Servisi
Set-Location <proje-koku>\mhrs-noshow-engine
.\.venv\Scripts\python.exe -m uvicorn mhrs_noshow.demo.app:create_demo_app --factory --host 127.0.0.1 --port 8000 --workers 1

# Terminal 2 — Streamlit Canlı Sunum Arayüzü
Set-Location <proje-koku>\mhrs-noshow-engine
.\.venv\Scripts\python.exe -m streamlit run ui/streamlit_app.py --server.address 127.0.0.1 --server.port 8501
```

Tarayıcıda `http://127.0.0.1:8501` adresini açın. Farklı bir API adresi için
`MHRS_API_BASE_URL` ortam değişkeni desteklenir (varsayılan:
`http://127.0.0.1:8000`).

## 5 Dakikalık Sunum Modu ve Ekip Akışı

Sol menüdeki **Sunum Modu (5 Dakikalık Akış)** anahtarı açıldığında beş ana
bölüm **← Önceki Bölüm** / **Sonraki Bölüm →** butonları ve konuşmacı notları
ile sırayla gezilebilir. Normal modda beş sekmenin tamamı aynı anda üst çubukta
erişilebilirdir.

1. **Bölüm 1 — Veri Seti ve Model Eğitimi (Atakan Mergen)**
   - KPI kartları: `1.000` sentetik hasta, `5.696` toplam randevu, `4.066`
     kullanılabilir kayıt.
   - Randevu durumu dağılımı grafiği: `GELDI 3.936`, `IPTAL 888`, `GELMEDI 691`,
     `BEKLIYOR 181` (adet ve yüzde).
   - Zaman bazlı ayrım: Eğitim `3.231`, Test `814`, Gap `21` (detayda iç
     doğrulama: `2.553 / 647 / 31`).
   - Model karşılaştırması: `LogisticRegression AP = 0.321824` >
     `RandomForestClassifier AP = 0.311616`; `14` özellik. Yeniden eğitim
     butonu yoktur.
   - Ek açılır alan: Sentetik SQLite Doktor Takvimi (Dr. `#15`, `2026-11-09`).

2. **Bölüm 2 — Hasta Risk Tahmini (Zeynep Berra Ürün)**
   - **Sentetik Vakaları Yükle** ardından 5 vaka seçilebilir:
     `case-9001-dusuk`, `case-9002-cok-dusuk`, `case-9010-orta`,
     `case-9021-yuksek-bonus` (`%87.67` / `yuksek`), `case-9030-bilinmiyor`
     (`null` — asla `%0` gösterilmez).
   - API'den gelen risk etiketi yeniden hesaplanmaz.
   - Ek açılır alanlar: Kaynak SQLite Bilinmeyen Risk (`#5512`) ve Klasik E2E
     (`#9001`).

3. **Bölüm 3 — Streamlit / FastAPI Entegrasyonu (Duru Rençber)**
   - Canlı `/health`, `/api/v1/model/info` ve kullanılan demo uç noktaları.
   - **Canlı HTTP İsteği Gönder** ile `Streamlit → api_client.py → HTTP GET →
     FastAPI → Model/Prediction → HTTP JSON Yanıtı → Streamlit` diyagramı,
     gerçekten ölçülen HTTP durum kodu ve yanıt süresi (`ms`) ile istek/yanıt
     JSON önizlemesi.

4. **Bölüm 4 — Deneysel Yedek Kontenjan (Ebrar Yapıcı)**
   - `case-9021-yuksek-bonus` (`%87.67 > %70`, kesin koşul `probability > 0.70`).
   - Yan yana aday karşılaştırması: `YEDEK-9051` (`HASTA_CAKISMASI` ile
     reddedildi) vs. `YEDEK-9050` (`09:00–09:15`, `YEDEK_SIMULASYON`,
     `simulation_only=true`, `requires_human_approval=true`,
     `automatically_approved=false`).
   - Sınır davranışı detayı (`0.6999`, `0.7000`, `0.7001`, `null`).
   - Ek açılır alanlar: Bağımsız E2E Strateji A vs B Çizelgeleme ve A/B/C
     Monte Carlo Simülasyonu.

5. **Bölüm 5 — Model Performansı (Bedirhan Çetin)**
   - **Performans Raporunu Getir** ile kilitli test (`n = 814`) sonuçları:
     Accuracy `%77.15`, F1-Score `%40.76`, Precision `%36.57`, Recall `%46.04`,
     ROC-AUC `0.7009`, Average Precision `0.3385`, Brier Score `0.1315`,
     Confusion Matrix `[[564, 111], [75, 64]]`.
   - Açık eşik ayrımı: Accuracy/F1/Precision/Recall/CM `0.19` eşiğinde;
     ROC-AUC/AP/Brier eşikten bağımsızdır. `0.19` operasyonel/klinik karar
     eşiği değildir.
   - Model sürümü karşılaştırması: Kilitli rapor `0.1.0-b256ccce5fd0` vs.
     çalışan API `0.1.0-7c1e26a92974`.
