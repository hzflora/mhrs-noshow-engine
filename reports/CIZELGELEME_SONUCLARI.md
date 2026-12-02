# Çizelgeleme ve simülasyon sonuçları - Aşama 2

## Kapsam ve korunmuş sistem

Bu rapor `scripts/simulate.py` gerçek çalıştırmasının çıktısıdır. Mevcut model,
veri, aşama 1/1.5 raporları, test kilitleri ve kaynak depo değiştirilmez.
Model yeniden eğitilmez. Geçmiş bağımsız test kümesi bu motorda okunmaz ve
politika seçimi/optimizasyon için kullanılmaz. Yeni ileri dönem holdout yoktur.
Bu nedenle aşağıdaki Monte Carlo sonuçları **bağımsız sentetik fixture'ın
olasılık ve hizmet süresi varsayımlarına bağlıdır**; gerçek dünyada kanıtlanmış
iyileşme veya ileri dönem model performansı değildir. En iyi strateji seçilip
otomatik uygulanmadı; olumsuz farklar da tabloda bırakıldı.

## Gerçek şemadan okunan örnek günlük takvim

Doktor 15, 2026-11-09; karar anı 2026-11-06 09:00:00, Europe/Istanbul.
Mesai 08:00:00-16:00:00,
molalar [('12:00:00', '13:00:00')].
Slot/hizmet süresi 10 dk. Şemada bitiş/gerçek hizmet
süresi alanı bulunmadığından randevu bitişi doktor-günün `slot_dk` alanından
çıkarıldı. Eksik doktor-gün süresi için varsayılan süre uydurulmaz, hata verilir.

| randevu_id | hasta_id | baslangic | bitis | plan_durumu | cifte | no_show_probability | risk_kaynagi | risk_gerekcesi |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 5512 | 556 | 2026-11-09 08:20:00 | 2026-11-09 08:30:00 | AKTIF | False | bilinmiyor | bilinmiyor | Randevunun 24 saat önceki tahmin anına henüz ulaşılmadı. |
| 5513 | 896 | 2026-11-09 08:30:00 | 2026-11-09 08:40:00 | AKTIF | False | bilinmiyor | bilinmiyor | Randevunun 24 saat önceki tahmin anına henüz ulaşılmadı. |
| 5514 | 360 | 2026-11-09 08:50:00 | 2026-11-09 09:00:00 | AKTIF | False | bilinmiyor | bilinmiyor | Randevunun 24 saat önceki tahmin anına henüz ulaşılmadı. |
| 5515 | 26 | 2026-11-09 09:00:00 | 2026-11-09 09:10:00 | AKTIF | False | bilinmiyor | bilinmiyor | Randevunun 24 saat önceki tahmin anına henüz ulaşılmadı. |
| 5516 | 471 | 2026-11-09 09:10:00 | 2026-11-09 09:20:00 | AKTIF | False | bilinmiyor | bilinmiyor | Randevunun 24 saat önceki tahmin anına henüz ulaşılmadı. |
| 5517 | 776 | 2026-11-09 09:20:00 | 2026-11-09 09:30:00 | AKTIF | False | bilinmiyor | bilinmiyor | Randevunun 24 saat önceki tahmin anına henüz ulaşılmadı. |
| 5518 | 683 | 2026-11-09 09:50:00 | 2026-11-09 10:00:00 | AKTIF | False | bilinmiyor | bilinmiyor | Randevunun 24 saat önceki tahmin anına henüz ulaşılmadı. |
| 5519 | 418 | 2026-11-09 10:00:00 | 2026-11-09 10:10:00 | AKTIF | False | bilinmiyor | bilinmiyor | Randevunun 24 saat önceki tahmin anına henüz ulaşılmadı. |
| 5520 | 699 | 2026-11-09 10:20:00 | 2026-11-09 10:30:00 | AKTIF | False | bilinmiyor | bilinmiyor | Randevunun 24 saat önceki tahmin anına henüz ulaşılmadı. |
| 5521 | 255 | 2026-11-09 10:30:00 | 2026-11-09 10:40:00 | AKTIF | False | bilinmiyor | bilinmiyor | Randevunun 24 saat önceki tahmin anına henüz ulaşılmadı. |
| 5522 | 710 | 2026-11-09 10:40:00 | 2026-11-09 10:50:00 | AKTIF | False | bilinmiyor | bilinmiyor | Randevunun 24 saat önceki tahmin anına henüz ulaşılmadı. |
| 5523 | 48 | 2026-11-09 10:50:00 | 2026-11-09 11:00:00 | AKTIF | False | bilinmiyor | bilinmiyor | Randevunun 24 saat önceki tahmin anına henüz ulaşılmadı. |
| 5524 | 91 | 2026-11-09 11:00:00 | 2026-11-09 11:10:00 | AKTIF | False | bilinmiyor | bilinmiyor | Randevunun 24 saat önceki tahmin anına henüz ulaşılmadı. |
| 5525 | 20 | 2026-11-09 11:20:00 | 2026-11-09 11:30:00 | AKTIF | False | bilinmiyor | bilinmiyor | Randevunun 24 saat önceki tahmin anına henüz ulaşılmadı. |
| 5526 | 302 | 2026-11-09 11:40:00 | 2026-11-09 11:50:00 | AKTIF | False | bilinmiyor | bilinmiyor | Randevunun 24 saat önceki tahmin anına henüz ulaşılmadı. |
| 5527 | 225 | 2026-11-09 13:00:00 | 2026-11-09 13:10:00 | AKTIF | False | bilinmiyor | bilinmiyor | Randevunun 24 saat önceki tahmin anına henüz ulaşılmadı. |
| 5528 | 297 | 2026-11-09 13:10:00 | 2026-11-09 13:20:00 | AKTIF | False | bilinmiyor | bilinmiyor | Randevunun 24 saat önceki tahmin anına henüz ulaşılmadı. |
| 5529 | 318 | 2026-11-09 13:30:00 | 2026-11-09 13:40:00 | AKTIF | False | bilinmiyor | bilinmiyor | Randevunun 24 saat önceki tahmin anına henüz ulaşılmadı. |
| 5530 | 600 | 2026-11-09 13:40:00 | 2026-11-09 13:50:00 | AKTIF | False | bilinmiyor | bilinmiyor | Randevunun 24 saat önceki tahmin anına henüz ulaşılmadı. |
| 5531 | 716 | 2026-11-09 14:00:00 | 2026-11-09 14:10:00 | AKTIF | False | bilinmiyor | bilinmiyor | Randevunun 24 saat önceki tahmin anına henüz ulaşılmadı. |
| 5532 | 382 | 2026-11-09 14:10:00 | 2026-11-09 14:20:00 | AKTIF | False | bilinmiyor | bilinmiyor | Randevunun 24 saat önceki tahmin anına henüz ulaşılmadı. |
| 5533 | 332 | 2026-11-09 14:20:00 | 2026-11-09 14:30:00 | AKTIF | False | bilinmiyor | bilinmiyor | Randevunun 24 saat önceki tahmin anına henüz ulaşılmadı. |
| 5534 | 722 | 2026-11-09 14:30:00 | 2026-11-09 14:40:00 | AKTIF | False | bilinmiyor | bilinmiyor | Randevunun 24 saat önceki tahmin anına henüz ulaşılmadı. |
| 5535 | 506 | 2026-11-09 14:50:00 | 2026-11-09 15:00:00 | AKTIF | False | bilinmiyor | bilinmiyor | Randevunun 24 saat önceki tahmin anına henüz ulaşılmadı. |
| 5536 | 64 | 2026-11-09 15:00:00 | 2026-11-09 15:10:00 | AKTIF | False | bilinmiyor | bilinmiyor | Randevunun 24 saat önceki tahmin anına henüz ulaşılmadı. |
| 5537 | 758 | 2026-11-09 15:10:00 | 2026-11-09 15:20:00 | AKTIF | False | bilinmiyor | bilinmiyor | Randevunun 24 saat önceki tahmin anına henüz ulaşılmadı. |
| 5538 | 932 | 2026-11-09 15:20:00 | 2026-11-09 15:30:00 | IPTAL | False | bilinmiyor | bilinmiyor | Bu doktorun gelecekteki aktif normal kaydı değil. |
| 5539 | 618 | 2026-11-09 15:20:00 | 2026-11-09 15:30:00 | AKTIF | False | bilinmiyor | bilinmiyor | Randevunun 24 saat önceki tahmin anına henüz ulaşılmadı. |
| 5540 | 590 | 2026-11-09 15:30:00 | 2026-11-09 15:40:00 | AKTIF | False | bilinmiyor | bilinmiyor | Randevunun 24 saat önceki tahmin anına henüz ulaşılmadı. |
| 5541 | 880 | 2026-11-09 15:40:00 | 2026-11-09 15:50:00 | AKTIF | False | bilinmiyor | bilinmiyor | Randevunun 24 saat önceki tahmin anına henüz ulaşılmadı. |
| 5542 | 391 | 2026-11-09 15:50:00 | 2026-11-09 16:00:00 | AKTIF | False | bilinmiyor | bilinmiyor | Randevunun 24 saat önceki tahmin anına henüz ulaşılmadı. |

Kapasite: `{"slot_minutes_source": "doktor_takvimi.slot_dk", "inferred_service_duration": true, "calculated_slots": 42, "declared_slots": 42, "declared_capacity_matches": true, "active_bookings": 30, "cancelled_bookings": 1, "occupied_slots": 30, "free_slots": 12, "scheduled_occupancy": 0.7142857142857143, "existing_conflicts": [], "off_grid_or_outside": []}`.
Bu **plan doluluğudur**, gerçek hizmet kullanımı değildir. Mevcut çakışmalar
ve ızgara dışı kayıtlar analiz JSON'unda ayrı raporlanır. Veri anında bilinen
iptaller kapasite işgal etmez; henüz bilinmeyen gelecek iptaller aktif sayılır.
GELDI/GELMEDI, hedef veya sonraki teyit alanı çizelgeleme DTO'suna taşınmaz.
Hasta çakışması için aynı günün diğer doktor randevuları da kontrol edilir.

### Model riskleri ve alternatifler

PredictionService yeniden kullanıldı; erken/frozen model tahmini açılmadı.
24 saat penceresi, model eğitim bitişi veya randevunun o anda mevcut olması
kontrolünü geçemeyen risk **bilinmiyor** kalır. Yeni bir saat için eski model
skoru taşınmaz; başka saate ait skor geçersizdir. Risk kaynağı her kayıtta
model/senaryo/bilinmiyor olarak yazılır. Gerçek veri gününün Monte Carlo durumu:
`skipped`. Bilinmeyen risk otomatik olarak 0.5 veya başka bir
sayıya çevrilmez; bağımsız fixture sonuçları bu günün başarısı gibi sunulmaz.

İlk mevcut hastaya önerilen, birbirine alternatif en fazla 10 saat:

| başlangıç | bitiş | tür | gerekçe |
| --- | --- | --- | --- |
| 2026-11-09 08:00:00 | 2026-11-09 08:10:00 | NORMAL | Mesai/mola, branş, hasta ve doktor çakışması kontrol edildi. Risk eksik veya klasik strateji; olasılık uydurmadan ilk uygun saat. |
| 2026-11-09 08:10:00 | 2026-11-09 08:20:00 | NORMAL | Mesai/mola, branş, hasta ve doktor çakışması kontrol edildi. Risk eksik veya klasik strateji; olasılık uydurmadan ilk uygun saat. |
| 2026-11-09 08:40:00 | 2026-11-09 08:50:00 | NORMAL | Mesai/mola, branş, hasta ve doktor çakışması kontrol edildi. Risk eksik veya klasik strateji; olasılık uydurmadan ilk uygun saat. |
| 2026-11-09 09:30:00 | 2026-11-09 09:40:00 | NORMAL | Mesai/mola, branş, hasta ve doktor çakışması kontrol edildi. Risk eksik veya klasik strateji; olasılık uydurmadan ilk uygun saat. |
| 2026-11-09 09:40:00 | 2026-11-09 09:50:00 | NORMAL | Mesai/mola, branş, hasta ve doktor çakışması kontrol edildi. Risk eksik veya klasik strateji; olasılık uydurmadan ilk uygun saat. |
| 2026-11-09 10:10:00 | 2026-11-09 10:20:00 | NORMAL | Mesai/mola, branş, hasta ve doktor çakışması kontrol edildi. Risk eksik veya klasik strateji; olasılık uydurmadan ilk uygun saat. |
| 2026-11-09 11:10:00 | 2026-11-09 11:20:00 | NORMAL | Mesai/mola, branş, hasta ve doktor çakışması kontrol edildi. Risk eksik veya klasik strateji; olasılık uydurmadan ilk uygun saat. |
| 2026-11-09 11:30:00 | 2026-11-09 11:40:00 | NORMAL | Mesai/mola, branş, hasta ve doktor çakışması kontrol edildi. Risk eksik veya klasik strateji; olasılık uydurmadan ilk uygun saat. |
| 2026-11-09 11:50:00 | 2026-11-09 12:00:00 | NORMAL | Mesai/mola, branş, hasta ve doktor çakışması kontrol edildi. Risk eksik veya klasik strateji; olasılık uydurmadan ilk uygun saat. |
| 2026-11-09 13:20:00 | 2026-11-09 13:30:00 | NORMAL | Mesai/mola, branş, hasta ve doktor çakışması kontrol edildi. Risk eksik veya klasik strateji; olasılık uydurmadan ilk uygun saat. |

Öneriler mevcut randevuyu taşımaz/iptal etmez; biri seçilirse eski randevunun
atomik değiştirilmesi ileride yetkili entegrasyonun sorumluluğudur.

## Çizelgeleme algoritması

- Yarı açık zaman aralıkları kullanılır. Slot ızgarası mesai başlangıcına bağlı,
  molalar ve kısmi son slot dışarıdadır. Çalışmayan/aktif olmayan doktor,
  resmî tatil, arife öğleden sonrası, branş/yaş/cinsiyet uyumsuzluğu reddedilir.
- **A:** Dışarıdan sağlanan aday sırasıyla ilk uygun boş saat.
- **B:** Aynı sırayı ve tüm sert kısıtları korur; boş saatlerin
  ±30 dakika komşuluğundaki beklenen katılım yükü sezgiseli.
  Gerekli komşu risklerinden biri eksikse tüm seçenekler ilk uygun saat
  sıralamasına döner. Küresel optimum veya klinik öncelik algoritması değildir.
- Normal atamalar her seçimden sonra bellekte rezerve edilerek sonraki
  adayla hekim/hasta çakışması önlenir. Mevcut randevular değiştirilmez.
- **C:** B'den sonra kalan adaylar için yalnız kapasite doluyken, en fazla
  2 ayrı `YEDEK_SIMULASYON` taslağı. Bir slota en fazla
  bir yedek, farklı hasta, bilinen riskler, en kötü birlikte gelme olasılığı
  ≤0.20 ve negatif demo maliyet farkı gerekir.
  Varsayılan politika yedek taslaklarını kapalı tutar; C karşılaştırması bunları
  açıkça yalnız fixture simülasyonunda açar. **Her öneri insan onayı ister,
  hiçbir öneri otomatik onaylanmaz.**

0.19 sınıflama ve 0.30/0.65 etiket eşikleri çizelgeleme politikası olarak
kullanılmadı. 0.20 birlikte gelme sınırı ayrı bir demo
risk kısıtıdır; hastane politikası olarak doğrulanmamıştır.

## Bağımsız günlük senaryo ve Monte Carlo

Fixture: 2030-01-07, 08:00-16:00, 12:00-13:00 mola, 28 slot, 23 aktif ve 1 iptal
kaydı; grup 5'ten gelmiş gibi sıralı 8 bağımsız aday. Kaynak eğitim/test satırları
kopyalanmadı. Tüm fixture riskleri **senaryo girdisidir**, model tahmini değildir.
Planların tamamı katılım çekilişlerinden **önce** üretildi.
Tam saat listesi `fixture_planlari.csv`, insan onaylı taslak gerekçeleri `analiz.json`.

1000 tekrar, seed=42. Aynı katılımcı A/B/C'de aynı uniform çekilişi ve
hizmet süresi çekilişini alır; eşlenik karşılaştırma yapılır. Temel varsayım
bağımsız katılım. Hizmet süresi slotun 0.8/1.0/1.4 katı, olasılıklar
0.25/0.50/0.25. Dakiklik ve gün sonunda sıranın tamamen bitirilmesi varsayılır;
gelmeyen hasta hizmet almaz. Mola korunur, molaya sığmayan bölünmez hizmet
mola sonuna ertelenir; son mesai sonrasındaki hizmet fazla mesai sayılır.

### Temel senaryonun ölçülen ortalamaları

| metrik | A | B | C |
| --- | --- | --- | --- |
| atanamayan_talep | 3.0000 | 3.0000 | 1.0000 |
| ayni_saat_cift_gelme | 0.0000 | 0.0000 | 0.3920 |
| bos_doktor_dk | 140.7570 | 140.9010 | 111.9810 |
| cakisma_orani | 0.2512 | 0.2584 | 0.3665 |
| cakisma_sayisi | 4.6410 | 4.7460 | 7.4100 |
| demo_maliyet | 235.2120 | 237.6450 | 270.7155 |
| fazla_mesai_dk | 1.6230 | 1.7670 | 1.7940 |
| kapasite_kullanim_orani | 0.6649 | 0.6645 | 0.7334 |
| katilan_hasta | 17.8320 | 17.8320 | 19.6730 |
| ortalama_bekleme_dk | 2.4965 | 2.5612 | 4.4588 |
| planli_cakisma_cifti | 0.0000 | 0.0000 | 2.0000 |
| toplam_bekleme_dk | 46.4340 | 47.5740 | 91.5810 |
| yedek_oneri_sayisi | 0.0000 | 0.0000 | 2.0000 |

Temel senaryoda B-A kapasite farkı -0.034 yüzde puan, toplam bekleme farkı 1.140 dk. Bu çalıştırmada B için üstünlük gösterilemedi. C-A kapasite farkı 6.851 yüzde puan; hasta başına ortalama bekleme farkı 1.962 dk, toplam demo maliyet farkı 35.504 birim. C kapasiteyi artırırken bu varsayımlarda bekleme ve maliyet kötüleşti. Yerel tek-slot maliyet filtresi günlük kuyruk etkisini kapsamaz; tek başına onay için yeterli değildir. B veya C üretim politikası seçilmedi.

Metrik tanımları:
- Kapasite kullanımı = molalar dışındaki normal mesai hizmet dakikası /
  (sanal hekim sayısı × çalışma dakikası), 0..1. Boş süre bunun tamamlayıcısıdır.
- `cakisma_sayisi`: gelen hastanın varışında bütün kaynakların önceki hastalar
  nedeniyle dolu olduğu kuyruk olayı; oran gelen hastalara bölünür. Uzun hizmet
  nedeniyle A/B'de de kuyruk oluşabilir; bu, normal plan çakışması değildir.
- `planli_cakisma_cifti`: randevu aralıklarının önceden çakışan çiftleri.
  A/B yeni normal önerilerinde sıfır olmalıdır. `ayni_saat_cift_gelme`, aynı
  başlangıç saatindeki iki hastanın da gerçekleşmede gelmesidir.
- Bekleme yalnız gerçekten gelen ve planlanan hastalar içindir; atanmayan
  adayların günlerce randevu beklemesi bu metrikte yoktur, sayıları ayrıca verilir.
- Fazla mesai tüm sanal kaynakların mesai sonrası sürelerinin toplamıdır.
- Günlük p05/p95 ve Monte Carlo ortalama standart hataları CSV'dedir;
  klinik belirsizlik aralığı veya model parametre belirsizliği değildir.

### A'ya göre farklar ve eşlenik Monte Carlo %95 aralıkları

| strateji | metrik | ortalama_fark | mc_alt95 | mc_ust95 |
| --- | --- | --- | --- | --- |
| B-A | kapasite_kullanim_orani | -0.0003 | -0.0006 | -0.0001 |
| B-A | bos_doktor_dk | 0.1440 | 0.0343 | 0.2537 |
| B-A | cakisma_sayisi | 0.1050 | -0.0087 | 0.2187 |
| B-A | cakisma_orani | 0.0072 | 0.0008 | 0.0136 |
| B-A | fazla_mesai_dk | 0.1440 | 0.0343 | 0.2537 |
| B-A | ortalama_bekleme_dk | 0.0647 | -0.0109 | 0.1402 |
| B-A | toplam_bekleme_dk | 1.1400 | -0.2521 | 2.5321 |
| B-A | katilan_hasta | 0.0000 | 0.0000 | 0.0000 |
| B-A | yedek_oneri_sayisi | 0.0000 | 0.0000 | 0.0000 |
| B-A | atanamayan_talep | 0.0000 | 0.0000 | 0.0000 |
| B-A | planli_cakisma_cifti | 0.0000 | 0.0000 | 0.0000 |
| B-A | ayni_saat_cift_gelme | 0.0000 | 0.0000 | 0.0000 |
| B-A | demo_maliyet | 2.4330 | 0.1838 | 4.6822 |
| C-A | kapasite_kullanim_orani | 0.0685 | 0.0674 | 0.0696 |
| C-A | bos_doktor_dk | -28.7760 | -29.2354 | -28.3166 |
| C-A | cakisma_sayisi | 2.7690 | 2.5887 | 2.9493 |
| C-A | cakisma_orani | 0.1153 | 0.1063 | 0.1242 |
| C-A | fazla_mesai_dk | 0.1710 | 0.0567 | 0.2853 |
| C-A | ortalama_bekleme_dk | 1.9622 | 1.7656 | 2.1588 |
| C-A | toplam_bekleme_dk | 45.1470 | 40.8530 | 49.4410 |
| C-A | katilan_hasta | 1.8410 | 1.8178 | 1.8642 |
| C-A | yedek_oneri_sayisi | 2.0000 | 2.0000 | 2.0000 |
| C-A | atanamayan_talep | -2.0000 | -2.0000 | -2.0000 |
| C-A | planli_cakisma_cifti | 2.0000 | 2.0000 | 2.0000 |
| C-A | ayni_saat_cift_gelme | 0.3920 | 0.3580 | 0.4260 |
| C-A | demo_maliyet | 35.5035 | 31.1457 | 39.8613 |

Bu aralıklar yalnız sabit simülasyon varsayımları altındaki örnekleme hatasını
gösterir; veri/model kalibrasyon ve bağımlılık belirsizliğini kapsamaz.
Politika sonuçlara göre yeniden ayarlanmadı.

## İkili katılım ve overbooking duyarlılığı

Birincilin gelme olasılığı a=1-p1, yedeğinki b=1-p2.
Bağımsızlıkta P(ikisi)=a*b, P(hiçbiri)=(1-a)*(1-b),
P(tek)=a*(1-b)+(1-a)*b. Ortak hava, ulaşım ve takvim nedeniyle bağımsızlık
garanti değildir. Birlikte gelmenin Fréchet aralığı
max(0,a+b-1)..min(a,b). Bağımlılık parametresi 0 bağımsızlık,
-1 alt sınır, +1 üst sınır; araları doğrusal karışımdır, Pearson korelasyonu değildir.

Fixture C taslakları:

| talep | saat | birincil | P_ikisi_gelir | P_tek_gelir | P_hicbiri | en_kotu_ikisi | demo_maliyet_farki |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Q06 | 08:15:00 | F01 | 0.1900 | 0.7700 | 0.0400 | 0.2000 | -4.2750 |
| Q07 | 10:00:00 | F08 | 0.1800 | 0.7400 | 0.0800 | 0.2000 | -4.0500 |

54 sabit ikili senaryo: birincil gelmeme 0.20/0.50/0.80,
yedek gelmeme 0.10/0.40/0.70, bağımlılık -1/0/+1, sanal kapasite 1/2.
Tam olasılıklar, boş kapasite, bekleme, fazla mesai ve maliyetler
`ikili_duyarlilik.csv` içindedir. İkili analiz tek slot, slot kadar hizmet ve
sonraki slotların bulunmadığı varsayımıdır; günlük kuyruk simülasyonuyla aynı
nesne değildir. İki sanal hekim mevcut doktorun kapasitesinin değiştiği anlamına gelmez.

Demo maliyetleri: `{"collision_event": 15.0, "idle_minute": 1.0, "waiting_minute": 0.5, "overtime_minute": 1.0}`.
Çakışma başına + boş kapasite dakikası + toplam hasta bekleme dakikası +
fazla mesai dakikası maliyetlerinin toplamıdır. Birimler soyuttur; gerçek
hastane maliyeti değildir. Varsayılan politika `config/scheduling.toml` içindedir.

Altı Monte Carlo stres koşulu (her birinde aynı 1000 tekrar ve A/B/C):
temel, riskler -0.10, riskler +0.15 (0.01..0.99'a kırpılır), %50 ortak şok,
%20 uzun hizmet ve aynı plan için iki sanal hekim. Ortak şokta günlerin %50'sinde
tüm hastaların katılımı aynı uniform değerden üretilir; marjinaller korunur,
bağımsızlık bozulur. Tüm koşulların sonuçları `monte_carlo_metrikleri.csv` ve
farkları `strateji_farklari.csv` içindedir. Politika seçimi için holdout değillerdir.

### Tüm stres koşullarının ölçülen ana sonuçları

| senaryo | metrik | A | B | C |
| --- | --- | --- | --- | --- |
| dusuk_no_show | demo_maliyet | 247.1895 | 249.7050 | 249.7050 |
| dusuk_no_show | fazla_mesai_dk | 2.3520 | 2.2620 | 2.2620 |
| dusuk_no_show | kapasite_kullanim_orani | 0.7619 | 0.7621 | 0.7621 |
| dusuk_no_show | toplam_bekleme_dk | 79.8690 | 81.2100 | 81.2100 |
| iki_sanal_hekim | demo_maliyet | 563.5845 | 563.5845 | 536.6475 |
| iki_sanal_hekim | fazla_mesai_dk | 1.0920 | 1.0920 | 1.0920 |
| iki_sanal_hekim | kapasite_kullanim_orani | 0.3331 | 0.3331 | 0.3675 |
| iki_sanal_hekim | toplam_bekleme_dk | 4.4430 | 4.4430 | 5.1030 |
| ortak_sok | demo_maliyet | 283.4685 | 287.5650 | 364.9740 |
| ortak_sok | fazla_mesai_dk | 4.4040 | 4.4970 | 7.3410 |
| ortak_sok | kapasite_kullanim_orani | 0.6591 | 0.6589 | 0.7208 |
| ortak_sok | toplam_bekleme_dk | 90.1950 | 92.7960 | 208.3860 |
| temel | demo_maliyet | 235.2120 | 237.6450 | 270.7155 |
| temel | fazla_mesai_dk | 1.6230 | 1.7670 | 1.7940 |
| temel | kapasite_kullanim_orani | 0.6649 | 0.6645 | 0.7334 |
| temel | toplam_bekleme_dk | 46.4340 | 47.5740 | 91.5810 |
| uzun_hizmet | demo_maliyet | 345.5847 | 355.8705 | 469.9002 |
| uzun_hizmet | fazla_mesai_dk | 7.6806 | 7.9236 | 10.6398 |
| uzun_hizmet | kapasite_kullanim_orani | 0.7842 | 0.7836 | 0.8598 |
| uzun_hizmet | toplam_bekleme_dk | 177.6954 | 185.8350 | 364.5924 |
| yuksek_no_show | demo_maliyet | 247.5015 | 248.7810 | 246.6870 |
| yuksek_no_show | fazla_mesai_dk | 0.8700 | 0.8970 | 0.8970 |
| yuksek_no_show | kapasite_kullanim_orani | 0.5074 | 0.5073 | 0.5647 |
| yuksek_no_show | toplam_bekleme_dk | 16.2570 | 16.8180 | 27.8520 |

## Entegrasyon ve teknik riskler

Grup 5 aday seçimi, aciliyet/konum sıralaması ve mesajlaşması yeniden yazılmadı;
yalnız sağlanan aday listesi alınır. Grup 6 için JSON/CSV sözleşmesi
`docs/ENTEGRASYON_SOZLESMELERI.md` içindedir. Henüz HTTP API yoktur.

Gerçek hizmet, varış/gecikme, karar anındaki takvim/profil sürümü ve sonuç kayıt
zamanları şemada yoktur. Güncel takvim geçmişe taşınmaz; DB okuyucu yalnız veri
anının bugünü/geleceğini destekler. Eski GELDI/GELMEDI sonucuna göre yeniden
planlama yapılmaz. Tahmin servisinin geçmiş sonuç zamanına ilişkin sınırlaması
sürer; gerçek sistemde olay zamanları gerekir. Şikayet/klinik aciliyet kararları,
seyahat süresi, cihaz/oda/personel kaynakları, hasta onayı ve kapasite hukuku
ayrı entegrasyon gerektirir. Sentetik senaryo iyileşmesi klinik kanıt değildir.
Önceki kalibrasyon değerlendirmesinde sigmoid kabul edilmedi ve yüksek risk
kuyruğunun desteği küçüktü. Model olasılığının kendisi de belirsizdir; Fréchet
sınırı yalnız verilen marjinallerin bağımlılığını sınırlar, hatalı kalibre edilmiş
olasılığı güvenli hâle getirmez. Otomatik operasyon politikası çıkarılamaz.

## Komut ve kontrol kayıtları

Yerel pytest: 91 geçti; referans unittest: 106 geçti. Lint, biçim, syntax ve bağımlılık kontrolleri başarılı. Önceki 126 dosya SHA-256 ile aynı. Deterministik tekrarın analiz/CSV özetleri aynı.

Oluşturulan dosyalar:

| Dosya / dizin | İşlev |
|---|---|
| src/mhrs_noshow/scheduling/domain.py | Sonuç alanı taşımayan değişmez DTO'lar |
| scheduling/repository.py | Salt okunur gerçek şema ve PredictionService adaptörü |
| scheduling/engine.py | Slot, uygunluk, çakışma, alternatif ve taslak üretimi |
| scheduling/overbooking.py | İkili olasılık, bağımlılık ve demo maliyet analizi |
| scheduling/simulation.py | Kuyruk gerçekleştirmesi ve eşlenik Monte Carlo |
| scheduling/fixtures.py | Kaynak veriden bağımsız gün ve duyarlılık girdileri |
| scheduling/report.py ve scripts/simulate.py | Tek komutlu demo ve JSON/CSV/Markdown |
| config/scheduling.toml | Ayrı demo politika ve maliyet ayarları |
| tests/test_scheduling.py | Kısıt, sızıntı ve kaynak testleri |
| tests/test_scheduling_simulation.py | Gerçekleşme ve Monte Carlo testleri |
| docs/ENTEGRASYON_SOZLESMELERI.md | Grup 5/6 girdi/çıktı ve sorumluluk sözleşmeleri |
| reports/cizelgeleme/ | Gerçek çalıştırma JSON/CSV ve kalite kayıtları |
| reports/CIZELGELEME_SONUCLARI.md | Bu rapor |

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/simulate.py
# Belirli gün; sadece veri anının bugünü veya geleceği:
.\.venv\Scripts\python.exe -X utf8 scripts/simulate.py `
  --doktor-id 15 --tarih 2026-11-09 --tekrar 1000 --tohum 42
```

Tüm ham çıktı `analiz.json`; ek test/kalite ve korunmuş dosya SHA-256 kaydı
`kalite_kontrolleri.json` içine yazılır. Randevu, hasta veya hekim kaydı yazılmadı.
FastAPI/arayüz, gerçek MHRS ve push yoktur. Sonraki aşamaya geçilmez.
