# MHRS Modül 3 + Modül 2 — Masaüstü ve Laptop Arasında Taşınabilirlik Rehberi

Bu rehber, projenin masaüstü bilgisayardan laptopa (her ikisi de Windows 11 x64 + Docker Desktop/WSL2) aynı kod, aynı model dosyaları, aynı sentetik SQLite veritabanı ve aynı container platformu (`linux/amd64`) ile aktarılmasını ve aynılığının SHA-256 ile doğrulanmasını açıklar.

---

## 1. Masaüstünden Laptopa Nasıl Aktarılır?

### Adım 1 — Masaüstünde Paketi Üret

```powershell
# Normal kullanım (Docker Engine çalışıyorsa Modül 3 image'ını da paketler):
.\scripts\export_portable_bundle.ps1

# Docker Engine kapalıysa yalnızca kaynak + model + DB + manifest paketlemek için:
.\scripts\export_portable_bundle.ps1 -SkipDockerImages
```

Çıktı dosyası: `dist/mhrs-portable-bundle.zip`

### Paketin İçeriği

| Bölüm | İçerik |
|---|---|
| `source/mhrs-noshow-engine-source.zip` | Modül 3 çalışma ağacı snapshot'ı (`.git`, `.venv`, `__pycache__`, `.pytest_cache`, `data`, `models`, `dist`, `scripts/docker-data`, `.env` hariç; takip edilmeyen yerel UI dosyaları dahil) |
| `artifacts/module3/models/noshow.joblib` | Modül 3 No-Show model artifact'i |
| `artifacts/module3/data/mhrs.db` | Ortak sentetik SQLite veritabanı (`user_version=102`) |
| `artifacts/module3/config/*.toml` | `risk.toml` ve `scheduling.toml` |
| `artifacts/module2/cikti/` | Modül 2 eğitilmiş modeli (`triyaj_model.joblib`), ortak DB kopyası (`mhrs.db`), `triyaj_rapor.json` ve `module2_manifest.json` |
| `images/mhrs-module3-noshow.tar` | Modül 3 Docker image'ı (Docker açıksa) |
| `manifest.json` | Commit SHA'ları, image ID'leri, Python/base image bilgisi ve tüm dosyaların SHA-256 değerleri |

> **Lisans ve Paylaşım Sınırı (Modül 2 Image):** Modül 2 deposu kökünde açık bir `LICENSE` dosyası bulunmadığından `export_portable_bundle.ps1` varsayılan olarak Modül 2 Docker image'ını `.tar` olarak dışa aktarmaz. Hedef bilgisayarda Modül 2 image'ı sabit commit (`8d0241fd79eaa98ee9f5e7cfd4562ae4a8bda6a7`) üzerinden yerel olarak build edilir. Yalnızca Modül 2 geliştiricilerinin açık izni varsa `-IncludeModule2Image` parametresi kullanılabilir.

### Adım 2 — Laptopta Paketi İçe Al

`dist/mhrs-portable-bundle.zip` dosyasını laptopa kopyalayın (USB, yerel ağ vb.) ve Modül 3 proje kök dizininde çalıştırın:

```powershell
.\scripts\import_portable_bundle.ps1 -BundlePath .\dist\mhrs-portable-bundle.zip
```

`import_portable_bundle.ps1` sırasıyla şunları yapar:

1. ZIP yapısını ve `manifest.json` içindeki tüm SHA-256 değerlerini doğrular (tek bir uyumsuzlukta işlemi durdurur).
2. Mevcut dosyaların üzerine körlemesine yazmaz; değişecek dosyalar için `backups/import-<zaman>/` altında yedek alır.
3. Modül 3 modelini (`models/noshow.joblib`) ve veritabanını (`data/mhrs.db`) yerleştirir.
4. Modül 2 kalıcı dizinini (`scripts/docker-data/module2/cikti/`) yerleştirir.
5. Pakette bulunan izinli Docker image `.tar` dosyalarını `docker load` ile yükler.
6. `bootstrap_module2.ps1 -StageDockerFiles` ile Modül 2 kardeş checkout'unun sabit commit'te olduğunu doğrular.

### Adım 3 — Laptopta Servisleri Başlat

```powershell
.\scripts\docker_prepare.ps1
.\scripts\docker_up.ps1
```

---

## 2. SHA-256 ve Aynılık Doğrulaması Nasıl Yapılır?

Her iki bilgisayarda şu komutu çalıştırın:

```powershell
.\scripts\docker_verify.ps1
```

Komut ekrana özet bir doğrulama tablosu yazar ve `reports/docker_verify_report.json` dosyasını üretir. Karşılaştırılan alanlar:

- Modül 3 ve Modül 2 commit SHA'ları
- Docker image ID'leri (`mhrs-module3-noshow:local`, `mhrs-module2-triyaj:local`)
- Container içi Python ve `scikit-learn` sürümleri
- `models/noshow.joblib` SHA-256
- `data/mhrs.db` SHA-256
- `scripts/docker-data/module2/cikti/triyaj_model.joblib` SHA-256
- `scripts/docker-data/module2/cikti/mhrs.db` == `data/mhrs.db` eşleşmesi
- SQLite `PRAGMA integrity_check` (`ok`) ve `PRAGMA user_version` (`102`)
- HTTP sağlık kontrolleri (`8000`, `8001`, `8501`)

İki bilgisayardaki `reports/docker_verify_report.json` çıktıları karşılaştırıldığında tüm artifact SHA-256 değerleri ve commit SHA'ları birebir eşleşmelidir.

---

## 3. Güncelleme Gerektiğinde Nasıl Davranılır?

- **Yalnızca Streamlit arayüzü veya Modül 3 kodu güncellendiyse:**
  1. `.\scripts\docker_down.ps1`
  2. `docker compose build mhrs-module3-api streamlit-ui` (veya `.\scripts\docker_prepare.ps1`)
  3. `.\scripts\docker_up.ps1`
  - Modül 2 modeli yeniden eğitilmez; mevcut `scripts/docker-data/module2/cikti/` korunur.
- **Modül 2 commit'i veya `data/mhrs.db` güncellendiyse:**
  1. Yeni commit SHA'sını `bootstrap_module2.ps1` ve `compose.yaml` içinde güncelleyin.
  2. `.\scripts\docker_prepare.ps1` ve `.\scripts\docker_up.ps1` çalıştırın.
  3. `mhrs-module2-init` değişiklikleri otomatik algılar, DB kopyasını günceller ve Modül 2 modelini yeniden eğitir.
  4. Laptopa aktarmak için yeni bir `.\scripts\export_portable_bundle.ps1` paketi oluşturun.
