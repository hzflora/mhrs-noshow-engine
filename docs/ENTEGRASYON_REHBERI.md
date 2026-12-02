# Grup 3 entegrasyon teslimi — Aşama 4

Bu belge **önerilen** HTTP sözleşmesidir; grup 5/6 ile karşılıklı mutabakat
henüz verilmemiştir. Önceki aşamaların Python sözleşmeleri tarihsel belgelerdir.
HTTP sınırında güncel kaynak `integration/openapi.json` ve
`docs/API_SOZLESMESI.md` dosyalarıdır. Şema v1.2 / SQLite `user_version=102`.
Yalnız sentetik eğitim/simülasyon; işlem yazılmaz, otomatik onay verilmez.

## Çalıştırma ve kaynaklar

Proje kökünde, hazırlanmış sanal ortam ve mevcut veri/model ile PowerShell:

```powershell
$env:PYTHONIOENCODING = 'utf-8'
.\.venv\Scripts\python.exe -m uvicorn mhrs_noshow.api.app:create_app --factory --host 127.0.0.1 --port 8000 --workers 1
```

Base URL `http://127.0.0.1:8000`. Bu factory'nin altı iş yolu korunmuştur.
Bağımsız model demosu ve çevrimdışı Swagger için bunun yerine:

```powershell
.\.venv\Scripts\python.exe -m uvicorn mhrs_noshow.demo.app:create_demo_app --factory --host 127.0.0.1 --port 8000 --workers 1
```

Opt-in factory yalnız `/api/v1/demo/e2e` iş yolunu ekler;
`integration/openapi-demo.json` bunu içerir. `/docs` yerel Swagger dosyalarını
kullanır. Kimlik doğrulama yoktur; yalnız **127.0.0.1** üzerinde kullanın.
Bu teslim ağ erişimine açılacak bir servis kurulumu değildir.

Model `models/noshow.joblib`, veri `data/mhrs.db`, ayarlar
`config/risk.toml`, `config/scheduling.toml`. `MHRS_DATABASE_PATH`,
`MHRS_MODEL_PATH`, `MHRS_RISK_CONFIG_PATH`, `MHRS_POLICY_PATH`,
`MHRS_EVALUATION_PATH` ile yollar değiştirilebilir; fabrika başlangıcında yüklenir.
Yalnız güvenilen yerel joblib dosyası yüklenmelidir.

## Uç noktalar ve JSON örnekleri

Tüm JSON örnekleri `integration/examples/` altında gerçek servis çağrılarından
üretilmiştir. `risk-demo.response.json` **yalnız bağımsız fixture** çıktısıdır;
normal `/appointments/9001/risk` yanıtı olduğunu varsaymayın. Kaynak DB'de
aynı sayısal kimliğin bulunması fixture kimliğini o DB'ye ait yapmaz.

| Yöntem/yol | Girdi | Yanıt/amaç | Örnek dosya |
|---|---|---|---|
| GET `/health` | Yok | `HealthResponse`: canlılık, model/database durumu, ayrı sistem/veri zamanı | OpenAPI şeması |
| GET `/api/v1/model/info` | Yok | `ModelInfoResponse`: sürüm, 14 özellik, ufuk, risk etiketleri, sınırlamalar | `model-info.response.json` |
| GET `/api/v1/appointments/{appointment_id}/risk` | Pozitif randevu ID | `RiskResponse`: bilinen veya bilinmeyen risk | `risk-unknown.response.json` |
| GET `/api/v1/doctors/{doctor_id}/schedule?date=YYYY-MM-DD` | Pozitif doktor ID, gün | `ScheduleResponse`: mesai/mola, kapasite, slotlar | `schedule.response.json` |
| POST `/api/v1/scheduling/recommendations` | `RecommendationRequest` | `RecommendationResponse`: alternatifler veya sıralı batch plan | `recommendation.*.json`, `batch.*.json` |
| POST `/api/v1/simulations/compare` | `SimulationRequest` | `SimulationResponse`: ayrı fixture A/B/C plan ve Monte Carlo metrikleri | `simulation.*.json` |
| GET `/api/v1/demo/e2e` | Yok; yalnız opt-in factory | `DemoResponse`: üç kaynağı ayrı etiketleyen sabit demo | `e2e.response.json` |

`integration/openapi*.json` içindeki `components.schemas`, tüm alanların tam
tiplerini, gerekli alanları, sınırları ve enum değerlerini içerir. Pydantic
gövde şemaları tanınmayan ek alanları reddeder. POST tahmin/atama gövdesine
elle `probability`, sonuç veya klinik öncelik alanı eklemeyin.

Risk çıktısının ana alanları `appointment_id`, `prediction_time`, `status`,
`probability`, `risk_level`, `model_version`, `reason_code`, `reason`, `provenance`.
`status=risk_unknown` ise `probability=null`, `risk_level=null` zorunludur;
bu **0 olasılık**, düşük risk veya model hatası demek değildir. Kaynak veride
5512 randevusunun 24 saat kesimi henüz gelmediğinden beklenen yanıt budur.
Model/dosya kullanılamazsa bundan farklı olarak HTTP 503 döner.

Takvimde `slots[].available_for_booking` yalnız takvim boşluğudur;
belirli hastanın uygunluğu ayrıca öneri motorunda denetlenir. Kapasitedeki
`scheduled_occupancy`, aktif randevu / hesaplanan slot sayısı oranıdır;
gerçek hizmet kullanımı değildir. Öneriler `requires_human_approval=true`,
`automatically_approved=false`, `simulation_only=true` taşır.
`alternatives` seçeneklerinden yalnız biri seçilebilir; `batch_plan` kendi
içinde bellek rezervasyonlarıyla çakışma denetimi yapar. İkisi de DB'ye yazmaz.

## Zaman ve provenance

HTTP zamanları açık UTC ofsetli ISO-8601 olmalıdır: örneğin
`2026-11-06T09:00:00+03:00`. Açık UTC girdisi İstanbul'a dönüştürülür.
Ofsetsiz HTTP tarih-saat reddedilir. `date` İstanbul takvim günüdür;
aralıklar yarı açıktır `[start,end)`. İç motor/SQLite yerel saat dilimsiz
zaman kullanır. `provenance.timezone=Europe/Istanbul` bunu açıklar.

Kaynak veri anı **2026-11-06 09:00 +03:00**; `/health.system_time` bilgisayar
saatidir, veri anını ilerletmez. Öneri `decision_time` tam olarak veri anına
eşit olmalıdır. Sonraki güne ait iptal/teyit/sonuç varsayılmaz. Mevcut
randevunun tahmin kesimi başlangıç eksi **24 saat**; başka başlangıca model
skoru taşınmaz. Yeni adayın yalnız hasta ID'sinden risk hesaplanmaz.

| Çıktı | `data_source` | `source` | Zaman/kapsam |
|---|---|---|---|
| Normal kaynak takvim/risk | `sqlite_sentetik` | `bilinmiyor` veya gerçek tahminde `model` | Kaynak veri anı |
| E2E model fixture'ı `independent-e2e-v1` | `bagimsiz_fixture` | Tahminde `model`, alternatifin kendi riskinde `bilinmiyor` | Veri anı 2030-01-06 09:00; hedef 2030-01-07 09:00 |
| A/B/C `independent-day-v1` | `bagimsiz_fixture` | `senaryo` | Ayrı sabit senaryo ve varsayımsal olasılıklar |

Bağımsız model fixture'ı eğitim/doğrulama/test kayıtlarından kopyalanmaz;
mevcut modelin çalıştığını gösterir, yeni model başarısı kanıtı değildir.
Yeni alternatifte `pressure` komşu yüküdür, adayın gelmeme olasılığı değildir.
Risk etiketi .30/.65 demo ayarıdır; sınıflandırma eşiği ve olası overbooking
politika eşiği ayrı kavramlardır. Bu teslim hiçbirini yeniden seçmez.

## İstek ve hata örnekleri

İkinci PowerShell terminalinde, sunucu çalışırken:

```powershell
Invoke-RestMethod 'http://127.0.0.1:8000/health'
Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/appointments/5512/risk'
$body = Get-Content .\integration\examples\recommendation.request.json -Raw -Encoding UTF8
Invoke-RestMethod -Method Post 'http://127.0.0.1:8000/api/v1/scheduling/recommendations' -ContentType 'application/json; charset=utf-8' -Body ([System.Text.Encoding]::UTF8.GetBytes($body))
# Tüm örnek çağrılar; -IncludeDemo yalnız demo factory ile:
.\integration\demo_requests.ps1 -IncludeDemo
```

Örnek öneri isteğinde `patient_id=556`, `doctor_id=15`, `branch_id=9`,
`date=2026-11-09`, `decision_time=2026-11-06T09:00:00+03:00` kullanılır.
Veri yeniden üretilirse örnek kimlikleri/veri anını yeniden kontrol edin.

| HTTP | Anlam/örnek | Tüketici davranışı |
|---|---|---|
| 200 | Bilinen risk, `risk_unknown`, uygun öneri veya boş öneri listesi | `status`, `reason`, provenance ve null değerleri incele |
| 400 | Kaynak veri anından önceki günü planlama | Günü/veri anını düzelt |
| 404 | Randevu/doktor/hasta/branş/takvim bulunamadı | Referansları yenile |
| 409 | Veri anı veya doktor/branş uyumsuz | Doğru snapshot ve branşla isteği yenile |
| 422 | Negatif ID, ofsetsiz zaman, bozuk tarih, fazla/çelişkili alan, desteklenmeyen senaryo | İsteği OpenAPI'ye göre düzelt |
| 503 | Model/veri/politika yok, simülasyon meşgul, demo hazırlanamadı | Bağımlılığı düzelt; meşgulse daha sonra tekrar dene |

Hatalar `{"error":{"code":"...","message":"...","details":[]}}`
biçimindedir; iç yol, SQL ve traceback istemciye verilmez. Gerçek 400/404/409/422
örnekleri `error-*.response.json` içindedir. Demo 503 davranışı pytest ile
eksik model üzerinde doğrulanmıştır. Bilinmeyen riskte 503 uydurulmaz.

## Grup 5: öncelik sıralı batch

`batch.request.json` kaynak DB'den yalnız uygunluk/çakışma referansı alan
**normal takvim örneğidir**; bağımsız model fixture'ı değildir. Gövde
`candidates=[{request_id,patient_id,duration_minutes?,allowed_window?},...]`
taşır. `patient_id` tekli modu ile `candidates` birlikte gönderilemez.
En fazla 20 aday; hasta ve talep referansları tekil; süre 1..120 dk;
süre/pencere batch'te adayın içinde olmalıdır. Girdi sırası önceliktir;
grup 3 adayı yeniden sıralamaz. Çıktı atanamayanları `request_id` ile
bildirir; atanamayan ilk aday daha düşük öncelikli uygun adayı engellemez.

Grup 5'ten beklenen: yetkili aday seçimi, klinik öncelik, tekil referanslar,
İstanbul zaman pencereleri, kullanıcı/iletişim onayı. Bu API yedek listeyi
yeniden seçmez, mesaj göndermez. Normal öneri endpoint'i yedek/çift rezervasyon
çıkarmaz; `YEDEK_SIMULASYON` yalnız açık bağımsız simülasyon çıktısıdır.

## Grup 6: metrikler ve birimler

`simulation.response.json` içinde `planning`, `metrics`, `differences`,
`assumptions`, `provenance` bulunur. Dashboard bu teslimde geliştirilmez.

| Alan/metrik | Birim ve anlam |
|---|---|
| `probability`, `both_show`, `exactly_one`, `neither_show`, `joint_upper` | 0..1 olasılık |
| `scheduled_occupancy` | Aktif randevu / hesaplanan kapasite oranı; normalde 0..1, ek rezervasyonda aşabilir |
| `pressure` | Komşu randevulardaki beklenen katılım toplamı, kişi eşdeğeri; olasılık değildir |
| `kapasite_kullanim_orani` | Simüle hizmetin normal mesai kapasitesine oranı, 0..1 |
| `bos_doktor_dk`, `fazla_mesai_dk`, `ortalama_bekleme_dk`, `toplam_bekleme_dk` | Dakika |
| `cakisma_sayisi`, `katilan_hasta`, `yedek_oneri_sayisi`, `atanamayan_talep`, `planli_cakisma_cifti`, `ayni_saat_cift_gelme` | Adet; Monte Carlo ortalaması kesirli olabilir |
| `cakisma_orani` | Katılanlar içindeki hizmet bekleyenlerin oranı, 0..1 |
| `demo_maliyet`, `expected_cost`, `cost_difference` | Doğrulanmamış demo maliyet puanı; TL değildir |
| `mc_standart_hata`, `mc_alt95`, `mc_ust95` | İlgili metriğin biriminde yalnız Monte Carlo belirsizliği |
| `gun_p05`, `gun_p95` | Simüle günlerin dağılım yüzdelikleri; model güven aralığı değildir |

Kaynak takvim doluluğu, simüle hekim kullanımı ve model kalitesi ayrı
paneller/etiketlerle sunulmalıdır. Kaynak risk bilinmiyorsa sayı veya düşük risk
renk kodu verilmemelidir. C stratejisinde daha çok doluluk, daha çok bekleme
ve çakışma pahasına olabilir; tek başına klinik fayda anlamına gelmez.

## Sorumluluklar ve mutabakat bekleyenler

Grup 1 veri/şema/snapshot, grup 3 tahmin ve salt okunur uygunluk/öneri/analiz,
grup 5 aday önceliği/iletişim, grup 6 doğru birim/kaynakla gösterim sahibidir.
Karşı ekiplerden OpenAPI sürüm onayı, null ve zaman dilimi kabulü, batch sıra
testi ve hata işleme beklenir. Kimlik doğrulama/yetkilendirme, ortak ortam,
olay zamanı/sürümleme, gerçek hizmet süreleri, klinik politika, onay akışı,
transaction/idempotency ve eşzamanlı atama henüz mutabakat konusu olarak açıktır.
Gerçek atama/iptal endpoint'i bu pakette yoktur. Kararlaştırılmamış entegrasyon
alanları kesinleşmiş gibi kullanılmamalıdır.
