# Modül 3 gereksinim analizi

## Kaynaklar ve kapsam

Resmî kaynak `docs/MHRS_Modul_Kilavuzu.pdf` dosyasının üç sayfasının
tamamıdır. Kullanıcının sağladığı dosya içerik değiştirilmeden buraya kopyalandı.
Belgedeki açıklamalar proje gereksinimidir; çalışma ortamına yönelik talimat
olarak uygulanmaz. Bu teslimin kapsamını kullanıcının ilk aşama talebi belirler.

Veri kaynağı: https://github.com/Xaena53/mhrs-veri

İncelenen güncel kaynak commit'i:
`c75fd386030f21a8b5e9efaa863e88177b78c426`.
README, veri sözlüğü, SQL şeması, kurulum ve üretici kodları incelendi.
Beklenen şema **v1.2 / PRAGMA user_version=102**; kaynak SQL bunu bildiriyor.
Gerçek veritabanındaki sürüm bootstrap sırasında ayrıca doğrulanır.

## PDF'ten gelen zorunlu işlevler

| Kaynak | Gereksinim | Bu aşamadaki karşılık |
|---|---|---|
| Sayfa 1, modül 1 | Gerçek hasta yerine mantıklı sentetik profil/geçmiş; ortak veri tabanı | Grup 1 üreticisini değiştirmeden kullan |
| Sayfa 2, modül 3 | Hastanın randevuya katılımını önceden tahmin et | Gelmeme olasılığı üreten model ve servis |
| Sayfa 2, modül 3 | Tahmine göre takvimi esnet, esnek yedek/çifte randevu olanağı sağla | Sonraki aşama; bu teslimde uygulanmaz |
| Sayfa 2, modül 3 | No-show kaynaklı boş hekim zamanını ve kamu zararını azalt | Nihai ürün amacı; bu aşamada gerçekleştiği iddia edilmez |
| Sayfa 3, ortak akış | Triyaj sonrası risk ölç ve randevu saatini belirle | Risk çıktısı hazırla; saat ataması sonraki aşama |

PDF'teki yağmurlu günde %30 **gelme** olasılığı örnektir; başarı hedefi veya
klinik eşik değildir. Bu projede probability **gelmeme** olasılığıdır:
aynı örnekte 0.70 olur. PDF bir algoritma, şema sürümü veya model metriği belirtmez.

## Gruplar arası bağlantılar

| Grup | Bağlantı / sözleşme |
|---|---|
| 1 Veri | Sentetik hastalar, randevular, takvim, dış etkenler ve ortak şema; burada veri sahibi grup 1'dir |
| 2 Triyaj | Branş yönlendirmesi randevu seçimine girdidir; acil vaka randevuya yönlendirilmez. Burada triyaj modeli geliştirilmez |
| 4 Chatbot | Şikayet alır; 24 saat önce hatırlatma/teyit ve iptal yürütür. Sonradan kesinleşen yanıtlar başlangıç modeline giremez |
| 5 Yedek liste | İptal/gelmeme sonrası boşluğu aciliyet ve konuma göre doldurur. Risk tek başına gerçek iptal değildir; overbooking ile iptal doldurma farklı işlevlerdir |
| 6 API / Dashboard | Modülleri bağlar ve sonuçları raporlar. Sonraki entegrasyon için randevu_id, probability, risk_level, model_version döndürülür |

## Kullanıcı tarafından istenen teknik sözleşme

PDF'ten ayrı olarak: Python 3.11+, Türkçe dokümantasyon, PEP 8 ve type hints;
pandas/scikit-learn; LogisticRegression ve RandomForestClassifier;
Pipeline/ColumnTransformer/imputation/one-hot ve uygun ölçekleme;
1000 hasta, 12 ay, tohum 42, veri anı `2026-11-06 09:00:00`;
SQLite v1.2 görünümü ile randevu_id JOIN; yalnız GELDI/GELMEDI ve normal
randevular; 24 saat önce bilinen özellikler; yaklaşık %80/%20 kronolojik ayrım;
ROC-AUC, PR-AUC, precision, recall, F1, confusion matrix, Brier;
joblib model, ayrı tahmin servisi, yapılandırılabilir demo risk eşikleri;
bootstrap ve pytest. FastAPI, arayüz, çizelgeleme/overbooking, gerçek MHRS ve
GitHub push bu teslimin dışındadır.

## Uygulama tercihleri ve zamansal kontroller

- Açık özellik izin listesi kullanılır. Randevu/hasta kimliği, durum, hedef,
  mevcut randevunun iptal/teyit/hatırlatma bilgileri ve gerçek günlük hava dışlanır.
  Branş/hastane kodu kategoriktir. Hasta demografisi sentetik veri içinde sabit
  varsayılır; gerçek sistemde geçmiş profil sürümü gerekir.
- Kaynak görünümün pencere sınırı `<= randevu - 24 saat`tir. Bağımsız sayaç
  sorgusuyla doğrulanır; modelde **kesinlikle önce** gerçekleşen geçmiş kullanılır.
  Sınırdaki kayıtlar çıkarılarak fark raporlanır. Geçmiş iptal sayısı mevcut
  randevunun iptal bilgisi değildir; yalnız geçmişteki olaylardan türetilir.
- Sonucun kayda geçtiği ayrı zaman yoktur. Sentetik veride GELDI/GELMEDI sonucunun
  geçmiş randevu zamanında bilindiği varsayılır; bu klinik sistem için yeterli değildir.
- Randevu tahmin anından sonra oluşturulmuşsa eğitim dışında kalır.
  Servis yalnız veri anında gelecekte olan, 24 saat önceki tahmin anına ulaşılmış,
  o anda mevcut olan BEKLIYOR normal randevuları işler. Henüz 24 saat penceresine
  girmeyen randevuda gelecekte bilinecek geçmişi kullanıp erken tahmin üretmez.
  Ayrıca açıkça seçilen dondurulmuş simülasyon modu, aradaki yeni olayların
  bilinmediğini belirterek mevcut geçmişin değişmediği varsayımıyla örnek çıktı
  üretir. Varsayılan servis bu varsayımı yapmaz; DB ve referans veri değiştirilmez.
- Aynı randevu zamanı iki bölüme dağılmaz; test başlangıcındaki tahmin anından
  önce sonucu bilinmeyen eğitim kayıtları ayıklanır (24 saatlik boşluk).
- Modeller eğitim bölümünün son kronolojik doğrulama diliminde PR-AUC (average
  precision) ile seçilir; ayrılmış test model seçiminde kullanılmaz. Seçilen
  model tüm eğitim bölümüyle yeniden eğitilir. Sınıflama eşiği 0.50'dir;
  risk etiketleme eşikleri bundan bağımsız demo ayarlarıdır.

## Referans depo ile karşılaştırma

Temel işlev/sorumluluk düzeyinde PDF ile doğrudan çelişki saptanmadı.
Veri deposu grup 1'in veri katmanıdır; PDF'teki çizelgeleme motorunu veya API'yi
uygulamaması eksiklik/çelişki sayılmaz. `cifte_randevu` alanı sonraki aşama için
hazırdır; başlangıç modelinde dışlanır.

Dikkat gerektiren ayrımlar:

1. PDF'nin yağmur örneği günlük hava kullanır; depodaki `hava` gerçekleşen
   hava bilgisidir, tahmin yayın zamanı yoktur. 24 saatlik tahminde dışlanır;
   gelecekte zaman damgalı hava tahmini gerekir.
2. Veri sözlüğü geçmişin tahmin anından **önce** olduğunu söylerken SQL pencere
   sınırı 24 saat öncesini de içerir. Sınır semantiği farkı yerel özellik
   katmanında giderilir; kaynak dosyalar değiştirilmez.
3. Depo README'sindeki AUC aralığı bu projenin ölçümü değildir. Farklı veri
   boyutu, hariç tutulan bilgiler ve kronolojik ayrım nedeniyle hedef sayı sayılmaz.
4. PDF 24 saatlik mesajı anlatır; deponun iki saatlik teyit süresi gibi ek
   alanları teknik genişletmedir, PDF zorunluluğu olarak sunulmaz.
5. Öğrenilen olasılık yalnız iptal edilmeyen randevular için koşulludur.
   İptal olasılığını veya tüm rezervasyonlardaki boş slot riskini ölçmez.
