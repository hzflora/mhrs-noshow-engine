# MHRS Modül 3 + Modül 2 — Docker ve Entegrasyon Doğrulama Raporu

> [!NOTE]
> **Tarihsel Mimari Notu:** Bu rapor önceki mimari aşamasını belgelemektedir; raporun yazıldığı tarihte Modül 2 ayrı yerel checkout olarak kullanılmıştır. Daha sonra gerçek Modül 2 kaynak kodu `integrations/module2/` altına dahil edilerek tek depo mimarisine geçilmiştir. Güncel kurulum için `README.md` ve `docs/DOCKER_KURULUM.md` dosyalarını esas alın.

- **Tarih:** 2026-12-10
- **Çalışma Dizini (Modül 3):** `<proje-koku>/mhrs-noshow-engine`
- **Kardeş Dizin (Modül 2):** `../mhrs-ai-triyaj` @ `8d0241fd79eaa98ee9f5e7cfd4562ae4a8bda6a7`
- **Yerel Python Ortamı (`.venv`):** Python `3.14.0rc3`, `scikit-learn==1.9.1`, `streamlit==1.68.0`
- **Hedef Container Ortamı:** `python:3.12.10-slim-bookworm` (`linux/amd64`, `TZ=Europe/Istanbul`)

---

## 1. Bütünlük Kontrolü (İşlem Öncesi vs. İşlem Sonrası SHA-256)

| Dosya | Başlangıç SHA-256 | Sonuç SHA-256 | Durum |
|---|---|---|---|
| `models/noshow.joblib` | `1BC489F1F004AEB17D5EC7F79C774E3ADEC18BEC57398A0F06C00507F3D71DC1` | `1BC489F1F004AEB17D5EC7F79C774E3ADEC18BEC57398A0F06C00507F3D71DC1` | DEĞİŞMEDİ |
| `data/mhrs.db` | `C1AD07FD23364D720343203C9DF501AE8FD4A63483AB6122BDE77E204048B0AD` | `C1AD07FD23364D720343203C9DF501AE8FD4A63483AB6122BDE77E204048B0AD` | DEĞİŞMEDİ |
| `config/risk.toml` | `122F3C4DB0D89FA67D34484135E5F84F0D150564E58EA27A120A24FA127DF540` | `122F3C4DB0D89FA67D34484135E5F84F0D150564E58EA27A120A24FA127DF540` | DEĞİŞMEDİ |
| `config/scheduling.toml` | `7321ABECD3E5735C4681E2C63E5C6142181244204B99E81F0CED90B9D4B4E404` | `7321ABECD3E5735C4681E2C63E5C6142181244204B99E81F0CED90B9D4B4E404` | DEĞİŞMEDİ |
| `reports/egitim.json` | `2DB63555BC8530750799D4F976935254BB4B2DD8A9C7548D6B85D3D5F4D494D0` | `2DB63555BC8530750799D4F976935254BB4B2DD8A9C7548D6B85D3D5F4D494D0` | DEĞİŞMEDİ |
| `reports/degerlendirme/nihai_sonuc.json` | `6A04C5EBFDE005FCF628C92E63941505158E08C12E26FEDEDA24BE9A6CD83FFE` | `6A04C5EBFDE005FCF628C92E63941505158E08C12E26FEDEDA24BE9A6CD83FFE` | DEĞİŞMEDİ |

### Yeni Üretilen Modül 2 Hazırlık Artifact'leri (`scripts/docker-data/module2/cikti/`)

- `mhrs.db` SHA-256: `C1AD07FD23364D720343203C9DF501AE8FD4A63483AB6122BDE77E204048B0AD` (**Kaynak `data/mhrs.db` ile birebir aynı**)
- SQLite kontrolü: `PRAGMA integrity_check = ok`, `PRAGMA user_version = 102`
- `triyaj_model.joblib` SHA-256: `396588EF1132E0AB1CA02B08BF5BFA3C42B2443648BD8DED56B569204B06A14D`
- Idempotency testi (`docker/module2/init_module2.py` 2. çalıştırma): DB kopyalama ve model eğitimi atlandı (`Ortak DB kopyası güncel` + `Geçerli Modül 2 modeli ve manifest bulundu; yeniden eğitim atlandı`).

---

## 2. Otomatik Test ve Kalite Sonuçları

### Modül 3

| Kontrol | Komut | Sonuç |
|---|---|---|
| Hedefli UI + Demo Bonus + Birleşik E2E Testleri | `pytest tests/test_ui.py tests/test_demo_bonus.py tests/test_presentation_ui.py tests/test_unified_e2e_ui.py -q -W error` | **25 geçti, 0 başarısız** (12.78s) |
| Tam Modül 3 Test Paketi | `pytest -q` (`NO_PROXY=127.0.0.1,localhost`) | **224 geçti, 2 başarısız** (53.99s) |
| Ruff Lint | `ruff check src scripts tests ui docker/module2/init_module2.py` | **0 hata** (`All checks passed!`) |
| Ruff Format | `ruff format --check src scripts tests ui docker/module2/init_module2.py` | **69 dosya formatlı** |
| Bytecode Derleme | `python -m compileall -q src scripts tests ui docker/module2/init_module2.py` | **Başarılı (exit 0)** |
| Bağımlılık Tutarlılığı | `pip check` | `No broken requirements found.` |

> **Tam test paketindeki 2 önceden var olan başarısızlık (`tests/test_demo_e2e.py`):**
> 1. `test_demo_http_cached_offline_and_original_risk`: Önceki canlı demo görevinde `create_demo_app` içine eklenen 3 demo endpoint'i (`/api/v1/demo/cases`, `/api/v1/demo/cases/{case_id}`, `/api/v1/demo/model-performance`) nedeniyle OpenAPI yol sayısı 7 yerine 10 olmuştur.
> 2. `test_exported_examples_obey_existing_contracts`: `integration/examples/e2e.response.json` dosyası eski örnek snapshot'ına karşı kıyaslanmaktadır.
> Test kilitleri koruma kuralı gereği bu iki çekirdek teste dokunulmamış ve sonuçlar gizlenmemiştir.

### Modül 2 (`../mhrs-ai-triyaj` @ `8d0241fd79eaa98ee9f5e7cfd4562ae4a8bda6a7`)

| Test Paketi | Komut | Sonuç |
|---|---|---|
| Altyapı Testleri | `python -m unittest discover tests -q` | **106 geçti, 0 başarısız** (36.82s) |
| Triyaj Testleri | `python -m unittest discover tests_triyaj -v` | **11 geçti, 1 başarısız** (20.21s) |

> **Modül 2 başarısız test açıklaması:** `test_mhrs_db_doktor_ve_hasta_entegrasyonu`, temiz Modül 2 checkout'unda `cikti/mhrs.db` dosyası henüz bulunmadığı için `len(sonuc.uygun_doktorlar) == 0` sonucuyla başarısız olmuştur. Docker Compose çalışma zamanında `scripts/docker-data/module2/cikti/mhrs.db` dosyası `/app/cikti/mhrs.db` konumuna salt okunur bağlandığından bu bağımlılık otomatik karşılanır.

---

## 3. Docker ve Gerçek HTTP Doğrulama Sonuçları

### Docker Compose Şema ve Script Doğrulamaları

- `docker compose config --quiet` → **Başarılı (exit 0)**
- `.\scripts\bootstrap_module2.ps1 -StageDockerFiles` → **Başarılı (exit 0)**; Modül 2 temiz checkout doğrulandı, Docker yardımcı dosyaları `.git/info/exclude` içine eklendi.
- `.\scripts\export_portable_bundle.ps1 -SkipDockerImages` → **Başarılı**; `dist\mhrs-portable-bundle.zip` oluşturuldu (SHA-256: `536FC096B829CB0408CAAEC1061374006F4A1EAB3A4F7EF5C2B8555B65FB98A6`).
- `.\scripts\docker_verify.ps1` → **Başarılı (exit 0)**; tablo ve `reports/docker_verify_report.json` üretildi.

### Docker Engine Durumu (Önemli Kısıtlama)

Bu bilgisayarda Docker Desktop `29.1.3` ve Docker Compose `v2.40.3-desktop.1` CLI kurulu olmakla birlikte **Docker Desktop Linux Engine daemon'u kapalıdır** (`open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified`).

Bu nedenle aşağıdaki canlı container adımları bu oturumda **çalıştırılamamıştır**:

- `docker compose build`
- `docker compose up -d` ve `docker compose ps`
- Container içi `python:3.12.10` / `scikit-learn` runtime smoke testi
- Container restart idempotency testi
- Docker image `.tar` dışa aktarma (`docker save`)

### Yerel Gerçek HTTP Entegrasyon Testleri (FastAPI Doğrudan Çalıştırma)

Docker daemon kapalı olduğundan, Modül 2 (`triyaj.api:app`, port `18001`) ve Modül 3 (`mhrs_noshow.demo.app:create_demo_app`, port `18000`) servisleri yerel `.venv` üzerinden geçici olarak başlatılıp `ui/triyaj_client.py` ve `ui/api_client.py` ile gerçek HTTP çağrıları yapılmıştır:

- `GET /saglik` (Modül 2) → **HTTP 200** (`{"durum": "ok", "modul": "ai-triyaj", "surum": "1.0.0"}`)
- `GET /health` (Modül 3) → **HTTP 200** (`status=ok`, `data_snapshot_time=2026-11-06T09:00:00+03:00`)
- `GET /api/v1/model/info` (Modül 3) → **HTTP 200** (`model_version=0.1.0-7c1e26a92974`)
- `POST /triyaj/analiz` (normal şikâyet, `hasta_id=556`) → **HTTP 200** (`acil_mi=False`, `aciliyet=ONCELIKLI`, `onerilen_brans=Kardiyoloji (brans_id=2)`, `guven_skoru=0.9897`)
- `POST /triyaj/analiz` (acil şikâyet) → **HTTP 200** (`acil_mi=True`, `aciliyet=ACIL`)
- `GET /api/v1/doctors/15/schedule?date=2026-11-09` (Modül 3) → **HTTP 200** (geçerli `ScheduleResponse`)
- `POST /api/v1/scheduling/recommendations` (branş uyuşmazlığı testi: doktor 15 + branş 2) → **HTTP 409** (`Doktor ve istenen branş uyuşmuyor.`) — doğrulama kuralı doğru çalıştı.
- Birleşik Streamlit akışı (`tests/test_unified_e2e_ui.py`) → Normal akış, ACIL güvenlik kapısı (Modül 3'e sıfır istek), `guven_skoru` / No-Show ayrımı ve `requires_human_approval=True` / `automatically_approved=False` bayrakları AppTest ile doğrulandı.

---

## 4. Sonraki Adım (Docker Desktop Açıldığında)

Docker Desktop başlatıldığında şu üç komutla canlı container doğrulaması tamamlanabilir:

```powershell
.\scripts\docker_prepare.ps1
.\scripts\docker_up.ps1
.\scripts\docker_verify.ps1
```
