# Yerel Swagger varlıkları

`swagger-ui-bundle.js`, `swagger-ui.css`, `LICENSE` ve `NOTICE`,
resmi `swagger-ui-dist` npm paketinin **5.36.0** sürümünden alınmıştır.
Kaynak tarball, SHA-512 paket bütünlüğü ve dosya SHA-256 değerleri
`manifest.json` içindedir. Paket bütünlüğü indirmede kontrol edilmiştir.
Lisans Apache-2.0; yerel lisans/bildirim dosyaları dağıtıma dahildir.
`favicon.svg` bu projede oluşturulmuş basit işarettir.

Uygulama tekniği: [FastAPI yerel Swagger varlıkları](https://fastapi.tiangolo.com/how-to/custom-docs-ui-assets/).
Swagger validator URL kapalıdır; demo sayfası yerel varlıklara başvurur.

Bir üst klasördeki `schema_v102.sql`, kaynak veri deposunun
`c75fd386030f21a8b5e9efaa863e88177b78c426` commit'indeki
`schema/schema.sql` dosyasının birebir yapısal kopyasıdır. Veri satırı içermez.
Referans kaynak veya kayıtları değiştirilmemiştir; demo satırları
`fixture.py` içinde bağımsız olarak tanımlanır.
