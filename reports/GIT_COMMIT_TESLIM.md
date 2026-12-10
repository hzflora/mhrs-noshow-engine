# MHRS Modül 3 — Git Commit ve Push Teslim Raporu

> [!NOTE]
> **Tarihsel Mimari Notu:** Bu rapor önceki mimari aşamasını belgelemektedir; raporun yazıldığı tarihte Modül 2 ayrı yerel checkout olarak kullanılmıştır. Daha sonra gerçek Modül 2 kaynak kodu `integrations/module2/` altına dahil edilerek tek depo mimarisine geçilmiştir. Güncel kurulum için `README.md` ve `docs/DOCKER_KURULUM.md` dosyalarını esas alın.

- **Tarih:** 2026-12-10
- **Depo:** `https://github.com/hzflora/mhrs-noshow-engine.git`
- **Push Edilen Branch:** `main` (`origin/main`)
- **Remote Eşleşme (`git rev-list --left-right --count origin/main...HEAD`):** `0	0` (tam eşleşme)
- **Modül 2 Kardeş Deposu:** `../mhrs-ai-triyaj` @ `8d0241f` (temiz, commit/push yapılmadı)

---

## 1. Önceki Commit Geçmişi

| SHA | Mesaj |
|---|---|
| `1063390` | `file: Add first week presentation via upload` |
| `ad87253` | `fix(ci): preserve SQL and Swagger asset line endings` |
| `7d32562` | `feat: implement MHRS no-show prediction and scheduling engine` |

---

## 2. Oluşturulan ve Push Edilen Yeni Commit'ler

| Sıra | Commit SHA | Commit Mesajı | Geliştirme Aşaması |
|---|---|---|---|
| 1 | `549d412` | `feat(demo): add selectable synthetic cases and bonus workflows` | Seçilebilir sentetik demo vakaları, %70 yedek kontenjan bonusu ve kilitli performans özeti (`src/mhrs_noshow/demo/cases.py`, `src/mhrs_noshow/demo/app.py`, `tests/test_demo_bonus.py`, `reports/STREAMLIT_BONUS_DOGRULAMA.md`) |
| 2 | `f98711f` | `feat(ui): add guided five-part presentation dashboard` | Beş ekip üyesi için yönlendirmeli Streamlit sunum arayüzü, Sunum Modu, okunabilirlik/tema ve UI testleri (`.streamlit/config.toml`, `requirements-ui.txt`, `ui/{__init__,formatters,api_client,training_summary,presentation,streamlit_app}.py`, `tests/{test_ui,test_presentation_ui}.py`, `reports/STREAMLIT_FULL_DEMO_REVIEW.md`) |
| 3 | `9109474` | `feat(docker): containerize module 3 API and Streamlit` | Modül 3 API ve Streamlit için ortak sabitlenmiş `python:3.12.10-slim-bookworm` Docker altyapısı (`Dockerfile`, `.dockerignore`, `.gitignore`) |
| 4 | `409ea62` | `feat(integration): add isolated triage service and unified workflow` | İzole Modül 2 triyaj servisi Docker şablonları, `compose.yaml` ve birleşik Modül 2 + Modül 3 Streamlit akışı (`docker/module2/{Dockerfile,.dockerignore,requirements.lock}`, `compose.yaml`, `ui/{triyaj_client,e2e_flow}.py`, `tests/test_unified_e2e_ui.py`) |
| 5 | `1c17cce` | `feat(devops): add portable Docker bundle and verification tools` | Modül 2 tek seferlik DB/eğitim hazırlığı, PowerShell yönetim ve masaüstü-laptop taşınabilirlik araçları (`docker/module2/init_module2.py`, `scripts/{bootstrap_module2,docker_prepare,docker_up,docker_down,docker_status,docker_logs,docker_verify,export_portable_bundle,import_portable_bundle}.ps1`) |
| 6 | `0b8c16b` | `docs: document Docker deployment and cross-device setup` | Docker kurulum, mimari, taşınabilirlik, Streamlit demo dokümantasyonu ve doğrulama raporu (`README.md`, `docs/{STREAMLIT_DEMO,DOCKER_KURULUM,DOCKER_MIMARISI,DOCKER_TASINABILIRLIK}.md`, `reports/DOCKER_DOGRULAMA.md`) |

---

## 3. Çalıştırılan Testler ve Bilinen Başarısızlıklar

| Paket / Kontrol | Sonuç | Not |
|---|---|---|
| `pytest tests/test_demo_bonus.py -q -W error` (Commit 1) | **7 geçti, 0 başarısız** | — |
| `pytest tests/test_ui.py tests/test_presentation_ui.py -q -W error` (Commit 2) | **13 geçti, 0 başarısız** | — |
| `docker compose config --quiet` (Commit 3 & 4) | **Geçti (exit 0)** | — |
| `pytest tests/test_unified_e2e_ui.py -q -W error` (Commit 4) | **5 geçti, 0 başarısız** | — |
| `ruff check` + `compileall` (`docker/module2/init_module2.py`, Commit 5) | **0 hata** | — |
| Modül 3 tam `pytest` paketi | **224 geçti, 2 başarısız** | Önceden var olan `tests/test_demo_e2e.py::test_demo_http_cached_offline_and_original_risk` (OpenAPI 10 vs 7 yol) ve `test_exported_examples_obey_existing_contracts` — test kilitleri değiştirilmedi. |
| Modül 2 altyapı testleri (`unittest discover tests`) | **106 geçti, 0 başarısız** | — |
| Modül 2 triyaj testleri (`unittest discover tests_triyaj`) | **11 geçti, 1 başarısız** | Temiz checkout'ta `cikti/mhrs.db` bulunmadığından `test_mhrs_db_doktor_ve_hasta_entegrasyonu` başarısız (Docker çalışma zamanında `/app/cikti/mhrs.db` bağlanır). |

---

## 4. Commit Dışında Bırakılan Yerel Artifact'ler ve Çalışma Ağacı Durumu

### Git'e Eklenmeyen Büyük / Yerel Artifact'ler (`.gitignore` veya bilinçli dışlama)

- `.venv/`, `__pycache__/`, `.pytest_cache/`
- `data/mhrs.db` ve `models/noshow.joblib`
- `scripts/docker-data/` (Modül 2 ortak DB kopyası ve `triyaj_model.joblib`)
- `dist/mhrs-portable-bundle.zip`
- `reports/docker_verify_report.json` (makineye özel doğrulama çıktısı)
- Modül 2 kaynak kodu (`../mhrs-ai-triyaj` ayrı depoda tutuldu, Modül 3'e kopyalanmadı)

### Çalışma Ağacında Kalan Dosyalar

- `streamlit_app.py` (kök dizinde önceden bulunan takip edilmeyen kullanıcı dosyası — korundu)
- `reports/docker_verify_report.json` (yerel makine doğrulama çıktısı — commit edilmedi)
- `reports/GIT_COMMIT_TESLIM.md` (bu teslim raporu)
