# MHRS — Modül 2 Ana Arayüz, Modül 3 Navigasyon ve Doktor Takvimi 404 Düzeltme Raporu

> [!NOTE]
> **Tarihsel Mimari Notu:** Bu rapor önceki mimari aşamasını belgelemektedir; raporun yazıldığı tarihte Modül 2 ayrı yerel checkout olarak kullanılmıştır. Daha sonra gerçek Modül 2 kaynak kodu `integrations/module2/` altına dahil edilerek tek depo mimarisine geçilmiştir. Güncel kurulum için `README.md` ve `docs/DOCKER_KURULUM.md` dosyalarını esas alın.

- **Tarih:** 2026-12-10
- **Modül 3 Deposu:** `<proje-koku>/mhrs-noshow-engine`
- **Modül 2 Yerel Checkout:** `../mhrs-ai-triyaj` @ `8d0241fd79eaa98ee9f5e7cfd4562ae4a8bda6a7` (yerel değişiklikler; commit/push yapılmadı)

---

## 1. Yeni Kullanıcı Giriş Akışı

1. Kullanıcı tarayıcıda **`http://127.0.0.1:8501`** adresini açar ve doğrudan **Modül 2 AI Triyaj (Ön Değerlendirme)** ana ekranıyla karşılaşır.
2. Kullanıcı şikâyetini yazar (veya hazır semptom örneklerinden birine tıklar); isteğe bağlı hasta bağlamı seçebilir.
3. Modül 2 relative `/triyaj/analiz` çağrısıyla önerilen polikliniği, aciliyet düzeyini, hekim özetini ve uygun aktif hekim kartlarını gösterir.
4. **ACİL** tespit edilirse belirgin acil servis uyarısı gösterilir ve randevu planlamaya geçiş butonu sunulmaz.
5. **ONCELIKLI** veya **RUTIN** sonuçlarda kullanıcı **Randevu planlamaya devam et →** butonuna (veya üst sağdaki **Modül 3 — No-Show Engine →** butonuna) basarak **`http://127.0.0.1:8502`** adresindeki Modül 3 randevu planlama ekranına geçer.
6. Modül 3 varsayılan olarak **Randevu Planlama (Uçtan Uca)** sekmesini açar; beş kişilik teknik sunum panosu ayrı **Teknik Sunum / Geliştirici Paneli** sekmesinde ve **Sunum Modu** içinde korunur.

---

## 2. Host Port Değişiklikleri

| Servis | Container Portu | Yeni Host Portu (`127.0.0.1`) | Amaç |
|---|---:|---:|---|
| `mhrs-module2-api` | `8001` | `8501` ve `8001` | `8501`: Modül 2 Ana Web Arayüzü · `8001`: Modül 2 FastAPI / Swagger |
| `streamlit-ui` | `8501` | `8502` | Modül 3 No-Show Engine (Streamlit) Arayüzü |
| `mhrs-module3-api` | `8000` | `8000` | Modül 3 FastAPI / Swagger |

---

## 3. Modül 2 Arayüzüne Eklenen Butonlar ve UX İyileştirmeleri

- **Üst navigasyon (sağ üst, mobil uyumlu):** `Randevu planlama ve gelmeme riski değerlendirmesi` açıklamasıyla birlikte `http://127.0.0.1:8502` adresine giden **Modül 3 — No-Show Engine →** butonu eklendi.
- **Sonuç sonrası aksiyon:** Acil olmayan analiz sonuçlarında doktor önerileri kart düzenine alındı ve tek kullanımlık handoff token üreten **Randevu planlamaya devam et →** butonu eklendi.
- **Yükleniyor göstergesi ve sade hata mesajları:** Analiz sırasında `Şikâyetiniz değerlendiriliyor, lütfen bekleyin...` göstergesi ve teknik olmayan kullanıcı dostu hata metinleri eklendi.

---

## 4. Modül 3 Dönüş Navigasyonu ve Sadeleştirme

- Üst başlığa `http://127.0.0.1:8501` (`MHRS_MODULE2_UI_URL`) adresine dönen **← Modül 2 — AI Triyaj'a dön** butonu eklendi.
- Varsayılan açılış sekmesi **Randevu Planlama (Uçtan Uca)** yapıldı; beş ekip üyesi sunum ekranı **Teknik Sunum / Geliştirici Paneli** sekmesine alındı.
- Teknik terimler sadeleştirildi (`Randevuya gelmeme riski (No-Show)`, `Tahmini gelmeme olasılığı`, `Doktor takvimi`, `Henüz tahmin üretilemiyor (null)`).

---

## 5. Handoff Mekanizması (Modül 2 → Modül 3)

- **Endpoint'ler (Modül 2 `triyaj/api.py`, demo-only, bellek içi):**
  - `POST /triyaj/handoff`: Yalnızca asgari kişisel-veri-dışı bağlamı kabul eder (`hasta_id`, `brans_id`, `brans_adi`, `aciliyet`, `aciliyet_puani`, `acil_mi`, `guven_skoru`, `alternatif_brans`, `doktor_ozeti`, `uygun_doktorlar`, `kisit_uyarilari`). `extra="forbid"` ile şikâyet metni (`metin`) veya kişisel bilgi alanlarını HTTP 422 ile reddeder.
  - `GET /triyaj/handoff/{token}`: `secrets.token_urlsafe(32)` ile üretilen token'ı atomik olarak tüketip bellekten siler (tek kullanımlık, 5 dakika TTL). Geçersiz/tekrar kullanımda HTTP 404, süre dolduğunda HTTP 410 döner.
- **Veritabanı yazımı yok:** Handoff verisi SQLite'a yazılmaz; URL query parametresinde şikâyet metni veya sağlık verisi taşınmaz (yalnızca `?handoff=<token>`).
- **Model ayrımı:** Modül 2 `guven_skoru` hiçbir zaman Modül 3 No-Show olasılığı olarak kullanılmaz.

---

## 6. Takvim 404 (`SCHEDULE_NOT_FOUND`) Hatasının Gerçek Nedeni

Modül 2, `doktorlar` tablosundaki aktif hekimleri döndürür; ancak her aktif hekimin `doktor_takvimi` tablosunda sabit bir günde (ör. `2026-11-09`) çalışma kaydı bulunmaz. Örneğin canlı doğrulamada Kardiyoloji için dönen **Doktor #8**'in ilk gerçek çalışma günü **`2026-11-12`** olarak kayıtlıdır; sabit `2026-11-09` tarihiyle sorgulandığında haklı olarak `HTTP 404 — SCHEDULE_NOT_FOUND` dönüyordu.

---

## 7. Yeni `GET /api/v1/doctors/{doctor_id}/schedule-dates` Endpoint'i

- **Konum:** `src/mhrs_noshow/api/{schemas,service,routes}.py`, istemci metodu `ui/api_client.py::get_doctor_schedule_dates`.
- **Davranış:** Salt okunur SQLite sorgusuyla yalnızca `dt.tarih >= date(veri_ani)` tarihlerini sıralı döndürür; `active`, `working`, `holiday_closed`, `total_slots`, `slot_minutes` ve `bookable` alanlarını tipli `ScheduleDatesResponse` modeliyle sunar. Bilinmeyen doktor için `HTTP 404 — DOCTOR_NOT_FOUND`, takvim kaydı olmayan doktor için boş `dates: []` döndürür.
- **UI entegrasyonu (`ui/e2e_flow.py`):** Yalnızca `bookable == True` tarihler seçilebilir sunulur; branş uyuşmazlığı kontrol edilir; uygun günü olmayan doktorda `/schedule` isteği gönderilmeden kullanıcıya başka doktor seçmesi önerilir.

---

## 8. Otomatik Test Sonuçları

| Test Paketi | Sonuç |
|---|---|
| `pytest tests/test_schedule_dates_and_ux.py tests/test_ui.py tests/test_demo_bonus.py tests/test_presentation_ui.py tests/test_unified_e2e_ui.py -q -W error` | **30 geçti, 0 başarısız** (36.56s) |
| `ruff check src scripts tests ui docker/module2/init_module2.py` | **0 hata** (`All checks passed!`) |
| `ruff format --check src scripts tests ui docker/module2/init_module2.py` | **70 dosya formatlı** |

---

## 9. Gerçek Docker Compose HTTP Doğrulamaları

Çalışan servisler (`docker compose ps`):
- `mhrs-module2-api`: `healthy` (`127.0.0.1:8501->8001`, `127.0.0.1:8001->8001`)
- `mhrs-module3-api`: `healthy` (`127.0.0.1:8000->8000`)
- `streamlit-ui`: `healthy` (`127.0.0.1:8502->8501`)

Doğrulanan canlı HTTP çağrıları:
1. `GET http://127.0.0.1:8501/` → **HTTP 200** (Modül 2 HTML + `Modül 3 — No-Show Engine →` + `http://127.0.0.1:8502` + `Randevu planlamaya devam et`)
2. `GET http://127.0.0.1:8502/` ve `/_stcore/health` → **HTTP 200**
3. `GET http://127.0.0.1:8501/saglik` ve `8001/saglik` → **HTTP 200**
4. `GET http://127.0.0.1:8000/health` → **HTTP 200** (`status=ok`, `data_snapshot_time=2026-11-06T09:00:00+03:00`)
5. `POST http://127.0.0.1:8501/triyaj/analiz` (Kardiyoloji şikâyeti, `hasta_id=556`) → **HTTP 200** (`brans=Kardiyoloji`, `id=2`, `doktor_sayisi=1`, `guven=0.9902`)
6. `POST /triyaj/handoff` + `GET /triyaj/handoff/{token}` → oluşturma **200**, ilk tüketim **200**, tekrar deneme **404**, fazladan `metin` alanı **422**
7. `GET http://127.0.0.1:8000/api/v1/doctors/8/schedule-dates` → **HTTP 200**, ilk uygun tarih `2026-11-12`
8. `GET http://127.0.0.1:8000/api/v1/doctors/8/schedule?date=2026-11-12` → **HTTP 200** (`free_slots=14/28`)
9. `POST http://127.0.0.1:8000/api/v1/scheduling/recommendations` → **HTTP 200**, `5` taslak öneri (`simulation_only=True`, `requires_human_approval=True`, `automatically_approved=False`)
10. `POST http://127.0.0.1:8501/triyaj/analiz` (ACİL şikâyeti) → **HTTP 200** (`acil_mi=True`, `aciliyet=ACIL`, planlama akışı tetiklenmez)

---

## 10. Korunan Dosyaların SHA-256 Sonuçları

| Dosya | SHA-256 | Durum |
|---|---|---|
| `models/noshow.joblib` | `1BC489F1F004AEB17D5EC7F79C774E3ADEC18BEC57398A0F06C00507F3D71DC1` | DEĞİŞMEDİ |
| `data/mhrs.db` | `C1AD07FD23364D720343203C9DF501AE8FD4A63483AB6122BDE77E204048B0AD` | DEĞİŞMEDİ |
| `config/risk.toml` | `122F3C4DB0D89FA67D34484135E5F84F0D150564E58EA27A120A24FA127DF540` | DEĞİŞMEDİ |
| `config/scheduling.toml` | `7321ABECD3E5735C4681E2C63E5C6142181244204B99E81F0CED90B9D4B4E404` | DEĞİŞMEDİ |
| `reports/egitim.json` | `2DB63555BC8530750799D4F976935254BB4B2DD8A9C7548D6B85D3D5F4D494D0` | DEĞİŞMEDİ |
| `reports/degerlendirme/nihai_sonuc.json` | `6A04C5EBFDE005FCF628C92E63941505158E08C12E26FEDEDA24BE9A6CD83FFE` | DEĞİŞMEDİ |

---

## 11. Değiştirilen / Oluşturulan Dosyalar

- **Modül 3 API:** `src/mhrs_noshow/api/schemas.py`, `src/mhrs_noshow/api/service.py`, `src/mhrs_noshow/api/routes.py`
- **Modül 3 UI:** `ui/api_client.py`, `ui/triyaj_client.py`, `ui/e2e_flow.py`, `ui/streamlit_app.py`
- **Docker ve Script'ler:** `compose.yaml`, `scripts/docker_up.ps1`, `scripts/docker_status.ps1`, `scripts/docker_verify.ps1`
- **Dokümantasyon ve Raporlar:** `docs/DOCKER_KURULUM.md`, `docs/DOCKER_MIMARISI.md`, `reports/UX_MODULE_NAV_SCHEDULE_FIX.md`
- **Testler:** `tests/test_schedule_dates_and_ux.py`
- **Modül 2 Yerel Checkout (`../mhrs-ai-triyaj`, commit/push yapılmadı):** `triyaj/api.py`, `triyaj/web/index.html`

---

## 12. Bilinen Sınırlamalar

- Bu makinedeki yerel ağ/sertifika ortamında `docker compose build` sırasında Docker Hub `auth.docker.io` metadata isteği `x509: certificate signed by unknown authority` hatası vermiştir. Mevcut yerel `mhrs-module3-noshow:local` ve `mhrs-module2-triyaj:local` image'ları (`python:3.12.10`) ve `compose.yaml` içindeki salt okunur `:ro` kaynak bağlamaları ile canlı Docker Compose yığını eksiksiz başlatılıp doğrulanmıştır.
- Handoff token deposu yalnızca bellek içi (tek worker, 5 dakika TTL, demo amaçlı) çalışır; container yeniden başlatıldığında aktif token'lar temizlenir.
