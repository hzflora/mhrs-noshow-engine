# Gerçek deney sonuçları - 28 Kasım 2026

Bu rapordaki sayılar yerel çalıştırmadan alınmıştır; kaynak README'deki
performans örneklerinden aktarılmamıştır. Makine öğrenmesi yalnız sentetik
veri üzerinde ölçüldü.

## Gereksinim ve kaynak kontrolü

Resmî PDF'nin üç sayfası metin ve görsel olarak incelendi. İşlevler, gruplar
arası sözleşmeler ve teknik tercihler `docs/GEREKSINIMLER.md` içindedir.
Referans depo commit'i `c75fd386030f21a8b5e9efaa863e88177b78c426`, şema v1.2 / 102.
Kaynak dosyaları değiştirilmedi; depo işlem öncesinde ve sonrasında temizdi.
Temel sorumluluklarda PDF ile çelişki yok; günlük gerçek hava, 24 saatlik sayaç
sınırının dahil olması ve ek teyit kuralları analizde ayrıca açıklanmıştır.

## Veri üretimi ve bütünlük kontrolü

Python 3.12.14, Faker 40.43.0; 1000 hasta, 12 ay, tohum 42,
veri anı `2026-11-06 09:00:00`. Kaynak üretici ve yükleyici çalıştırıldı.
Kaynak mantıksal denetimleri: **TEMİZ**; SQLite `integrity_check=ok`,
`foreign_key_check` sonucu boş, `user_version=102`.

Bootstrap iki kez başarıyla çalıştı. 13 CSV'nin bütün SHA-256 özetleri ve
manifestleri birebir aynıydı. Üretim kaydı `reports/veri_uretimi.json` içindedir.

| Durum | Kayıt |
|---|---:|
| Toplam | 5696 |
| GELDI | 3936 |
| GELMEDI | 691 |
| IPTAL | 888 |
| BEKLIYOR | 181 |

Sonuçlanmış 4627 kayıttan 187 çifte randevu, ardından 374 tahmin anından
sonra oluşturulmuş normal randevu dışlandı. Eğitim adayı 4066 satır:
3476 geldi, 590 gelmedi. Model özelliklerinde eksik yoktur. Görünümde
181 bekleyen hedefi NULL'dır ve eğitim dışındadır. Tüm sütunların eksik
değerleri ve veri türleri `reports/egitim.json` içindedir.

4808 görünüm satırında geçmiş sayaçları bağımsız sorguyla doğrulandı.
Tam 24 saat sınırını içeren 4 kaydın geçmişi model için kesin önce koşuluna
uyarlandı. Kaynak SQL değiştirilmedi.

## Kronolojik ayrım ve model seçimi

Dış eğitim: 3231 kayıt, `2025-11-06 08:10:00` - `2026-08-31 10:30:00`.
Test: 814 kayıt, `2026-09-01 10:40:00` - `2026-11-05 15:00:00`.
Test oranı %20.02; 24 saatlik boşlukta 21 kayıt dışlandı.
Testte 675 geldi, 139 gelmedi (%17.08).

İç doğrulama: 2553 eğitim, 647 doğrulama, 31 boşluk kaydı.
Doğrulama PR-AUC/AP: LogisticRegression **0.321824**, RandomForest
**0.311616**. Önceden belirlenen bu kuralla **LogisticRegression** seçildi.
Testin PR-AUC/AP değeri RandomForest için az farkla daha iyi olsa da testle
model seçimi yapılmadı. Teste bakılarak hiperparametre/eşik ayarlanmadı.
Her satırda o tahmin anına kadar bilinen geçmiş kullanıldı. Önceki test
randevusunun sonucu zamanında biliniyorsa sonraki test satırının geçmişine
girebilir; model yeniden eğitilmez. Tüm test döneminin tek bir başlangıç
anında tahmin edildiği iddia edilmez.

## Bağımsız test metrikleri

| Metrik | LogisticRegression | RandomForestClassifier |
|---|---:|---:|
| ROC-AUC | 0.700879 | 0.693237 |
| PR-AUC / AP | 0.338471 | 0.341219 |
| PR-AUC / trapez | 0.334908 | 0.338330 |
| Precision | 0.350000 | 0.000000 |
| Recall | 0.050360 | 0.000000 |
| F1 | 0.088050 | 0.000000 |
| Brier score | 0.131496 | 0.131399 |

Sınıflama eşiği 0.50; pozitif sınıf GELMEDI. RandomForest bu eşikte hiç pozitif
üretmedi; precision tanımsız olduğu durumda 0 olarak raporlandı (`zero_division=0`).
Bu sıfırlar gizlenmedi. Sabit eğitim gelmeme oranı tahmininin test Brier skoru
0.142633'tür; düşük Brier daha iyidir. AP ve ROC-AUC için yüksek daha iyidir.

Confusion matrix düzeni `[[TN, FP], [FN, TP]]`:

- LogisticRegression: `[[662, 13], [132, 7]]`.
- RandomForestClassifier: `[[675, 0], [139, 0]]`.

Seçilen pipeline `models/noshow.joblib` içinde yereldir ve Git dışındadır.
Model sürümü: `0.1.0-b256ccce5fd0`. Model dış eğitim bölümünde eğitildi;
bağımsız test sonuçlarıyla yeniden eğitilmedi.

## Tahmin kontrolü

Veri anında 24 saatlik pencerede uygun normal BEKLIYOR kaydı bulunmadı.
Bu nedenle varsayılan örnek tahmin komutu açık hata verdi; kayıt veya sonuç
uydurulmadı. Tahmin servisi gerçek pencereyi bağımsız test fixture'ında işledi.

Açık `--dondurulmus-simulasyon` seçeneğiyle gelecekteki 5512 numaralı
randevu için veri anında bilinen geçmiş dondurularak çıktı üretildi:

```json
{
  "randevu_id": 5512,
  "probability": 0.14597048117125863,
  "risk_level": "dusuk",
  "model_version": "0.1.0-b256ccce5fd0"
}
```

Bu çıktı gerçek zamanlı 24 saatlik tahmin olarak sunulmaz; aradaki gelecekteki
olaylar bilinmez. Salt okunur DB erişimi kullanılır. Hasta ID'si model girdisi
değildir. Risk eşikleri klinik doğrulaması olmayan 0.30 / 0.65 demo ayarlarıdır.

## Test ve kalite kontrolü

- Yerel pytest: **19 geçti**, `-W error` ile uyarılar da hata sayıldı.
- Referans unittest: **106 geçti**, her iki bootstrap çalıştırmasında başarılı.
- Ruff lint ve biçim denetimi, Python syntax derlemesi ve bağımlılık denetimi
  son doğrulama komutlarıdır. Çıkışları `reports/dogrulama.json` içine kaydedilir.
- İlk lint turundaki biçim sorunları düzeltildi. İlk pytest turunda görülen
  pandas / NumPy 2.5 uyumluluk uyarıları NumPy 2.3.5 ile giderildi; uyarı
  filtreleyerek gizlenmedi. Başarısız pytest testi kalmadı.

## Çalıştırılan temel komutlar

Sanal ortam, Codex'in birlikte getirdiği Python 3.12.14 yürütücüsüyle
`-m venv .venv` kullanılarak oluşturuldu. Bağımlılıklar
`uv --cache-dir tmp/uv-cache pip install --python .venv/Scripts/python.exe -e '.[dev]'`
ile kuruldu. Ağ gerektiren klonlama ve kurulum ortam izinleriyle tamamlandı.

```powershell
git clone https://github.com/Xaena53/mhrs-veri external/mhrs-veri
.\.venv\Scripts\python.exe -X utf8 scripts/bootstrap.py
.\.venv\Scripts\python.exe -W error -X utf8 scripts/train.py
.\.venv\Scripts\python.exe -X utf8 scripts/predict.py
.\.venv\Scripts\python.exe -X utf8 scripts/predict.py --dondurulmus-simulasyon
.\.venv\Scripts\python.exe -m pytest -q -W error
.\.venv\Scripts\python.exe -m ruff check src scripts tests
.\.venv\Scripts\python.exe -m ruff format --check src scripts tests
.\.venv\Scripts\python.exe -m compileall -q src scripts tests
.\.venv\Scripts\python.exe -m pip check
git -C external/mhrs-veri status --porcelain --untracked-files=all
```

Varsayılan predict komutunun bu sabit veride uygun pencere bulamaması bilinen,
raporlanmış durumdur. Dondurulmuş demo ayrı seçenekle başarıyla çalışmıştır.

## Kalan riskler ve durma noktası

Sentetik veri dış geçerlilik sağlamaz. Sonuç kayıt zamanı ve geçmiş profil
sürümleri yoktur; sonuçların randevu saatinde bilindiği varsayımı doğrulanmalıdır.
İptal seçilim etkisi, tek coğrafya, aynı hastanın zaman içinde tekrar görünmesi,
kalibrasyon ve düşük recall sonraki değerlendirmelerde ele alınmalıdır.
0.50 sınıflama ve 0.30 / 0.65 risk eşikleri operasyon kararı için doğrulanmamıştır.

FastAPI, web arayüzü, overbooking ve gerçek MHRS işlemi geliştirilmedi;
GitHub'a push yapılmadı. İlk aşama burada sona erer.
