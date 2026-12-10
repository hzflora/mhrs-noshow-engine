# MHRS Modül 3 + Modül 2 — Docker Kurulum ve Çalıştırma Rehberi

Bu rehber, **MHRS Modül 3 (No-Show Tahmini ve Akıllı Çizelgeleme)** ile bu depoya dahil edilen **MHRS Modül 2 (AI Triyaj)** servislerinin ve **Streamlit** arayüzünün tek depo üzerinden Docker Compose ile kurulmasını, başlatılmasını, doğrulanmasını, durdurulmasını ve sorun giderilmesini açıklar.

---

## 1. Ön Koşullar (Windows 10/11 x64)

- **Windows 10/11 x64**
- **Git** (Windows için Git)
- **Docker Desktop** (WSL2 arka ucu etkin, Linux Engine çalışır durumda, `linux/amd64` platformu)
- **İlk build için internet erişimi**

> **Not:** Normal Docker kurulumunda bilgisayara ayrıca Python kurulumu, sanal ortam (`.venv`), host üzerinde `data/mhrs.db` veya `models/noshow.joblib` dosyalarının önceden hazırlanması ya da harici bir Modül 2 Git deposunun klonlanması **gerekmez**. Docker Desktop kurulu değilse veya Linux Engine çalışmıyorsa Compose komutları hata verip durur.

---

## 2. Temiz Bilgisayarda İlk Kurulum (Tek Depo)

Gerçek Modül 2 (AI Triyaj) kaynak kodu `integrations/module2/` klasörüne dahil edilmiştir (kaynak depo ve sabitlenen commit SHA için [integrations/module2/UPSTREAM.md](../integrations/module2/UPSTREAM.md) dosyasına bakın). Başka bir repo klonlamadan veya kardeş klasör oluşturmadan yalnızca şu üç komutla sistemi başlatabilirsiniz:

```powershell
git clone https://github.com/hzflora/mhrs-noshow-engine.git
cd mhrs-noshow-engine
docker compose up -d --build
```

---

## 3. İlk Açılışta ve Başlatmada Neler Oluyor?

`compose.yaml` içindeki beş servis bağımlılık sırasıyla çalışır:

1. **`mhrs-module3-init`** (tek seferlik hazırlık, `restart: "no"`):
   - Kalıcı `mhrs-module3-data` Docker volume'u (`/app/runtime`) içinde sentetik SQLite veritabanını (`mhrs.db`) otomatik olarak hazırlar.
   - `PRAGMA integrity_check`, `PRAGMA foreign_key_check` ve `PRAGMA user_version = 102` kontrollerini yapar.
   - Geçerli model ve manifest yoksa mevcut `scripts/train.py` ile `noshow.joblib` modelini otomatik olarak eğitir.
2. **`mhrs-module2-init`** (tek seferlik hazırlık, `restart: "no"`):
   - `mhrs-module3-init` başarıyla tamamlandıktan sonra `mhrs-module3-data` volume'undaki ortak `mhrs.db` dosyasını salt okunur (`/source-data/mhrs.db`) doğrular.
   - Veritabanını kendi kalıcı `mhrs-module2-data` volume'una (`/app/cikti/mhrs.db`) kopyalar ve SHA-256 eşleşmesini kontrol eder.
   - Geçerli model ve manifest yoksa gerçek Modül 2 eğitim koduyla (`python -m triyaj.egit`) `triyaj_model.joblib` dosyasını otomatik olarak eğitir.
3. **`mhrs-module2-api`** (`127.0.0.1:8501` ve `127.0.0.1:8001`):
   - `mhrs-module2-init` başarıyla tamamlandıktan sonra `mhrs-module2-data` volume'unu salt okunur (`:ro`) bağlayarak Modül 2 FastAPI ve web arayüzünü başlatır (`/saglik` sağlık kontrolü).
4. **`mhrs-module3-api`** (`127.0.0.1:8000`):
   - `mhrs-module3-init` başarıyla tamamlandıktan sonra `mhrs-module3-data` volume'unu salt okunur (`:ro`) bağlayarak Modül 3 FastAPI servisini (`mhrs_noshow.demo.app:create_demo_app`) başlatır (`/health` sağlık kontrolü).
5. **`streamlit-ui`** (`127.0.0.1:8502` → container içi `:8501`):
   - Hem `mhrs-module3-api` hem de `mhrs-module2-api` sağlıklı (`healthy`) duruma geçtikten sonra Modül 3 Streamlit arayüzünü başlatır (`/_stcore/health` sağlık kontrolü).

### Başlangıç ve Kalıcılık Notları

- `mhrs-module3-init` ve `mhrs-module2-init` container'larının görevlerini bitirdikten sonra **`Exited (0)`** durumuna geçmesi **beklenen ve normal** davranıştır.
- İlk açılışta Docker image build, sentetik veritabanı üretimi ve iki modelin eğitimi yapıldığı için süreç normal yeniden başlatmalardan daha uzun sürebilir.
- Sonraki başlatmalarda `mhrs-module3-data` ve `mhrs-module2-data` kalıcı volume'larındaki geçerli veritabanı ve model dosyaları yeniden kullanılır; gereksiz yeniden eğitim yapılmaz.

---

## 4. Servisler ve Portlar

Tüm host portları yalnızca `127.0.0.1` arayüzüne bağlanır (yerel ağa veya internete açılmaz):

| Bileşen | Host Adresi | Docker İç Ağı Adresi | Görevi / Sağlık Kontrolü |
|---|---|---|---|
| **Modül 2 AI Triyaj Web UI** | `http://127.0.0.1:8501` | `http://mhrs-module2-api:8001` | İlk giriş, şikâyet analizi (`GET /`) |
| **Modül 2 FastAPI** | `http://127.0.0.1:8001/docs` | `http://mhrs-module2-api:8001` | Triyaj API (`GET /saglik`) |
| **Modül 3 Streamlit** | `http://127.0.0.1:8502` | `http://streamlit-ui:8501` | No-Show ve randevu planlama arayüzü (`GET /_stcore/health`) |
| **Modül 3 FastAPI** | `http://127.0.0.1:8000/docs` | `http://mhrs-module3-api:8000` | No-Show, takvim ve çizelgeleme API (`GET /health`) |

> **Ana Giriş Noktası:** Kullanıcıların ilk karşılaşacağı ana ekran **Modül 2 AI Triyaj Web UI** (`http://127.0.0.1:8501`) adresidir. Acil olmayan şikâyet analizlerinin ardından **Randevu planlamaya devam et** akışıyla tek kullanımlık (5 dakika TTL) handoff token üzerinden **Modül 3 Streamlit** (`http://127.0.0.1:8502`) arayüzüne geçilir.

Streamlit container'ı Docker iç ağı üzerinden şu ortam değişkenlerini kullanır:

- `MHRS_API_BASE_URL=http://mhrs-module3-api:8000`
- `MHRS_TRIYAJ_API_BASE_URL=http://mhrs-module2-api:8001`
- `MHRS_MODULE2_UI_URL=http://127.0.0.1:8501`

---

## 5. Kurulum Sonrası Doğrulama

```powershell
docker compose ps -a

Invoke-WebRequest http://127.0.0.1:8501/
Invoke-WebRequest http://127.0.0.1:8502/_stcore/health
Invoke-WebRequest http://127.0.0.1:8000/health
Invoke-WebRequest http://127.0.0.1:8001/saglik
```

Beklenen durum:

- `mhrs-module3-init` ve `mhrs-module2-init`: `Exited (0)`
- `mhrs-module2-api`, `mhrs-module3-api`, `streamlit-ui`: `Up (healthy)`
- Dört `Invoke-WebRequest` çağrısının tamamı: HTTP `200` (`StatusCode : 200`)

---

## 6. Loglar, Yeniden Başlatma ve Durdurma

```powershell
# Tüm servislerin son 100 log satırı
docker compose logs --tail=100

# Init container'larının veri üretimi ve model eğitim logları
docker compose logs mhrs-module3-init
docker compose logs mhrs-module2-init

# Kalıcı volume'ları koruyarak durdurma
docker compose down

# Mevcut kalıcı volume'larla yeniden başlatma
docker compose up -d
```

> **Önemli Veri Koruma Uyarısı:**
> - `docker compose down` kalıcı Docker volume'larını (`mhrs-module3-data`, `mhrs-module2-data`) **korur**.
> - `docker compose down -v` kalıcı volume'ları **siler**. Bu komut çalıştırıldığında ortak veritabanı ve her iki model bir sonraki `docker compose up -d` başlangıcında sıfırdan yeniden üretilir ve eğitilir. Kalıcı veriyi bilerek sıfırlamak istemiyorsanız `-v` bayrağını kullanmayın.

---

## 7. Hatalar Nasıl Teşhis Edilir?

| Belirti | Olası Neden | Çözüm |
|---|---|---|
| `Docker Engine çalışmıyor` veya pipe hatası | Docker Desktop kapalı veya WSL2 başlamadı | Docker Desktop'ı başlatıp Linux Engine'in hazır olmasını bekleyin. |
| İlk açılış uzun sürüyor | `mhrs-module3-init` ve `mhrs-module2-init` veritabanı üretimi ve model eğitimini yürütüyor | `docker compose logs -f mhrs-module3-init mhrs-module2-init` ile ilerlemeyi izleyin. |
| `mhrs-module3-init` hata ile çıktı (exit != 0) | Sentetik DB üretimi veya `scripts/train.py` eğitimi kesildi | `docker compose logs mhrs-module3-init` çıktısını inceleyip `docker compose up -d --build` ile tekrar deneyin. |
| `mhrs-module2-init` hata ile çıktı (exit != 0) | Ortak DB doğrulaması veya `triyaj.egit` eğitimi başarısız oldu | `docker compose logs mhrs-module2-init` çıktısını inceleyin. |
| `mhrs-module2-api` veya `mhrs-module3-api` sağlıklı olmuyor | İlgili init adımı tamamlanmamış veya port (`8000`, `8001`, `8501`, `8502`) başka bir süreççe kullanılıyor | `docker compose ps -a` ve `docker compose logs --tail=100` çıktılarını kontrol edin. |
| Streamlit "API erişilemiyor" diyor | `mhrs-module3-api` veya `mhrs-module2-api` henüz `healthy` değil veya durmuş | `docker compose ps -a` ile her iki API'nin durumunu doğrulayın ve gerekirse `docker compose up -d` çalıştırın. |
