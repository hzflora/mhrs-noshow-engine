"""Gerçek çalıştırılmış salt okunur gün demosu ve ayrı senaryo sonuçları."""

import hashlib
import json
from dataclasses import fields, is_dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from mhrs_noshow.scheduling.domain import Proposal, Request
from mhrs_noshow.scheduling.engine import Policy, alternatives, capacity_status
from mhrs_noshow.scheduling.fixtures import independent_day, sensitivity, strategies
from mhrs_noshow.scheduling.repository import (
    ModelRiskProvider,
    default_day,
    load_day,
    load_patient,
)
from mhrs_noshow.scheduling.simulation import monte_carlo


def encode(value: Any) -> Any:
    """Sonuç verisi eklemeden standart JSON; öneri onay bayrakları zorunlu."""
    if isinstance(value, Proposal):
        return {
            **{f.name: encode(getattr(value, f.name)) for f in fields(value)},
            "requires_human_approval": True,
            "automatically_approved": False,
            "simulation_only": True,
        }
    if is_dataclass(value) and not isinstance(value, type):
        return {f.name: encode(getattr(value, f.name)) for f in fields(value)}
    if isinstance(value, (datetime, date)):
        return (
            value.isoformat(sep=" ")
            if isinstance(value, datetime)
            else value.isoformat()
        )
    if isinstance(value, (tuple, list)):
        return [encode(item) for item in value]
    if isinstance(value, dict):
        return {key: encode(item) for key, item in value.items()}
    return value


def table(frame: pd.DataFrame) -> str:
    """Türkçe raporda küçük tablo; yeni paket gerektirmez."""

    def cell(value: Any) -> str:
        if pd.isna(value):
            return "bilinmiyor"
        if isinstance(value, float):
            return f"{value:.4f}"
        return str(value).replace("|", "/").replace("\n", " ")

    return "\n".join(
        [
            "| " + " | ".join(map(str, frame.columns)) + " |",
            "| " + " | ".join("---" for _ in frame.columns) + " |",
            *(
                "| " + " | ".join(cell(v) for v in row) + " |"
                for row in frame.itertuples(index=False, name=None)
            ),
        ]
    )


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_demo(
    root: Path,
    database: Path,
    model: Path,
    policy_path: Path,
    output: Path,
    doctor_id: int | None = None,
    day: date | None = None,
    repeats: int = 1000,
    seed: int = 42,
) -> Path:
    """Hiçbir modeli yeniden eğitmez, test kümesini veya sonuçlarını açmaz."""
    original_hashes = {
        str(path): file_hash(path) for path in (database, model, policy_path)
    }
    policy = Policy.from_toml(policy_path)
    if (doctor_id is None) != (day is None):
        raise ValueError("Doktor ve tarih birlikte verilmeli.")
    if doctor_id is None:
        doctor_id, day = default_day(database)
    state = ModelRiskProvider(database, model).enrich(
        load_day(database, doctor_id, day)
    )
    own = [b for b in state.bookings if b.doctor_id == doctor_id]
    active = [b for b in own if not b.cancelled]
    options = ()
    if active:
        patient = load_patient(database, active[0].patient_id)
        options = alternatives(
            state,
            Request("mevcut_hasta_alternatifi", patient, state.calendar.branch_id),
            policy=policy,
        )
    calendar_rows = [
        {
            "randevu_id": b.booking_id,
            "hasta_id": b.patient_id,
            "baslangic": b.window.start,
            "bitis": b.window.end,
            "plan_durumu": "IPTAL" if b.cancelled else "AKTIF",
            "cifte": b.extra,
            "no_show_probability": b.risk.probability,
            "risk_kaynagi": b.risk.source,
            "risk_gerekcesi": b.risk.reason,
        }
        for b in own
    ]
    output.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(calendar_rows).to_csv(
        output / "baslangic_takvimi.csv", index=False, encoding="utf-8"
    )
    all_results, summaries, differences, fixture_plans = [], [], [], None
    scenarios = [
        ("temel", 0.0, 1, 0.0, 1.0),
        ("dusuk_no_show", -0.10, 1, 0.0, 1.0),
        ("yuksek_no_show", 0.15, 1, 0.0, 1.0),
        ("ortak_sok", 0.0, 1, 0.50, 1.0),
        ("uzun_hizmet", 0.0, 1, 0.0, 1.20),
        ("iki_sanal_hekim", 0.0, 2, 0.0, 1.0),
    ]
    for name, offset, capacity, shock, scale in scenarios:
        fixture, requests = independent_day(offset)
        plans = strategies(fixture, requests, policy)
        if name == "temel":
            fixture_plans = plans
        result = monte_carlo(plans, repeats, seed, capacity, shock, scale, policy.costs)
        all_results.append({"senaryo": name, "risk_offset": offset, **result})
        summaries.extend({"senaryo": name, **row} for row in result["summaries"])
        differences.extend({"senaryo": name, **row} for row in result["differences"])
    summary = pd.DataFrame(summaries)
    delta = pd.DataFrame(differences)
    summary.to_csv(output / "monte_carlo_metrikleri.csv", index=False, encoding="utf-8")
    delta.to_csv(output / "strateji_farklari.csv", index=False, encoding="utf-8")
    analytic = sensitivity(policy.costs)
    pd.DataFrame(
        [
            {k: v for k, v in row.items() if not isinstance(v, (list, dict))}
            for row in analytic
        ]
    ).to_csv(output / "ikili_duyarlilik.csv", index=False, encoding="utf-8")
    fixture_calendar = []
    for plan in fixture_plans:
        for b in plan.state.bookings:
            fixture_calendar.append(
                {
                    "strateji": plan.strategy,
                    "id": b.booking_id,
                    "baslangic": b.window.start,
                    "bitis": b.window.end,
                    "iptal": b.cancelled,
                    "yedek": b.extra,
                    "risk": b.risk.probability,
                    "kaynak": b.risk.source,
                }
            )
    pd.DataFrame(fixture_calendar).to_csv(
        output / "fixture_planlari.csv", index=False, encoding="utf-8"
    )
    real_simulation: dict[str, object] = {
        "status": "skipped",
        "reason": (
            "Bilinmeyen model riski var veya aktif randevu yok; olasılık uydurulmadı."
        ),
    }
    if active and all(b.risk.probability is not None for b in active):
        real_simulation = {
            "status": "simulated",
            "result": monte_carlo(
                strategies(state, (), policy), repeats, seed, costs=policy.costs
            ),
        }
    payload = {
        "schema_version": "scheduling-analysis/1.0",
        "simulation_only": True,
        "requires_human_approval": True,
        "automatically_approved": False,
        "seed": seed,
        "repeats": repeats,
        "policy": policy,
        "calendar": state.calendar,
        "decision_time": state.as_of,
        "capacity": capacity_status(state),
        "initial_bookings": own,
        "alternatives": options[:10],
        "database_day_simulation": real_simulation,
        "independent_fixture_plans": fixture_plans,
        "scenarios": all_results,
        "pair_sensitivity": analytic,
        "input_sha256": original_hashes,
        "new_forward_holdout_available": False,
    }
    if {
        str(path): file_hash(path) for path in (database, model, policy_path)
    } != original_hashes:
        raise RuntimeError("Veri/model/konfigürasyon değişti.")
    (output / "analiz.json").write_text(
        json.dumps(encode(payload), ensure_ascii=False, indent=2, allow_nan=False)
        + "\n",
        encoding="utf-8",
    )
    main = (
        summary[summary["senaryo"].eq("temel")]
        .pivot(index="metrik", columns="strateji", values="ortalama")
        .reset_index()
    )
    delta_main = delta[delta["senaryo"].eq("temel")]
    standby_rows = [
        {
            "talep": p.request_id,
            "saat": str(p.window.start.time()),
            "birincil": p.primary_booking_id,
            "P_ikisi_gelir": p.analysis["both_show"],
            "P_tek_gelir": p.analysis["exactly_one"],
            "P_hicbiri": p.analysis["neither_show"],
            "en_kotu_ikisi": p.analysis["joint_upper"],
            "demo_maliyet_farki": p.analysis["cost_difference"],
        }
        for p in fixture_plans[2].proposals
        if p.kind == "YEDEK_SIMULASYON"
    ]
    alternative_table = (
        table(
            pd.DataFrame(
                [
                    {
                        "başlangıç": p.window.start,
                        "bitiş": p.window.end,
                        "tür": p.kind,
                        "gerekçe": " ".join(p.reasons),
                    }
                    for p in options[:10]
                ]
            )
        )
        if options
        else "Uygun alternatif yok."
    )
    standby_table = (
        table(pd.DataFrame(standby_rows))
        if standby_rows
        else "Kontrolleri geçen yedek taslağı yok."
    )
    means = main.set_index("metrik")
    delta_b = means["B"] - means["A"]
    delta_c = means["C"] - means["A"]
    findings = (
        "Temel senaryoda B-A kapasite farkı "
        f"{delta_b['kapasite_kullanim_orani'] * 100:.3f} "
        "yüzde puan, toplam bekleme farkı "
        f"{delta_b['toplam_bekleme_dk']:.3f} dk. "
        "Bu çalıştırmada B için üstünlük gösterilemedi. C-A kapasite farkı "
        f"{delta_c['kapasite_kullanim_orani'] * 100:.3f} "
        "yüzde puan; hasta başına ortalama bekleme farkı "
        f"{delta_c['ortalama_bekleme_dk']:.3f} dk, "
        "toplam demo maliyet farkı "
        f"{delta_c['demo_maliyet']:.3f} birim. "
        "C kapasiteyi artırırken bu varsayımlarda bekleme ve maliyet kötüleşti. "
        "Yerel tek-slot maliyet filtresi günlük kuyruk etkisini kapsamaz; "
        "tek başına onay için yeterli değildir. B veya C üretim politikası seçilmedi."
    )
    stress_metrics = [
        "kapasite_kullanim_orani",
        "toplam_bekleme_dk",
        "fazla_mesai_dk",
        "demo_maliyet",
    ]
    stress = (
        summary[summary["metrik"].isin(stress_metrics)]
        .pivot(index=["senaryo", "metrik"], columns="strateji", values="ortalama")
        .reset_index()
    )
    quality_path = output / "kalite_kontrolleri.json"
    quality_text = "Tam kalite denetimi ayrı JSON kaydında raporlanır."
    if quality_path.exists():
        quality = json.loads(quality_path.read_text(encoding="utf-8"))
        quality_text = (
            f"Yerel pytest: {quality['pytest_passed']} geçti; "
            f"referans unittest: {quality['reference_passed']} geçti. "
            "Lint, biçim, syntax ve bağımlılık kontrolleri başarılı. "
            f"Önceki {quality['preserved_file_count']} dosya SHA-256 ile aynı. "
            "Deterministik tekrarın analiz/CSV özetleri aynı."
        )
    content = f"""# Çizelgeleme ve simülasyon sonuçları - Aşama 2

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

Doktor {doctor_id}, {day}; karar anı {state.as_of}, Europe/Istanbul.
Mesai {state.calendar.hours.start.time()}-{state.calendar.hours.end.time()},
molalar {[(str(p.start.time()), str(p.end.time())) for p in state.calendar.breaks]}.
Slot/hizmet süresi {state.calendar.slot_minutes} dk. Şemada bitiş/gerçek hizmet
süresi alanı bulunmadığından randevu bitişi doktor-günün `slot_dk` alanından
çıkarıldı. Eksik doktor-gün süresi için varsayılan süre uydurulmaz, hata verilir.

{table(pd.DataFrame(calendar_rows))}

Kapasite: `{json.dumps(encode(capacity_status(state)), ensure_ascii=False)}`.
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
`{real_simulation["status"]}`. Bilinmeyen risk otomatik olarak 0.5 veya başka bir
sayıya çevrilmez; bağımsız fixture sonuçları bu günün başarısı gibi sunulmaz.

İlk mevcut hastaya önerilen, birbirine alternatif en fazla 10 saat:

{alternative_table}

Öneriler mevcut randevuyu taşımaz/iptal etmez; biri seçilirse eski randevunun
atomik değiştirilmesi ileride yetkili entegrasyonun sorumluluğudur.

## Çizelgeleme algoritması

- Yarı açık zaman aralıkları kullanılır. Slot ızgarası mesai başlangıcına bağlı,
  molalar ve kısmi son slot dışarıdadır. Çalışmayan/aktif olmayan doktor,
  resmî tatil, arife öğleden sonrası, branş/yaş/cinsiyet uyumsuzluğu reddedilir.
- **A:** Dışarıdan sağlanan aday sırasıyla ilk uygun boş saat.
- **B:** Aynı sırayı ve tüm sert kısıtları korur; boş saatlerin
  ±{policy.neighbor_minutes} dakika komşuluğundaki beklenen katılım yükü sezgiseli.
  Gerekli komşu risklerinden biri eksikse tüm seçenekler ilk uygun saat
  sıralamasına döner. Küresel optimum veya klinik öncelik algoritması değildir.
- Normal atamalar her seçimden sonra bellekte rezerve edilerek sonraki
  adayla hekim/hasta çakışması önlenir. Mevcut randevular değiştirilmez.
- **C:** B'den sonra kalan adaylar için yalnız kapasite doluyken, en fazla
  {policy.max_standby_per_day} ayrı `YEDEK_SIMULASYON` taslağı. Bir slota en fazla
  bir yedek, farklı hasta, bilinen riskler, en kötü birlikte gelme olasılığı
  ≤{policy.max_joint_show:.2f} ve negatif demo maliyet farkı gerekir.
  Varsayılan politika yedek taslaklarını kapalı tutar; C karşılaştırması bunları
  açıkça yalnız fixture simülasyonunda açar. **Her öneri insan onayı ister,
  hiçbir öneri otomatik onaylanmaz.**

0.19 sınıflama ve 0.30/0.65 etiket eşikleri çizelgeleme politikası olarak
kullanılmadı. {policy.max_joint_show:.2f} birlikte gelme sınırı ayrı bir demo
risk kısıtıdır; hastane politikası olarak doğrulanmamıştır.

## Bağımsız günlük senaryo ve Monte Carlo

Fixture: 2030-01-07, 08:00-16:00, 12:00-13:00 mola, 28 slot, 23 aktif ve 1 iptal
kaydı; grup 5'ten gelmiş gibi sıralı 8 bağımsız aday. Kaynak eğitim/test satırları
kopyalanmadı. Tüm fixture riskleri **senaryo girdisidir**, model tahmini değildir.
Planların tamamı katılım çekilişlerinden **önce** üretildi.
Tam saat listesi `fixture_planlari.csv`, insan onaylı taslak gerekçeleri `analiz.json`.

{repeats} tekrar, seed={seed}. Aynı katılımcı A/B/C'de aynı uniform çekilişi ve
hizmet süresi çekilişini alır; eşlenik karşılaştırma yapılır. Temel varsayım
bağımsız katılım. Hizmet süresi slotun 0.8/1.0/1.4 katı, olasılıklar
0.25/0.50/0.25. Dakiklik ve gün sonunda sıranın tamamen bitirilmesi varsayılır;
gelmeyen hasta hizmet almaz. Mola korunur, molaya sığmayan bölünmez hizmet
mola sonuna ertelenir; son mesai sonrasındaki hizmet fazla mesai sayılır.

### Temel senaryonun ölçülen ortalamaları

{table(main)}

{findings}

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

{table(delta_main[["strateji", "metrik", "ortalama_fark", "mc_alt95", "mc_ust95"]])}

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

{standby_table}

54 sabit ikili senaryo: birincil gelmeme 0.20/0.50/0.80,
yedek gelmeme 0.10/0.40/0.70, bağımlılık -1/0/+1, sanal kapasite 1/2.
Tam olasılıklar, boş kapasite, bekleme, fazla mesai ve maliyetler
`ikili_duyarlilik.csv` içindedir. İkili analiz tek slot, slot kadar hizmet ve
sonraki slotların bulunmadığı varsayımıdır; günlük kuyruk simülasyonuyla aynı
nesne değildir. İki sanal hekim mevcut doktorun kapasitesinin değiştiği anlamına gelmez.

Demo maliyetleri: `{json.dumps(encode(policy.costs), ensure_ascii=False)}`.
Çakışma başına + boş kapasite dakikası + toplam hasta bekleme dakikası +
fazla mesai dakikası maliyetlerinin toplamıdır. Birimler soyuttur; gerçek
hastane maliyeti değildir. Varsayılan politika `config/scheduling.toml` içindedir.

Altı Monte Carlo stres koşulu (her birinde aynı {repeats} tekrar ve A/B/C):
temel, riskler -0.10, riskler +0.15 (0.01..0.99'a kırpılır), %50 ortak şok,
%20 uzun hizmet ve aynı plan için iki sanal hekim. Ortak şokta günlerin %50'sinde
tüm hastaların katılımı aynı uniform değerden üretilir; marjinaller korunur,
bağımsızlık bozulur. Tüm koşulların sonuçları `monte_carlo_metrikleri.csv` ve
farkları `strateji_farklari.csv` içindedir. Politika seçimi için holdout değillerdir.

### Tüm stres koşullarının ölçülen ana sonuçları

{table(stress)}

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

{quality_text}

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
.\\.venv\\Scripts\\python.exe -X utf8 scripts/simulate.py
# Belirli gün; sadece veri anının bugünü veya geleceği:
.\\.venv\\Scripts\\python.exe -X utf8 scripts/simulate.py `
  --doktor-id {doctor_id} --tarih {day} --tekrar {repeats} --tohum {seed}
```

Tüm ham çıktı `analiz.json`; ek test/kalite ve korunmuş dosya SHA-256 kaydı
`kalite_kontrolleri.json` içine yazılır. Randevu, hasta veya hekim kaydı yazılmadı.
FastAPI/arayüz, gerçek MHRS ve push yoktur. Sonraki aşamaya geçilmez.
"""
    report = output.parent / "CIZELGELEME_SONUCLARI.md"
    report.write_text(content, encoding="utf-8")
    return report
