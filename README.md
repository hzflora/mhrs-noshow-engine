# MHRS Akıllı Otomasyon - Modül 3

Sentetik randevularla **gelmeme olasılığı** tahmini, çizelgeleme önerileri ve
bağımsız senaryo simülasyonu. Aşama 1, 1.5, 2 ve mevcut servisleri sunan
FastAPI adaptörü tamamlandı. Model ve önceki deney raporları korunur.

Bu çıktı eğitim ve simülasyon içindir. Gerçek MHRS bağlantısı, hasta işlemi,
mesaj gönderimi veya gerçek randevu yazma/otomatik overbooking onayı içermez.
FastAPI yalnız mevcut tahmin/çizelgeleme hesaplarını ve sentetik senaryoları sunar.

## Gereksinimler ve kaynak

- [Gereksinim analizi](docs/GEREKSINIMLER.md): üç sayfalık resmî PDF'nin
  tamamı, grup bağlantıları, PDF zorunlulukları / kullanıcı istekleri / uygulama
  tercihleri ve kaynakla farklar.
- [Gerçek deney sonuçları](reports/SONUCLAR.md) ve ayrıntılı
  [JSON eğitim raporu](reports/egitim.json).
- [Referans veri deposu](https://github.com/Xaena53/mhrs-veri), incelenen commit
  `c75fd386030f21a8b5e9efaa863e88177b78c426`; şema v1.2 / `user_version=102`.
  Kaynak `external/mhrs-veri` içindedir, dosyalarına müdahale edilmez.

## Windows PowerShell kurulumu

Yeni teslim/temiz kurulum adımları ve mock/gerçek HTTP ayrımı için
[teslim kontrol listesi](docs/TESLIM_KONTROL_LISTESI.md),
[entegrasyon test planı](docs/ENTEGRASYON_TEST_PLANI.md) ve
[teslim doğrulama raporu](reports/TESLIM_DOGRULAMA.md) kullanılır.
Kilitli bağımlılıklar Windows / Python **3.12.13 ve 3.12.10** ile temiz ortamda
doğrulandı. Önceki deneyin Python 3.12.14 kaydı korunur; farklı platform veya
patch sürümünde joblib dosyasının bayt düzeyinde aynı olduğu varsayılmaz.

İlk kurulum internet ve Git gerektirir. Yeni checkout'ta `.venv`, `data/`,
`models/`, `external/` **bulunması beklenmez**. Proje kökünde, kurulu Python
3.12 ile aşağıdaki akışı kullanın. Var olan bir çalışma kopyasında eğitim
komutunu çalıştırmadan önce mevcut modeli/raporları koruyun; tam kurulum
denetimi için ayrı dizin oluşturan `scripts/clean_install_check.py` tercih edilir.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.\.venv\Scripts\python.exe -m pip install --no-deps -e .
.\.venv\Scripts\python.exe scripts/bootstrap.py --report tmp/release/bootstrap.json
.\.venv\Scripts\python.exe scripts/train.py --report tmp/release/training.json
.\.venv\Scripts\python.exe scripts/demo_e2e.py --output tmp/release/demo
.\.venv\Scripts\python.exe -m pytest -q -W error
.\.venv\Scripts\python.exe scripts/api_smoke.py --output tmp/release/api-smoke
.\.venv\Scripts\python.exe scripts/demo_http_smoke.py --output tmp/release/demo-smoke --demo-json tmp/release/demo/demo.json
```

Temiz kurulumda mevcut eğitim koduyla **yeniden model eğitimi gerekir**;
model veya veritabanı GitHub'dan gelmez. Ayrılmış test üzerinde eşik/politika
optimizasyonu yapılmaz; eski değerlendirme kilitleri silinmez. Yeni bootstrap
klonu, uzak HEAD'den bağımsız olarak kayıtlı SHA'yı detached olarak açar;
var olan farklı/dirty referans depoyu değiştirmeden reddeder.
`--report` seçenekleri tarihsel sonuç raporlarına yazılmasını önler.
Demo örnekleri kurulumdaki modelden yeniden dışa aktarılır; `integration/`
örneklerinin değişmesi eski modelin güncellendiği anlamına gelmez.

Sözleşme ve HTTP kontrollerini ayrı çalıştırma:

```powershell
.\.venv\Scripts\python.exe -m pytest -m contract -q -W error
.\.venv\Scripts\python.exe -m pytest -m http -q -W error
.\.venv\Scripts\python.exe scripts/clean_install_check.py
.\.venv\Scripts\python.exe scripts/release_audit.py
```

`contract` gerçek grup uygulaması olmayan mock tüketicilerdir. `http` kendi
127.0.0.1 Uvicorn süreçlerini açıp kapatır; gerçek mevcut modeli kullanır.
OpenAPI 3.1 yanıtlarını denetlemek için `jsonschema` yalnız geliştirme
bağımlılığı olarak eklenmiştir. Temiz kurulum komutu her çalışmada yeni
`tmp/release/clean-*` dizini, yeni venv, ağdan önbelleksiz paket kurulumu,
bootstrap/eğitim, smoke ve tüm testleri çalıştırır. Başarısız adım rapora
yazılır; yerel model/DB kopyalanmaz.

`.github/workflows/ci.yml` aynı veri/model hazırlığını Windows üzerinde
yapar; CI'de yerel artifact varmış gibi kabul edilmez. Workflow henüz
GitHub üzerinde çalıştırılmadı. Commit/push bu teslimde yapılmaz.

Python 3.11+ ve Git gerekir. Önceki deney **Python 3.12.14 / Windows** ile
doğrulandı; yeni teslim ortamları 3.12.13 ve 3.12.10'dur. Kilitli paketler için
`requirements-lock.txt` kullanın.
Dosya, bu ortamda kurulan tüm çalışma/test bağımlılıklarını sabitler;
başka Python sürümü/platform için `pyproject.toml` üzerinden yeniden çözümleme
gerekebilir. NumPy `<2.4` sınırı pandas 2.3 ile görülen uyumluluk uyarısını önler.

```powershell
Set-Location D:\repo\mhrs-noshow-engine
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.\.venv\Scripts\python.exe -m pip install --no-deps -e .
```

Python 3.11 kullanıyorsanız `py -3.11 -m venv .venv` ve
`.\.venv\Scripts\python.exe -m pip install -e '.[dev,analysis,api]'` ile uyumlu sürümleri
çözün. Aktivasyon gerekmez; `.venv` içindeki Python doğrudan çağrılır.
İlk ortam uygulamayla gelen Python 3.12.14'e bağlıydı. Uygulama güncellemesinde
bu yol kaybolabileceğinden eski `.venv` hazır varsayılmamalıdır; bağımsız
kurulu Python ile yeni sanal ortam oluşturun. Eski venv taşınabilir değildir.

## Veri hazırlama

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/bootstrap.py
```

Bootstrap kaynak yoksa klonlar, mevcut commit'in sabit SHA ile aynı ve deponun
temiz olduğunu doğrular. Uzak HEAD sonradan değişmişse sessizce farklı veriye
geçmez; hata verip durur. Şu komutları kaynak dosyaları değiştirmeden çalıştırır:

```powershell
.\.venv\Scripts\python.exe -B external/mhrs-veri/uretici/uret.py --hasta 1000 --ay 12 --tohum 42 --veri-ani '2026-11-06 09:00:00' --cikti data/csv
.\.venv\Scripts\python.exe -B external/mhrs-veri/schema/kurulum.py --csv data/csv --db data/mhrs.db
```

Ardından SQLite sürüm, `integrity_check`, `foreign_key_check` ve kaynak
deponun 106 unittest testi çalışır. Hata alt süreç çıkış koduyla görünür olur;
alternatif/sahte veri üretilmez. Bootstrap mevcut üretilmiş `data/csv` ve
`data/mhrs.db` çıktılarını yeniden oluşturur. Doğrulama hatası olursa bu çıktılar
eğitim için kullanılmamalıdır; kaynak kurulum aracı bazı bütünlük hatalarında
kurulan veritabanını bırakabilir.

CSV SHA-256'ları, kaynak SHA, Faker sürümü ve üretim ayarları
`data/manifest.json` ile `reports/veri_uretimi.json` içine yazılır.
1000 hasta / 12 ay / tohum 42 / veri anı `2026-11-06 09:00:00` / Faker 40.43.0
sabittir. Aynı ortamda iki üretimin 13 CSV özeti birebir eşit ölçüldü.
Veritabanı ve modeller Git dışında kalır; anonim toplu raporlar Git'e uygundur.

## Eğitim

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/train.py
# İsteğe bağlı dosya yolları:
.\.venv\Scripts\python.exe -X utf8 scripts/train.py --db data/mhrs.db --model models/noshow.joblib --report reports/egitim.json
```

`v_noshow_ozellikleri`, `randevular` ile `randevu_id` üzerinden birleştirilir.
IPTAL/BEKLIYOR, çifte randevu ve 24 saat önce henüz oluşturulmamış randevular
eğitim dışında kalır. Hedef `1=GELMEDI`, `0=GELDI`dir.

Sayısal özellikler: yaş, kronik hastalık bayrağı, bekleme günü, saat,
tatil yakınlığı, mesafe ve üç geçmiş sayaç.
Kategorik özellikler: cinsiyet, branş, hastane, haftanın günü ve rezervasyon kaynağı.
Hasta/randevu kimliği, hedef/durum, günlük gerçek hava, hatırlatma, teyit ve
mevcut randevunun iptal bilgileri özellik değildir. Veri türü ve eksik değer
raporları JSON'dadır; gerçek örnekte model özelliklerinde eksik bulunmamasına
karşın imputasyon katmanı eksik değerli veriyi de destekler.

Görünümün geçmiş sayaçları bağımsız sorguyla doğrulanır. Tam 24 saat sınırındaki
kayıtlar çıkarılır, yalnız tahmin anından **önceki** geçmiş kalır. Modelin
geçmişi veri anından sonraki sonuçları da kullanamaz.

Son yaklaşık %20 kronolojik testtir; aynı randevu zamanı iki parçaya bölünmez.
Testin ilk tahmin anında henüz bilinmeyecek eğitim sonuçları 24 saatlik boşlukla
ayıklanır. İlk %80'in içindeki ikinci kronolojik ayrımda modeller PR-AUC (average
precision) ile seçilir; son test seçime katılmaz. İki model de dış eğitim verisiyle
yeniden eğitilip aynı testte ölçülür. Seçilen model test verisiyle yeniden
eğitilmeden `models/noshow.joblib` içine pipeline ve metadata olarak saklanır.
Girdi DB SHA-256'sı, sürümler, seed, özellikler ve eğitim bitişi metadata'dadır.
Her test satırı kendi tahmin anındaki geçmişi kullanır; önceki test randevularının
sonuçları o anda biliniyorsa sonraki satırın geçmişine girebilir. Bu, zaman
içinde ilerleyen değerlendirmedir; tüm test dönemini tek seferde önceden tahmin
etme deneyi değildir. Model test sırasında yeniden eğitilmez.

Sayısal imputasyon medyan, kategorik imputasyon en sık değer ve bilinmeyen
kategorilere dayanıklı one-hot kodlamadır. LogisticRegression için ölçekleme
uygulanır; ormanda gerekmez. Ön işleme yalnız eğitim bölümünden öğrenilir.
PR-AUC hem AP hem trapez alanı olarak yazılır. Precision/recall/F1 eşiği 0.50,
confusion matrix sırası `[[TN, FP], [FN, TP]]`dir; pozitif sınıf gelmemedir.

## Örnek tahmin ve simülasyon

```powershell
# Veri anında 24 saatlik pencereye girmiş uygun randevu varsa:
.\.venv\Scripts\python.exe -X utf8 scripts/predict.py
# Belirli randevu:
.\.venv\Scripts\python.exe -X utf8 scripts/predict.py --randevu-id 5512
# Sabit örnek veride çalışan, açıkça seçilen dondurulmuş demo:
.\.venv\Scripts\python.exe -X utf8 scripts/predict.py --dondurulmus-simulasyon
```

Bu veri setinin `2026-11-06 09:00:00` anında uygun 24 saatlik BEKLIYOR kaydı
**yoktur**. İlk iki komutun bu örnekte erken tahmini reddetmesi beklenir.
Duvar saati kullanılmaz; veri anı sabittir.

`--dondurulmus-simulasyon`, gelecekteki randevunun 24 saat önceki anını mevcut
geçmişin değişmediği varsayımıyla oynatır. Yeni hasta sonucu/olayı uydurmaz,
veritabanını değiştirmez. Aradaki sonuçlar bilinmediğinden bu bir gerçek zamanlı
24 saat tahmini değildir; CLI açıklamayı stderr'e, dört alanlı JSON'u stdout'a
yazar. Asıl servis varsayılan olarak erken tahmini reddeder.

```json
{
  "randevu_id": 5512,
  "probability": 0.14597048117125863,
  "risk_level": "dusuk",
  "model_version": "0.1.0-b256ccce5fd0"
}
```

`PredictionService.predict(randevu_id)` özellikleri salt okunur veritabanından
çeker; hasta ID'sini modele vermez. Gelecekteki normal BEKLIYOR randevu,
tahmin anında oluşturulmuş olma ve modelin eğitim bitişinin tahmin anından önce
olması kontrolleri vardır. Modeli bir kez yükleyen ayrı servis API entegrasyonu
için hazırdır. Yalnız güvenilen yerel joblib dosyalarını yükleyin.

Risk etiketleri ve eşikleri `config/risk.toml` içindedir: `<0.30` düşük,
`0.30 <= p < 0.65` orta, `>=0.65` yüksek. Bunlar klinik doğrulaması olmayan
demo ayarlarıdır; sınıflama eşiğiyle karıştırılmamalıdır.

## Test ve kalite komutları

```powershell
.\.venv\Scripts\python.exe -m pytest -q -W error
.\.venv\Scripts\python.exe -m ruff check src scripts tests
.\.venv\Scripts\python.exe -m ruff format --check src scripts tests
.\.venv\Scripts\python.exe -m compileall -q src scripts tests
.\.venv\Scripts\python.exe -m pip check
```

Birim testleri dış ağ/klon olmadan küçük, açıkça tanımlanmış bağımsız
fixture'larla çalışır. Tüm test kümesindeki artifact ve HTTP testleri için
bootstrap/eğitim/demo hazırlığı gerekir. Test fixture'ları gerçek deneyde
kaynak veri yerine kullanılmaz.
Testler hedef, filtreler, şema, sızıntı, geçmiş zaman sınırı, bilinmeyen kategori,
imputasyon, kronolojik boşluk, eğitim, model yükleme, tahmin ve risk sınırlarını
kapsar. Kaynak deponun unittest testleri ayrıca bootstrap içinde çalışır.

## Dosya düzeni

```text
config/risk.toml                 Demo risk ayarları
docs/                           Resmî PDF ve gereksinimler
external/mhrs-veri/              Değiştirilmemiş kaynak; Git dışında
data/                           CSV, SQLite, manifest; Git dışında
models/                         Joblib; Git dışında
reports/                        Gerçek deney ve veri üretimi raporları
src/mhrs_noshow/data/            Salt okunur erişim, kalite ve geçmiş denetimi
src/mhrs_noshow/features/        Ortak özellik izin listesi
src/mhrs_noshow/training/        Ayrım, pipeline, seçim ve metrikler
src/mhrs_noshow/prediction/      Ayrı model yükleme ve tahmin servisi
scripts/                        Bootstrap, eğitim, örnek tahmin
tests/                          Pytest
```

## Olasılık, risk sıralaması ve eşik değerlendirmesi

[Model değerlendirme raporu](reports/MODEL_DEGERLENDIRME.md), 41 doğrulama
eşiğini, zamansal örnek dışı sigmoid denemesini, kalibrasyon eğrilerini,
risk gruplarını/lift'i ve dönem kaymasını içerir. CSV/JSON ve beş PNG grafik
`reports/degerlendirme/` altındadır. Ek analiz bağımlılığı için
`python -m pip install -e '.[analysis]'` veya güncel kilit dosyası kullanılabilir.

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/evaluate_model.py --stage dogrulama
.\.venv\Scripts\python.exe -X utf8 scripts/evaluate_model.py --stage test
.\.venv\Scripts\python.exe -X utf8 scripts/evaluate_model.py --stage rapor
```

Bu veri/model için ilk iki adım tamamlanmıştır; mevcut kilit üzerinde yeniden
seçim/final test reddedilir. Rapor adımı yalnız saklanan ölçümleri okur ve
tekrarlanabilir. Yeni deneyde ileri tarihli yeni holdout ayırın.

Sigmoid doğrulamada iyileşmediği için kabul edilmedi. Doğrulamada F1 için seçilen
**0.19 sınıflama eşiği yalnız değerlendirme adayıdır**; çalışan model/eğitim
komutunun 0.50 eşiği ve tahmin servisi değiştirilmedi. Risk grupları 0.30/0.65
olarak kalır; overbooking politika eşiği tanımlanmadı.

## FastAPI - önerilen grup 5/6 entegrasyonu

[HTTP sözleşmesi](docs/API_SOZLESMESI.md) ve [API doğrulama raporu](reports/API_DOGRULAMA.md).
Sözleşme karşılıklı mutabakat bekleyen **önerilen** v1'dir. API'deki POST'lar
yalnız hesaplama yapar. Model startup/lifespan sırasında bir kez yüklenir.

Windows PowerShell kurulumu ve başlatma:

```powershell
Set-Location D:\repo\mhrs-noshow-engine
.\.venv\Scripts\python.exe -m pip install -e '.[dev,analysis,api]'
# Aynı doğrulanmış ortam için alternatif:
# .\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
# .\.venv\Scripts\python.exe -m pip install --no-deps -e .
.\.venv\Scripts\python.exe -m uvicorn mhrs_noshow.api.app:create_app --factory --host 127.0.0.1 --port 8000 --workers 1
```

İkinci PowerShell penceresinde:

```powershell
Start-Process 'http://127.0.0.1:8000/docs'
Invoke-RestMethod 'http://127.0.0.1:8000/health'
Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/model/info'
Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/appointments/5512/risk'
Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/doctors/15/schedule?date=2026-11-09'

$recommendationBody = @{
  patient_id = 556; doctor_id = 15; branch_id = 9
  date = '2026-11-09'; decision_time = '2026-11-06T09:00:00+03:00'
  risk_aware = $true; limit = 5
} | ConvertTo-Json -Depth 5
Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/scheduling/recommendations' `
  -Method Post -ContentType 'application/json' -Body $recommendationBody

$simulationBody = @{
  scenario_id = 'independent-day-v1'; seed = 42; repeats = 100
} | ConvertTo-Json
Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/simulations/compare' `
  -Method Post -ContentType 'application/json' -Body $simulationBody
```

`2026-11-06T09:00:00+03:00` **sentetik veri anıdır**, bugün değildir. Başka karar
zamanı 409; açık ofsetsiz zaman 422 döner. Veri anında 5512'nin tahmin penceresi
henüz gelmediğinden risk yanıtı 200 + `risk_unknown`, probability=null'dır.
Takvim yanıtı profilleri/telefonları veya komşu hastaların kimliklerini göstermez.
Tek hasta önerileri birbirinin alternatifidir; topluca atama yapılmaz. Grup 5
sıralı batch örneği HTTP sözleşmesindedir.

Simülasyon endpoint'i yalnız açık fixture seçer. C, insan onayı gerektiren
deneysel taslaktır; onay veya randevu yazma endpoint'i yoktur. Swagger UI standart
FastAPI CDN varlıklarını kullanır; çevrimdışı ortamda OpenAPI JSON okunabilir.
Sunucuyu `Ctrl+C` ile kapatın.

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_api.py -q -W error
.\.venv\Scripts\python.exe -m pytest -q -W error
.\.venv\Scripts\python.exe -m ruff check src scripts tests
.\.venv\Scripts\python.exe -m ruff format --check src scripts tests
.\.venv\Scripts\python.exe -m compileall -q src scripts tests
.\.venv\Scripts\python.exe -m pip check
# Kendi geçici Uvicorn sürecini açar, gerçek HTTP testi yapar, sonra kapatır:
.\.venv\Scripts\python.exe -X utf8 scripts/api_smoke.py
```

Bu ortamda Starlette 1.10 TestClient'in desteklenen HTTPX2 bağımlılığı dev
ekindedir; eski HTTPX uyumluluk uyarısı filtrelenmedi. Codex Windows sandbox'ı
asyncio'nun yerel loopback soketini engelleyebilir; doğrulama izinli yerel
ortamda yapıldı. Ek dış servis gerekmez.

Kaynak yolları `create_app(Settings(...))` ile veya `MHRS_DATABASE_PATH`,
`MHRS_MODEL_PATH`, `MHRS_RISK_CONFIG_PATH`, `MHRS_POLICY_PATH`,
`MHRS_EVALUATION_PATH` ortam değişkenleriyle verilebilir. Model/ayar değişimi
sonrası servis yeniden başlatılmalıdır. Kimlik doğrulama ve ağ yayını bu yerel
demo kapsamının dışındadır.

## Aşama 4: bağımsız uçtan uca demo ve entegrasyon teslimi

[Canlı sunum rehberi](docs/DEMO_REHBERI.md),
[grup 5/6 entegrasyon rehberi](docs/ENTEGRASYON_REHBERI.md) ve
[çalıştırma raporu](reports/UÇTAN_UCA_DEMO.md).
Mevcut altı iş endpoint'i korunur. Ayrı demo factory'si gerçek joblib tahminini
kohortlardan kopyalanmamış, sabit `independent-e2e-v1` girdileriyle gösterir.
Kaynak takvim, bağımsız model fixture'ı ve ayrı A/B/C senaryosu çıktıda etiketlidir.

Hazır veri/model/sanal ortam ile çevrimdışı PowerShell:

```powershell
$env:PYTHONIOENCODING = 'utf-8'
.\.venv\Scripts\python.exe scripts/demo_e2e.py
.\.venv\Scripts\python.exe -m uvicorn mhrs_noshow.demo.app:create_demo_app --factory --host 127.0.0.1 --port 8000 --workers 1
# İkinci terminalde:
.\integration\demo_requests.ps1 -IncludeDemo
```

Bu factory'de `http://127.0.0.1:8000/docs` yerel paketlenmiş Swagger dosyaları
kullanır; `/api/v1/demo/e2e` açıkça sentetik yanıt verir. Model/veri/venv Git'te
bulunmadığından çevrimdışı sunum öncesinde bunları hazırlayın. Normal factory'nin
risk_unknown davranışı değişmez. Yalnız **127.0.0.1** üzerinde kullanın;
kimlik doğrulaması olmayan sürümü ağ erişimine açmayın.

`integration/` altında altı yolun OpenAPI'si, ayrı demo OpenAPI'si, gerçek
JSON istek/yanıtları ve PowerShell çağrıları vardır. Sözleşme mutabakat bekler.
Demo yeniden eğitim veya yeni model performansı değerlendirmesi yapmaz;
aday saati değiştiğinde eski model skorunu o saate taşımaz.

```powershell
.\.venv\Scripts\python.exe scripts/demo_http_smoke.py
.\.venv\Scripts\python.exe -m pytest -q -W error
```

E2E testleri mevcut `models/noshow.joblib`, `data/mhrs.db`, dış referans şeması
ve dışa aktarılmış `integration/` örneklerini gerektirir. Önce `demo_e2e.py`
çalıştırın. Asıl 137 test korunur; yeni 20 test mevcut modelle gerçek akışı da
doğrular. Kod, veri, önceki raporlar ve model koruma kanıtları yeni rapordadır.

## Tek Depodan Docker Compose Kurulumu (Modül 2 + Modül 3 Birleşik Sistem)

Gerçek Modül 2 (AI Triyaj) kaynak kodu `integrations/module2/` altında bu depoya
dahil edilmiştir. Temiz bir bilgisayarda başka bir depo klonlamadan, harici
klasör oluşturmadan veya elle veritabanı/model üretmeden doğrudan başlatılabilir:

```powershell
git clone https://github.com/hzflora/mhrs-noshow-engine.git
cd mhrs-noshow-engine
docker compose up -d --build
```

İlk çalıştırmada `mhrs-module3-init` ve `mhrs-module2-init` servisleri ortak
sentetik SQLite veritabanını (`user_version=102`) ve her iki modülün modellerini
kalıcı Docker volume'ları içine otomatik olarak üretir; sonraki başlatmalarda
mevcut artefaktlar korunur ve yeniden eğitim yapılmaz.

- **Modül 2 Ana Arayüz (AI Triyaj):** `http://127.0.0.1:8501`
- **Modül 3 Arayüz (No-Show Engine / Streamlit):** `http://127.0.0.1:8502`
- **Modül 3 FastAPI (Swagger):** `http://127.0.0.1:8000/docs`
- **Modül 2 FastAPI (Swagger):** `http://127.0.0.1:8001/docs`

Ayrıntılar için [Docker Kurulum Rehberi](docs/DOCKER_KURULUM.md) ve
[Docker Mimarisi](docs/DOCKER_MIMARISI.md) dosyalarına bakın.

## Streamlit canlı demo arayüzü (isteğe bağlı)

Modül 3'ün mevcut FastAPI uç noktalarını HTTP üzerinden sunan isteğe bağlı
Streamlit arayüzü `ui/streamlit_app.py` altındadır. Ayrıntılar için
[Streamlit demo rehberi](docs/STREAMLIT_DEMO.md) dosyasına bakın.

İsteğe bağlı arayüz bağımlılıklarını kurma (`requirements-lock.txt` değiştirilmez):

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-ui.txt
```

İki ayrı PowerShell terminalinde yalnızca `127.0.0.1` üzerinde çalıştırma:

```powershell
# Terminal 1 — FastAPI bağımsız demo servisi:
.\.venv\Scripts\python.exe -m uvicorn mhrs_noshow.demo.app:create_demo_app --factory --host 127.0.0.1 --port 8000 --workers 1

# Terminal 2 — Streamlit arayüzü (varsayılan API: http://127.0.0.1:8000, MHRS_API_BASE_URL desteklenir):
.\.venv\Scripts\python.exe -m streamlit run ui/streamlit_app.py --server.address 127.0.0.1 --server.port 8501
```

Arayüz model yüklemez, SQLite'a doğrudan bağlanmaz ve FastAPI'yi kendiliğinden
başlatmaz; yalnızca gerçek HTTP API yanıtlarını gösterir.

## Kalan teknik riskler

- Sentetik ve tek coğrafyalı veri gerçek hasta davranışını doğrulamaz.
  Hasta bazında farklı bir dış test yapılmadı; aynı sentetik hasta zaman içinde
  iki bölümde bulunabilir, hasta kimliği özellik olarak kullanılmaz.
- Sonuçların kayda geçtiği ayrı zaman yoktur. Geçmiş randevu sonucunun o saatte
  bilindiği, demografi ve mesafenin veri dönemi boyunca sabit olduğu varsayılır.
  Gerçek sistemde olay zamanları, profil sürümleri ve zaman damgalı hava tahmini gerekir.
- Model iptal edilmeyen normal randevular için koşullu olasılık öğrenir.
  İptal ve kısa süre önce oluşturulmuş randevular ayrı model/politika gerektirir.
- 0.50 eşiğinde LogisticRegression recall **0.0504**, RandomForest recall **0**.
  Bu eşikle operasyon kararı alınamaz. Eşik maliyeti ve kalibrasyon ayrıca,
  bağımsız doğrulamayla ele alınmalıdır; test verisiyle eşik ayarlanmadı.
- Dondurulmuş demo gelecekteki yeni olayları bilmez; gerçek 24 saatlik üretim
  tahmini için o andaki güncel veri ve izleme gerekir.
- Çizelgeleme sezgiseli ve API'nin gerçek operasyon politikası olarak kullanımı
  için ileri dönem doğrulaması, kapasite/bekleme güvenliği ve grup 4/5/6 ile
  karşılıklı sözleşme mutabakatı gerekir. Sonraki aşamaya kendiliğinden geçilmez.
