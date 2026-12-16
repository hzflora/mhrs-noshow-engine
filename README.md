# MHRS Modül 3 — Akıllı Randevu Çizelgeleme ve No-Show Tahmin Motoru

Sentetik MHRS verisi üzerinde **No-Show (randevuya gelmeme) risk tahmini**, **çakışmasız randevu önerisi** ve **bağımsız senaryo simülasyonu** sunan Modül 3 servisi ile bu depoya dahil edilmiş **Modül 2 (AI Triyaj)** uygulamasının tek depo Docker kurulumu.

## 1. Projenin Amacı ve Kapsamı

Modül 3'ün temel görevleri şunlardır:

- Mevcut randevular için No-Show (gelmeme) risk tahmini üretmek.
- Doktor çalışma takvimini, mesai/mola aralıklarını ve boş slotları değerlendirmek.
- Çakışmasız, salt okunur taslak randevu önerileri oluşturmak.
- A/B/C bağımsız senaryo simülasyonları çalıştırmak.
- Diğer MHRS modülleriyle sürüm kontrollü HTTP API üzerinden entegre olmak.

### Önemli Kapsam ve Güvenlik Sınırları

- Sistem tamamen **sentetik veri** üzerinde çalışan bir eğitim, demo ve simülasyon projesidir.
- Gerçek MHRS sistemine bağlanmaz.
- Gerçek hasta kaydı, muayene kaydı veya randevu kaydı oluşturmaz; veritabanına randevu yazmaz.
- Otomatik randevu onayı veya otomatik overbooking onayı vermez.
- Üretilen tüm randevu önerileri **taslaktır** ve insan onayı gerektirir (`simulation_only=true`, `requires_human_approval=true`, `automatically_approved=false`).

## 2. Tek Depo Mimarisi

Proje artık tek bir Git deposundan çalışır:

- **GitHub Deposu:** `https://github.com/hzflora/mhrs-noshow-engine`
- **Modül 2 (AI Triyaj) Kaynak Kodu:** `integrations/module2/`
- **Modül 2 Kaynak Commit ve İzlenebilirlik Bilgisi:** [integrations/module2/UPSTREAM.md](integrations/module2/UPSTREAM.md)

Kullanıcıların Modül 2 deposunu ayrıca klonlaması, kardeş klasör oluşturması veya ayrı bir repo hazırlaması gerekmez.

```mermaid
flowchart LR
    U["Kullanıcı Tarayıcısı"] -->|"1. İlk giriş ve şikâyet analizi (127.0.0.1:8501)"| M2API["mhrs-module2-api<br/>Modül 2 AI Triyaj API + Web UI<br/>127.0.0.1:8501 & 8001"]
    M2API -->|"2. Randevu planlamaya devam et<br/>Tek kullanımlık handoff token (5 dk TTL)"| UI["streamlit-ui<br/>Modül 3 Streamlit Arayüzü<br/>127.0.0.1:8502"]
    U -->|"3. Randevu planlama ve demo (127.0.0.1:8502)"| UI

    UI -->|"GET /triyaj/handoff/{token}<br/>POST /triyaj/analiz"| M2API
    UI -->|"GET /health, /schedule-dates, /schedule<br/>POST /recommendations, /simulations/compare"| M3API["mhrs-module3-api<br/>Modül 3 FastAPI<br/>127.0.0.1:8000"]

    M3INIT["mhrs-module3-init<br/>(tek seferlik hazırlık)"] -->|"DB üret + doğrula + No-Show eğit"| V3[("mhrs-module3-data<br/>Ortak mhrs.db (v102)<br/>+ noshow.joblib")]
    V3 -.->|"salt okunur (ro)"| M3API
    V3 -.->|"mhrs.db salt okunur (ro)"| M2INIT["mhrs-module2-init<br/>(tek seferlik hazırlık)"]
    M2INIT -->|"DB doğrula + kopyala + Triyaj eğit"| V2[("mhrs-module2-data<br/>mhrs.db kopyası<br/>+ triyaj_model.joblib")]
    V2 -.->|"salt okunur (ro)"| M2API
```

## 3. Docker ile Kurulum (Önerilen Kurulum)

Yeni bir bilgisayarda sistemi ayağa kaldırmak için yalnızca şu üç komut yeterlidir:

```powershell
git clone https://github.com/hzflora/mhrs-noshow-engine.git
cd mhrs-noshow-engine
docker compose up -d --build
```

### Ön Koşullar

- Windows 10/11 x64
- Git
- Docker Desktop
- WSL2 altyapısı
- Docker Desktop Linux Engine çalışır durumda
- İlk build için internet erişimi

> **Önemli:** Normal Docker kurulumunda bilgisayara ayrıca **Python kurulumu**, **sanal ortam (`.venv`)**, **manuel veritabanı üretimi**, **manuel model eğitimi** veya **başka bir Git deposu klonlama** gerekmez.

### İlk Açılışta Neler Oluyor?

`compose.yaml` içindeki beş servis bağımlılık sırasıyla şu görevleri yürütür:

1. **`mhrs-module3-init`**
   - Sentetik SQLite veritabanını (`mhrs.db`) hazırlar.
   - Şema sürümünü (`PRAGMA user_version = 102`) ve veri bütünlüğünü (`integrity_check`, `foreign_key_check`) denetler.
   - `noshow.joblib` modelini gerekli olduğunda eğitir.
   - Çıktıları `mhrs-module3-data` kalıcı Docker volume'unda saklar.
2. **`mhrs-module2-init`**
   - Modül 3'ün hazırladığı ortak SQLite veritabanını salt okunur olarak doğrular.
   - Kendi kalıcı volume'una (`mhrs-module2-data`) kopyalar ve SHA-256 eşleşmesini kontrol eder.
   - Gerçek Modül 2 eğitim koduyla (`python -m triyaj.egit`) `triyaj_model.joblib` dosyasını gerekli olduğunda üretir.
   - Çıktıları `mhrs-module2-data` volume'unda saklar.
3. **`mhrs-module2-api`**
   - Modül 2'nin gerçek FastAPI uygulamasını ve web arayüzünü çalıştırır.
4. **`mhrs-module3-api`**
   - Modül 3 FastAPI uygulamasını (çevrimdışı Swagger ve demo uç noktalarıyla birlikte) çalıştırır.
5. **`streamlit-ui`**
   - Modül 3 kullanıcı ve sunum arayüzünü çalıştırır.

**Başlangıç Notları:**

- `mhrs-module3-init` ve `mhrs-module2-init` tek seferlik hazırlık container'larıdır; görevlerini başarıyla tamamladıktan sonra `Exited (0)` durumuna geçmeleri **normaldir**.
- İlk açılışta Docker image'ları oluşturulup sentetik veritabanı ve her iki makine öğrenmesi modeli eğitileceği için başlangıç süresi daha uzun olabilir.
- Sonraki başlatmalarda kalıcı volume'lardaki (`mhrs-module3-data`, `mhrs-module2-data`) geçerli veritabanı ve model dosyaları yeniden kullanılır; gereksiz yeniden eğitim yapılmaz.

## 4. Servis ve Port Tablosu

Tüm host portları güvenlik gereği yalnızca `127.0.0.1` arayüzüne bağlanır:

| Bileşen | Host adresi | Görevi |
|---|---|---|
| Modül 2 AI Triyaj Web UI | http://127.0.0.1:8501 | İlk giriş, şikâyet analizi |
| Modül 2 FastAPI | http://127.0.0.1:8001/docs | Triyaj API |
| Modül 3 Streamlit | http://127.0.0.1:8502 | No-Show ve randevu planlama arayüzü |
| Modül 3 FastAPI | http://127.0.0.1:8000/docs | No-Show, takvim ve çizelgeleme API |

- **Ana kullanıcı girişi** Modül 2 AI Triyaj Web UI (`http://127.0.0.1:8501`) ekranıdır.
- Modül 2'de şikâyet analizi tamamlandıktan sonra (acil olmayan durumlarda) **"Randevu planlamaya devam et"** akışıyla tek kullanımlık handoff token üzerinden Modül 3 (`http://127.0.0.1:8502`) arayüzüne geçilir.

## 5. Kurulum Sonrası Doğrulama ve Yönetim

Servislerin durumunu ve sağlık uç noktalarını doğrulamak için:

```powershell
docker compose ps -a

Invoke-WebRequest http://127.0.0.1:8501/
Invoke-WebRequest http://127.0.0.1:8502/_stcore/health
Invoke-WebRequest http://127.0.0.1:8000/health
Invoke-WebRequest http://127.0.0.1:8001/saglik
```

Beklenen sonuçlar:

- `docker compose ps -a` çıktısında `mhrs-module3-init` ve `mhrs-module2-init` servisleri `Exited (0)`, üç çalışma servisi (`mhrs-module2-api`, `mhrs-module3-api`, `streamlit-ui`) ise `Up (healthy)` olmalıdır.
- Yukarıdaki dört `Invoke-WebRequest` çağrısının tamamı **HTTP `200`** (`StatusCode : 200`) döndürmelidir.

### Günlük Yönetim Komutları

```powershell
docker compose logs --tail=100
docker compose logs mhrs-module3-init
docker compose logs mhrs-module2-init
docker compose down
docker compose up -d
```

> **Önemli Veri Koruma Uyarısı:**
> - `docker compose down` kalıcı Docker volume'larını (`mhrs-module3-data`, `mhrs-module2-data`) **korur**.
> - `docker compose down -v` kalıcı volume'ları **siler**.
> - `down -v` çalıştırıldığında ortak SQLite veritabanı ve her iki model bir sonraki başlangıçta sıfırdan yeniden hazırlanır ve eğitilir. Kalıcı veriyi gerçekten sıfırlamak istemiyorsanız `-v` seçeneğini kullanmayın.

## 6. Modül Ekipleri İçin Entegrasyon Rehberi

Bu bölüm, MHRS projesindeki diğer modül ekiplerinin sorumluluk sınırlarını ve Modül 3 ile entegrasyon noktalarını özetler.

### Modül 1 — Sentetik Veri ve Şema

- Modül 3, ortak sentetik SQLite veritabanını salt okunur olarak kullanır.
- Şema sürümü `102` (`PRAGMA user_version = 102`) ve sentetik veri anı `2026-11-06 09:00:00 +03:00` (`Europe/Istanbul`) olarak sabittir.
- Doktor, branş ve çalışma takvimi kapsamı tamamen üretilmiş veriye bağlıdır.
- Modül 3, veritabanında bulunmayan doktor takvimlerini uydurmaz ve takvime sahte kayıt eklemez.
- Bir branşta ileri tarihli `bookable=True` takvim günü yoksa bu branş için uygun randevu önerisi üretilmez.
- Örneğin KBB branşında görülen ileri tarihli takvim kapsamı eksikliği, veri üretimi tarafındaki sentetik takvim kapsamıyla ilgili bir sınırlamadır. Modül 3 bu eksikliği gizlemez; veri kapsamı genişletilecekse ilgili veri üretim ekibiyle (Modül 1) birlikte değerlendirilmelidir.

### Modül 2 — AI Triyaj

- Gerçek Modül 2 kaynak kodu `integrations/module2/` altındadır ([UPSTREAM.md](integrations/module2/UPSTREAM.md)).
- Şikâyet analizi, aciliyet değerlendirmesi ve branş/doktor yönlendirmesi Modül 2 tarafından sağlanır.
- Modül 3, Modül 2'nin önerdiği doktor ve branş referanslarını (`doktor_id`, `brans_id`) kullanarak gerçek takvim uygunluğunu denetler.
- `guven_skoru`, Modül 2'nin triyaj/sınıflandırma güven skorudur; **kesinlikle No-Show olasılığı değildir** ve iki değer birbirinin yerine kullanılmaz.
- `ACIL` (`acil_mi=true`) triyaj sonucunda randevu planlama akışı güvenlik gereği durdurulur.
- Handoff token (`POST /triyaj/handoff` → `GET /triyaj/handoff/{token}`) tek kullanımlık ve **5 dakika TTL**'lidir; orijinal şikâyet metni URL'ye yazılmadan aktarılır.

### Modül 3 — No-Show Tahmini ve Çizelgeleme

- Mevcut randevunun No-Show risk tahmini, randevu başlangıcından **24 saat önceki** özellik kesim kuralına bağlıdır.
- Yeni taslak randevular veritabanına henüz kayıtlı olmadığından risk tahmini `null` (`status="risk_unknown"`) olabilir.
- `null` sonucu; sıfır risk (`0.0`), düşük risk veya boş slotun uygunsuz olduğu anlamına gelmez.
- Takvim uygunluğu ile No-Show risk tahmini birbirinden bağımsızdır.
- Tüm randevu önerileri `simulation_only=true`, `requires_human_approval=true`, `automatically_approved=false` güvenlik sınırları içindedir.

### Modül 5 ve Modül 6 Entegrasyonları

Diğer servislerin Modül 3 HTTP API'sini tüketirken başvurması gereken temel belgeler:

- [Diğer Modüller İçin Entegrasyon Rehberi](docs/ENTEGRASYON_REHBERI.md)
- [HTTP API Sözleşmesi](docs/API_SOZLESMESI.md)
- Makine tarafından okunabilir OpenAPI şemaları ve gerçek örnekler: `integration/openapi.json`, `integration/openapi-demo.json`, `integration/examples/`

Bu belgelerde aşağıdaki tüm entegrasyon ayrıntıları tanımlıdır:

- **API Base URL:** Yerel host üzerinde `http://127.0.0.1:8000` (Docker iç ağında `http://mhrs-module3-api:8000`).
- **JSON sözleşmeleri:** İstek/yanıt şemaları, zorunlu alanlar ve ek alan reddi (`422`).
- **ID eşleşmeleri:** Ortak SQLite şemasına (`user_version=102`) dayalı `patient_id`, `doctor_id`, `branch_id` ve `appointment_id` referansları.
- **Tarih/saat ve timezone:** `Europe/Istanbul`; HTTP isteklerinde açık UTC ofseti (`+03:00` veya `Z`) zorunludur, ofsetsiz zamanlar `422` döner ve `decision_time` sabit veri anıyla (`2026-11-06T09:00:00+03:00`) eşleşmelidir (`409`).
- **`null` / risk semantiği:** `status="risk_unknown"` durumunda `probability=null` ve `risk_level=null` döner; `0.0` geçerli bilinen risktir.
- **Hata kodları:** `400`, `404`, `409`, `422`, `503` anlamları ve beklenen tüketici davranışı.
- **Batch öneri sırası:** `candidates` listesindeki Modül 5 öncelik sırası korunur; çakışmasız normal taslaklar üretilir.
- **Simülasyon metrikleri ve birimleri:** `independent-day-v1` bağımsız fixture'ı üzerinde A/B/C strateji karşılaştırması, Monte Carlo istatistikleri ve ölçü birimleri.

## 7. API Endpoint Özeti

Modül 3 FastAPI çekirdek uç noktaları:

| Method | Endpoint | Açıklama |
|---|---|---|
| GET | `/health` | API sağlık ve veri/model durumu |
| GET | `/api/v1/model/info` | Model bilgileri |
| GET | `/api/v1/appointments/{appointment_id}/risk` | Mevcut randevu risk tahmini |
| GET | `/api/v1/doctors/{doctor_id}/schedule-dates` | Doktorun gerçek planlı uygun günleri |
| GET | `/api/v1/doctors/{doctor_id}/schedule?date=YYYY-MM-DD` | Günlük doktor takvimi |
| POST | `/api/v1/scheduling/recommendations` | Taslak randevu önerileri |
| POST | `/api/v1/simulations/compare` | A/B/C senaryo karşılaştırması |

Ayrıntılı istek/yanıt gövdeleri, doğrulama kuralları, hata yanıtları ve örnek JSON çıktıları için [API Sözleşmesi](docs/API_SOZLESMESI.md) ve `integration/examples/` dizinine bakın.

> **Not:** Docker Compose içindeki `mhrs-module3-api` servisi `mhrs_noshow.demo.app:create_demo_app` ile başlar; yukarıdaki tüm çekirdek uç noktaları aynen korurken çevrimdışı `/docs` ve sunum amaçlı `/api/v1/demo/...` uç noktalarını da sunar.

## 8. Yerel Geliştirme ve Test Ortamı (Docker Olmadan)

Normal kullanım ve demo için Docker kurulumu yeterlidir. Kod geliştirme, linting veya tam `pytest` paketi çalıştırmak isteyen geliştiriciler Windows üzerinde Python **3.12** (CI hedefi: `3.12.10`) ile yerel sanal ortam kurabilir.

Çekirdek bağımlılıklar (`requirements-lock.txt`) ile Streamlit UI bağımlılıkları (`requirements-ui.txt`) bilinçli olarak ayrı tutulur. Tam test kümesi (Streamlit UI testleri dahil) için **iki dosyanın birlikte kurulması** gerekir:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.\.venv\Scripts\python.exe -m pip install -r requirements-ui.txt
.\.venv\Scripts\python.exe -m pip install --no-deps -e .
```

Temiz yerel ortamda veri, model, demo ve doğrulama adımları (mevcut raporları ezmeden `tmp/release/` altına yazar):

```powershell
.\.venv\Scripts\python.exe scripts/bootstrap.py --report tmp/release/bootstrap.json
.\.venv\Scripts\python.exe scripts/train.py --report tmp/release/training.json
.\.venv\Scripts\python.exe scripts/demo_e2e.py --output tmp/release/demo
.\.venv\Scripts\python.exe -m pytest -q -W error
.\.venv\Scripts\python.exe -m ruff check src scripts tests
.\.venv\Scripts\python.exe -m ruff format --check src scripts tests
.\.venv\Scripts\python.exe -m pip check
```

## 9. Statik Sunum Prova Web Sitesi (GitHub Pages)

Beş ekip üyesinin Docker kurmadan veya arka uç servislerini çalıştırmadan kendi sunum bölümlerini prova edebilmesi için `presentation/` altında tamamen statik bir sunum rehberi sitesi bulunur.

- **Ne yapar / Ne yapmaz:** `ui/presentation.py` içindeki kanonik `PRESENTATION_SECTIONS` kaynağından üretilen bu site, her sunucu için ekran yönlendirmesi, işlem sırası, beklenen çıktı, önemli değerler, konuşmacı notları, kontrol listesi ve teknik uyarıları sunar. **Tamamen statiktir;** canlı MHRS uygulaması değildir, FastAPI/Streamlit/Docker çalıştırmaz ve gerçek API isteği göndermez.
- **Yayın Adresi (GitHub Pages):** `https://hzflora.github.io/mhrs-noshow-engine/`
- **Otomatik Yayın Akışı:** [deploy-pages.yml](.github/workflows/deploy-pages.yml) iş akışı, ilgili sunum dosyaları `main` dalına gönderildiğinde veya Actions sekmesinden manuel `workflow_dispatch` ile tetiklendiğinde `python scripts/build_presentation_site.py` komutunu çalıştırıp `presentation/` çıktısını resmi GitHub Pages adımlarıyla yayınlar.
- **İçerik Güncelleme:** Konuşmacı metinleri, başlıklar veya vurgular değiştirildiğinde tek doğruluk kaynağı olan [ui/presentation.py](ui/presentation.py) güncellenir ve ardından aşağıdaki komutla statik JSON ile HTML sayfaları yeniden üretilir:

```powershell
python scripts/build_presentation_site.py
```

## 10. Dokümantasyon ve Raporlar

Ayrıntılı teknik analizler, deney metrikleri ve entegrasyon rehberleri ilgili dosyalarda tutulur:

- **Proje ve Gereksinimler**
  - [Gereksinim analizi](docs/GEREKSINIMLER.md)
  - [Modül 2 kaynak ve commit kaydı](integrations/module2/UPSTREAM.md)
- **Model ve Deney Sonuçları**
  - [Model değerlendirme](reports/MODEL_DEGERLENDIRME.md)
  - [Eğitim sonuçları](reports/SONUCLAR.md) ve [JSON eğitim raporu](reports/egitim.json)
- **API ve Entegrasyon**
  - [API sözleşmesi](docs/API_SOZLESMESI.md)
  - [Diğer modüller için entegrasyon rehberi](docs/ENTEGRASYON_REHBERI.md)
- **Kurulum, Mimari ve Sunum**
  - [Docker kurulum rehberi](docs/DOCKER_KURULUM.md)
  - [Docker mimarisi](docs/DOCKER_MIMARISI.md)
  - [Canlı demo rehberi](docs/DEMO_REHBERI.md)
  - [Streamlit sunum rehberi](docs/STREAMLIT_DEMO.md)
- **Teslim ve Kalite**
  - [Teslim kontrol listesi](docs/TESLIM_KONTROL_LISTESI.md)
