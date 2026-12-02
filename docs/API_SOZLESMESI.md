# Önerilen HTTP API sözleşmesi - v1

Bu sözleşme grup 5/6 ile iki taraflı mutabakatla henüz kesinleşmemiştir;
**önerilen** entegrasyon sözleşmesidir. Yalnız sentetik eğitim/demonstrasyon
içindir. Gerçek MHRS, randevu yazma/iptal veya otomatik overbooking onayı yoktur.

## Mevcut sözleşmeden küçük HTTP uyarlamaları

Önceki `ENTEGRASYON_SOZLESMELERI.md` Python DTO'ları saat dilimsiz İstanbul
zamanı kullanır ve HTTP sunmaz. Bu aşama iş kurallarını değiştirmeden HTTP
adaptörü ekler. HTTP zamanları `+03:00` veya `Z` gibi açık ofset gerektirir;
adaptör Europe/Istanbul'a çevirip motorun yerel saatine dönüştürür. Naive
HTTP zamanları 422'dir. Yanıtlar açık `+03:00` ofseti taşır.

Takvimde tarihsel durum/olay sürümü bulunmadığından `decision_time`, DB'nin
`veri_ani` değeriyle aynı an olmalıdır; daha erken veya daha geç zaman 409'dur.
Sabit veri anı sunucunun bugünü gibi kullanılmaz. `/health` sistem zamanını
ayrı, veri kullanan yanıtlar sentetik veri anını provenance içinde gösterir.

Önceki aday DTO'su profil bilgisi içerebiliyordu. HTTP üzerinden yalnız hasta
referansı alınır; doğum/cinsiyet/kayıt uygunluğu salt okunur DB'den bulunur,
yanıta hasta profili veya iletişim bilgisi eklenmez. Grup 5 sıra önceliği batch
aday listesinde korunur. Tek hasta modu alternatifler döndürür; batch modu
mevcut `build_plan` ile birbirine çakışmayan normal taslaklar döndürür.

Simülasyon yalnız açık `scenario_id=independent-day-v1` ile bağımsız fixture
üzerinde çalışır. Gerçek DB satırlarını, önceki test kohortunu veya dışarıdan
sonuç etiketini senaryo diye kabul etmez. Sınıflama 0.19, risk etiketi 0.30/0.65
ve demo birlikte gelme kısıtı ayrı kalır; istekten otomatik onay alınamaz.

## Endpoint'ler

| Yöntem | Yol | İşlev |
|---|---|---|
| GET | /health | Liveness; sistem zamanı ve model yüklenme durumu |
| GET | /api/v1/model/info | Mevcut modelin sürümü, özellikleri, demo risk etiketleri ve değerlendirme tarihi |
| GET | /api/v1/appointments/{appointment_id}/risk | PredictionService; bilinen veya açık unknown risk |
| GET | /api/v1/doctors/{doctor_id}/schedule?date=YYYY-MM-DD | Mesai/mola, kapasite, dolu/boş slotlar |
| POST | /api/v1/scheduling/recommendations | Tek hasta alternatifleri veya grup 5 sıralı normal batch taslakları |
| POST | /api/v1/simulations/compare | Açık bağımsız sentetik A/B/C karşılaştırması |
| GET | /docs, /openapi.json | Swagger UI ve tipli OpenAPI sözleşmesi |

Model uygulama lifespan başlangıcında bir kez yüklenir; her istek yeniden
yüklemez. DB bağlantıları istek içindeki mevcut salt okunur bağlantı işleviyle
açılır/kapanır. Uygulama `create_app(settings)` factory ve FastAPI dependency
injection ile testte izole edilebilir. Model yüklenemezse liveness ve bağımsız
takvim/senaryo hesapları çalışabilir; model gerektiren endpoint'ler 503 döndürür.

## Örnek istekler

Tek hasta; zaman bu veri setinin sabit anıdır, gerçek bugün değildir:

```json
{
  "patient_id": 556,
  "doctor_id": 15,
  "branch_id": 9,
  "date": "2026-11-09",
  "decision_time": "2026-11-06T09:00:00+03:00",
  "risk_aware": true,
  "limit": 5
}
```

`branch_id` kaynak doktorun branşıyla eşleşmelidir; örnekte doktor 15'in branşı
DB'de 9 olarak teyit edilmiştir. `patient_id` yerine, en fazla
20 elemanlı `candidates` listesi verilebilir; ikisi birlikte verilemez:

```json
{
  "doctor_id": 15,
  "branch_id": 9,
  "date": "2026-11-09",
  "decision_time": "2026-11-06T09:00:00+03:00",
  "candidates": [
    {"request_id": "Q01", "patient_id": 556},
    {"request_id": "Q02", "patient_id": 896}
  ]
}
```

Birbirine alternatif tek hasta seçenekleri topluca atanamaz. Batch girdi sırası
grup 5'in önceliğidir; grup 3 yeni klinik/konum sıralaması üretmez. `limit` yalnız
tek hasta alternatif listesini sınırlar. İsteğe bağlı `duration_minutes` açık
pozitif süre; `allowed_window` açık ofsetli start/end aralığıdır. Verilmezse
doktor-gün slot süresi kullanılır. İptal/teyit/sonuç/olasılık enjeksiyonu gibi
tanımsız istek alanları 422 ile reddedilir.

Simülasyon:

```json
{
  "scenario_id": "independent-day-v1",
  "seed": 42,
  "repeats": 100,
  "risk_offset": 0.0,
  "capacity": 1,
  "common_shock": 0.0,
  "service_scale": 1.0
}
```

Tekrar 2..1000, seed 0..4294967295, sanal kapasite 1..2, ortak şok 0..1,
hizmet çarpanı 0.5..2, risk farkı -1..1. İsteğe bağlı `candidate_order`, yalnız
fixture Q01..Q08 referanslarıyla sıra/alt küme seçer; gerçek hasta listesi değildir.
Varsayımlar, seed, tekrar, fixture bilgi zamanı, risk kaynağı, A/B/C taslakları,
ortalama/p05/p95/MC standart hatası ve eşlenik farklar döner. Bu metrikler yeni
ileri dönem başarısı değildir. Aynı süreçte tek Monte Carlo isteği çalışır;
eşzamanlı ikinci hesap 503 alır. HTTP hesapları dosya/DB çıktısı yazmaz.

## Yanıtlar ve hatalar

Risk yanıtında `status=known` ise probability 0..1 ve risk etiketi doludur.
`status=risk_unknown` ise probability ve risk_level null'dır; reason/reason_code
ve provenance kaynağı bilinmiyor olarak belirtilir. **0.0 geçerli bilinen risktir**.
Modelin olmayışı, bulunmayan randevu ve uygun olmayan mevcut randevu ayrı durumlardır.
`prediction_time`, randevudan 24 saat önceki özellik kesimidir;
`provenance.decision_time`, isteğin sabit sentetik veri anıdır. Birbirleriyle
ve `/health.system_time` ile aynı zaman oldukları varsayılmaz.

Tüm önerilerde reason ve provenance; `simulation_only=true`,
`requires_human_approval=true`, `automatically_approved=false` bulunur.
Kaynaklar model/senaryo/bilinmiyor, veri kaynakları sqlite_sentetik/bagimsiz_fixture.
Takvim yanıtı komşu hastaların kimlik/profil/iletişim bilgilerini içermez.
Önerilerde provenance.source yeni adayın risk kaynağıdır: hasta kimliğinden
yeni olasılık hesaplanmadığından bilinmiyor kalır. `pressure`, varsa yalnız
komşu randevuların beklenen katılım toplamıdır; yeni hastanın olasılığı değildir.

| HTTP | Anlam |
|---|---|
| 200 | Hesap tamamlandı; unknown risk veya boş uygunluk listesi de açık bir sonuçtur |
| 400 | Geçmiş gün için desteklenmeyen planlama talebi |
| 404 | Pozitif kimlik mevcut değil veya doktor-gün takvimi yok |
| 409 | Karar zamanı snapshot ile uyuşmuyor veya mevcut doktor/branş ilişkisi çelişiyor |
| 422 | Kimlik/tarih/saat/limit/şema doğrulaması başarısız |
| 503 | DB/model/politika kaynağı kullanılamıyor veya simülasyon meşgul |
| 500 | Beklenmeyen iç hata; istemciye yalnız genel hata döner |

Hata gövdesi `{"error":{"code":"...","message":"...","details":[]}}`.
SQL, dosya yolu, traceback ve doğrulamadaki ham kullanıcı girdisi döndürülmez.
Hatalı istekler de bu zarfı kullanır; OpenAPI şeması hata modelini bildirir.

## Sınırlamalar ve mutabakat

Kimlik doğrulama/yetkilendirme, kurum ağı yayını, gerçek hasta ve gerçek MHRS
bu demo kapsamının dışındadır. Yerel sunucu 127.0.0.1 üzerinde açılmalıdır.
Grup 5 aday referansları/öncelik ve grup 6 metrik adları, birimleri ve hata
kodları karşılıklı onay bekler. Klinik uygunluk, sonuç olay zamanları, profil
sürümleri ve model kalibrasyon sınırlamaları devam eder. Atomik randevu atama,
iptal ve overbooking onayı için endpoint yoktur.

Uygulama yaşam döngüsü ve test yaklaşımı için başvurulan birincil kaynaklar:
[FastAPI lifespan](https://fastapi.tiangolo.com/advanced/events/) ve
[FastAPI TestClient](https://fastapi.tiangolo.com/tutorial/testing/).
