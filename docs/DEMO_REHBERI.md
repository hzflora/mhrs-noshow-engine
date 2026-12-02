# Çevrimdışı canlı sunum rehberi

Bu sunum yalnız sentetik eğitim/simülasyon içindir. Üç bölüm gösterilir:
**kaynak SQLite takvimi**, **bağımsız fixture üzerinde gerçek model**,
**ayrı A/B/C senaryosu**. Veriler ve riskler aynı kaynaktanmış gibi sunulmaz.

## Sunumdan önce

Proje `D:\repo\mhrs-noshow-engine` altında mevcut sanal ortam,
`data/mhrs.db`, `models/noshow.joblib`, `config/`, `integration/` ve `src/`
ile hazır olmalıdır. Veri/model/venv Git dışında kaldığından yalnız Git kopyası
çevrimdışı sunuma yeterli değildir. İlk kurulum komutları README'dedir;
hazırlığı internet bulunan makinede yapın. Bu aşama modeli yeniden eğitmez.

PowerShell açıp:

```powershell
Set-Location D:\repo\mhrs-noshow-engine
$env:PYTHONIOENCODING = 'utf-8'
.\.venv\Scripts\python.exe scripts/demo_e2e.py
```

Bu tek komut bağımsız SQLite fixture'ını geçici klasörde oluşturur, kayıtlı
joblib ile tahmin yapar, mevcut öneri ve simülasyon servislerini çağırır.
Kaynak DB/model değişmez. Sonuç `reports/e2e/demo.json`, örnekler
`integration/examples/`, OpenAPI `integration/openapi*.json` içine yazılır.
Beklenen kısa çıktı:

```text
independent-e2e-v1: mevcut model p=0.24041586
Öneri: 2030-01-07T09:30:00+03:00
Kaynak risk: risk_unknown; p=null
```

Bu değer mevcut model sürümü `0.1.0-b256ccce5fd0` ve sabit fixture içindir.
Bir başarı yüzdesi değildir. Fixture kaynak şemasının yapısını kullanır;
eğitim/test/doğrulama satırlarını kullanmaz.

## Sunucuyu açma

Aynı terminalde:

```powershell
.\.venv\Scripts\python.exe -m uvicorn mhrs_noshow.demo.app:create_demo_app --factory --host 127.0.0.1 --port 8000 --workers 1
```

Terminali açık bırakın. Tarayıcıda `http://127.0.0.1:8000/docs` açın.
Bu demo factory'sinde Swagger JS/CSS/favicon yereldir; internet gerekmez.
Otomatik ReDoc bu factory'de kapalıdır. `/health` altında model/database
hazır olmalıdır. `system_time` ile `data_snapshot_time` farklı olabilir.
Kaynak veri anı 2026-11-06 09:00'dır; bugünün tarihine çevirmeyin.

## A–B: kaynak takvim ve boşluklar

Swagger'da GET `/api/v1/doctors/{doctor_id}/schedule` → **Try it out**:
`doctor_id=15`, `date=2026-11-09` → **Execute**.

Yanıtta `provenance.data_source=sqlite_sentetik`; 10 dakikalık 42 slot,
30 aktif randevu, 12 boş slot ve 1 iptal görülür. `slots` içindeki
`status=free` ve `available_for_booking=true` saatleri gösterin.
Bunlar belirli hastaya otomatik uygunluk veya kayıt hakkı vermez.

## F: bilinmeyen risk doğru davranıştır

GET `/api/v1/appointments/{appointment_id}/risk` → `appointment_id=5512`.
`status=risk_unknown`, `probability=null`, `risk_level=null`,
`reason_code=PREDICTION_WINDOW_NOT_REACHED` beklenir. Hedefin tahmin kesimi
2026-11-08 08:20, kaynak veri anından sonradır. Servis geleceği varsaymaz.
“Null, sıfır olasılık değildir” açıklamasını yapın.

## C–D–E: bağımsız fixture, gerçek model, çakışmasız öneri

GET `/api/v1/demo/e2e` → **Try it out → Execute**.
`demo_only=true`, `fixture_id=independent-e2e-v1` başlıklarını gösterin.
`independent_model_flow` içindeki:

1. `provenance.data_source=bagimsiz_fixture`; hedef 2030-01-07 09:00,
   veri/tahmin kesimi 2030-01-06 09:00 +03:00. Tam 24 saat korunur.
2. `feature_schema`: yalnız eğitimdeki 14 özellik. Hasta/randevu ID'si,
   gerçek hava, teyit, hatırlatma ve gelecek sonuçlar model girdisi değildir.
3. `prediction`: `status=known`, `probability=0.24041586135481374`,
   `risk_level=dusuk`, mevcut model sürümü. .30/.65 etiketleri demo ayarıdır.
4. `engine_input_risks`: mevcut randevular için modelden hesaplanan riskler.
   `chronological_recommendation` ilk olarak 08:30'u gösterir.
   `risk_aware_recommendation` 09:30'u, `pressure=0.7595841386451863`
   ile önerir; 08:30 komşu yükü 2.4426741210037535'tir.
5. `conflicts`: 09:00 `DOLU_SLOT` + `HASTA_CAKISMASI`; 09:15 yalnız
   `HASTA_CAKISMASI` (aynı hasta başka doktorda). Bu saatler önerilmez.
6. `alternative_probability=null`: 09:00 skoru yeni 09:30 saatine
   taşınmamıştır. Komşu yükü, önerilen adayın olasılığı değildir.

Kaynak takvimle bu fixture'ı karıştırmayın. Öneri eski randevuyu taşımaz;
veritabanına kayıt yazılmaz. Sentetik profil varsayımları ve görülmemiş
hastane kategorisi nedeniyle bu örnek model doğruluğunu ölçmez.

## Normal API'den öneri alma

POST `/api/v1/scheduling/recommendations` gövdesine
`integration/examples/recommendation.request.json` içeriğini yapıştırın.
`patient_id=556`, `doctor_id=15`, `branch_id=9`, `date=2026-11-09`,
`decision_time=2026-11-06T09:00:00+03:00`, `limit=3`.

Yanıt `mode=alternatives`, `proposals`, `reason`, kaynak provenance ve
insan onayı bayrakları içerir. Kaynakta komşu riskler bilinmiyorsa klasik
sıralamaya döner; olasılık uydurulmaz. Alternatifler birlikte atanacak plan
değildir. Batch örneği `batch.request.json` dosyasındadır.

## G–H: ayrı A/B/C simülasyonu ve onay

POST `/api/v1/simulations/compare` gövdesi:

```json
{"scenario_id":"independent-day-v1","seed":42,"repeats":100}
```

Bu, model fixture'ından ayrı, elle tanımlı riskleri olan **senaryo**dur.
`provenance.source=senaryo`, `new_forward_holdout=false` gösterin.
A ilk boş, B düşük komşu yükü, C kontrollü yedek **taslağı** stratejisidir.
A/B beşer normal öneri ve üçer atanamayan aday; C beş normal, iki yedek
taslağı ve bir atanamayan aday üretir.

C'nin `YEDEK_SIMULASYON` önerilerinde `requires_human_approval=true`,
`automatically_approved=false` gösterin. Hizmet süresi rastgeleliği normal
planlarda bile bekleme doğurabilir. `metrics` oran/süre/adet, `differences`
Monte Carlo farklarıdır; klinik iyileşme veya model test skoru değildir.
Birim tablosu ENTEGRASYON_REHBERI.md içindedir.

## Tarayıcı olmadan tüm akış

Sunucu açıkken ikinci PowerShell:

```powershell
Set-Location D:\repo\mhrs-noshow-engine
.\integration\demo_requests.ps1 -IncludeDemo
# Yalnız bağımsız model akışını daha kısa görüntülemek için:
$demo = Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/demo/e2e'
$demo.independent_model_flow.prediction | ConvertTo-Json -Depth 10
$demo.independent_model_flow.risk_aware_recommendation | ConvertTo-Json -Depth 15
```

Tekrarlanabilir gerçek HTTP kontrolü kendi yerel sunucusunu açıp kapatır:

```powershell
.\.venv\Scripts\python.exe scripts/demo_http_smoke.py
```

Bu kontrolün öncesinde `demo_e2e.py` çalıştırılmış olmalı; HTTP yanıtı diskteki
CLI çıktısıyla karşılaştırılır. Sunumu bitirirken açık Uvicorn terminalinde
**Ctrl+C** kullanın. Sonraki aşamayı veya gerçek işlemi başlatmayın.

## Sorun giderme

| Belirti | Yapılacak işlem |
|---|---|
| Python/bağımlılık yok | `.venv\Scripts\python.exe` kullanın; README kurulumunu sunum öncesi tamamlayın |
| 503 / `health=degraded` | Veri/model/konfigürasyon yollarını ve konsol kaydını kontrol edin; eğitim başlatmayın |
| `/api/v1/demo/e2e` 404 | Asıl factory açıktır; demo factory komutuyla yeniden başlatın |
| Normal risk `null` | Beklenen veri anı davranışı; bağımsız demo bölümüne geçin |
| Öneri 409 | `decision_time` veri anına eşit değil veya branş yanlış; örnek JSON'u kullanın |
| 422 | Tarih/pozitif ID/ofset/alanları OpenAPI'ye göre düzeltin |
| 8000 portu dolu | Kendi eski demo terminalini kapatın; başka süreçleri rastgele sonlandırmayın |
| Swagger boş | Demo factory ve `/demo-assets/swagger-ui-bundle.js` erişimini kontrol edin |
| PowerShell script politikası engeli | Komutları tek tek çalıştırın; sistem politikasını değiştirmek gerekli değildir |
| Fixture/model şema uyumsuz | Demosu 503 olur; elle olasılık yazmayın, kaydı inceleyin |

İnternet kesildiğinde hazırlanmış CLI, HTTP ve yerel Swagger çalışır.
Model/veri/sanal ortam dosyaları eksikse çevrimdışı ilk kurulum vaat edilmez.
Kimlik doğrulama olmayan bu sürümü ağ üzerinden erişime açmayın.
