# Grup 2/5/6 entegrasyon test planı

Sözleşme öneri durumundadır. Gerçek grup 2/5/6 kodları elde bulunmadığından
bugünkü kanıtlar **mock tüketici sözleşmesi** ve **grup 3 üzerinde gerçek
yerel HTTP** testidir. Canlı ekip entegrasyonu için ayrı kabul kapısı vardır.

## Katmanlar ve yürütme

| Katman | Komut | Kapsam |
|---|---|---|
| Mevcut regresyon | `python -m pytest -q -W error` | Önceki testlerin tamamı dahil |
| Mock sözleşme | `python -m pytest -m contract -q -W error` | Grup davranışlarını taklit eden tüketici; TestClient ve izole API fixture'ı |
| Gerçek HTTP | `python -m pytest -m http -q -W error` | Gerçek Uvicorn/TCP, kayıtlı joblib, referans DB ve bağımsız bilinen-risk DB'si |
| Temiz kurulum | `python scripts/clean_install_check.py` | Yeni dizin/venv, ağdan önbelleksiz kilitli kurulum, bootstrap/eğitim/test/smoke |
| Teslim denetimi | `python scripts/release_audit.py` | Git adayları, ignore örnekleri, boyut ve sınırlı sır deseni taraması |

`integration/openapi.json` altı iş yolunun, `openapi-demo.json` yedi yolun
kaydedilmiş şemasıdır. JSON Schema 2020-12 doğrulayıcı, buradaki `$ref`,
zorunlu alan, tip, enum, sınır ve ek alan kurallarını uygular; uygulama
Pydantic DTO'sundan yeniden şema çıkararak kendi kendini doğrulamaz.
Yanlış tip/değer, eksik provenance ve ofsetsiz datetime negatif kontrolleri
doğrulayıcının bozuk yanıtı yakaladığını sınar. Çapraz alan iş kuralları
OpenAPI'de her zaman ifade edilmediği için ayrıca denetlenir.

## Otomatik senaryo matrisi

| Ekip/kapsam | Girdi / koşul | Beklenen |
|---|---|---|
| Grup 2 | Geçerli branch_id ve uygun hekim | 200, normal öneri şeması |
| Grup 2 | 0/negatif/string ID | 422 güvenli hata zarfı |
| Grup 2 | Pozitif fakat bulunamayan branş | 404 |
| Grup 2 | Var olan farklı hekim branşı | 409 BRANCH_MISMATCH |
| Grup 5 | İki uygun aday, tek ortak boş slot | Önce listedeki aday; ikincisi atanmayanlarda |
| Grup 5 | Aynı adaylar ters öncelikte | İlk kabul edilen değişir; sıralamayı grup 3 belirlemez |
| Grup 5 | Tekrarlı request_id / patient_id | 422; örtük birleştirme yapılmaz |
| Grup 5 | Hekim dolu / aynı hasta başka doktorda | Boş öneri ve atanmayan talep; çakışan öneri yok |
| Grup 5 | Eşit/ters zaman aralığı, ofsetsiz zaman | 422 |
| Grup 5 | Bilinmeyen yeni aday riski | Kaynak bilinmiyor; olasılık uydurulmaz, normal uygunluk çalışır |
| Grup 6 | Takvim kapasitesi ve iptal | Hesaplanan/dolu/boş tutarlı, plan doluluğu açık oran |
| Grup 6 | Bilinen risk / sıfır risk / bilinmeyen | 0 geçerli bilinen olasılık; null bilinmeyen; ayrı status/kaynak |
| Grup 6 | Kaynak / model fixture / A/B/C | sqlite_sentetik ile bagimsiz_fixture ve model/senaryo ayrımı korunur |
| Grup 6 | A/B/C metrikleri | 13 metrik × 3 strateji, birimler ve MC alanları |
| Tümü | Eksik model / eksik DB | Health degraded, bağımlı işlemler 503; dosya yolu sızmaz |
| Tümü | Geçmiş gün / bulunamayan kayıt / bozuk ID | 400 / 404 / 422 ve OpenAPI hata şeması |
| Koruma | HTTP çalışırken DB UPDATE denemesi | Salt okunur bağlantı reddeder; kaynak DB öncesi/sonrası SHA aynı |
| Koruma | Aynı sabit senaryo ve seed | Aynı metrikler; otomatik onay false |

Gerçek HTTP bilinen-risk testi, mevcut modeli ayrı `independent-e2e-v1`
SQLite fixture'ıyla normal risk endpoint'inden de sorgular. Bu test sunucusunun
normal endpoint'i SQLite sentetik kaynağı bildirir; fixture kimliği test
kaydında ayrıca etiketlenir. Üretim endpoint'i fixture adına değiştirilmez.
Referans sunucunun bağımsız demo yanıtı `bagimsiz_fixture` etiketini taşır.
Elle olasılık verme, pipeline fit etme veya gerçek MHRS bağlantısı yoktur.

## Metrik birimi sözleşmesi

`integration/metric-units.json` önerilen makinece okunabilir birim haritasıdır.
Dakika metrikleri dk; oranlar 0..1; kişi/olay/taslaklar adet;
`demo_maliyet` soyut puandır, para değildir. Monte Carlo adet ortalamaları
kesirli olabilir. `pressure` komşu beklenen katılım toplamıdır; yeni adayın
gelmeme olasılığı değildir. `gun_p05/p95` günlük dağılımdır;
MC standart hata/aralıkları model kalibrasyon belirsizliğini kapsamaz.

## Temiz kurulum ve CI kapısı

Yeni dizine yalnız Git teslim adayları kopyalanır. Başlangıçta venv/veri/model/
external olmadığı denetlenir. Ağdan `--no-cache-dir` kilitli kurulum,
ayrı Python/SQLite/kütüphane sürüm kaydı, sabit SHA bootstrap, değişmeyen
eğitim kodu ve demo/smoke/tüm testler çalışır. Tarihsel raporların hash'leri
aynı kalmalıdır; değerlendirme kilitleri kaldırılmaz ve assessment komutu
yeniden çalıştırılmaz. Eşik/politika araması yapılmaz.

Temiz ortamda yeni joblib gerekir. Aynı seed ile farklı Python patch'i,
sayısal kütüphane/BLAS/platform veya SQLite dosya sürümü bayt eşitliği vaadi
değildir. DB/CSV/kaynak/kütüphane/model özetleri ölçülüp raporlanır.
Kütüphane sürümleri kilitle uyuşmazsa kurulum başarılı sayılmaz.

CI, Windows/Python 3.12.10 üzerinde aynı hazırlığı yapar; yerel artifact
varsaymaz. GitHub Actions uzaktan çalıştırılması, yerel test sonucundan ayrı
bir kabul adımıdır ve push öncesi tamamlandı diye raporlanmaz.
3.12.13 yerel temiz kurulumda kullanılmıştır; GitHub'ın Windows Python
paket kataloğunda bulunmadığından CI için 3.12.10 seçilmiştir.

## Gerçek grup uygulamaları hazır olduğunda canlı kabul

Bu bölüm **henüz çalıştırılmadı**:

1. Grup 2 gerçek triyaj çıktısının ortak branch_id kataloğuyla eşleşmesi,
   bilinmeyen/çekimser sonuç ve acil hastanın randevu akışına sokulmaması.
   Grup 3 triyaj/aciliyet mantığını yeniden geliştirmez.
2. Grup 5 gerçek sıralama motorunun en az üç adayla gönderdiği sıranın
   korunması; ilk aday uygunsuzsa sonraki uygun adayın işlenmesi; tekil ID,
   zaman penceresi ve atanamayan geri bildirimlerinin kendi listesine aktarılması.
3. Grup 6 gerçek dashboard'unda null risk, model/fixture/senaryo kaynağı,
   yüzdeye dönüştürülen oranlar, dakika/adet/soyut puan ve hata zarfı gösterimi.
   Kaynak plan doluluğu ile simüle kullanım aynı grafik verisi sayılmamalı.
4. Ortak snapshot/ofset mutabakatı; İstanbul gün sınırı ve UTC girdisi;
   hekim/branş referanslarının gruplar arasında aynı katalog sürümüne ait olması.
5. Onaylanmış ortak test ortamında model/DB kesintisi ve yeniden başlatma;
   kullanıcıya güvenli hata, bilinmeyene sıfır yazmama ve uygun tekrar davranışı.
6. İşlem yazma ayrı aşamada yetkilendirilirse kullanıcı onayı, kimlik
   doğrulama, transaction/idempotency ve eşzamanlı çakışma için yeni kabul planı.
   Bu teslimde atama/iptal endpoint'i veya otomatik overbooking yoktur.

Kabul kanıtında her grubun sürümü/commit'i, ortak veri/şema sürümü, ortam,
gerçek istek/yanıt ve ekip onayı yer almalıdır. Mock testinin geçmesi bu
canlı kabulü tamamlamaz.
