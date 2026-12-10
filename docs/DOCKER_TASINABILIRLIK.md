# MHRS Modül 3 + Modül 2 — Masaüstü ve Laptop Arasında Taşınabilirlik Rehberi

Bu rehber, **tek depo mimarisine** geçen MHRS Modül 2 + Modül 3 uygulamasının yeni bir bilgisayarda (Windows 11 x64 + Docker Desktop/WSL2, hedef platform `linux/amd64`) sıfırdan kurulmasını, kalıcı Docker volume'larının yönetimini ve isteğe bağlı çevrimdışı taşınabilir paket aktarımını açıklar.

---

## 1. Yeni Bilgisayarda Önerilen Kurulum (Tek Depo)

Gerçek Modül 2 kaynak kodu `integrations/module2/` altında bu depoya dahil edilmiştir. Başka bir Git deposu klonlamaya, manuel kaynak kopyalamaya veya elle veritabanı/model eğitmeye gerek yoktur:

```powershell
git clone https://github.com/hzflora/mhrs-noshow-engine.git
cd mhrs-noshow-engine
docker compose up -d --build
```

### Otomatik Veritabanı ve Model Hazırlığı (Kalıcı Docker Volume'ları)

- **`mhrs-module3-data` volume'u:** `mhrs-module3-init` servisi ilk açılışta `mhrs.db` (`PRAGMA integrity_check=ok`, `user_version=102`, tohum `42`, `veri_ani=2026-11-06 09:00:00`) ve `noshow.joblib` dosyalarını otomatik olarak üretir ve `module3_manifest.json` kaydını yazar.
- **`mhrs-module2-data` volume'u:** `mhrs-module2-init` servisi ortak `mhrs.db`'yi doğrulayıp kopyalar ve gerçek Modül 2 eğitim kodu (`python -m triyaj.egit`) ile `triyaj_model.joblib` dosyasını üretir.
- Sonraki başlatmalarda (`.\scripts\docker_down.ps1` → `.\scripts\docker_up.ps1`) geçerli artefaktlar kalıcı volume'larda korunduğundan gereksiz yeniden eğitim yapılmaz.
- `docker_down.ps1` kesinlikle `docker compose down -v` kullanmaz; kalıcı volume'ları silmez.

---

## 2. Çevrimdışı Taşınabilir Paket (İsteğe Bağlı)

İnternet erişimi kısıtlı bir ortama veya çevrimdışı masaüstü–laptop aktarımına ihtiyaç duyulduğunda taşınabilir ZIP paketi kullanılabilir.

### Paketi Oluşturma (Kaynak Bilgisayar)

```powershell
# Docker açıksa Modül 3 ve Modül 2 image'ları dahil tam paket:
.\scripts\export_portable_bundle.ps1

# Docker kapalıysa yalnızca kaynak (integrations/module2 dahil) + mevcut yerel artefaktlar:
.\scripts\export_portable_bundle.ps1 -SkipDockerImages
```

Çıktı dosyası: `dist/mhrs-portable-bundle.zip`

| Bölüm | İçerik |
|---|---|
| `source/mhrs-noshow-engine-source.zip` | Tüm Modül 3 + dahil edilmiş `integrations/module2/` kaynak kodu (`.git`, `.venv`, `data`, `models`, `dist`, `.env` hariç) |
| `artifacts/module3/` | Varsa yerel `models/noshow.joblib` ve `data/mhrs.db` |
| `images/*.tar` | Docker açıksa `mhrs-module3-noshow:local` ve `mhrs-module2-triyaj:local` image arşivleri |
| `manifest.json` | Commit SHA'ları, `integrations/module2/UPSTREAM.md` kaynak SHA'sı, image ID'leri ve tüm dosya SHA-256 özetleri |

### Paketi İçe Aktarma (Hedef Bilgisayar)

```powershell
.\scripts\import_portable_bundle.ps1 -BundleZip .\dist\mhrs-portable-bundle.zip
```

`import_portable_bundle.ps1`:

1. ZIP yapısını ve `manifest.json` içindeki tüm SHA-256 özetlerini doğrular (uyuşmazlıkta işlemi durdurur).
2. Mevcut dosyaları değiştirmeden önce zaman damgalı yedek (`tmp/import-backup-*`) oluşturur.
3. Pakette bulunan yerel artefaktları yerleştirir ve Docker image `.tar` dosyalarını `docker load` ile yükler.
4. `integrations/module2/` kaynak klasörünün mevcut olduğunu doğrular (harici depo klonlamaz).

Ardından servisleri başlatın:

```powershell
.\scripts\docker_up.ps1
```

---

## 3. Aynılık ve Sağlık Doğrulaması

Her iki bilgisayarda şu komutu çalıştırın:

```powershell
.\scripts\docker_verify.ps1
```

Komut, commit SHA, `integrations/module2/` kaynak durumu, Docker image ID'leri, container içi Python/`scikit-learn` sürümleri, SQLite bütünlüğü (`integrity_check=ok`, `user_version=102`) ve 4 HTTP uç noktasını (`8501`, `8502`, `8000`, `8001`) doğrulayıp `reports/docker_verify_report.json` dosyasına yazar.

---

## 4. Güncelleme Durumunda Ne Yapılır?

- **Kod değişikliği sonrası:** `docker compose up -d --build` yeterlidir; kalıcı Docker volume'larındaki geçerli DB ve modeller korunur.
- **Temiz sıfırdan yeniden üretim gerekirse:** Kalıcı volume'ları bilinçli olarak sıfırlamak için yalnızca geliştirici kararıyla `docker compose down -v` ve ardından `docker compose up -d --build` çalıştırılabilir.
