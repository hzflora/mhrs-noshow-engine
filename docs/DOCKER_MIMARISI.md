# MHRS Modül 3 + Modül 2 — Docker ve Entegrasyon Mimarisi

Bu belge, Modül 2 ve Modül 3 servislerinin izole container'larda nasıl çalıştığını, ortak SQLite veritabanının nasıl paylaşıldığını, Modül 2 modelinin ne zaman eğitildiğini ve birleşik Streamlit uçtan uca akışının sınırlarını açıklar.

---

## 1. Servis Topolojisi

```mermaid
flowchart LR
    U["Kullanıcı Tarayıcısı<br/>Ana Giriş: 127.0.0.1:8501 (Modül 2)<br/>Randevu Planlama: 127.0.0.1:8502 (Modül 3)"] --> M2["mhrs-module2-api<br/>127.0.0.1:8501 + 8001<br/>triyaj.api:app"]
    U --> UI["streamlit-ui<br/>127.0.0.1:8502 -> :8501<br/>Python 3.12.10 · Streamlit"]
    UI -->|"HTTP (Docker DNS)<br/>GET /triyaj/handoff/{token}<br/>POST /triyaj/analiz"| M2
    UI -->|"HTTP (Docker DNS)<br/>GET /health, /schedule-dates, /schedule<br/>POST /recommendations"| M3["mhrs-module3-api<br/>127.0.0.1:8000<br/>create_demo_app"]
    INIT["mhrs-module2-init<br/>(tek seferlik)"] -->|"DOĞRULA + KOPYALA + EĞİT"| M2DATA["scripts/docker-data/module2/cikti/<br/>mhrs.db + triyaj_model.joblib<br/>+ module2_manifest.json"]
    SRCDB["./data/mhrs.db<br/>(salt okunur)"] -.->|"ro mount"| INIT
    SRCDB -.->|"ro mount"| M3
    M3MOD["./models/noshow.joblib<br/>(salt okunur)"] -.->|"ro mount"| M3
    M2DATA -.->|"ro mount (/app/cikti)"| M2
```

### Neden Ayrı Container'lar?

- **Bağımlılık izolasyonu:** Modül 2 (`mhrs-ai-triyaj`) ve Modül 3 (`mhrs-noshow-engine`) farklı paket sürümleri gerektirebilir. Modül 2 kodları ve bağımlılıkları Modül 3 Python ortamına karışmaz.
- **Tek image, çift rol (Modül 3):** `mhrs-module3-noshow:local` image'ı hem `mhrs-module3-api` hem `streamlit-ui` servisleri tarafından farklı komutlarla çalıştırılır.
- **Salt okunur çalışma:** Her iki API servisi de veritabanı ve model dosyalarını `:ro` (salt okunur) volume olarak bağlar; hiçbir runtime isteği SQLite veritabanına yazamaz.

---

## 2. Python ve Bağımlılık Sabitleme

| Bileşen | Taban Image | Platform | Zaman Dilimi | Bağımlılık Dosyası |
|---|---|---|---|---|
| **Modül 3 API & Streamlit** | `python:3.12.10-slim-bookworm` | `linux/amd64` | `Europe/Istanbul` (`tzdata`) | `requirements-lock.txt` + `requirements-ui.txt` |
| **Modül 2 Init & API** | `python:3.12.10-slim-bookworm` | `linux/amd64` | `Europe/Istanbul` (`tzdata`) | `docker/module2/requirements.lock` |

- Modül 3 `Dockerfile` kurulum sonrası `pip check` çalıştırır ve non-root `mhrs` kullanıcısı ile çalışır.
- Modül 2 `docker/module2/Dockerfile` yalnızca triyaj eğitimi ve FastAPI için gereken paketleri kurar; Modül 2'nin kendi Streamlit bağımlılıklarını eklemez.

---

## 3. DB ve Model Dosyaları Nereye Kaydedilir?

| Artifact | Host Konumu | Container İçi Konum | Erişim |
|---|---|---|---|
| Modül 3 kaynak SQLite | `./data/mhrs.db` | `/app/data/mhrs.db` (M3), `/source-db/mhrs.db` (M2 init) | Salt okunur (`ro`) |
| Modül 3 No-Show modeli | `./models/noshow.joblib` | `/app/models/noshow.joblib` | Salt okunur (`ro`) |
| Modül 3 konfigürasyonları | `./config/` | `/app/config/` | Salt okunur (`ro`) |
| Modül 3 kilitli raporlar | `./reports/` | `/app/reports/` | Salt okunur (`ro`) |
| Modül 2 ortak DB kopyası | `./scripts/docker-data/module2/cikti/mhrs.db` | `/app/cikti/mhrs.db` | Init: `rw`, API: `ro` |
| Modül 2 eğitilmiş modeli | `./scripts/docker-data/module2/cikti/triyaj_model.joblib` | `/app/cikti/triyaj_model.joblib` | Init: `rw`, API: `ro` |
| Modül 2 eğitim raporu ve manifest | `./scripts/docker-data/module2/cikti/triyaj_rapor.json` ve `module2_manifest.json` | `/app/cikti/` | Init: `rw`, API: `ro` |

- `./scripts/docker-data/` dizini `.gitignore` içine eklenmiştir; Git deposuna eklenmez ancak host üzerinde kalıcıdır.

---

## 4. Modül 2 Modeli Ne Zaman Eğitilir? (Hangi Durumlarda Yeniden Eğitim Gerekir?)

`mhrs-module2-init` container'ı `docker/module2/init_module2.py` script'ini çalıştırır:

1. Kaynak `data/mhrs.db` üzerinde `PRAGMA integrity_check == 'ok'` ve `PRAGMA user_version == 102` doğrulaması yapar.
2. `scripts/docker-data/module2/cikti/mhrs.db` yoksa veya SHA-256 değeri kaynakla farklıysa kopyayı günceller.
3. Aşağıdaki koşulların **tamamı** sağlanıyorsa yeniden eğitim **yapılmaz** (mevcut model doğrudan kullanılır):
   - `triyaj_model.joblib`, `triyaj_rapor.json` ve `module2_manifest.json` dosyaları mevcut.
   - `manifest.source_db_sha256` == güncel `data/mhrs.db` SHA-256.
   - `manifest.module2_commit` == sabit Modül 2 commit SHA (`8d0241fd79eaa98ee9f5e7cfd4562ae4a8bda6a7`).
   - `manifest.scikit_learn_version` == container içindeki `scikit-learn` sürümü.
   - `manifest.model_sha256` == diskteki `triyaj_model.joblib` SHA-256.
4. Bu koşullardan herhangi biri bozulursa `python -m triyaj.egit --db /app/cikti/mhrs.db --cikti /app/cikti/triyaj_model.joblib --rapor /app/cikti/triyaj_rapor.json` komutu otomatik çalışır ve yeni `module2_manifest.json` yazılır.

**Özetle yeniden eğitim yalnızca şu durumlarda tetiklenir:**
- İlk kurulumda (`triyaj_model.joblib` yoksa),
- `data/mhrs.db` değiştiğinde,
- Modül 2 commit sürümü güncellendiğinde,
- Container içindeki `scikit-learn` sürümü değiştiğinde veya model dosyası bozulduğunda.

Servislerin normal yeniden başlatılmasında (`docker_down.ps1` → `docker_up.ps1`) yeniden eğitim yapılmaz.

---

## 5. Modül 2 + Modül 3 API Eşleştirmesi ve Güvenlik Sınırları

Birleşik Streamlit sekmesi (**“6. Uçtan Uca (M2+M3)”** / `ui/e2e_flow.py`):

1. `POST /triyaj/analiz` (Modül 2) → `onerilen_brans.brans_id`, `uygun_doktorlar[].doktor_id`, `acil_mi`, `aciliyet`, `guven_skoru`, `doktor_ozeti`.
2. **ACİL Güvenlik Kapısı:** `acil_mi == true` veya `aciliyet == "ACIL"` durumunda akış durdurulur; Modül 3 takvim veya öneri çağrısı **kesinlikle gönderilmez**, acil servis uyarısı gösterilir.
3. Acil değilse:
   - `GET /api/v1/doctors/{doctor_id}/schedule?date=...` (Modül 3) ile seçilen doktorun takvimi getirilir.
   - `GET /health` yanıtındaki `data_snapshot_time` (açık `+03:00` ofsetli) `decision_time` olarak kullanılarak `POST /api/v1/scheduling/recommendations` (Modül 3) çağrılır:
     - `onerilen_brans.brans_id` → `branch_id`
     - `uygun_doktorlar[].doktor_id` → `doctor_id`
     - seçilen `hasta_id` → `patient_id`
4. **Kritik Model Ayrımı:**
   - Modül 2 `guven_skoru` = şikâyet metni sınıflandırma güveni.
   - Modül 3 `probability` = randevuya gelmeme (No-Show) olasılığı.
   - İki değer asla birbirinin yerine kullanılmaz. Yeni randevu taslağı henüz DB'ye kaydedilmediğinden No-Show olasılığı bilinmiyor (`null`) olarak gösterilir.
5. **Salt Taslak Kuralı:** Tüm öneriler `simulation_only=true`, `requires_human_approval=true`, `automatically_approved=false` bayraklarıyla sunulur; veritabanına kayıt yazılmaz.
