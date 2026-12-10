# MHRS Modül 2: Akıllı Semptom Analizi ve Poliklinik Yönlendirme (AI Triyaj)

1. Grubun (`mhrs-veri`) ortak SQLite şeması (`v_triyaj_veri`, `branslar`, `hastalar`, `doktorlar`, `hastaneler`) üzerine inşa edilmiş, mevcut altyapıya dokunmadan çalışan temiz Python triyaj modülü.

## Mimari

- `triyaj/semalar.py` — Çıktı ve domain veri modelleri (`TriyajSonucu`, `BransBilgisi`, `BransOnerisi`, `DoktorOnerisi`)
- `triyaj/veri.py` — `cikti/mhrs.db` (yoksa `cikti/ornek_gorunum/v_triyaj_veri.csv`) okuma, `kalip_no` bazlı `GroupShuffleSplit` ve doktor/hasta sorguları
- `triyaj/kurallar.py` — Türkçe normalizasyon, bağlamsal **Acil Durum Güvenlik Kalkanı** (`ACIL_UYARI_MESAJI`) ve `branslar` yaş/cinsiyet kısıt filtresi
- `triyaj/model.py` — Değiştirilebilir `TemelTriyajModeli` arayüzü ve kelime + karakter n-gram tabanlı `SklearnTriyajModeli`
- `triyaj/servis.py` — Kural + AI model + DB entegrasyonunu birleştiren `TriyajServisi.analiz_et(...)`
- `triyaj/egit.py` — `kalip_no` sızıntısız değerlendirme, 5-katlı `GroupKFold` raporu ve üretim modeli kaydı
- `triyaj/api.py` — Diğer modüller (Chatbot, Yedek Liste, Dashboard) için FastAPI REST servisi
- `triyaj/arayuz.py` — Dijital Danışma (Müracaat) Streamlit web arayüzü

## Kurulum ve Kullanım

```powershell
# 1. Sanal ortam ve bağımlılıklar
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements-triyaj.txt

# 2. Sentetik veritabanını oluşturma (Modül 1)
.\.venv\Scripts\python.exe uretici/uret.py --hasta 500 --ay 6 --tohum 42 --cikti cikti/csv
.\.venv\Scripts\python.exe schema/kurulum.py --csv cikti/csv --db cikti/mhrs.db

# 3. Triyaj modelini eğitme ve kalip_no bazlı değerlendirme
.\.venv\Scripts\python.exe -m triyaj.egit

# 4. Testleri çalıştırma
.\.venv\Scripts\python.exe -m unittest discover tests_triyaj -v

# 5. REST API başlatma (Swagger: http://127.0.0.1:8000/docs)
.\.venv\Scripts\uvicorn.exe triyaj.api:app --reload --port 8000

# 6. Dijital Danışma arayüzünü başlatma
.\.venv\Scripts\streamlit.exe run triyaj/arayuz.py
```
