# Actions #1 satır sonu düzeltmesi — 2 Aralık 2026

## Log incelemesi ve kök neden

[Actions #1](https://github.com/hzflora/mhrs-noshow-engine/actions/runs/46914723889),
`verify` job `143579436084`, commit
`7d325626dc014e5d07a60cfb95adf4d814cf512f` incelendi.
Windows runner'da sonuç **199 başarılı / 2 başarısız**; sonraki smoke ve
syntax adımları pytest başarısızlığı nedeniyle atlanmıştı.

- SQL karşılaştırması: logda ilk fark byte 72, `\r` / `\n`;
  paketlenmiş şema CRLF, referans şema LF. Referans depo kendi
  `.gitattributes` dosyasında SQL için `text=auto`, `eol=lf` kullanıyor.
- Swagger JS: manifestin beklediği SHA-256
  `b164c5a22535e40dae08c00271674a67e437ec195098c55fcedf8ffac7ac3c88`.
  Logdaki gerçek değer
  `32d7be86de66f332cd374664bb49186cc57c93a0d73e8a76b631da714bda671f`.
  Git blob'undaki dosyanın **tek LF byte'ını CRLF'ye çevirmek**, logdaki bu
  hash'i birebir üretiyor. Dosya sürümü veya manifest hash'i yanlış değil;
  checkout dosyaya bir CR byte'ı ekliyor.
- CSS, LICENSE ve NOTICE için de Windows clone'da aynı dönüşüm ölçüldü.
  Test ilk JS uyuşmazlığında durduğu için Actions logu bunları ayrıca göstermiyor.

Önceki temiz kurulum denetimi dosya kopyalama kullanıyordu; Git checkout'un
satır sonu dönüşümünü kapsamıyordu. Bu doğrulama gerçek Git clone kullandı.

## En küçük kalıcı düzeltme

Üretim değişikliği yalnız kök `.gitattributes` dosyasındaki iki kuraldır:

```gitattributes
/src/mhrs_noshow/demo/schema_v102.sql -text
/src/mhrs_noshow/demo/assets/** -text
```

`-text`, bu dosyalarda checkin/checkout sırasında satır sonu dönüşümünü
kapatır; global `core.autocrlf` değiştirilmez. Dosyalar mevcut Git blob'larının
baytlarıyla çıkarılır. Kural şema kopyası ve yerel Swagger klasörüyle sınırlıdır.
[Git'in resmî açıklaması](https://git-scm.com/docs/gitattributes#_text).

Testlere, manifestteki hash değerlerine, SQL veya asset içeriklerine
dokunulmadı. Hash hesaplamasında satır sonu normalizasyonu, alternatif hash
kabulü veya test atlama eklenmedi. Şemanın mevcut kesin byte karşılaştırması
da korunuyor. Git blob'ları zaten doğru olduğundan renormalize gerekmedi.

## Temiz Windows clone kanıtı

Windows üzerinde yeni dizine `git clone --no-local --no-checkout` yapıldı;
`core.autocrlf=true` açık bırakılarak eski HEAD checkout edildi. Veri/model/
venv kopyalanmadı; yeni Python 3.12.10 venv'i, kilitli paketler ve sabit
referans commit ile bootstrap hazırlandı.

1. Attributes olmadan aynı iki test **2 başarısız** sonucuyla yeniden üretildi.
   JS hash'i Actions logundaki `32d7…671f` ile birebir aynıydı.
2. Commit oluşturmadan önerilen `.gitattributes` yalnız geçici test klonunun
   index'ine eklendi; `git checkout-index --all --force` ile Git yeniden
   checkout yaptı. Ana çalışma alanının index'i değiştirilmedi.
3. Şema ve dört manifest dosyası artık Git blob'larıyla bayt düzeyinde aynı;
   bütün manifest SHA-256 kontrolleri doğru. İki hedef test **2 başarılı**.
4. Yalnız test klonunda mevcut eğitim ve demo hazırlığı çalıştırıldı.
   **201 test / 19.94 saniye, 0 hata, 0 skip**.

| Kontrol | Sonuç |
|---|---|
| Referans unittest | 106 başarılı |
| Ruff / format | Başarılı; 55 dosya biçimli |
| compileall / pip check | Başarılı |
| Gerçek API smoke | 13 istek başarılı |
| Gerçek demo smoke | 18 istek başarılı |
| Testler sonrası dosya hash'leri | Checkout sonrasıyla aynı |

Doğrulanan SHA-256 değerleri:

| Dosya | SHA-256 |
|---|---|
| schema_v102.sql | `64655f953eda0c70e429a8d9894c1a8e70566c9bf18b7632924ec02932cd3231` |
| swagger-ui-bundle.js | `b164c5a22535e40dae08c00271674a67e437ec195098c55fcedf8ffac7ac3c88` |
| swagger-ui.css | `7eb9f5a125e4bc9b3f0b71869b66d1a3d7c501f972f53d44ef91c2ae6c5bda5e` |
| LICENSE | `cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30` |
| NOTICE | `0d20d1adef18aee3f40dd258172155521ce702ac445cb5f7b7d60ed32dad2fb2` |

Komutlar, öncesi/sonrası hash'ler, beklenen negatif kontrol çıkışı ve log
özetleri [makinece okunabilir kanıtta](ci_satir_sonu/dogrulama.json).
Ham loglar ve test klonu `tmp/checkout-fix/` altında Git dışındadır.
İlk sandbox clone girişimi MSYS izin hatası verdi; doğrulama izinli yerel
ortamda tamamlandı. Bu yerel Windows doğrulamasıdır; yeni GitHub run'ı değildir.

## Koruma ve teslim

Başlangıçta özetlenen **155 mevcut dosyanın tamamı değişmeden kaldı**.
Ana ML modeli, SQLite/CSV verileri, API/scheduling iş kuralları, testler,
değerlendirme metrikleri ve kilitler korunmuştur. Yalnız `.gitattributes`
ve bu rapor/JSON kanıtı eklendi. Ana index değişmedi; hiçbir yerde yeni
commit oluşturulmadı veya push yapılmadı. Actions yeniden çalıştırılmadı.
