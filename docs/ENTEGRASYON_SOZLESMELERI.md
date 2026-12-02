# Grup 3 çizelgeleme ve simülasyon sözleşmeleri (v1)

## Sınır ve sahiplik

Bu sözleşme yeni SQLite sütunları tanımlamaz. Kaynak şema v1.2 / 102'dir.
Mevcut model, tahmin servisi, eğitim/değerlendirme ayrımları ve test kilitleri
korunur. Bu aşamada HTTP API veya veritabanına yazma metodu yoktur.

Grup 1 hasta/hekim/takvim/randevu verisinin sahibidir. Grup 5 yedek adayları
seçer, klinik aciliyet ve konuma göre sıralar; grup 3 bu sıralamayı değiştirmez,
yedek listeyi sorgulamaz, bildirim göndermez. Grup 6 analiz çıktılarını okur;
gerçek atama/iptal ve onay akışı sonraki entegrasyona aittir.

## Zaman, süre ve veri anı

- Tarih `YYYY-MM-DD`, zaman `YYYY-MM-DD HH:MM:SS`; Europe/Istanbul yerel zaman.
  Python DTO'ları saat dilimsiz datetime ister; UTC girdiyi çağıran taraf açıkça
  dönüştürmelidir. Aralıklar yarı açıktır: `[start,end)`.
- DB karar anı yalnız `veri_bilgisi.veri_ani`dır; duvar saati kullanılmaz.
  Eski takvim/sonuç durumlarını yeniden kuracak olay günlüğü olmadığı için
  geçmiş gün planlama reddedilir. Aynı günün yalnız karar anından sonraki
  saatleri önerilir. Veri anından sonra oluşmuş rezervasyon/iptal kullanılamaz.
- `doktor_takvimi`: `baslangic_saat`, `bitis_saat`, `ogle_baslangic`,
  `ogle_bitis`, `slot_dk`, `toplam_slot`, `calisiyor`. Doktorun `aktif` alanı
  ayrıca denetlenir; branş sınırları ve tatiller gerçek tablolardan okunur.
- Randevu bitiş/hizmet süresi sütunu yoktur. Mevcut rezervasyonun süresi kendi
  doktor-günün `slot_dk` değeridir. Eksik takvim/sürede branş ortalaması veya
  sabit 15 dakika sessizce kullanılmaz; hata verilir. Gerçek hizmet süresi
  entegrasyonda ayrıca sürümlü ve karar anında bilinen bir girdi olmalıdır.
- Hesaplanan slot kapasitesi ile `toplam_slot` farkı analizde işaretlenir.
  Kapasite hesabı gerçek mesai ve molalardan yapılır. İptal edilenler kapasite
  işgal etmez; gelecekte kesinleşecek iptal kapasite boşaltmış sayılmaz.

## Grup 5 aday girdisi

Python sözleşmesi `scheduling.domain.Request` ve `Patient` sınıflarıdır.
Girdi **öncelik sıralı** `tuple[Request,...]`; aynı listede talep ve hasta
kimlikleri tekil olmalıdır. Kimlikler yalnız eşleştirme/çakışma içindir;
makine öğrenmesi özelliği yapılmaz. Şikayet triyajı ve klinik öncelik bu modülde
hesaplanmaz. Tek hastaya ait örnek, yalnız bağımsız senaryo içindir:

```json
{
  "request_id": "Q01",
  "patient": {
    "patient_id": "C01",
    "birth_date": "1990-01-01",
    "sex": "K",
    "registered_at": "2029-01-01"
  },
  "branch_id": 1,
  "duration_minutes": null,
  "allowed_window": null,
  "risk": {
    "probability": 0.10,
    "source": "senaryo",
    "known_at": "2030-01-06 08:00:00",
    "valid_for_start": null,
    "model_version": null,
    "reason": "Yalnız bağımsız fixture varsayımı"
  }
}
```

Bu JSON bir HTTP uç noktası veya hazır JSON parser vaadi değildir; üst modülün
tarih/DTO dönüştürücüsü için alan sözleşmesidir. `duration_minutes=null`
doktor-gün slot süresini kullanır; pozitif bir süre açıkça verilirse ardışık
aralığın tamamı çakışma ve mola açısından denetlenir. `allowed_window` verilirse
start/end aralığının tamamı bu pencerede olmalıdır. Klinik uygunluk için yaş ve
cinsiyet kontrol edilir; daha kapsamlı tıbbi uygunluk kararı verilmez.

`risk.source` yalnız `model`, `senaryo`, `bilinmiyor` olabilir. Bilinmiyorda
`probability=null` zorunludur. Bilinen riskte sonlu 0..1 olasılık ve bilgi zamanı
gerekir. Senaryo olasılıkları klinik/model tahmini değildir. Başka zamanlara
taşınabilmeleri bağımsız fixture'ın sabit marjinal risk varsayımıdır.

Model riskinde sürüm ve `valid_for_start` zorunludur. `known_at`, bu başlangıçtan
tam 24 saat öncedir ve karar anını geçemez. Başka saate ait model skoru alternatif
saate taşınmaz; yeni özelliklerle yetkili yeniden skor gerekir. Yeni randevu
henüz DB'de yoksa yalnız hasta ID'sinden model tahmini üretilmez.

`Booking`/`Request` girdilerinde `durum`, `hedef_gelmedi`, `GELDI/GELMEDI`,
`attends` veya gelecek sonuç alanı yoktur. Bunlar karar vericisine verilmemelidir.
DB adaptörü iptali zaman damgasından aktif/iptal olarak çıkarır; sonuç sınıfını
SELECT etmez. Modelin güvenli geçmiş sayaçları mevcut prediction service'ten gelir.

## Öneri çıktısı ve onay

`alternatives` birbirine alternatif seçeneklerdir; bütün öneriler aynı anda
atanamaz. `build_plan` çoklu aday için sırayla bellek rezervasyonu yaparak normal
önerilerin birbirleriyle de çakışmasını önler. Öneri sözleşmesi:

```json
{
  "request_id": "Q01",
  "patient_id": "C01",
  "doctor_id": 1,
  "window": {"start": "2030-01-07 08:30:00", "end": "2030-01-07 08:45:00"},
  "kind": "NORMAL",
  "reasons": ["Mesai, mola, branş, hasta ve hekim çakışması kontrol edildi."],
  "pressure": null,
  "primary_booking_id": null,
  "analysis": null,
  "requires_human_approval": true,
  "automatically_approved": false,
  "simulation_only": true
}
```

`NORMAL` hiçbir mevcut aktif hekim/hasta aralığıyla çakışamaz.
`YEDEK_SIMULASYON` ayrı türdür; `primary_booking_id` ve ikili risk/maliyet
analizi içerir. İnsan onayı gerektirir; bir onay/atama uç noktası yoktur.
0.19 sınıflama, 0.30/0.65 risk etiketi ve `max_joint_show` birlikte gelme sınırı
birbirinden bağımsızdır. Sonuncusu ayrı, doğrulanmamış demo kısıtıdır.
Varsayılan yedek taslak üretimi kapalıdır; otomatik onay her koşulda kapalıdır.

Hiçbir öneri mevcut randevuyu taşımaz. Gelecekte gerçek işlem yapılacaksa eski
randevu, takvim ve hasta çakışmaları transaction içinde yeniden denetlenmeli;
eşzamanlılık/benzersizlik kısıtları, hasta onayı ve idempotency korunmalıdır.
Bu görevde böyle bir yazma işlemi uygulanmadı.

## Grup 6 analiz çıktısı

`reports/cizelgeleme/analiz.json` üst alanları:

| Alan | Anlam |
|---|---|
| schema_version | `scheduling-analysis/1.0` |
| simulation_only / requires_human_approval | Her zaman true |
| automatically_approved | Her zaman false |
| decision_time, calendar, capacity | Kaynak veri anı ve doktor-gün kapasitesi |
| initial_bookings | Sonuç etiketi içermeyen başlangıç kayıtları ve risk kaynakları |
| alternatives | İlk mevcut hasta için birbirine alternatif taslaklar |
| database_day_simulation | Bilinmeyen riskte `skipped`; metrik sıfırmış gibi sunulmaz |
| independent_fixture_plans | Bağımsız fixture'ın A/B/C bellek planları |
| scenarios | Her stres koşulunun ortalama, günlük p05/p95 ve MC standart hatası |
| pair_sensitivity | 54 analitik risk/bağımlılık/sanal kapasite koşulu |
| input_sha256 | DB, model ve simülasyon konfigürasyonu özeti |
| new_forward_holdout_available | Bu teslimde false |

CSV çıktıları:

- `baslangic_takvimi.csv`: yalnız seçili kaynak doktorun günü; iptal, çıkarılan
  bitiş, risk ve kaynak/gerekçe.
- `fixture_planlari.csv`: bağımsız günlük planların tüm saatleri.
- `monte_carlo_metrikleri.csv`: senaryo × strateji × metrik.
- `strateji_farklari.csv`: aynı rastgele çekilişlerle B-A / C-A farkları ve
  yalnız Monte Carlo hatasını gösteren aralıklar.
- `ikili_duyarlilik.csv`: iki hastanın katılım durumları ve demo maliyetleri.

Metrik birimleri raporda açıklanır. Kapasite kullanımı ve çakışma oranı 0..1;
diğer süreler dakikadır. Kuyruk olayını planlı çift rezervasyonla karıştırmayın.
Atanmayan adayların günlerce bekleme maliyeti burada ölçülmez. İki sanal hekim
stresi kaynak doktor kaydına ikinci kapasite eklemez.

## Sonuçların ayrılması ve eksik entegrasyonlar

Simülasyon `Plan` üretildikten sonra `Realization(attends,service_minutes)`
çekilişlerini alır. Sonuçlar yalnız değerlendirme katmanına girer; planlayıcı
gerçekleşme/sonuç verisi alamaz. Monte Carlo bilinmeyen riskle çalışmayı reddeder.

Ortak hava/ulaşım bağımlılığı, zaman damgalı takvim ve sonuç olayları, gerçek
hizmet/varış süreleri, seyahat süresi, cihaz/oda/personel kapasitesi ve klinik
uygunluk politikaları eksiktir. Grup 5 aday onayı/mesajı ve grup 6 atomik atama
entegrasyonu ileride ele alınmalıdır. Bu simülasyon gerçek MHRS bağlantısı,
gerçek hasta işlemi veya klinik başarı kanıtı değildir.
Modelin kalibrasyon ve seyrek yüksek risk kuyruğu sınırlamaları devam eder.
Birlikte gelme bağımlılık sınırları, marjinal olasılıkların yanlış olmasını
düzeltmez; ayrı ileri dönem doğrulaması ve güvenlik politikası gerekir.
