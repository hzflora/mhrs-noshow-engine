# Uçtan uca demo ve entegrasyon teslimi — 28 Kasım 2026

## Sonuç

Mevcut model ve servislerle bağımsız, deterministik bir demo tamamlandı.
Gerçek joblib tahmini **0.24041586135481374**, öneri **2030-01-07 09:30 +03:00**.
Normal API'nin kaynak veri anında `risk_unknown` dönmesi korunur.
Bu bir model performans testi veya yeni ileri dönem doğrulaması değildir.

Asıl 137 pytest testi korunarak 20 yeni test eklendi: toplam **157 geçti**.
Referans deponun **106 unittest** testi geçti. Gerçek loopback HTTP üzerinden
**18 istek** doğrulandı. PowerShell teslim script'i de gerçek sunucuda başarıyla
çalıştırıldı. Ruff, format, compileall ve pip check başarılı.
Önceden korunan **154 dosyanın SHA-256 özeti aynı**; model, kaynak DB,
önceki kaynak kod, testler, raporlar, test kilitleri ve bağımlılık kilidi değişmedi.

## Yeni dosyalar ve mimari sınır

| Dosya/klasör | Amaç |
|---|---|
| `src/mhrs_noshow/demo/fixture.py` | Dört yeni sentetik hasta ve sekiz elle tanımlı bağımsız randevu; yalnız yeni geçici DB oluşturma |
| `src/mhrs_noshow/demo/schema_v102.sql` | Resmî v1.2 şemanın birebir yapısal kopyası; kohort verisi yok |
| `src/mhrs_noshow/demo/service.py` | Mevcut ApiService/PredictionService/ModelRiskProvider ve motor ile tipli demo çıktısı |
| `src/mhrs_noshow/demo/app.py` | Opt-in demo factory, `/api/v1/demo/e2e`, başlangıçta bir kez hesaplanan yanıt ve yerel Swagger |
| `src/mhrs_noshow/demo/assets/` | Swagger UI 5.36.0 JS/CSS, Apache lisansı/NOTICE, bütünlük manifesti ve yerel favicon |
| `scripts/demo_e2e.py` | Tek komutla demo, JSON örnekleri ve iki OpenAPI dışa aktarımı |
| `scripts/demo_http_smoke.py` | Kendi geçici yerel Uvicorn süreciyle gerçek HTTP ve hata kontrolleri |
| `tests/test_demo_e2e.py` | Gerçek model, determinism, şema, sızıntı, zaman, çakışma, cache, offline varlık ve 503 testleri |
| `integration/` | JSON istek/yanıt örnekleri, OpenAPI ve PowerShell çağrıları |
| `docs/ENTEGRASYON_REHBERI.md` | Önerilen grup 5/6 sözleşmesi, birimler, sorumluluklar ve beklenen mutabakat |
| `docs/DEMO_REHBERI.md` | Adım adım çevrimdışı üniversite sunumu |
| `reports/e2e/` | Ölçülmüş demo/HTTP/kalite/koruma/tekrar kanıtları |

README'ye Aşama 4 komutları, pyproject'e yalnız demo şeması/varlıkları için
package-data eklendi. Yeni bağımlılık eklenmedi. Mevcut altı iş yolunu veren
`api.app:create_app` değiştirilmedi; demo factory'sinde yedinci yol vardır.
Model veya scheduling iş kuralı yeniden yazılmadı. Demo, mevcut servislerdeki
salt okunur bağlantı ve tahmin koşullarını kullanır.

Schema kaynağı `mhrs-veri` commit
`c75fd386030f21a8b5e9efaa863e88177b78c426`; kaynak repo çalışma ağacı temizdir.
Swagger paketinin SHA-512 bütünlüğü indirmede, dosya SHA-256'ları testte
doğrulandı. Varlıkların lisans ve kaynak bilgisi kendi klasöründedir.

## Gerçek çalıştırılmış akış: A–H

**A/B — kaynak takvim:** Referans SQLite, doktor 15, 2026-11-09;
42 hesaplanan/bildirilen slot, 30 aktif randevu, 1 iptal, 12 boş slot,
plan doluluğu 0.7142857142857143. `data_source=sqlite_sentetik`.
Bu gerçek hasta takvimi değil, referans üreticinin sentetik takvimidir.

**C — bağımsız model girdisi:** `independent-e2e-v1` kohort DB'sinden
profil veya randevu satırı kopyalamaz. Hastalar 9001–9004, hekimler 901/902,
hastane 901 yeni fixture kimlikleridir. Tahmin hedefi randevu 9001;
oluşturma 2029-12-20 10:00, randevu **2030-01-07 09:00**, veri/tahmin anı
**2030-01-06 09:00**, tümü Europe/Istanbul. `frozen_simulation` açılmadı.

Özellikler mevcut pipeline'ın `feature_names_in_` ve metadata şemasıyla
aynı sırada 14 alandır:

| Alan | Değer |
|---|---|
| yas / cinsiyet / kronik_var | 35 / E / 0 |
| bekleme_gun / saat / haftanin_gunu | 18 / 9 / 1 |
| brans_id / hastane_id / kaynak | 1 / 901 / NORMAL |
| tatil_yakin / mesafe_km | 0 / 7.5 |
| onceki_randevu_sayisi / onceki_gelmeme_sayisi / onceki_iptal_sayisi | 2 / 1 / 1 |

Görülmemiş hastane kategorisi mevcut `OneHotEncoder(handle_unknown=ignore)`
ile işlenir. Tahmin mevcut LogisticRegression pipeline'ından gelir:

```json
{
  "appointment_id": 9001,
  "prediction_time": "2030-01-06T09:00:00+03:00",
  "status": "known",
  "probability": 0.24041586135481374,
  "risk_level": "dusuk",
  "model_version": "0.1.0-b256ccce5fd0"
}
```

Tam yanıtta `source=model`, `data_source=bagimsiz_fixture`, veri/karar zamanı
ve `simulation_only=true` provenance alanları da bulunur.

**D — mevcut motora aktarım:** `ModelRiskProvider.enrich`, kendi doktorunun
08:15, 08:45 ve 09:00 randevularının gerçek model skorlarını `Booking.risk`
üzerinden motora verir. 09:00 skorunun tahmin yanıtıyla birebir aynı olduğu
denetlenir. İstek penceresi 08:30–09:45, süre 15 dakikadır.

| Sıralama | İlk normal alternatif | Komşuluk yükü |
|---|---|---:|
| A, kronolojik | 08:30–08:45 | Kullanılmadı / null |
| B, modelden gelen komşu riskleri | 09:30–09:45 | 0.7595841386451863 |
| B, ikinci alternatif | 08:30–08:45 | 2.4426741210037535 |

09:30 yükü tam olarak `1 - p(09:00)` değeridir; diğer seçenekte ek komşular
vardır. Bu sezgisel, küresel optimum veya hasta bazında en iyi zaman iddiası
taşımaz. 09:00 riskinin başka saate aktarımı mevcut `usable_risk` ile reddedilir;
yeni alternatifin kendi `alternative_probability=null` ve risk kaynağı
`bilinmiyor` kalır. Öneri mevcut randevuyu taşımaz veya iptal etmez.

**E — çakışma:** 09:00 için `HASTA_CAKISMASI` ve `DOLU_SLOT`;
09:15 için `HASTA_CAKISMASI` (aynı hasta hekim 902'de) döndü.
İki saat de alternatiflere alınmadı. 08:30'da veri anından önce iptal
edilmiş kayıt kapasite işgal etmedi. Bağımsız takvim 28 slot / 25 boş / 3 aktif.

**F — bilinmeyen risk:** Normal API, kaynak randevu 5512 için 200 ve
`risk_unknown`, `probability=null`, `risk_level=null` döndürdü.
Kesim 2026-11-08 08:20; kaynak veri anı 2026-11-06 09:00 olduğundan bu
doğrudur. Demo endpoint'i bu davranışı değiştirmedi.

**G/H — bağımsız A/B/C:** Aşağıdaki sonuçlar yeni model fixture'ına değil,
mevcut ayrı `independent-day-v1` senaryosuna aittir. Bu senaryonun riskleri
elle tanımlı varsayımlardır; modelden üretilmiş gibi sunulmaz. Seed=42,
100 Monte Carlo tekrar, sanal hekim kapasitesi 1, ortak şok=0,
risk ofseti=0, hizmet ölçeği=1. Planlar sonuç çekilişlerinden önce oluşturulur.

| Ölçülen senaryo ortalaması | A | B | C |
|---|---:|---:|---:|
| Hekim kapasite kullanımı (oran) | 0.667571 | 0.666571 | 0.735143 |
| Boş hekim süresi (dk) | 139.62 | 140.04 | 111.24 |
| Ortalama hasta beklemesi (dk) | 2.436182 | 2.665015 | 4.553623 |
| Bekleme/çakışma olayı (adet) | 4.68 | 4.76 | 7.50 |
| Fazla mesai (dk) | 1.50 | 1.92 | 1.92 |
| Katılan hasta (adet) | 17.93 | 17.93 | 19.75 |
| Atanamayan aday (adet) | 3 | 3 | 1 |
| Yedek taslağı (adet) | 0 | 0 | 2 |
| Demo maliyeti (puan, TL değil) | 234.12 | 238.26 | 272.175 |

B-A kullanım farkı -0.001, yalnız MC %95 aralığı
[-0.00209026, 0.00009026]; B'nin üstünlüğü gösterilmedi.
C-A kullanım farkı 0.06757143, MC aralığı [0.06403180, 0.07111105];
maliyet farkı +38.055 puan, MC aralığı [25.17801188, 50.93198812].
C daha çok katılımın yanında bekleme ve maliyet de artırdı. Bu aralıklar
senaryo/prediksiyon doğruluğu veya klinik güvenlik belirsizliğini kapsamaz.
Tam 39 metrik ve 26 fark, JSON'da ortalama, MC hata ve günlük p05/p95 ile bulunur.

A/B beş normal taslak, C beş normal + iki `YEDEK_SIMULASYON` taslağı
üretir. Her yedekte insan onayı gerekli, otomatik onay **false**.
Gerçek takvim riskleri bilinmediğinden bu takvimde olasılık uydurarak
simülasyon yapılmadı; ayrı senaryo kullanıldı.

## Kalite, tekrar ve koruma kanıtları

| Kontrol | Gerçek sonuç | Kanıt |
|---|---|---|
| pytest `-q -W error` | 157 başarılı, eski 137 dahil | Yeni test dosyası; çalıştırma kayıtları |
| Referans unittest | 106 başarılı | `tmp/e2e/referans-test.log` |
| Ruff | Başarılı | `e2e/kalite_kontrolleri.json` |
| Ruff format | 48 dosya biçimli | Aynı kalite kaydı |
| compileall | Çıkış 0 | Aynı kalite kaydı |
| pip check | Bozuk bağımlılık yok | Aynı kalite kaydı |
| Gerçek HTTP | 18 başarılı istek; CLI yanıtıyla aynı | `e2e/http_smoke.json` |
| PowerShell örnekleri | Çıkış 0; stderr boş; kendi sunucusu kapandı | `e2e/powershell_http.json` |
| Tekrar üretim | 18 JSON dosyası bayt düzeyinde aynı | `e2e/determinism.json` |
| Önceki dosyalar | 154/154 aynı, değişen yok | `e2e/koruma_kontrolu.json` |

Model SHA-256:
`f52c4316d2fe74bddda5b4111155885e20b78e39ebd62d2223abb462621ae13c`.

DB SHA-256:
`58444ae1e6366aa6c25a079964337608051a990c7bf6450cac0e9137ae47d295`.

Yeni testler, gerçek pipeline ile tekrar skor eşitliğini; eğitim çağrısının
yasaklanmasını; ID/sonuç/hava/hatırlatma/teyit özelliklerinin yokluğunu;
geçmiş sayaçlarını; kesimden bir saniye önce bilinmeyen riski; başka saate
skor taşımamayı; çakışmayı; salt okunurluğu; var olan dosyayı ezmemeyi;
determinism'i; provenance ayrımını; yedek onayını; altı/yedi yol ayrımını;
HTTP cache ve yerel Swagger bütünlüğünü doğrular.

HTTP negatif kontrolleri beklenen 400/404/409/422 yanıtlarını verdi.
Eksik modelle demo 503 `DEMO_UNAVAILABLE`, health `degraded` olur;
yerel dosya yolu istemciye sızmaz. Bu 503 pytest ile gerçekten denendi.
TestClient ve Uvicorn kontrolleri Windows sandbox'ın loopback kısıtı nedeniyle
izinli yerel ortamda çalıştırıldı; uygulamaya kısıtı aşan değişiklik eklenmedi.

İlk geliştirme çalıştırmasında export çağrısında zorunlu `scenario_id`
atlanmıştı; Pydantic hatası görüldü ve düzeltildi. İlk Ruff kontrolünde
format/uzun satır bulguları düzeltildi. Nihai kontrollerde başarısız test,
atlanan test veya gizlenen uyarı yoktur.

## Çalıştırılan ana komutlar

PowerShell, proje kökünden (referans testinde belirtilen klasörden):

```powershell
.\.venv\Scripts\python.exe scripts/demo_e2e.py
.\.venv\Scripts\python.exe -m pytest tests/test_demo_e2e.py -q -W error
.\.venv\Scripts\python.exe -m pytest -q -W error
.\.venv\Scripts\python.exe scripts/demo_http_smoke.py
pwsh -NoProfile -File integration/demo_requests.ps1 -IncludeDemo
.\.venv\Scripts\python.exe -m ruff check src scripts tests
.\.venv\Scripts\python.exe -m ruff format --check src scripts tests
.\.venv\Scripts\python.exe -m compileall -q src scripts tests
.\.venv\Scripts\python.exe -m pip check
# external/mhrs-veri klasöründe:
..\..\.venv\Scripts\python.exe -B -m unittest discover tests -v
```

HTTP script'i geçici portu kendisi seçti. PowerShell script'i için demo
factory'si yalnız 127.0.0.1:8000 üzerinde geçici başlatılıp kendi process
handle'ı ile kapatıldı. Tekrar kontrolünde demo komutu yeniden çalıştırıldı;
çıktılar hashlib SHA-256 ile karşılaştırıldı. Aynı yöntem önceden alınan
154 dosyalık başlangıç özetini koruma kaydındaki `observed` ile karşılaştırdı.
GitHub push yapılmadı.

## Entegrasyon hazırlığı ve açık konular

Hazır: tipli OpenAPI ve gerçek örnekler, açık zaman/null/provenance semantiği,
grup 5 sırasını koruyan batch taslakları, grup 6 birim tablosu, salt okunur
yerel API, gerçek model demosu, çevrimdışı Swagger ve tekrarlanabilir kontroller.

Mutabakat bekleyen: grup 5/6 sözleşme kabulü, kimlik doğrulama/yetkilendirme,
ortak çalışma ortamı, olay zamanları/profil sürümleri, gerçek hizmet süreleri,
klinik kapasite ve risk politikaları, kullanıcı onayı, atomik yazma ve
eşzamanlılık/idempotency. Bu teslim bunları tamamlanmış saymaz.

Model sentetik veriden öğrenmiştir. Kalibrasyon ve seyrek yüksek risk kuyruğu
sınırlamaları önceki rapordaki gibi sürer; bu aşamada model, eşik, veri bölümü
ve test kilidi değiştirilmedi. Geçmiş sonuçların randevu anında bilindiği ve
profil alanlarının sabit olduğu varsayımı sürer; kaynak şemada gerçek sonuç
kayıt zamanı yoktur. Gelecekten hava/teyit/hatırlatma kullanılmadı.
Bağımsız 2030 fixture'ı gerçek 2030 dağılımını doğrulamaz.

Sunumun çevrimdışı çalışması için Git dışında tutulan veri/model/sanal ortam
önceden hazır olmalıdır. Randevu yazma/iptal, gerçek MHRS, gerçek hasta,
otomatik overbooking, grup 5 motoru ve grup 6 dashboard'u geliştirilmedi.
Sonraki aşamaya geçilmedi.
