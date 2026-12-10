# MHRS Modül 3 + Modül 2 — Docker Kurulum ve Çalıştırma Rehberi

Bu rehber, **MHRS Modül 3 (No-Show Tahmini ve Akıllı Çizelgeleme)** ile **MHRS Modül 2 (AI Triyaj)** servislerinin ve birleşik **Streamlit** arayüzünün Docker Compose ile tek komut düzeninde kurulmasını, başlatılmasını, durdurulmasını ve sorun giderilmesini açıklar.

---

## 1. Ön Koşullar (Windows 11 x64)

- **Docker Desktop** (WSL2 arka ucu etkin, `linux/amd64` platformu)
- **Git** (Windows için Git)
- **PowerShell 5.1+**
- Modül 3 yerel deposu (`mhrs-noshow-engine` kök dizini)
- Mevcut sentetik veritabanı ve Modül 3 modeli:
  - `data/mhrs.db` (`PRAGMA user_version = 102`)
  - `models/noshow.joblib`

> **Not:** Docker Desktop kurulu değilse veya Linux Engine başlatılmamışsa yönetim script'leri hata verip durur; sahte başarı üretmez.

---

## 2. İlk Kurulum Nasıl Yapılır?

Proje kök dizininde (`mhrs-noshow-engine`) sırasıyla şu iki komutu çalıştırın:

```powershell
.\scripts\docker_prepare.ps1
.\scripts\docker_up.ps1
```

### `docker_prepare.ps1` Ne Yapar?

1. Modül 2 deposunu (`https://github.com/beytullaherden1/mhrs-ai-triyaj`) kardeş dizine (`..\mhrs-ai-triyaj`) klonlar ve sabit commit'e (`8d0241fd79eaa98ee9f5e7cfd4562ae4a8bda6a7`) checkout yapar.
2. Modül 2 deposu zaten varsa `git status` ve commit SHA kontrolü yapar; kullanıcı değişikliği veya farklı commit varsa otomatik resetlemez, durur ve raporlar.
3. Modül 3 içindeki `docker/module2/*` şablonlarını Modül 2 kardeş dizinine yerel olarak kopyalar ve Modül 2'nin `.git/info/exclude` dosyasına ekler (Modül 2 deposu temiz kalır).
4. `scripts/docker-data/module2/cikti/` kalıcı hazırlık dizinini oluşturur.
5. `docker compose config --quiet` ve `docker compose build` adımlarını çalıştırır.

---

## 3. Modül 2 Deposu Nasıl Hazırlanır?

Sadece Modül 2 deposunu hazırlamak veya doğrulamak için:

```powershell
.\scripts\bootstrap_module2.ps1 -StageDockerFiles
```

- Modül 2 kök dizininde açık bir `LICENSE` dosyası bulunmadığından kaynak kodu Modül 3 deposuna kopyalanmaz (vendor edilmez) ve kamuya yayımlanmaz; yalnızca yerel Docker build için kardeş dizinde tutulur.

---

## 4. Docker Compose Nasıl Başlatılır?

```powershell
.\scripts\docker_up.ps1
```

Başlatma sırası `compose.yaml` tarafından otomatik yönetilir:

1. `mhrs-module2-init` (tek seferlik hazırlık): `data/mhrs.db` dosyasını salt okunur doğrular (`PRAGMA integrity_check` ve `user_version = 102`), `scripts/docker-data/module2/cikti/mhrs.db` konumuna kopyalar ve gerekliyse Modül 2 modelini eğitir.
2. `mhrs-module2-api` (port `8001`): `mhrs-module2-init` başarıyla tamamlandıktan sonra başlar ve `/saglik` kontrolünden geçer.
3. `mhrs-module3-api` (port `8000`): opt-in demo factory (`mhrs_noshow.demo.app:create_demo_app`) ile başlar ve `/health` kontrolünden geçer.
4. `streamlit-ui` (port `8501`): hem Modül 2 hem Modül 3 API'leri sağlıklı olduktan sonra başlar.

---

## 5. Hangi Adresler Kullanılır?

Tüm host portları yalnızca `127.0.0.1` arayüzüne bağlanır (LAN/internete açılmaz):

| Servis | Host Adresi | Docker İç Ağı Adresi | Sağlık Kontrolü |
|---|---|---|---|
| **Modül 2 Ana Arayüz (AI Triyaj)** | `http://127.0.0.1:8501` | `http://mhrs-module2-api:8001` | `GET /saglik` |
| **Modül 3 Arayüz (No-Show Engine / Streamlit)** | `http://127.0.0.1:8502` | `http://streamlit-ui:8501` | `/_stcore/health` |
| **Modül 3 FastAPI (Swagger)** | `http://127.0.0.1:8000/docs` | `http://mhrs-module3-api:8000` | `GET /health` |
| **Modül 2 FastAPI (Swagger)** | `http://127.0.0.1:8001/docs` | `http://mhrs-module2-api:8001` | `GET /saglik` |

> **Ana Giriş Noktası:** Kullanıcıların ilk karşılaşacağı ana ekran **Modül 2 AI Triyaj** (`http://127.0.0.1:8501`) arayüzüdür. Üst navigasyondaki **Modül 3 — No-Show Engine →** veya ön değerlendirme sonrası **Randevu planlamaya devam et →** butonuyla `http://127.0.0.1:8502` adresine güvenli tek kullanımlık aktarım token'ı ile geçilir.

Streamlit container'ı ortam değişkenleriyle iç DNS adreslerini kullanır:

- `MHRS_API_BASE_URL=http://mhrs-module3-api:8000`
- `MHRS_TRIYAJ_API_BASE_URL=http://mhrs-module2-api:8001`

---

## 6. Durum, Loglar ve Durdurma

### Durum kontrolü

```powershell
.\scripts\docker_status.ps1
```

### Logları izleme

```powershell
.\scripts\docker_logs.ps1
# Tek bir servisin son 100 satırı için:
.\scripts\docker_logs.ps1 -Service mhrs-module2-api -Tail 100
```

### Docker servislerini durdurma

```powershell
.\scripts\docker_down.ps1
```

> **Önemli:** `docker_down.ps1` yalnızca `docker compose down` çalıştırır; `docker compose down -v` **kullanmaz**. Bu sayede `data/mhrs.db`, `models/noshow.joblib` ve `scripts/docker-data/module2/cikti/` altındaki Modül 2 modeli/veritabanı kopyası silinmez.

---

## 7. Hatalar Nasıl Teşhis Edilir?

| Belirti | Olası Neden | Çözüm |
|---|---|---|
| `Docker Desktop / Engine çalışmıyor` | Docker Desktop kapalı veya WSL2 başlamadı | Docker Desktop'ı başlatıp "Engine running" durumunu bekleyin. |
| `mhrs-module2-init` hata ile çıktı | `data/mhrs.db` eksik veya `user_version != 102` | `.\scripts\docker_verify.ps1` ile SQLite bütünlüğünü ve hash'ini kontrol edin. |
| `mhrs-module2-api` 503 döndürüyor | `triyaj_model.joblib` henüz hazır değil | `docker compose logs mhrs-module2-init` ile eğitim çıktısını inceleyin. |
| Modül 3 API 500/uyarı veriyor | Host'ta `models/noshow.joblib` eksik | `.\scripts\docker_verify.ps1` ile model dosya yolunu ve SHA-256 değerini doğrulayın. |
| Streamlit "API erişilemiyor" diyor | İlgili API container'ı durmuş veya sağlıksız | `.\scripts\docker_status.ps1` ve `.\scripts\docker_logs.ps1` ile servis durumunu kontrol edin. |
| `bootstrap_module2.ps1` durdu | Modül 2 dizininde farklı commit veya yerel değişiklik var | Kardeş `..\mhrs-ai-triyaj` dizininde `git status` ve `git rev-parse HEAD` kontrolü yapın. |
