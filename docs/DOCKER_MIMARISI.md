# MHRS Modül 3 + Modül 2 — Docker ve Entegrasyon Mimarisi

Bu belge, tek Git deposu (`hzflora/mhrs-noshow-engine`) içinde Modül 2 ve Modül 3 servislerinin izole container'larda nasıl çalıştığını, ortak SQLite veritabanının kalıcı Docker volume'ları üzerinden nasıl paylaşıldığını, modellerin ne zaman eğitildiğini ve birleşik akışın güvenlik sınırlarını açıklar.

---

## 1. Servis Topolojisi

```mermaid
flowchart LR
    U["Kullanıcı Tarayıcısı<br/>Ana Giriş: 127.0.0.1:8501 (Modül 2)<br/>Randevu Planlama: 127.0.0.1:8502 (Modül 3)"] --> M2["mhrs-module2-api<br/>127.0.0.1:8501 + 8001<br/>triyaj.api:app"]
    U --> UI["streamlit-ui<br/>127.0.0.1:8502 -> :8501<br/>Python 3.12.10 · Streamlit"]
    UI -->|"HTTP (Docker DNS)<br/>GET /triyaj/handoff/{token}<br/>POST /triyaj/analiz"| M2
    UI -->|"HTTP (Docker DNS)<br/>GET /health, /schedule-dates, /schedule<br/>POST /recommendations, /simulations/compare"| M3["mhrs-module3-api<br/>127.0.0.1:8000<br/>create_demo_app"]

    INIT3["mhrs-module3-init<br/>(tek seferlik, Exited 0)"] -->|"ÜRET + DOĞRULA + EĞİT"| VOL3[("mhrs-module3-data<br/>/app/runtime<br/>mhrs.db + noshow.joblib<br/>+ module3_manifest.json")]
    VOL3 -.->|"ro mount (/app/runtime)"| M3
    VOL3 -.->|"ro mount (/source-data)"| INIT2["mhrs-module2-init<br/>(tek seferlik, Exited 0)"]
    INIT2 -->|"DOĞRULA + KOPYALA + EĞİT"| VOL2[("mhrs-module2-data<br/>/app/cikti<br/>mhrs.db + triyaj_model.joblib<br/>+ module2_manifest.json")]
    VOL2 -.->|"ro mount (/app/cikti)"| M2
```

### Neden Ayrı Container'lar ve Kalıcı Volume'lar?

- **Tek depo, sıfır harici klon:** Gerçek Modül 2 kaynak kodu `integrations/module2/` altında yer alır ([UPSTREAM.md](../integrations/module2/UPSTREAM.md)). Harici klasör veya ikinci bir Git deposu gerekmez.
- **Bağımlılık izolasyonu:** Modül 2 ve Modül 3 kendi Dockerfile ve kilitli paket listeleriyle (`integrations/module2/requirements.lock` vs. `requirements-lock.txt` + `requirements-ui.txt`) izole biçimde derlenir.
- **Tek image, çift rol (Modül 3):** `mhrs-module3-noshow:local` image'ı `mhrs-module3-init`, `mhrs-module3-api` ve `streamlit-ui` servisleri tarafından farklı komutlarla kullanılır.
- **Salt okunur çalışma:** Her iki API servisi de (`mhrs-module2-api`, `mhrs-module3-api`) kendi veri/model volume'unu `:ro` (salt okunur) bağlar; hiçbir runtime isteği SQLite veritabanına yazamaz.

---

## 2. Python ve Bağımlılık Sabitleme

| Bileşen | Taban Image | Platform | Zaman Dilimi | Bağımlılık Dosyası |
|---|---|---|---|---|
| **Modül 3 Init, API & Streamlit** | `python:3.12.10-slim-bookworm` | `linux/amd64` | `Europe/Istanbul` (`tzdata`) | `requirements-lock.txt` + `requirements-ui.txt` |
| **Modül 2 Init & API** | `python:3.12.10-slim-bookworm` | `linux/amd64` | `Europe/Istanbul` (`tzdata`) | `integrations/module2/requirements.lock` |

- Modül 3 `Dockerfile` kurulum sonrası `pip check` çalıştırır ve non-root `mhrs` kullanıcısı ile çalışır.
- Modül 2 `integrations/module2/Dockerfile` yalnızca triyaj eğitimi ve FastAPI için gereken paketleri kurar.

---

## 3. Veritabanı ve Model Dosyaları Nerede Saklanır?

Docker kurulumunda host dizininde `data/mhrs.db` veya `models/noshow.joblib` bulunması gerekmez. Üretilen tüm veritabanı ve model dosyaları iki adlandırılmış kalıcı Docker volume'unda saklanır:

| Artifact | Docker Volume | Container İçi Konum | Erişim |
|---|---|---|---|
| Ortak sentetik SQLite (`mhrs.db`, `user_version=102`) | `mhrs-module3-data` | `/app/runtime/mhrs.db` (M3), `/source-data/mhrs.db` (M2 init) | M3 init: `rw`, M3 API & M2 init: `ro` |
| Modül 3 No-Show modeli (`noshow.joblib`), rapor ve manifest | `mhrs-module3-data` | `/app/runtime/` | M3 init: `rw`, M3 API: `ro` |
| Modül 3 konfigürasyonları ve kilitli raporlar | Image içinde | `/app/config/`, `/app/reports/` | Salt okunur |
| Modül 2 ortak DB kopyası (`mhrs.db`) | `mhrs-module2-data` | `/app/cikti/mhrs.db` | M2 init: `rw`, M2 API: `ro` |
| Modül 2 eğitilmiş modeli (`triyaj_model.joblib`), rapor ve manifest | `mhrs-module2-data` | `/app/cikti/` | M2 init: `rw`, M2 API: `ro` |

- `docker compose down` bu iki kalıcı volume'u korur; `docker compose down -v` ise siler ve bir sonraki başlangıçta sıfırdan yeniden hazırlanmalarını tetikler.

---

## 4. Init Servisleri ve Otomatik Model Eğitimi

### `mhrs-module3-init` (`docker/module3/init_module3.py`)

1. `/app/runtime/mhrs.db` dosyasının mevcut ve geçerli (`PRAGMA integrity_check == 'ok'`, `user_version == 102`, `foreign_key_check == []`) olup olmadığını kontrol eder; geçerli değilse dahil edilmiş sentetik üreticiyle (`tohum=42`, `veri_ani=2026-11-06 09:00:00`) üretir.
2. `noshow.joblib` ve `module3_manifest.json` mevcutsa ve `db_sha256`, `scikit_learn_version` ve `model_sha256` eşleşiyorsa yeniden eğitim yapmaz.
3. Aksi halde `scripts/train.py` ile modeli eğitir, manifest'i yazar ve `Exited (0)` ile çıkar.

### `mhrs-module2-init` (`integrations/module2/init_module2.py`)

1. `/source-data/mhrs.db` dosyasını salt okunur olarak doğrular (`PRAGMA integrity_check == 'ok'`, `PRAGMA user_version == 102`).
2. `/app/cikti/mhrs.db` yoksa veya SHA-256 değeri farklıysa kopyalar ve doğrular.
3. `triyaj_model.joblib`, `triyaj_rapor.json` ve `module2_manifest.json` mevcutsa ve `source_db_sha256`, `module2_commit` (`8d0241fd79eaa98ee9f5e7cfd4562ae4a8bda6a7`), `scikit_learn_version` ve `model_sha256` eşleşiyorsa yeniden eğitim yapmaz.
4. Aksi halde `python -m triyaj.egit` komutuyla modeli eğitir, manifest'i yazar ve `Exited (0)` ile çıkar.

---

## 5. Modül 2 + Modül 3 API Eşleştirmesi ve Güvenlik Sınırları

1. **Handoff Akışı:** Modül 2 web arayüzünde (`http://127.0.0.1:8501`) acil olmayan şikâyet analizinden sonra `POST /triyaj/handoff` ile tek kullanımlık, 5 dakika TTL'li bir token üretilir. Modül 3 Streamlit (`http://127.0.0.1:8502`) bu token'ı `GET /triyaj/handoff/{token}` ile tüketir; orijinal şikâyet metni URL'ye yazılmaz.
2. **ACİL Güvenlik Kapısı:** `acil_mi == true` veya `aciliyet == "ACIL"` durumunda randevu planlama akışı durdurulur; Modül 3 takvim veya öneri çağrısı gönderilmez.
3. **Takvim ve Öneri Çağrıları:** Acil olmayan durumlarda Modül 3 `GET /api/v1/doctors/{doctor_id}/schedule-dates`, `GET /api/v1/doctors/{doctor_id}/schedule?date=...` ve `POST /api/v1/scheduling/recommendations` uç noktaları Modül 2'den gelen `doktor_id` ve `brans_id` referanslarıyla çağrılır.
4. **Kritik Skor Ayrımı:**
   - Modül 2 `guven_skoru` = şikâyet metni triyaj/sınıflandırma güveni.
   - Modül 3 `probability` = mevcut randevuya gelmeme (No-Show) olasılığı.
   - İki değer asla birbirinin yerine kullanılmaz. Yeni randevu taslağı veritabanına kayıtlı olmadığından No-Show olasılığı `null` (`risk_unknown`) olabilir; bu sıfır risk veya uygunsuz slot anlamına gelmez.
5. **Salt Taslak Kuralı:** Tüm öneriler `simulation_only=true`, `requires_human_approval=true`, `automatically_approved=false` sınırları içindedir; veritabanına kayıt yazılmaz.
