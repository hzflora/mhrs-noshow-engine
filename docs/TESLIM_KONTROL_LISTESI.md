# Kaynak kod teslim kontrol listesi

Bu liste grup 3'ün yerel teslim hazırlığıdır. Diğer grupların gerçek
uygulamalarıyla entegrasyon tamamlandı anlamına gelmez. Ölçülmüş sonuçlar
`reports/TESLIM_DOGRULAMA.md` içindedir. Commit veya push yapılmaz.

## Kurulum ve artifact hazırlığı

- [ ] Git ve bağımsız kurulu Python 3.12 hazır; `python --version` / `py -0p`
  doğrulandı. 3.12.13 ve 3.12.10 yerelde test edildi; GitHub CI hedefi 3.12.10'dur.
  Python 3.11+ proje alt sınırıdır; diğer sürüm/platformlar ayrıca test ister.
- [ ] Yeni çalışma dizininde venv oluşturuldu; `--system-site-packages`
  kullanılmadı. Başka makineden `.venv` kopyalanmadı.
- [ ] `pip install -r requirements-lock.txt`, ardından
  `pip install --no-deps -e .` başarılı. `pip check` temiz.
- [ ] Bootstrap sabit kaynak commit
  `c75fd386030f21a8b5e9efaa863e88177b78c426` üzerinde çalıştı;
  1000 hasta / 12 ay / seed 42 / veri anı `2026-11-06 09:00:00`.
- [ ] Şema 102, SQLite bütünlük/yabancı anahtar ve referans unittest
  kontrolleri geçti. `data/manifest.json` sürüm/CSV özetleri incelendi.
- [ ] Yeni checkout'ta mevcut eğitim kodu çalıştırılarak joblib oluşturuldu;
  rapor `tmp/release/training.json` gibi ayrı yola yazıldı.
  Var olan model değiştirilmedi; değerlendirme/test kilitleri silinmedi.
- [ ] `demo_e2e.py --output tmp/release/demo` çalıştı. Entegrasyon örnekleri
  bu kurulumdaki modelden üretildi. Aynı seed tek başına farklı kütüphane,
  platform ve DB sürümlerinde aynı joblib baytlarını garanti etmez.

Tam komutlar README'nin temiz kurulum bölümündedir. İsteğe bağlı
`python scripts/clean_install_check.py` aynı akışı yeni geçici çalışma
alanında yapar. Git teslim adayları kopyalanır; venv/DB/model kopyalanmaz.
İlk kurulum internet ister; hazırlanmış demo sonradan çevrimdışı çalışabilir.
Makineye bağlı Python uygulama yolu taşınabilir bir kurulum değildir.

## API ve demo

- [ ] `python -m uvicorn mhrs_noshow.api.app:create_app --factory --host
  127.0.0.1 --port 8000 --workers 1` ile normal API açıldı.
- [ ] `/health` sistem zamanı ile sabit veri anını ayrı gösteriyor.
- [ ] Kaynak riskte `risk_unknown`, `probability=null` sıfır olasılık gibi
  yorumlanmıyor. Model yokluğu 503, bilinmeyen risk 200 durumudur.
- [ ] Demo factory `mhrs_noshow.demo.app:create_demo_app` ile `/docs`
  yerel varlıklar kullanıyor; `/api/v1/demo/e2e` açıkça sentetik.
- [ ] Kaynak takvim / bağımsız model fixture'ı / ayrı A/B/C senaryosu,
  provenance ve metrik birimleriyle ayırt edildi.
- [ ] İnsan onayı true, otomatik onay false; yazma/iptal endpoint'i yok.
- [ ] Kaynak DB bağlantısında yazma girişimi reddediliyor ve dosya SHA'sı
  test öncesi/sonrası aynı. Sunucular test sonunda kapandı.

Kimlik doğrulamasız sürüm yalnız 127.0.0.1 içindir; ağ erişimine açmayın.

## Test kapıları

- [ ] Mevcut 157 test ve ek testler: `python -m pytest -q -W error`.
- [ ] Mock tüketiciler: `python -m pytest -m contract -q -W error`.
- [ ] Gerçek HTTP: `python -m pytest -m http -q -W error`.
- [ ] API smoke ayrı çıktı yolunda; demo smoke `--demo-json` ile bu
  kurulumun yeni demo çıktısını okuyor.
- [ ] Referans unittest (bootstrap içinde veya external/mhrs-veri'de
  `python -B -m unittest discover tests -v`).
- [ ] Ruff check/format, compileall, pip check temiz.
- [ ] Mevcut model, veri, kaynak iş kuralları, ayarlar, tarihsel raporlar
  ve değerlendirme kilitleri SHA-256 ile korundu.

## GitHub'a dahil ve hariç

**Dahil:** `src/`, `scripts/`, `tests/`, `config/`, resmî PDF/dokümantasyon,
README/pyproject/kilit, OpenAPI ve anonim örnekler, küçük toplu kanıt raporları,
`.github/workflows/ci.yml`. Paketlenmiş Swagger varlıkları yaklaşık 2 MB'dır;
çevrimdışı demo için lisans/NOTICE/manifest ile bilinçli olarak dahildir.

**Hariç:** `.venv*`, `venv/`, `data/`, `models/`, `external/`, SQLite/joblib,
cache, egg-info/build/dist, `tmp/`, ham temiz kurulum logları, `.env*`
(`.env.example` hariç), anahtar/sertifikalar, `.aws/.codex/.agents`, IDE ayarları.

- [ ] `git status --short` ve `git ls-files --cached --others --exclude-standard`
  incelendi. Proje ilk teslimde tamamen untracked olabilir; bu durum
  dosyaların yanlışlıkla stage edildiği anlamına gelmez.
- [ ] `python scripts/release_audit.py` geçti. Script stage/commit/push yapmaz.
- [ ] 5 MiB üzeri aday dosya ve yüksek güvenli token/özel anahtar desenleri
  incelendi. Otomatik desen taraması kapsamlı sır denetimi garantisi değildir.
- [ ] İnsan incelemesi tamamlandıktan sonra Git işlemleri ayrıca yetkilendirilecek.

## Grup 2/5/6 kabul gereksinimleri

- [ ] Grup 2 branş ID alanı/türü, ortak ID kataloğu, acil vaka akışı ve
  yönlendirme kapsamı mutabakatı. Grup 3 triyaj/aciliyet hesaplamaz.
- [ ] Grup 5 tekil talep/hasta ID, sıralı öncelik, süre/pencere ve atanmayan
  aday semantiği kabulü. Uygun olmayan yüksek öncelikli aday, uygun düşük
  öncelikli adayın değerlendirilmesini engellemez.
- [ ] Grup 6 null/kaynak/provenance, dakika/oran/adet/soyut maliyet ve MC
  belirsizliği anlamlarını kabul etti; gerçek doluluk ve senaryo ayrı gösteriliyor.
- [ ] Karşı grupların uygulamalarıyla `ENTEGRASYON_TEST_PLANI.md` canlı
  senaryoları çalıştırıldı. Mevcut mock testleri bu adımın yerine geçmez.

## Açık teknik sınırlamalar

Kimlik doğrulama/yetkilendirme ve ortak ortam, olay kayıt zamanları/profil
sürümleri, gerçek hizmet/varış süreleri, klinik kapasite/risk politikası,
kalibrasyon ve yeni ileri dönem doğrulaması henüz çözülmedi. Atomik atama,
iptal, idempotency/eşzamanlılık ve kullanıcı onayı bu sürümde uygulanmaz.
Model/durum/risk eşikleri ve scheduling sezgiseli bu teslimde optimize edilmez.
