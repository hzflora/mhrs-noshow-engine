# Teslim doğrulaması — 2 Aralık 2026

## Sonuç ve kapsam

Kaynak kod teslimi için sözleşme, gerçek HTTP, temiz kurulum ve Git denetimleri
eklendi. Mevcut ML modeli, eşikler, çizelgeleme iş kuralları ve değerlendirme
sonuçları değiştirilmedi. Yeniden eğitim yalnız yeni geçici çalışma alanlarında,
mevcut eğitim koduyla kurulum gereği yapıldı. Gerçek grup 2/5/6 uygulamaları
elde olmadığından **canlı ekip entegrasyonu tamamlandı iddiası yoktur**.

Çalışma alanında **201 pytest testi** geçti: eski 157 + yeni 44.
Referans deponun **106 testi** ayrıca geçti. Ruff, format, compileall ve
pip check başarılı. Nihai Python 3.12.13 temiz kurulumunda da 201 test,
referans testleri ve iki gerçek HTTP smoke akışı başarılıdır.

CI hedefi Python 3.12.10 ile ayrı temiz kurulumda da **201 test**,
106 referans testi ve 13 + 18 HTTP smoke isteği geçti; kanıt
`teslim/temiz-kurulum-ci-python.json` dosyasındadır. GitHub Actions workflow'u
yerel olarak hazırlanmıştır; **GitHub üzerinde çalıştırılmadı**.
Commit, stage veya push yapılmadı.

## İnceleme ve değişiklikler

README, pyproject, kilit, API/entegrasyon/demo belgeleri, mevcut testler,
bootstrap/eğitim/tahmin/API/scheduling kodları incelendi. İş modülleri yeniden
tasarlanmadı. Kaydedilmiş altı/yedi yollu OpenAPI şemaları temel alındı.

| Dosya | Değişiklik |
|---|---|
| `tests/contract_support.py`, `test_contracts.py` | OpenAPI 3.1 / JSON Schema 2020-12 ve mock tüketici kuralları |
| `tests/http_support.py`, `test_release_http.py` | Kendi Uvicorn süreçleriyle gerçek HTTP; mevcut joblib, kaynak ve bağımsız SQLite |
| `tests/test_release_audit.py` | Kaynak data modülü ile üretilen veri ayrımı; sır içeriğinin rapora sızmaması; ignore kuralları |
| `scripts/clean_install_check.py` | Yeni dizin/venv, önbelleksiz kurulum, sabit veri, mevcut eğitim, smoke ve tüm kalite kontrolleri |
| `scripts/release_audit.py` | Salt okunur Git teslim adayları, boyut, ignore ve sınırlı sır deseni taraması |
| `scripts/bootstrap.py` | Yeni klonu sabit SHA'ya detached checkout; tarihsel raporu ezmemek için `--report` |
| `scripts/demo_http_smoke.py` | Başka demo çıktı yolunu okumak için `--demo-json`; varsayılan akış korunur |
| `integration/metric-units.json` | Grup 6 için önerilen makinece okunabilir metrik birimleri |
| `pyproject.toml`, `requirements-lock.txt` | Yalnız geliştirme için jsonschema; pytest marker tanımları |
| `.gitignore` | Venv, kişisel ayar ve sır dosyası kuralları genişletildi |
| `.github/workflows/ci.yml` | Windows/Python, kilitli paketler, bootstrap/eğitim, tüm testler ve smoke |
| `docs/TESLIM_KONTROL_LISTESI.md`, `docs/ENTEGRASYON_TEST_PLANI.md`, README | Temiz kurulum, teslim sınırı ve canlı kabul adımları |

JSON Schema'yı elle yeniden uygulamak yerine yalnız test bağımlılığı
`jsonschema==4.26.0` eklendi. Beş yeni kilit girdisi jsonschema ve onun
attrs/jsonschema-specifications/referencing/rpds-py bağımlılıklarıdır.
Mevcut 43 paket sürümü değiştirilmedi. Çalışma zamanı ML/API bağımlılıkları
ve yeni endpoint sayısı değişmedi.

## Mock tüketici sözleşme sonuçları

**19 ek test**, TestClient ve izole API fixture'ıyla geçti. Bu fixture'ın
tahmin sağlayıcısı mock'tur; gerçek model başarısı veya gerçek ekip uygulaması
kanıtı değildir. Önceki 46 API regresyon testi de korunmuş TestClient testleridir.

- Grup 2: geçerli branş, 0/negatif/string ID, bulunamayan branş ve
  hekim/branş uyumsuzluğu; beklenen 200/422/404/409 gövdeleri.
- Grup 5: tek slot için sırayı ters çevirme, dış önceliğin korunması,
  tekil request_id/patient_id, atanmayanlar, hekim/hasta çakışması ve
  eşit/ters zaman aralıkları.
- Grup 6: bilinen/sıfır/bilinmeyen risk, null semantiği, kapasite ve
  kaynak ayrımı, 13 metrik/birim, A/B/C ve onay bayrakları.
- Bozulmuş mock yanıtta 1.1 olasılık, eksik provenance ve ofsetsiz zaman
  OpenAPI tabanlı doğrulayıcı tarafından gerçekten reddedildi.

Doğrulayıcı uygulama DTO'sunu yeniden üretmez; teslim edilmiş
`integration/openapi*.json` dosyasından tip/alan/ref/sınır/enum doğrular.
OpenAPI'nin ifade etmediği sıra, null/status ve kaynak iş kuralları ayrıca
mock tüketicilerle denetlenir. Birim haritası öneridir, karşı ekip onayı değildir.

## Gerçek HTTP entegrasyon sonuçları

**22 yeni test, 40 gerçek HTTP isteği** başarılı. TestClient kullanılmadı;
yalnız 127.0.0.1 üzerinde açılan Uvicorn süreçleri urllib ile çağrıldı.
Model sağlayıcısı mock edilmedi; mevcut joblib pipeline kullanıldı.

İki normal durum sunucusu vardır: kaynak SQLite ile demo factory; ayrı
bağımsız fixture DB'siyle normal API factory. Diğer iki sunucu model veya DB
yolunun bulunmamasını sınadı. Tüm kendi süreçleri test sonunda kapatıldı.

| Senaryo | Denetlenen sonuç |
|---|---|
| Health ve model bilgisi | Şema, model/database hazır bilgileri, 24 saat ufku |
| Kaynak bilinmeyen risk | 200, risk_unknown, probability/risk_level null, bilinmiyor kaynağı |
| Normal endpoint'te bilinen risk | Yeni bağımsız 9001 kaydı, gerçek model; demo tahminiyle aynı probability ve sürüm |
| Bağımsız model demosu | demo_only, fixture kaynağı, provenance, cache tekrarı ve onay bayrakları |
| Takvim ve alternatifler | Kapasite, boşluklar, NORMAL türü ve yeni aday için bilinmeyen risk |
| Batch | Aynı boş slota iki uygun aday; ters sırada kazanan değişir, diğeri atanmayanlarda |
| Çakışma | Dolu hekim saati ve aynı hastanın diğer hekim randevusu önerilmez |
| Branş doğrulama | Kaynak hekim/branş uyumsuzluğu 409; bulunamayan branş 404 |
| Geçersiz girdiler | Yinelenen ID, ofsetsiz zaman, ters pencere, elle probability, negatif ID 422 |
| Kaynak/gün hatası | Olmayan randevu 404, geçmiş gün 400, yanlış karar anı 409 |
| A/B/C | Aynı seed'de eşit çıktı, 39 metrik, kaynak senaryo, otomatik onay false |
| Eksik model veya DB | Health degraded; bağımlı çağrılar güvenli 503; bağımsız senaryo çalışıyor |

Her JSON yanıtı doğru durum kodunun kaydedilmiş OpenAPI şemasına karşı
doğrulandı; yalnız HTTP 200 kontrolü yapılmadı. Hata gövdeleri iç yol,
traceback veya ham kullanıcı girdisi taşımadı.

HTTP sürerken kaynak DB'ye mevcut `connect()` üzerinden UPDATE girişimi
`readonly` hatasıyla reddedildi. Kaynak DB'nin test öncesi ve sonrası SHA-256'sı
aynı. API'de atama/iptal/yazma endpoint'i yoktur.

Tam test modülü sayıları `teslim/test-ozeti.json`; HTTP kayıtlarının
kısa özeti, kaynak log özetleri ve SHA'lar `teslim/http.json` içindedir.
Ham, tekrarlı yanıtlar `tmp/release/` altında Git dışında bırakıldı.

## Temiz kurulum sonucu ve tekrar üretilebilirlik

İlk Python 3.12.13 denemesi 192 testle; son kaynak sürümüyle ikinci deneme
**201 testle** başarılı oldu. Her denemede ayrı `tmp/release/clean-*` dizini
kullanıldı. Başlangıçta `.venv`, `data`, `models`, `external` yokluğu denetlendi.
Yalnız Git teslim adayları kopyalandı; yerel SQLite/joblib veya eski venv
kullanılmadı. Yeni venv'in user-site ve modül yolu kontrol edildi.

`pip install --no-cache-dir -r requirements-lock.txt` paketleri ağdan kurdu.
48 kilitli paket sürümü importlib metadata ile birebir kontrol edildi.
Kaynak repo yeni klonlandı ve
`c75fd386030f21a8b5e9efaa863e88177b78c426` commit'ine detached geçildi.
Bootstrap 1000 hasta / 12 ay / seed 42 / sabit veri anı ile CSV ve DB üretti,
SQLite bütünlüğü ve 106 kaynak testi geçti.

**Temiz kurulumda model yeniden eğitilmelidir.** Mevcut `train.py` aynı
kronolojik ayırma ve seçim koduyla çağrıldı. Yeni bir eşik/model/politika
araması yapılmadı; `evaluate_model.py` çalıştırılmadı ve mevcut test kilitleri
silinmedi. Eğitim raporu `tmp/release/training.json`, veri raporu ayrı yoldadır.
Bağımsız demo hazırlandı; API smoke **13**, demo smoke **18** gerçek isteği geçti.

Yeni ortam Python 3.12.13 / Windows 11 / SQLite 3.50.4'tür. Eski kayıttaki
Python 3.12.14 ve DB başlığındaki SQLite yazıcı 3.53.1 farklıdır:

| Karşılaştırma | Ölçülen sonuç |
|---|---|
| Kaynak commit, seed, Faker ve kilitli kütüphaneler | Beklenen sürümler |
| 13 CSV SHA-256 | Eski kaynakla birebir aynı |
| SQLite tablo satırları | Salt okunur içerik özetleri birebir aynı |
| SQLite fiziksel dosyası | Yalnız 98/99 numaralı sıfır tabanlı başlık baytları farklı |
| DB writer sürümü | 3053001 → 3050004 |
| Joblib bayt özeti | Eski modelden farklı; metadata/DB fiziksel kimliği değişti |
| İki 3.12.13 temiz kurulumunun yeni joblib'i | Birbirleriyle aynı SHA ölçüldü |
| Bağımsız örnek olasılık | Her iki modelde 0.24041586135481374 |

Mevcut model sürümü `0.1.0-b256ccce5fd0`; 3.12.13 yeniden kurulum sürümü
`0.1.0-7c1e26a92974`. Kimlik mevcut kodda fiziksel DB SHA'sını içerdiği için
aynı tablo verisi farklı SQLite başlığında farklı model kimliği üretir.
Bu kimlik algoritması değiştirilmedi. Tek örnekte aynı olasılık ölçülmesi
genel model eşitliği veya yeni bağımsız performans kanıtı sayılmadı.

İki 3.12.13 kurulum kanıtı `teslim/temiz-kurulum-ilk.json` ve
`teslim/temiz-kurulum.json`; Python 3.12.10 denetimi ayrı JSON'dadır.
Tüm adım komutları/çıkış kodları/süreleri/log SHA'ları kayıtlarda bulunur.
Tarihsel raporlar geçici çalışma kopyalarında da değişmeden kaldı.

| Nihai denetim ortamı | pytest | Diğer kapılar |
|---|---:|---|
| Mevcut kaynak/model, ayrı Python 3.12.13 denetim venv'i | 201 / 24.05 sn | 106 referans; kalite temiz |
| Sıfırdan Python 3.12.13 / SQLite 3.50.4 | 201 / 20.29 sn | 48 kilit sürümü, bootstrap, referans, 13 + 18 smoke, kalite temiz |
| Sıfırdan Python 3.12.10 / SQLite 3.47.1 | 201 / 20.09 sn | Aynı kapıların tamamı başarılı |

3.12.10 kurulumunda da CSV'ler/tablo içerikleri aynı ve fiziksel DB farkı
yalnız aynı iki başlık baytıdır; writer sürümü 3047001'dir. Demo olasılığı
yine 0.24041586135481374 ölçüldü. Farklı Python derlemelerinde joblib
baytlarının aynı olacağı varsayılmadı.

## GitHub kaynak paketi ve CI

`git status` üzerinde mevcut proje dosyaları untracked durumdadır;
bu görevde stage/commit/push yapılmadı. Git teslim adayları
`git ls-files --cached --others --exclude-standard` ile salt okunur incelendi.
`teslim/github-hazirlik.json` dosya/byte/SHA envanterini içerir.

Dahil: src/scripts/tests/config, README/pyproject/kilit, dokümantasyon/PDF,
OpenAPI/anonim örnekler, küçük toplu raporlar ve CI workflow.
Yaklaşık 2 MB yerel Swagger varlığı çevrimdışı demo gereği lisans/NOTICE ile
bilinçli dahil tutulur. 5 MiB üzeri aday dosya bulunmadı.

Hariç: `.venv*`, data/SQLite, models/joblib, external repo, tmp/cache/build,
egg-info, ham kurulum logları, `.env`, anahtar/sertifikalar ve kişisel IDE/
Codex/AWS ayarları. Ignore denemeleri başarılı; yüksek güvenli token/özel
anahtar deseni taramasında bulgu yok. Bu sınırlı tarama insan kaynak/sır
incelemesinin yerine geçtiği iddiası taşımaz.

Workflow Windows üzerinde paket kurulumu, Ruff/format, sabit commit bootstrap,
mevcut eğitim, demo hazırlığı, tüm pytest, HTTP smoke, compileall ve pip check
yapar. Yerel model/veri dosyalarını var saymaz; yalnız pip cache kullanır.
Yetki `contents: read`, checkout credential kalıcılığı kapalıdır.

GitHub Windows Python kataloğunda 3.12.13 paketi bulunmadığı doğrulandı;
CI için mevcut 3.12.10 seçildi. Yerel dağıtım testi GitHub runner'ının kendisi
değildir. Kaynaklar: [GitHub Python manifesti](https://raw.githubusercontent.com/actions/python-versions/main/versions-manifest.json),
[GitHub Python CI rehberi](https://docs.github.com/en/actions/tutorials/build-and-test-code/python),
[jsonschema doğrulayıcı](https://python-jsonschema.readthedocs.io/en/stable/validate/).

## SHA-256 koruması

149 eski dosyalık başlangıç kaydı alındı. Gerekli, açıklanmış üç değişiklik:
`bootstrap.py`, `demo_http_smoke.py` ve bağımlılık kilidine test girdileri.
Kalan **146/146 korunan dosya aynı**; eski test dosyalarının tamamı aynı.
README/pyproject/.gitignore teslim dokümantasyonu/yapılandırması olarak güncellendi.
İş kurallarının olduğu `src/`, ayarlar, eski metrikler ve test kilitleri korunur.

Mevcut model SHA:
`f52c4316d2fe74bddda5b4111155885e20b78e39ebd62d2223abb462621ae13c`.

Mevcut DB SHA:
`58444ae1e6366aa6c25a079964337608051a990c7bf6450cac0e9137ae47d295`.

Tam başlangıç/son özetler ve izinli değişiklik ayrımı `teslim/koruma.json`.
Referans repo çalışma ağacı temizdir. Sanal ortamlar, eğitim kopyaları ve
ham loglar Git dışında kalır.

## Başarısızlıklar ve sınırlamalar

1. Eski `.venv` kaldırılmış uygulama Python 3.12.14 yoluna bağlı olduğundan
   başlamadı. Mevcut `.venv` değiştirilmedi; denetim yeni 3.12.13 ortamı ve
   temiz çalışma alanlarıyla yapıldı. Kullanıcı yeni kurulumda bağımsız Python
   kurmalı; uygulamanın özel Python yolunu veya başka makinenin venv'ini taşımamalı.
2. `uv` kataloğunda 3.12.14 indirmesi bulunamadı; 3.12.13 kullanıldı.
   Offline venv seed denemesinde pip önbellekte yoktu; standart ensurepip ile
   yerel denetim ortamı hazırlandı. Gerçek temiz kurulumlar önbelleksiz ağ kurulumudur.
3. Sandbox içindeki editable build, geçici yolun GUID süslü parantezlerinde
   setuptools hatası verdi. İzinli yerel ortamda aynı kurulum başarılı;
   uygulama/paket kaynaklarında buna özel workaround eklenmedi.
4. İlk ek test çalıştırması 34 geçti / 1 başarısızdı. Testin öncelikli adayının
   başka hekimde randevusu vardı; motor doğru eledi. İki adayın uygun olduğu
   10:45 slotuyla test düzeltildi, scheduling algoritması değiştirilmedi.
5. İlk Git taraması `src/mhrs_noshow/data` kodunu üretilen kök `data/` ile
   karıştırdı. Kök klasör kuralı düzeltildi ve regresyon testi eklendi.
   Format/uzun satır bulguları giderildi. Son testlerde başarısızlık/skip yoktur.
6. GitHub workflow henüz uzaktan çalışmadı; gerçek grup uygulamalarıyla canlı
   testler ve karşılıklı sözleşme mutabakatı bekleniyor.

Kalibrasyon, sentetik veri, seyrek yüksek risk, sonuçların bilinme zamanı ve
profil sürümü sınırlamaları devam eder. .30/.65 risk etiketleri, sınıflandırma
eşiği ve olası overbooking politika eşiği ayrıdır; yeniden seçilmedi.
Kimlik doğrulaması olmayan API yalnız 127.0.0.1 içindir. Gerçek hasta/MHRS,
randevu atama/iptali veya otomatik onay bu teslimde yoktur.

## Diğer ekiplerden beklenen kararlar ve komutlar

Grup 2: ortak branş kataloğu/tipleri ve acil/çekimser yönlendirme sözleşmesi.
Grup 5: aday önceliği, tekil referanslar, zaman pencereleri, atanmayan geri
bildirimi ve kullanıcı/iletişim onayı. Grup 6: null/kaynak gösterimi, metrik
birimleri ve MC belirsizliğinin doğru sunumu. Ortak ortam, kimlik doğrulama,
snapshot/olay zamanları, gerçek süre/kapasite ve atomik işlem mutabakatı açıktır.
Canlı kabul senaryoları `docs/ENTEGRASYON_TEST_PLANI.md` içinde ayrı işaretlidir.

Bu makinede kullanılan ana doğrulama komutları:

```powershell
tmp/release/driver/Scripts/python.exe -m pytest -q -W error --junitxml=tmp/release/pytest.xml
tmp/release/driver/Scripts/python.exe -m ruff check src scripts tests
tmp/release/driver/Scripts/python.exe -m ruff format --check src scripts tests
tmp/release/driver/Scripts/python.exe -m compileall -q src scripts tests
tmp/release/driver/Scripts/python.exe -m pip check
tmp/release/driver/Scripts/python.exe scripts/clean_install_check.py
tmp/release/driver/Scripts/python.exe scripts/release_audit.py
# external/mhrs-veri klasöründe:
../../tmp/release/driver/Scripts/python.exe -B -m unittest discover tests -v
```

Kullanıcı için normal yeni venv komutları README ve teslim kontrol listesindedir.
Temiz kurulum script'i her çalışmada yeni dizin oluşturur, eski test kilidini
kaldırmaz ve mevcut modeli değiştirmez. Bu aşama sonunda duruldu; sonraki
ürün/entegrasyon geliştirmesine geçilmedi.
