# Model değerlendirme: olasılık, risk sıralaması ve karar eşikleri

## Sonuç ve korunan sistem

Sabit LogisticRegression için seçilen değerlendirme yaklaşımı **ham**,
doğrulamada seçilen sınıflama eşiği **0.19**.
Sigmoid kabul edilmedi; ham olasılık korundu. Bu eşik yalnız F1 amaçlı demo adayıdır;
operasyonel/klinik veya overbooking kararı değildir. Çalışan model, 0.50
sınıflama davranışı, prediction servisi ve risk konfigürasyonu değiştirilmedi.

| metrik | doğrulama | nihai test |
| --- | --- | --- |
| roc_auc | 0.701668 | 0.700879 |
| pr_auc_ap | 0.321824 | 0.338471 |
| brier_score | 0.118906 | 0.131496 |
| log_loss | 0.390676 | 0.422973 |
| precision | 0.346457 | 0.365714 |
| recall | 0.453608 | 0.460432 |
| f1 | 0.392857 | 0.407643 |

Test confusion matrix `[[TN, FP], [FN, TP]]`:
`[[564, 111], [75, 64]]`.
Sabit dış eğitim gelmeme oranını veren tahminin test Brier skoru
0.142633. Brier, kalibrasyonla birlikte ayırt
edicilik ve temel belirsizliği de ölçer; tek başına kalibrasyon kanıtı değildir.

## Deney protokolü ve testin tek kullanımı

İlk aşamadaki dış eğitim 3231 / test 814, iç eğitim 2553 / doğrulama 647
ayrımı ve 24 saatlik boşluklar aynen korundu. Ayrım metadatası önceki eğitim
raporuyla birebir karşılaştırıldı. İç doğrulamadaki ham AP de yeniden üretildi.
RandomForest yeniden seçime sokulmadı; model ve hiperparametreler sabit tutuldu.

Kalibrasyon, **yalnız iç eğitim** içindeki üç genişleyen zamansal katın
örnek dışı tahminlerinden öğrenildi. Her katın eğitim sonucu ilk tahmin anından
kesinlikle öncedir. İlk %40 başlangıç eğitimidir; sonraki üç %20 blok kalibrasyon
içindir. Aynı randevu iki kalibrasyon katına girmez. Kalibrasyon satırları ile
647 seçim/doğrulama satırı ayrıdır; test ikisinde de kullanılmaz.

| kat | eğitim n | eğitim sonu | kalibrasyon n | kalibrasyon başı | kalibrasyon sonu |
| --- | --- | --- | --- | --- | --- |
| 1 | 1015 | 2026-02-25 14:45:00 | 510 | 2026-02-27 11:45:00 | 2026-04-06 08:15:00 |
| 2 | 1528 | 2026-04-03 15:45:00 | 510 | 2026-04-06 08:30:00 | 2026-05-12 08:30:00 |
| 3 | 2021 | 2026-05-11 08:30:00 | 512 | 2026-05-12 08:45:00 | 2026-06-30 15:20:00 |

Kalibrasyon desteği: n=1532,
gelmedi=222.
Sigmoid `sigmoid(a * logit(p) + b)` biçiminde, C=1 sabit düzenlemeli tek değişkenli
lojistik regresyondur; scikit-learn'ün Platt uygulamasının birebir kopyası değildir.
Kalibrasyon katsayıları doğrulamada yeniden öğrenilmez.

Sonuçlara bakmadan yazılan protokol: en az 500 kalibrasyon kaydı, her iki
kalibrasyon/seçim sınıfında en az 50 kayıt; pozitif eğim; en az 0.002 mutlak
ve %5 göreli Brier iyileşmesi; hasta kümesi bootstrap kazanç aralığının alt
sınırı >0; log loss kötüleşmemeli. 2000 tekrar, tohum 42. Bunlar evrensel
istatistiksel standart değil, bu deneye ait temkinli kabul kurallarıdır.

Seçim, politikayı ve girdi SHA-256'larını `degerlendirme/politika_kilidi.json`
içine yazdıktan sonra sonlandırıldı. Nihai test yalnız kilitli yaklaşım/eşikle
**bir kez** hesaplandı. Yeni test eşik taraması veya ikinci kalibrasyon adayı yok.
`test_calistirma_kaydi.json` ikinci çalıştırmayı engeller; rapor/grafik yeniden
üretimi yalnız kayıtlı ölçümleri okur. Testteki %10/%20/%30 dilimleri önceden
belirlenmiş betimsel çıktılardır, seçim aracı değildir.

Bu, ilk aşamada zaten raporlanmış **aynı** test dönemidir; tüm proje açısından
daha önce hiç görülmemiş yeni bir kohort değildir. Bu aşamada test sonucu
üzerinden hiçbir karar geri beslenmedi. Yeni bir politika arama turu için ileri
tarihli yeni holdout gerekir.

Doğrulama skorları 2553 iç eğitim satırında eğitilen taban modelden gelir;
nihai test, mevcut 3231 satırda yeniden eğitilmiş joblib modelinden gelir.
Kalibrasyon kabul edilseydi yalnız eğitimden öğrenilmiş aynı dönüşüm aktarılacaktı.
Kat modellerinden yeniden eğitilmiş modele skor aktarımı ölçek kayması riski taşır;
gerekirse gelecekte yeniden eğitme sonrası bağımsız bir kalibrasyon dönemi ayrılmalıdır.

## Kalibrasyon bulguları

| yaklaşım | Brier | log loss |
| --- | --- | --- |
| ham | 0.118906 | 0.390676 |
| sigmoid | 0.120574 | 0.399308 |

Sigmoid eğimi 0.375545, sabiti -1.104698. Doğrulamada Brier kazancı (ham - sigmoid) **-0.001668**, eşlenik hasta bootstrap %95 aralığı [-0.006512, 0.002943].

Kalibrasyon uyum örneğinde Brier ham=0.130061, sigmoid=0.120875; bunlar kabul ölçümü değildir.

| kontrol | geçti |
| --- | --- |
| kalibrasyon_satiri_yeterli | True |
| kalibrasyon_siniflari_yeterli | True |
| secim_siniflari_yeterli | True |
| pozitif_egim | True |
| mutlak_brier_kazanci | False |
| goreli_brier_kazanci | False |
| bootstrap_alt_sinir_pozitif | False |
| log_loss_kotulesmedi | False |

Uyum verisindeki iyileşmenin bağımsız doğrulamada tersine dönmesi,
aşırı uyum veya katlar arasında skor/dağılım aktarımı sorunu olabileceğini
gösterir; nedenleri bu deneyle ayrıştırılamaz. Küçük kuyruk dilimlerine
bakarak yeni kalibrasyon/hiperparametre araması yapılmadı.

Ham modelin doğrulama ortalama tahmini %15.86, gözlenen oran %14.99; testte ortalama tahmin %15.45, gözlenen oran %17.08. Doğrulamadaki hafif fazla tahmin, testte eksik tahmine dönüşüyor. Bu bulgu yalnız betimseldir; testten yeniden kalibrasyon yapılmadı.

![Kalibrasyon eğrileri](degerlendirme/grafikler/kalibrasyon.png)

10 eşit genişlikte olasılık dilimi (0.10 adım) kullanıldı. Boş dilimler çizilmez
ve oranları sıfır kabul edilmez. Seyrek kuyruk dilimlerinde belirsizlik yüksektir.
Wilson aralıkları randevuları bağımsız varsayar; aynı hastanın tekrarları ve zaman
bağımlılığı nedeniyle betimseldir. Brier farkı için hasta bootstrap tekrarları
hastaya ait tüm doğrulama kayıtlarını birlikte taşır; ortak takvim etkisini tam
yakalamaz ve kesin klinik güven aralığı değildir.

### Ham doğrulama kalibrasyon dilimleri

| dilim | alt | ust | n | gelmedi | oran | alt95 | ust95 | ortalama_olasilik |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 0.000000 | 0.100000 | 214 | 13 | 0.060748 | 0.035841 | 0.101146 | 0.079055 |
| 2 | 0.100000 | 0.200000 | 315 | 42 | 0.133333 | 0.100178 | 0.175324 | 0.135051 |
| 3 | 0.200000 | 0.300000 | 61 | 19 | 0.311475 | 0.209374 | 0.435914 | 0.245986 |
| 4 | 0.300000 | 0.400000 | 19 | 9 | 0.473684 | 0.273298 | 0.682922 | 0.356666 |
| 5 | 0.400000 | 0.500000 | 13 | 4 | 0.307692 | 0.126807 | 0.576307 | 0.442172 |
| 6 | 0.500000 | 0.600000 | 15 | 5 | 0.333333 | 0.151763 | 0.582865 | 0.544571 |
| 7 | 0.600000 | 0.700000 | 4 | 2 | 0.500000 | 0.150039 | 0.849961 | 0.650286 |
| 8 | 0.700000 | 0.800000 | 4 | 1 | 0.250000 | 0.045587 | 0.699358 | 0.727187 |
| 9 | 0.800000 | 0.900000 | 0 | 0 | ölçülemedi | ölçülemedi | ölçülemedi | ölçülemedi |
| 10 | 0.900000 | 1.000000 | 2 | 2 | 1.000000 | 0.342380 | 1.000000 | 0.976879 |

### Nihai test kalibrasyon dilimleri

| dilim | alt | ust | n | gelmedi | oran | alt95 | ust95 | ortalama_olasilik |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 0.000000 | 0.100000 | 293 | 26 | 0.088737 | 0.061276 | 0.126843 | 0.078465 |
| 2 | 0.100000 | 0.200000 | 360 | 55 | 0.152778 | 0.119295 | 0.193593 | 0.134465 |
| 3 | 0.200000 | 0.300000 | 85 | 25 | 0.294118 | 0.207855 | 0.398185 | 0.238853 |
| 4 | 0.300000 | 0.400000 | 36 | 15 | 0.416667 | 0.271406 | 0.577997 | 0.343431 |
| 5 | 0.400000 | 0.500000 | 20 | 11 | 0.550000 | 0.342085 | 0.741802 | 0.461131 |
| 6 | 0.500000 | 0.600000 | 11 | 3 | 0.272727 | 0.097461 | 0.565645 | 0.547329 |
| 7 | 0.600000 | 0.700000 | 6 | 2 | 0.333333 | 0.096771 | 0.700007 | 0.643521 |
| 8 | 0.700000 | 0.800000 | 0 | 0 | ölçülemedi | ölçülemedi | ölçülemedi | ölçülemedi |
| 9 | 0.800000 | 0.900000 | 2 | 1 | 0.500000 | 0.094531 | 0.905469 | 0.805785 |
| 10 | 0.900000 | 1.000000 | 1 | 1 | 1.000000 | 0.206549 | 1.000000 | 0.979615 |

## Doğrulama eşik analizi

0.10-0.50, 0.01 adımla 41 eşik. Karar `p >= eşik`; pozitif GELMEDI.
Seçim: en yüksek F1; eşitlikte en yüksek precision, sonra yüksek eşik.
FP/FN maliyetleri verilmediği için F1 yalnız demo amacıdır; maliyet optimumu
veya klinik optimum değildir. Precision paydası sıfırsa 0 raporlanır.
Seçilmiş eşikteki doğrulama metriği aynı veriyle seçildiğinden iyimser olabilir.
Çalışan sisteme bu eşik otomatik uygulanmadı.

| esik | precision | recall | f1 | FP | FN | TP | TN |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0.100000 | 0.193995 | 0.865979 | 0.316981 | 349 | 13 | 84 | 201 |
| 0.110000 | 0.200000 | 0.783505 | 0.318658 | 304 | 21 | 76 | 246 |
| 0.120000 | 0.208861 | 0.680412 | 0.319613 | 250 | 31 | 66 | 300 |
| 0.130000 | 0.234432 | 0.659794 | 0.345946 | 209 | 33 | 64 | 341 |
| 0.140000 | 0.258333 | 0.639175 | 0.367953 | 178 | 35 | 62 | 372 |
| 0.150000 | 0.277512 | 0.597938 | 0.379085 | 151 | 39 | 58 | 399 |
| 0.160000 | 0.304598 | 0.546392 | 0.391144 | 121 | 44 | 53 | 429 |
| 0.170000 | 0.314103 | 0.505155 | 0.387352 | 107 | 48 | 49 | 443 |
| 0.180000 | 0.326241 | 0.474227 | 0.386555 | 95 | 51 | 46 | 455 |
| 0.190000 | 0.346457 | 0.453608 | 0.392857 | 83 | 53 | 44 | 467 |
| 0.200000 | 0.355932 | 0.432990 | 0.390698 | 76 | 55 | 42 | 474 |
| 0.210000 | 0.357798 | 0.402062 | 0.378641 | 70 | 58 | 39 | 480 |
| 0.220000 | 0.349515 | 0.371134 | 0.360000 | 67 | 61 | 36 | 483 |
| 0.230000 | 0.361702 | 0.350515 | 0.356021 | 60 | 63 | 34 | 490 |
| 0.240000 | 0.359551 | 0.329897 | 0.344086 | 57 | 65 | 32 | 493 |
| 0.250000 | 0.361446 | 0.309278 | 0.333333 | 53 | 67 | 30 | 497 |
| 0.260000 | 0.358025 | 0.298969 | 0.325843 | 52 | 68 | 29 | 498 |
| 0.270000 | 0.391892 | 0.298969 | 0.339181 | 45 | 68 | 29 | 505 |
| 0.280000 | 0.385714 | 0.278351 | 0.323353 | 43 | 70 | 27 | 507 |
| 0.290000 | 0.396825 | 0.257732 | 0.312500 | 38 | 72 | 25 | 512 |
| 0.300000 | 0.403509 | 0.237113 | 0.298701 | 34 | 74 | 23 | 516 |
| 0.310000 | 0.400000 | 0.226804 | 0.289474 | 33 | 75 | 22 | 517 |
| 0.320000 | 0.407407 | 0.226804 | 0.291391 | 32 | 75 | 22 | 518 |
| 0.330000 | 0.396226 | 0.216495 | 0.280000 | 32 | 76 | 21 | 518 |
| 0.340000 | 0.403846 | 0.216495 | 0.281879 | 31 | 76 | 21 | 519 |
| 0.350000 | 0.392157 | 0.206186 | 0.270270 | 31 | 77 | 20 | 519 |
| 0.360000 | 0.404255 | 0.195876 | 0.263889 | 28 | 78 | 19 | 522 |
| 0.370000 | 0.391304 | 0.185567 | 0.251748 | 28 | 79 | 18 | 522 |
| 0.380000 | 0.380952 | 0.164948 | 0.230216 | 26 | 81 | 16 | 524 |
| 0.390000 | 0.390244 | 0.164948 | 0.231884 | 25 | 81 | 16 | 525 |
| 0.400000 | 0.368421 | 0.144330 | 0.207407 | 24 | 83 | 14 | 526 |
| 0.410000 | 0.333333 | 0.123711 | 0.180451 | 24 | 85 | 12 | 526 |
| 0.420000 | 0.363636 | 0.123711 | 0.184615 | 21 | 85 | 12 | 529 |
| 0.430000 | 0.343750 | 0.113402 | 0.170543 | 21 | 86 | 11 | 529 |
| 0.440000 | 0.354839 | 0.113402 | 0.171875 | 20 | 86 | 11 | 530 |
| 0.450000 | 0.354839 | 0.113402 | 0.171875 | 20 | 86 | 11 | 530 |
| 0.460000 | 0.379310 | 0.113402 | 0.174603 | 18 | 86 | 11 | 532 |
| 0.470000 | 0.407407 | 0.113402 | 0.177419 | 16 | 86 | 11 | 534 |
| 0.480000 | 0.384615 | 0.103093 | 0.162602 | 16 | 87 | 10 | 534 |
| 0.490000 | 0.384615 | 0.103093 | 0.162602 | 16 | 87 | 10 | 534 |
| 0.500000 | 0.400000 | 0.103093 | 0.163934 | 15 | 87 | 10 | 535 |

![Eşik etkisi](degerlendirme/grafikler/esik_etkisi.png)

Ham ve (denendiyse) sigmoid 41 eşik tablosu ayrıca CSV olarak saklandı.
Test için 41 eşik tablosu üretilmedi; yalnız kilitli eşik ölçüldü.

## Risk sıralaması ve sabit risk grupları

Üst %10, %20 ve %30 **kümülatif** gruplardır; n=ceil(pay * dönem büyüklüğü).
Bağlı skorlar randevu ID'si artan sırasıyla çözülür; ID modele özellik olarak
girmez. Lift = üst gruptaki gözlenen oran / aynı dönemin toplam gelmeme oranı.
Rastgele sıralamanın beklenen lift'i 1'dir; rastgele bir örneklem simülasyonu
yapılmış gibi sunulmaz. Pozitif eğimli sigmoid tekdüzedir; sıralamayı iyileştirmesi
beklenmez, olasılık değerlerini değiştirir.

### Doğrulama üst risk grupları

| ust_pay | n | gelmedi | oran | alt95 | ust95 | temel_oran | lift | gelmeyen_yakalama_orani |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0.100000 | 65 | 26 | 0.400000 | 0.289720 | 0.521440 | 0.149923 | 2.668041 | 0.268041 |
| 0.200000 | 130 | 44 | 0.338462 | 0.262799 | 0.423397 | 0.149923 | 2.257573 | 0.453608 |
| 0.300000 | 195 | 56 | 0.287179 | 0.228270 | 0.354312 | 0.149923 | 1.915517 | 0.577320 |

### Önceden seçilen yaklaşımın nihai test üst risk grupları

| ust_pay | n | gelmedi | oran | alt95 | ust95 | temel_oran | lift | gelmeyen_yakalama_orani |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0.100000 | 82 | 37 | 0.451220 | 0.348113 | 0.558692 | 0.170762 | 2.642393 | 0.266187 |
| 0.200000 | 163 | 59 | 0.361963 | 0.292151 | 0.438131 | 0.170762 | 2.119698 | 0.424460 |
| 0.300000 | 245 | 78 | 0.318367 | 0.263224 | 0.379119 | 0.170762 | 1.864396 | 0.561151 |

![Risk sıralaması ve lift](degerlendirme/grafikler/risk_siralamasi.png)

### Sabit demo risk grupları: doğrulama

| dilim | alt | ust | n | gelmedi | oran | alt95 | ust95 | ortalama_olasilik |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 0.000000 | 0.300000 | 590 | 74 | 0.125424 | 0.101099 | 0.154595 | 0.126210 |
| 2 | 0.300000 | 0.650000 | 48 | 18 | 0.375000 | 0.252153 | 0.516372 | 0.443914 |
| 3 | 0.650000 | 1.000000 | 9 | 5 | 0.555556 | 0.266651 | 0.811221 | 0.761030 |

### Sabit demo risk grupları: nihai test

| dilim | alt | ust | n | gelmedi | oran | alt95 | ust95 | ortalama_olasilik |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 0.000000 | 0.300000 | 738 | 106 | 0.143631 | 0.120172 | 0.170782 | 0.124255 |
| 2 | 0.300000 | 0.650000 | 71 | 31 | 0.436620 | 0.327461 | 0.552285 | 0.424041 |
| 3 | 0.650000 | 1.000000 | 5 | 2 | 0.400000 | 0.117621 | 0.769276 | 0.790437 |

Testte düşük/orta/yüksek gruplar sırasıyla n=738/71/5. Yüksek grupta gözlenen oran %40.00, ortalama tahmin %79.04. Kuyrukta fazla tahmin işareti var; çok küçük destek nedeniyle yüksek etiketinin güvenilirliği ve risk gruplarında katı artan gözlenen oran doğrulanamaz. Bu bilgiyle eşikler değiştirilmedi.

![Demo risk grupları](degerlendirme/grafikler/risk_gruplari.png)

Dilimler `[0,0.30)`, `[0.30,0.65)`, `[0.65,1]`. Boş grupta oran bilinmiyor;
çok az kayıtla yüksek grubun güvenilirliği doğrulanamaz. Risk grubu eşikleri
0.30/0.65 sabit ve klinik olarak doğrulanmamıştır. **Sınıflama demo eşiği**
0.19 bunlardan ayrıdır. Gelecekteki **overbooking
politika eşiği tanımsızdır (`null`)**; bu çalışmada kapasite kararı üretilmez.

## Dönem oranları ve dağılım değişimi

| donem | n | gelmedi | oran | alt95 | ust95 | baslangic | bitis |
| --- | --- | --- | --- | --- | --- | --- | --- |
| egitim | 2553 | 346 | 0.135527 | 0.122796 | 0.149353 | 2025-11-06 08:10:00 | 2026-06-30 15:20:00 |
| dogrulama | 647 | 97 | 0.149923 | 0.124485 | 0.179493 | 2026-07-01 15:30:00 | 2026-08-31 10:30:00 |
| test | 814 | 139 | 0.170762 | 0.146472 | 0.198144 | 2026-09-01 10:40:00 | 2026-11-05 15:00:00 |
| dis_egitim_birlesik | 3231 | 448 | 0.138657 | 0.127169 | 0.151003 | 2025-11-06 08:10:00 | 2026-08-31 10:30:00 |

`dis_egitim_birlesik`, iç eğitim ve doğrulamayı içeren 3231 satırlık yeniden
eğitim kümesidir; ilk üç dönemden bağımsız dördüncü örneklem değildir.
Doğrulama - eğitim farkı 1.440 yüzde puan; test - eğitim farkı 3.523 yüzde puan.

Ölçülen belirgin farklar: önceki randevu sayısı ortalaması 2.54'ten 5.63'e yükseldi (standart fark 1.101). Branş toplam varyasyonu 0.168, haftanın günü toplam varyasyonu 0.193. Temel oran artışı ve bileşim farkı izleme gerektiriyor; bunlar tek başına kavram kaymasını kanıtlamaz.

![Aylık hedef oranları](degerlendirme/grafikler/zamansal_dagilim.png)

Sayısal değişim `(dönem ortalaması - iç eğitim ortalaması) / iç eğitim std`;
standart sapma sıfırsa ölçülemez. Kategorik toplam varyasyon 0..1'dir.
Bu ölçülerdeki değişim veri kaymasına işaret edebilir; tek başına concept drift
veya nedensellik kanıtı değildir. Geçmiş sayaçlarının dönem ilerledikçe büyümesi
beklenen maruziyet değişimidir ve model izlenirken dikkate alınmalıdır.
Mevsimsellik, hasta/branş bileşimi ve sentetik üretim mekanizması ayrıştırılmadan
oran değişiminin nedeni kesinleştirilemez. Testte ölçülen dağılım farklarıyla
politika/model değiştirilmedi.

### Doğrulama özellik kayması

| ozellik | olcum | deger | egitim_ortalama | donem_ortalama |
| --- | --- | --- | --- | --- |
| yas | standart_ortalama_farki | -0.105186 | 40.466118 | 37.993818 |
| kronik_var | standart_ortalama_farki | -0.068417 | 0.285938 | 0.255023 |
| bekleme_gun | standart_ortalama_farki | 0.046930 | 11.956913 | 12.460587 |
| saat | standart_ortalama_farki | -0.039954 | 11.446533 | 11.349304 |
| tatil_yakin | standart_ortalama_farki | -0.035703 | 0.077556 | 0.068006 |
| mesafe_km | standart_ortalama_farki | -0.088538 | 15.214924 | 12.153787 |
| onceki_randevu_sayisi | standart_ortalama_farki | 0.906225 | 2.538190 | 5.080371 |
| onceki_gelmeme_sayisi | standart_ortalama_farki | 0.543638 | 0.344301 | 0.795981 |
| onceki_iptal_sayisi | standart_ortalama_farki | 0.551773 | 0.486486 | 0.948995 |
| cinsiyet | toplam_varyasyon | 0.069230 | ölçülemedi | ölçülemedi |
| brans_id | toplam_varyasyon | 0.209764 | ölçülemedi | ölçülemedi |
| hastane_id | toplam_varyasyon | 0.090030 | ölçülemedi | ölçülemedi |
| haftanin_gunu | toplam_varyasyon | 0.031733 | ölçülemedi | ölçülemedi |
| kaynak | toplam_varyasyon | 0.017243 | ölçülemedi | ölçülemedi |

### Test özellik kayması

| ozellik | olcum | deger | egitim_ortalama | donem_ortalama |
| --- | --- | --- | --- | --- |
| yas | standart_ortalama_farki | -0.086629 | 40.466118 | 38.429975 |
| kronik_var | standart_ortalama_farki | -0.061862 | 0.285938 | 0.257985 |
| bekleme_gun | standart_ortalama_farki | -0.082179 | 11.956913 | 11.074939 |
| saat | standart_ortalama_farki | -0.016396 | 11.446533 | 11.406634 |
| tatil_yakin | standart_ortalama_farki | -0.028157 | 0.077556 | 0.070025 |
| mesafe_km | standart_ortalama_farki | 0.032208 | 15.214924 | 16.328501 |
| onceki_randevu_sayisi | standart_ortalama_farki | 1.101358 | 2.538190 | 5.627764 |
| onceki_gelmeme_sayisi | standart_ortalama_farki | 0.623588 | 0.344301 | 0.862408 |
| onceki_iptal_sayisi | standart_ortalama_farki | 0.769441 | 0.486486 | 1.131450 |
| cinsiyet | toplam_varyasyon | 0.049158 | ölçülemedi | ölçülemedi |
| brans_id | toplam_varyasyon | 0.168109 | ölçülemedi | ölçülemedi |
| hastane_id | toplam_varyasyon | 0.041449 | ölçülemedi | ölçülemedi |
| haftanin_gunu | toplam_varyasyon | 0.192768 | ölçülemedi | ölçülemedi |
| kaynak | toplam_varyasyon | 0.011252 | ölçülemedi | ölçülemedi |

## Veri sızıntısı ve tahmin zamanı yeniden denetimi

- Tahmin anı randevudan 24 saat öncesidir. Sonradan oluşturulan normal kayıtlar
  (374) ve çifte kayıtlar
  (187) eğitim dışı kaldı.
- Model girdisi açık izin listesidir: kimlikler, hedef/durum, günlük gerçek hava,
  mevcut iptal, hatırlatma ve teyit giremez. Bağımsız geçmiş sorgusu
  4808 satırı doğruladı;
  4 tam sınır kaydı
  kesin önce koşuluna uyarlandı. Testlerde sınır ve sonradan eklenen sonuç
  değişimlerine karşı değişmezlik tekrar kontrol edildi.
- Sonucun kayda geçme zamanı yoktur. GELDI/GELMEDI sonucunun randevu saatinde
  bilindiği varsayımı sürüyor; gerçek sistemde sonuç olay zamanı gerekir.
  Güncel demografi/mesafe geçmişte sabit varsayılır; geçmiş profil sürümleri yoktur.
- Eğitim/kalibrasyon/test içinde önceki randevu sonucu kendi tahmin anından önce
  biliniyorsa sonraki kaydın geçmişine girebilir. Bu zaman içinde ilerleyen
  değerlendirmedir; tüm dönemin tek anda topluca tahmini değildir.
- İptal edilenler dışlandığından olasılık iptal edilmeyen normal randevulara
  koşulludur. Aynı hastalar dönemler arasında bulunabilir; hasta kimliği modelde
  olmasa da yeni hasta genellemesi ayrıca ölçülmelidir.

## Yeniden üretim, kontroller ve sonraki adım

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/evaluate_model.py --stage dogrulama
.\.venv\Scripts\python.exe -X utf8 scripts/evaluate_model.py --stage test
.\.venv\Scripts\python.exe -X utf8 scripts/evaluate_model.py --stage rapor
```

İlk iki adım bu deney için tamamlandığında tekrar çalışmayı reddeder.
Rapor adımı saklanan ölçümleri okuyarak güvenle tekrar çalışabilir. Yeni bir
deney farklı bir ileri dönem test kümesiyle ve yeni protokolle tasarlanmalıdır;
mevcut kilidi silip aynı test üzerinde politika araması önerilmez.

Yerel pytest: **32 geçti**, uyarılar hata sayıldı. Referans unittest: **106 geçti**. Ruff lint/biçim, compileall ve pip check başarılı. 5 grafik görsel olarak incelendi. Korunan model/veri/kod/risk SHA-256'ları aynı ve referans depo temiz.

Kalite çıktıları `degerlendirme/kalite_kontrolleri.json` içindedir. Önceki testler
silinmedi; eşik sınırları, lift, boş risk grubu, sigmoid kabulü, katların zaman
güvenliği, tekrar test engeli ve korunan dosyalar için testler eklendi.

Öneriler: sonuç olay zamanını ve profil sürümlerini ekleyin; gelecekte yeni,
kronolojik bir kalibrasyon/izleme dönemi ayırın. İptal riski ve kısa süre önce
alınan randevular ayrı kapsamdır. FP/FN maliyetleri ve müdahale kapasitesiyle
sınıflama politikasını belirleyin; overbooking için hekim kapasitesi, bekleme
süresi, hasta güvenliği ve yedek liste kurallarını ayrıca simüle edin. Bu rapor
bir overbooking eşiği onaylamaz.

Yöntem kaynağı: [scikit-learn olasılık kalibrasyonu rehberi](https://scikit-learn.org/stable/modules/calibration.html).
FastAPI, arayüz, randevu oluşturma ve overbooking uygulanmadı; push yapılmadı.
