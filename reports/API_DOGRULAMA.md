# FastAPI doğrulama raporu - 28 Kasım 2026

## Sonuç ve kapsam

Mevcut PredictionService, ModelRiskProvider, load_day, alternatives, build_plan,
independent_day, strategies ve monte_carlo işlevlerinin üzerine HTTP adaptörü
eklendi. İş kuralları yeniden yazılmadı. Model yeniden eğitilmedi; aşama 1/1.5/2
metrikleri yeniden hesaplanıp eski raporlara yazılmadı. Önceki model, veri,
raporlar, kaynak kod ve test kilitleri korundu.

**137 pytest testi (91 mevcut + 46 API), 106 referans unittest ve 13 gerçek HTTP
kontrolü başarılı.** Yeni API sözleşmesi grup 5/6 ile mutabakat bekleyen
**önerilen** v1'dir. Gerçek MHRS ve gerçek hasta kullanılmadı; randevu yazma,
iptal veya otomatik overbooking onayı endpoint'i eklenmedi.

## Çalışan endpoint'ler ve gerçek HTTP kaydı

Geçici Uvicorn adresi: `http://127.0.0.1:54021`. Aşağıdaki istekler TestClient
üzerinden değil, urllib ile gerçek TCP/HTTP loopback üzerinden yapıldı.
404/409/422 satırları beklenen negatif kontrollerdir; başarısız test değildir.
Sunucu test sonunda kendi process handle'ı üzerinden kapatıldı.

| Yöntem | Gerçek istek yolu | HTTP |
|---|---|---:|
| GET | /health | 200 |
| GET | /api/v1/model/info | 200 |
| GET | /api/v1/appointments/5512/risk | 200 |
| GET | /api/v1/doctors/15/schedule?date=2026-11-09 | 200 |
| POST | /api/v1/scheduling/recommendations | 200 |
| POST | /api/v1/simulations/compare | 200 |
| POST | /api/v1/simulations/compare | 200 |
| GET | /api/v1/appointments/2147483647/risk | 404 |
| GET | /api/v1/doctors/15/schedule?date=2026-02-30 | 422 |
| POST | /api/v1/scheduling/recommendations | 409 |
| POST | /api/v1/simulations/compare | 422 |
| GET | /openapi.json | 200 |
| GET | /docs | 200 |

Tam istek/yanıtlar: `reports/api/http_smoke.json`.
Çalışan sunucudan alınan şema: `reports/api/openapi.json`.
OpenAPI altı işlev yolu içerir; /docs HTML ve Swagger UI işareti doğrulandı.
Swagger varlıklarının CDN'den tarayıcıda indirilmesi bu HTTP testinin kapsamında
 değildir; çevrimdışı istemci OpenAPI JSON kullanabilir.

## Örnek HTTP istek ve yanıtları

Aşağıdaki JSON'lar yukarıdaki gerçek çalıştırmanın kaydından alınmıştır.
"Alıntı" denilen örneklerde yalnız belirtilen alanlar gösterilir; tam yanıtlar
ham kayıttadır.

### GET /health - HTTP 200

```json
{
  "status": "ok",
  "service": "mhrs-noshow",
  "system_time": "2026-11-28T11:16:23.593931+03:00",
  "data_snapshot_time": "2026-11-06T09:00:00+03:00",
  "timezone": "Europe/Istanbul",
  "model_loaded": true,
  "database_ready": true,
  "simulation_only": true
}
```

Sistem saati, sabit sentetik veri anından ayrıdır. Veri anı bugün gibi gizlice
kullanılmaz. Health liveness 200'dür; model/veri/ayar eksikse status=degraded
olabilir. Model gerektiren hesaplar ayrıca 503 döndürür.

### GET /api/v1/model/info - HTTP 200 (alan alıntısı)

```json
{
  "model_version": "0.1.0-b256ccce5fd0",
  "model_name": "LogisticRegression",
  "supported_features": [
    "yas",
    "kronik_var",
    "bekleme_gun",
    "saat",
    "tatil_yakin",
    "mesafe_km",
    "onceki_randevu_sayisi",
    "onceki_gelmeme_sayisi",
    "onceki_iptal_sayisi",
    "cinsiyet",
    "brans_id",
    "hastane_id",
    "haftanin_gunu",
    "kaynak"
  ],
  "prediction_horizon_hours": 24,
  "risk_labels": {
    "low_threshold": 0.3,
    "high_threshold": 0.65,
    "low_label": "dusuk",
    "medium_label": "orta",
    "high_label": "yuksek",
    "clinically_validated": false
  },
  "evaluation_date": "2026-11-28",
  "contract_status": "onerilen"
}
```

Değerlendirme tarihi önceki kalite kaydından okunur; dosya yok/bozuksa null ve
sınırlama açıklaması döner. Dosya mtime'ı veya bugünün tarihi model değerlendirme
tarihi diye kullanılmaz. Risk etiketleri yalnız demo ayarıdır.

### GET /api/v1/appointments/5512/risk - HTTP 200

```json
{
  "appointment_id": 5512,
  "prediction_time": "2026-11-08T08:20:00+03:00",
  "status": "risk_unknown",
  "probability": null,
  "risk_level": null,
  "model_version": "0.1.0-b256ccce5fd0",
  "reason_code": "PREDICTION_WINDOW_NOT_REACHED",
  "reason": "24 saat önceki tahmin anına henüz ulaşılmadı.",
  "provenance": {
    "source": "bilinmiyor",
    "data_source": "sqlite_sentetik",
    "data_time": "2026-11-06T09:00:00+03:00",
    "decision_time": "2026-11-06T09:00:00+03:00",
    "timezone": "Europe/Istanbul",
    "model_version": "0.1.0-b256ccce5fd0",
    "simulation_only": true
  }
}
```

Bu veri anında uygun 24 saatlik BEKLIYOR kaydı bulunmadığından gerçek HTTP
örneği bilinmiyor riskidir. Sayı uydurulmadı ve frozen_simulation açılmadı.
`prediction_time`, randevudan 24 saat önceki özellik kesimidir;
`provenance.decision_time` sabit veri anıdır. Yeni gerçek model performansı
ölçülmedi. Geçerli 0.25 ve **0.0** yanıtları izole test fixture modelinden
üretildi; bunlar mevcut eğitilmiş modelin ölçümü olarak sunulmaz.

### GET /api/v1/doctors/15/schedule?date=2026-11-09 - HTTP 200 (alıntı)

```json
{
  "doctor_id": 15,
  "date": "2026-11-09",
  "hours": {
    "start": "2026-11-09T08:00:00+03:00",
    "end": "2026-11-09T16:00:00+03:00"
  },
  "breaks": [
    {
      "start": "2026-11-09T12:00:00+03:00",
      "end": "2026-11-09T13:00:00+03:00"
    }
  ],
  "slot_minutes": 10,
  "capacity": {
    "computed_slots": 42,
    "declared_slots": 42,
    "declared_capacity_matches": true,
    "active_bookings": 30,
    "cancelled_bookings": 1,
    "occupied_slots": 30,
    "free_slots": 12,
    "scheduled_occupancy": 0.7142857142857143,
    "conflict_count": 0,
    "outside_or_off_grid_count": 0
  },
  "provenance": {
    "source": "bilinmiyor",
    "data_source": "sqlite_sentetik",
    "data_time": "2026-11-06T09:00:00+03:00",
    "decision_time": "2026-11-06T09:00:00+03:00",
    "timezone": "Europe/Istanbul",
    "model_version": "0.1.0-b256ccce5fd0",
    "simulation_only": true
  }
}
```

Dolu/boş/past slot listesi tam yanıttadır. Doktor-gün slot_dk değeri kullanılır;
42 slot, 30 aktif ve 1 iptal kayıt, 12 boş slot bu veriyle ölçüldü. Plan doluluğu
hekim hizmet kullanımı değildir. Yanıt diğer hastaların kimlik/profil/iletişim
bilgilerini içermez. Molaya veya dolu aralığa normal öneri üretilemez.

### POST /api/v1/scheduling/recommendations - HTTP 200

Gerçek istek:

```json
{
  "patient_id": 556,
  "doctor_id": 15,
  "branch_id": 9,
  "date": "2026-11-09",
  "decision_time": "2026-11-06T09:00:00+03:00",
  "limit": 3
}
```

Yanıtın ilk önerisi ve alan alıntısı:

```json
{
  "mode": "alternatives",
  "reason": "Normal, çakışmasız öneriler; mevcut kayıtlar değiştirilmedi.",
  "provenance": {
    "source": "bilinmiyor",
    "data_source": "sqlite_sentetik",
    "data_time": "2026-11-06T09:00:00+03:00",
    "decision_time": "2026-11-06T09:00:00+03:00",
    "timezone": "Europe/Istanbul",
    "model_version": "0.1.0-b256ccce5fd0",
    "simulation_only": true
  },
  "automatically_approved": false,
  "requires_human_approval": true,
  "simulation_only": true,
  "proposal_count": 3,
  "first_proposal": {
    "request_id": "patient-alternatives",
    "doctor_id": 15,
    "window": {
      "start": "2026-11-09T08:00:00+03:00",
      "end": "2026-11-09T08:10:00+03:00"
    },
    "kind": "NORMAL",
    "reason": "Mesai/mola, branş, hasta ve doktor çakışması kontrol edildi. Risk eksik veya klasik strateji; olasılık uydurmadan ilk uygun saat.",
    "provenance": {
      "source": "bilinmiyor",
      "data_source": "sqlite_sentetik",
      "data_time": "2026-11-06T09:00:00+03:00",
      "decision_time": "2026-11-06T09:00:00+03:00",
      "timezone": "Europe/Istanbul",
      "model_version": "0.1.0-b256ccce5fd0",
      "simulation_only": true
    },
    "pressure": null,
    "pair_analysis": null,
    "requires_human_approval": true,
    "automatically_approved": false,
    "simulation_only": true
  }
}
```

Alternatifler birbirinin yerine geçer; hepsi topluca atanmaz. Sıralı batch
aday girdisi ayrı modda mevcut build_plan ile bellekte rezerve edilerek
birbirine çakışmayan normal taslaklar üretir. Hasta profili DB'den okunur,
HTTP yanıtına taşınmaz. Grup 5 öncelik sırası korunur. Yeni hastaya yalnız
kimliğinden olasılık hesaplanmaz; aday risk kaynağı bilinmiyor kalır.

### POST /api/v1/simulations/compare - HTTP 200 (alan alıntısı)

```json
{
  "scenario_id": "independent-day-v1",
  "seed": 42,
  "repeats": 10
}
```

```json
{
  "scenario_id": "independent-day-v1",
  "seed": 42,
  "repeats": 10,
  "capacity": 1,
  "strategies": [
    "A",
    "B",
    "C"
  ],
  "metric_record_count": 39,
  "difference_record_count": 26,
  "provenance": {
    "source": "senaryo",
    "data_source": "bagimsiz_fixture",
    "data_time": null,
    "decision_time": "2030-01-06T08:00:00+03:00",
    "timezone": "Europe/Istanbul",
    "model_version": null,
    "simulation_only": true
  },
  "new_forward_holdout": false,
  "automatically_approved": false
}
```

Aynı seed/istekle iki gerçek HTTP yanıtı birebir eşitti. Bu hesap yeni bir
bağımsız ileri dönem performansı değildir; fixture riskleri senaryo girdisidir.
C yalnız insan onayı gerektiren taslaklar içerir. HTTP hesapları DB, model,
önceki rapor veya yeni bir simülasyon çıktı dosyasına yazmaz. CPU kapsamı 2..1000
tekrar ve süreç başına tek aktif simülasyonla sınırlandı; ikinci eşzamanlı
simülasyon 503 + Retry-After alır. Son durum izole testte doğrulandı.

## Hata davranışları

### HTTP 404: GET /api/v1/appointments/2147483647/risk

```json
{
  "error": {
    "code": "APPOINTMENT_NOT_FOUND",
    "message": "Randevu bulunamadı.",
    "details": []
  }
}
```

### HTTP 422: GET /api/v1/doctors/15/schedule?date=2026-02-30

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "İstek doğrulanamadı.",
    "details": [
      {
        "location": [
          "query",
          "date"
        ],
        "message": "Input should be a valid date or datetime, day value is outside expected range",
        "type": "date_from_datetime_parsing"
      }
    ]
  }
}
```

### HTTP 409: POST /api/v1/scheduling/recommendations

```json
{
  "error": {
    "code": "DECISION_TIME_MISMATCH",
    "message": "Karar zamanı sentetik veri anıyla aynı olmalı; gelecekteki olaylar varsayılmadı.",
    "details": []
  }
}
```

### HTTP 422: POST /api/v1/simulations/compare

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "İstek doğrulanamadı.",
    "details": [
      {
        "location": [
          "body",
          "scenario_id"
        ],
        "message": "Input should be 'independent-day-v1'",
        "type": "literal_error"
      }
    ]
  }
}
```

Ek TestClient kontrolleri: olmayan doktor/hasta/takvim 404; geçmiş gün 400;
doktor-branş çelişkisi veya geçmiş/gelecek karar zamanı 409; açık ofsetsiz zaman,
geçersiz ID/tarih/limit, sonuç veya onay alanı enjeksiyonu 422; kullanılamayan
model/DB/politika veya tanınmayan tahmin girdisi hatası 503. Eksik model özelliği
ve uygun olmayan mevcut randevu 200 + risk_unknown; probability ve etiket null.

Model yükleme hatası ve geçersiz model metadatası fixture ile test edildi;
gerçek model dosyası bozulmadı/taşınmadı. Beklenmeyen hata 500 genel zarfla
döner. SQL, dosya yolu, traceback ve doğrulamanın ham kullanıcı girdisi istemciye
sızmaz. 405 yanıtında Allow başlığı korunur. Boş uygunluk listesi 200'dür;
olmayan nesne ile karıştırılmaz. Risk=0.0 bilinen bir sonuçtur, unknown değildir.

## Mimari ve yaşam döngüsü

- `create_app(Settings(...))` I/O yapmadan uygulama oluşturur. Lifespan'da bir
  ModelRiskProvider/PredictionService yüklenir; istek başına yeniden yüklenmez.
  Bu davranış fixture yükleyici sayacıyla sınandı. Yeniden başlatılan her worker
  kendi modelini bir kez yükler.
- FastAPI dependency injection, testte servis override ve kaynak yolları
  enjeksiyonu sağlar. Route, Pydantic şema, servis adaptörü ve hata katmanları
  ayrıdır; kalıcı DB session veya yeni optimizasyon altyapısı eklenmedi.
- Bağlantılar mevcut connect(mode=ro) üzerinden açılır/kapanır. Schedule profili
  içermeyen özet üretir; öneri motorunun mevcut sert kısıtları korunur.
- HTTP açık ofsetli zamanları İstanbul'a dönüştürür. Snapshot dışı karar anı
  reddedilir; tarihsel/future replay için olay geçmişi olmadığı belgelenmiştir.
- Sınıflama 0.19, demo etiket 0.30/0.65 ve mevcut ayrı birlikte gelme kısıtı
  birbirine bağlanmadı; hiçbir onay/yazma özelliği eklenmedi.

## Test ve kalite sonuçları

| Kontrol | Sonuç |
|---|---|
| Mevcut pytest | 91 geçti |
| Yeni API pytest | 46 geçti |
| Toplam pytest | 137 geçti, 0 başarısız; -W error |
| Referans unittest | 106 geçti, 0 başarısız |
| Ruff lint | Başarılı |
| Ruff format | 40 dosya uygun |
| compileall | Çıkış 0 |
| pip check | No broken requirements found |
| Gerçek HTTP | 13 kontrol başarılı, sunucu kapatıldı |
| Deterministik HTTP simülasyonu | İki aynı istek, aynı yanıt |
| Korunan içerik SHA-256 | 139 dosya aynı |

İzole fixture'lar: geçerli/sıfır/unknown risk, eksik özellik, zaman dışı tahmin,
çalışma/mola/dolu slot, diğer hekimde hasta çakışması, boş sonuç, batch sıra ve
çakışma, veri anı uyuşmazlığı, UTC dönüşümü, kaynak yükleme hataları, gizlilik,
OpenAPI, salt okunur POST ve hiçbir harici servis gerektirmeyen simülasyon.

Koruma kaydı `reports/api/kalite_kontrolleri.json` içindedir. Model, CSV/SQLite,
önceki rapor ve kilitler ile mevcut iş kodu/testleri değişmedi. İlk snapshot'ın
5 adet otomatik üretilen `.egg-info` dosyası iş verisi sayılmadı; bunların
PKG-INFO/requires/SOURCES dosyaları bağımlılık kurulumu nedeniyle beklenen
şekilde yeniden üretildi. Diğer 139 korunan içerik
birebir aynıdır. Önceki deney sonuçları üzerine yazılmadı.

Çözülen ortam durumları: ilk TestClient denemesi Windows sandbox asyncio
loopback başlangıcında takıldı; izinli yerel ortamda geçti. Eski HTTPX uyumluluk
uyarısı desteklenen HTTPX2 test bağımlılığıyla giderildi; uyarı filtrelenmedi.
Editable kurulumun sandbox geçici yol hatası izinli kurulumla giderildi.
Başarısız test kalmadı. Yeni uygulama koduna platform socket workaround'u eklenmedi.

| Doğrulanan paket | Sürüm |
|---|---|
| fastapi | 0.165.0 |
| pydantic | 2.14.4 |
| starlette | 1.10.0 |
| uvicorn | 0.54.0 |
| httpx2 | 2.16.2 |

## Dosyalar, komutlar ve entegrasyon ihtiyaçları

Yeni: `src/mhrs_noshow/api/` altında app, routes, schemas, service, settings,
exceptions ve paket dosyası; `tests/test_api.py`, `scripts/api_smoke.py`,
`docs/API_SOZLESMESI.md`, bu rapor ve `reports/api/` HTTP/OpenAPI/kalite kayıtları.
Güncellenenler: README, pyproject ve requirements-lock (API/test bağımlılıkları).

```powershell
.\.venv\Scripts\python.exe -m pip install -e '.[dev,analysis,api]'
.\.venv\Scripts\python.exe -m uvicorn mhrs_noshow.api.app:create_app --factory --host 127.0.0.1 --port 8000 --workers 1
# Ayrı PowerShell penceresinde: http://127.0.0.1:8000/docs
.\.venv\Scripts\python.exe -m pytest -q -W error
.\.venv\Scripts\python.exe -m ruff check src scripts tests
.\.venv\Scripts\python.exe -m ruff format --check src scripts tests
.\.venv\Scripts\python.exe -m compileall -q src scripts tests
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -W error -X utf8 scripts/api_smoke.py
```

Grup 5 aday referansı/öncelik, grup 6 metrik birimleri, hata kodları ve JSON
alanları üzerinde karşılıklı mutabakat gereklidir. Henüz gerçek yedek liste,
chatbot, hasta onayı veya atomik atama entegrasyonu yoktur. Kimlik doğrulama ve
kurum ağı yayını bu yerel demo kapsamının dışındadır. Model kalibrasyonu,
sonuçların bilinme zamanı, profil/takvim sürümleri ve ileri dönem dış geçerlilik
sınırlamaları sürer. Mevcut PredictionService ValueError mesajları güvenli hata
kodlarına izin listesiyle çevrilir; gelecekte typed domain exception sözleşmesi
karşılıklı sabitlenmelidir. Tanınmayan hatada skor üretilmez.

Birincil yöntem kaynakları: [FastAPI lifespan](https://fastapi.tiangolo.com/advanced/events/)
ve [TestClient](https://fastapi.tiangolo.com/tutorial/testing/).
Gerçek MHRS bağlantısı, gerçek hasta, push veya sonraki aşama çalışması yoktur.
