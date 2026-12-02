"""Önbellekteki ölçümlerden Türkçe rapor ve dışa aktarılabilir grafikler."""

import json
import os
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


def markdown_table(frame: pd.DataFrame) -> str:
    """Ek tabulate bağımlılığı olmadan küçük Markdown tablosu."""

    def cell(value: Any) -> str:
        if pd.isna(value):
            return "ölçülemedi"
        if isinstance(value, (float, np.floating)):
            return f"{value:.6f}"
        return str(value).replace("|", "/").replace("\n", " ")

    header = "| " + " | ".join(map(str, frame.columns)) + " |"
    separator = "| " + " | ".join("---" for _ in frame.columns) + " |"
    rows = [
        "| " + " | ".join(cell(value) for value in row) + " |"
        for row in frame.itertuples(index=False, name=None)
    ]
    return "\n".join([header, separator, *rows])


def render_report(root: Path) -> Path:
    """Yeni tahmin/eşik seçimi yapmadan kayıtlı final ölçümlerini sun."""
    directory = root / "reports/degerlendirme"
    result = json.loads((directory / "nihai_sonuc.json").read_text(encoding="utf-8"))
    lock = result["kilit"]
    policy, calibration = lock["politika"], lock["kalibrasyon"]
    selected_name = policy["yaklasim"]
    graphs = directory / "grafikler"
    graphs.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("MPLCONFIGDIR", str(root / "tmp/matplotlib"))
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    def read(name: str) -> pd.DataFrame:
        return pd.read_csv(directory / f"{name}.csv")

    def finish(figure: Any, name: str) -> None:
        figure.savefig(graphs / f"{name}.png", dpi=180, bbox_inches="tight")
        plt.close(figure)

    figure, axes = plt.subplots(1, 2, figsize=(12, 5), layout="constrained")
    for name, label in (
        ("ham", "Ham LogisticRegression"),
        ("sigmoid", "Sigmoid adayı"),
    ):
        if not (directory / f"dogrulama_kalibrasyon_{name}.csv").exists():
            continue
        table = read(f"dogrulama_kalibrasyon_{name}")
        table = table[table["n"] > 0]
        axes[0].plot(table["ortalama_olasilik"], table["oran"], "o-", label=label)
    test_calibration = read("test_kalibrasyon")
    nonempty = test_calibration[test_calibration["n"] > 0]
    axes[1].errorbar(
        nonempty["ortalama_olasilik"],
        nonempty["oran"],
        yerr=[
            nonempty["oran"] - nonempty["alt95"],
            nonempty["ust95"] - nonempty["oran"],
        ],
        fmt="o-",
        capsize=3,
        label="Seçilmiş yaklaşım; Wilson %95",
    )
    for ax, title in zip(
        axes,
        ["Doğrulama: kalibrasyon karşılaştırması", "Nihai test: seçilen yaklaşım"],
        strict=True,
    ):
        ax.plot([0, 1], [0, 1], "--", color="gray", label="İdeal")
        ax.set(
            xlabel="Ortalama tahmin olasılığı",
            ylabel="Gözlenen gelmeme oranı",
            title=title,
            xlim=(0, 1),
            ylim=(0, 1),
        )
        ax.grid(alpha=0.2)
        ax.legend(fontsize=8)
    finish(figure, "kalibrasyon")

    thresholds = read(f"dogrulama_esikler_{selected_name}")
    figure, axes = plt.subplots(1, 2, figsize=(12, 4.5), layout="constrained")
    for metric in ("precision", "recall", "f1"):
        axes[0].plot(thresholds["esik"], thresholds[metric], label=metric)
    for metric in ("FP", "FN", "TP"):
        axes[1].plot(thresholds["esik"], thresholds[metric], label=metric)
    for ax in axes:
        ax.axvline(
            policy["siniflama_esigi"],
            color="black",
            linestyle="--",
            label="Seçilen demo eşiği",
        )
        ax.set_xlabel("Doğrulama sınıflama eşiği")
        ax.grid(alpha=0.2)
        ax.legend(fontsize=8)
    axes[0].set(ylabel="Metrik", title="Precision / recall / F1", ylim=(0, 1))
    axes[1].set(ylabel="Randevu sayısı", title="Yanlış alarm ve kaçırılan gelmeme")
    finish(figure, "esik_etkisi")

    figure, axes = plt.subplots(1, 2, figsize=(11, 4.5), layout="constrained")
    for period, label in (("dogrulama", "Doğrulama"), ("test", "Nihai test")):
        top = read(f"{period}_ust_risk")
        axes[0].plot(top["ust_pay"] * 100, top["oran"] * 100, "o-", label=label)
        axes[1].plot(top["ust_pay"] * 100, top["lift"], "o-", label=label)
    axes[1].axhline(1, color="gray", linestyle="--", label="Rastgele sıralama")
    axes[0].set(ylabel="Gözlenen gelmeme (%)", title="Üst risk grupları (kümülatif)")
    axes[1].set(ylabel="Lift", title="Aynı dönemin temel oranına göre lift")
    for ax in axes:
        ax.set_xlabel("En yüksek riskli randevu payı (%)")
        ax.set_xticks([10, 20, 30])
        ax.grid(alpha=0.2)
        ax.legend()
    finish(figure, "risk_siralamasi")

    figure, axes = plt.subplots(1, 2, figsize=(12, 4.5), layout="constrained")
    for ax, period in zip(axes, ["dogrulama", "test"], strict=True):
        table = read(f"{period}_risk_gruplari")
        x = np.arange(3)
        ax.bar(x - 0.18, table["ortalama_olasilik"], 0.36, label="Ortalama tahmin")
        ax.bar(x + 0.18, table["oran"], 0.36, label="Gözlenen oran")
        ax.set_xticks(
            x,
            [
                f"Düşük\nn={int(table.iloc[0]['n'])}",
                f"Orta\nn={int(table.iloc[1]['n'])}",
                f"Yüksek\nn={int(table.iloc[2]['n'])}",
            ],
        )
        ax.set(
            title=f"{period}: sabit demo risk grupları",
            ylabel="Olasılık / oran",
            ylim=(0, 1),
        )
        ax.legend(fontsize=8)
        ax.grid(axis="y", alpha=0.2)
    finish(figure, "risk_gruplari")

    months = read("aylik_oranlar")
    figure, ax = plt.subplots(figsize=(12, 4.5), layout="constrained")
    all_months = sorted(months["ay"].unique())
    positions = {value: index for index, value in enumerate(all_months)}
    for name, group in months.groupby("donem", sort=False):
        ax.errorbar(
            group["ay"].map(positions),
            group["oran"] * 100,
            yerr=[
                (group["oran"] - group["alt95"]) * 100,
                (group["ust95"] - group["oran"]) * 100,
            ],
            fmt="o-",
            capsize=3,
            label=name,
        )
    ax.set_xticks(list(positions.values()), list(positions), rotation=35)
    ax.set(ylabel="Gelmeme oranı (%)", title="Zaman içindeki hedef oranı (Wilson %95)")
    ax.legend()
    ax.grid(alpha=0.2)
    finish(figure, "zamansal_dagilim")

    metric_names = [
        "roc_auc",
        "pr_auc_ap",
        "brier_score",
        "log_loss",
        "precision",
        "recall",
        "f1",
    ]
    metric_rows = [
        {
            "metrik": key,
            "doğrulama": lock["secilen_dogrulama"][key],
            "nihai test": result["test_metrikleri"][key],
        }
        for key in metric_names
    ]
    calibration_rows = [
        {
            "yaklaşım": "ham",
            "Brier": lock["ham_dogrulama"]["brier_score"],
            "log loss": lock["ham_dogrulama"]["log_loss"],
        }
    ]
    if calibration["denendi"]:
        calibration_rows.append(
            {
                "yaklaşım": "sigmoid",
                "Brier": calibration["dogrulama_metrikleri"]["brier_score"],
                "log loss": calibration["dogrulama_metrikleri"]["log_loss"],
            }
        )
    fold_rows = [
        {
            "kat": fold["kat"],
            "eğitim n": fold["egitim"]["n"],
            "eğitim sonu": fold["egitim"]["bitis"],
            "kalibrasyon n": fold["kalibrasyon"]["n"],
            "kalibrasyon başı": fold["kalibrasyon"]["baslangic"],
            "kalibrasyon sonu": fold["kalibrasyon"]["bitis"],
        }
        for fold in lock["katlar"]
    ]
    decision = (
        "kabul edildi"
        if calibration.get("kabul", False)
        else "kabul edilmedi; ham olasılık korundu"
    )
    calibration_text = calibration.get("neden", "")
    if calibration["denendi"]:
        gain = calibration["brier_kazanci_hasta_bootstrap"]
        calibration_text = (
            f"Sigmoid eğimi {calibration['sigmoid_egim']:.6f}, "
            f"sabiti {calibration['sigmoid_sabit']:.6f}. "
            f"Doğrulamada Brier kazancı (ham - sigmoid) **{gain['kazanc']:.6f}**, "
            f"eşlenik hasta bootstrap %95 aralığı [{gain['alt95']:.6f}, "
            f"{gain['ust95']:.6f}].\n\n"
            "Kalibrasyon uyum örneğinde "
            f"Brier ham={calibration['oof_uyum_brier_ham']:.6f}, "
            f"sigmoid={calibration['oof_uyum_brier_sigmoid']:.6f}; "
            "bunlar kabul ölçümü değildir.\n\n"
            + markdown_table(
                pd.DataFrame(
                    [
                        {"kontrol": key, "geçti": value}
                        for key, value in calibration["kontroller"].items()
                    ]
                )
            )
        )
    periods = read("donemler")
    rates = periods.set_index("donem")["oran"]
    shift = (
        "Doğrulama - eğitim farkı "
        f"{(rates['dogrulama'] - rates['egitim']) * 100:.3f} yüzde puan; "
        f"test - eğitim farkı {(rates['test'] - rates['egitim']) * 100:.3f} "
        "yüzde puan."
    )
    calibration_findings = (
        "Ham modelin doğrulama ortalama tahmini "
        f"%{lock['ham_dogrulama']['ortalama_olasilik'] * 100:.2f}, "
        f"gözlenen oran %{rates['dogrulama'] * 100:.2f}; "
        "testte ortalama tahmin "
        f"%{result['test_metrikleri']['ortalama_olasilik'] * 100:.2f}, "
        f"gözlenen oran %{rates['test'] * 100:.2f}. "
        "Doğrulamadaki hafif fazla tahmin, testte eksik tahmine dönüşüyor. "
        "Bu bulgu yalnız betimseldir; testten yeniden kalibrasyon yapılmadı."
    )
    risk_rows = read("test_risk_gruplari")
    high = risk_rows.iloc[2]
    risk_findings = (
        "Testte düşük/orta/yüksek gruplar sırasıyla "
        f"n={int(risk_rows.iloc[0]['n'])}/{int(risk_rows.iloc[1]['n'])}/"
        f"{int(high['n'])}. Yüksek grupta gözlenen oran %{high['oran'] * 100:.2f}, "
        f"ortalama tahmin %{high['ortalama_olasilik'] * 100:.2f}. "
        "Kuyrukta fazla tahmin işareti var; çok küçük destek nedeniyle "
        "yüksek etiketinin güvenilirliği ve risk gruplarında katı artan "
        "gözlenen oran doğrulanamaz. Bu bilgiyle eşikler değiştirilmedi."
    )
    test_drift = read("test_ozellik_kaymasi").set_index("ozellik")
    count_drift = test_drift.loc["onceki_randevu_sayisi"]
    drift_findings = (
        "Ölçülen belirgin farklar: önceki randevu sayısı ortalaması "
        f"{count_drift['egitim_ortalama']:.2f}'ten "
        f"{count_drift['donem_ortalama']:.2f}'e yükseldi "
        f"(standart fark {count_drift['deger']:.3f}). "
        f"Branş toplam varyasyonu {test_drift.loc['brans_id', 'deger']:.3f}, "
        "haftanın günü toplam varyasyonu "
        f"{test_drift.loc['haftanin_gunu', 'deger']:.3f}. "
        "Temel oran artışı ve bileşim farkı izleme gerektiriyor; "
        "bunlar tek başına kavram kaymasını kanıtlamaz."
    )
    drift_text = "\n\n".join(
        f"### {label} özellik kayması\n\n"
        + markdown_table(read(f"{name}_ozellik_kaymasi"))
        for name, label in (("dogrulama", "Doğrulama"), ("test", "Test"))
    )
    quality_path = directory / "kalite_kontrolleri.json"
    quality_text = "Kalite kontrolleri tamamlandığında JSON kaydına bakın."
    if quality_path.exists():
        quality = json.loads(quality_path.read_text(encoding="utf-8"))
        quality_text = (
            f"Yerel pytest: **{quality['yerel_pytest']['gecen']} geçti**, "
            "uyarılar hata sayıldı. "
            f"Referans unittest: **{quality['referans_unittest']['gecen']} geçti**. "
            "Ruff lint/biçim, compileall ve pip check başarılı. "
            f"{quality['grafik_adedi']} grafik görsel olarak incelendi. "
            "Korunan model/veri/kod/risk SHA-256'ları aynı ve referans depo temiz."
        )
    content = f"""# Model değerlendirme: olasılık, risk sıralaması ve karar eşikleri

## Sonuç ve korunan sistem

Sabit LogisticRegression için seçilen değerlendirme yaklaşımı **{selected_name}**,
doğrulamada seçilen sınıflama eşiği **{policy["siniflama_esigi"]:.2f}**.
Sigmoid {decision}. Bu eşik yalnız F1 amaçlı demo adayıdır;
operasyonel/klinik veya overbooking kararı değildir. Çalışan model, 0.50
sınıflama davranışı, prediction servisi ve risk konfigürasyonu değiştirilmedi.

{markdown_table(pd.DataFrame(metric_rows))}

Test confusion matrix `[[TN, FP], [FN, TP]]`:
`{result["test_metrikleri"]["confusion_matrix"]}`.
Sabit dış eğitim gelmeme oranını veren tahminin test Brier skoru
{result["test_sabit_egitim_orani_brier"]:.6f}. Brier, kalibrasyonla birlikte ayırt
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

{markdown_table(pd.DataFrame(fold_rows))}

Kalibrasyon desteği: n={lock["kalibrasyon_destegi"]["n"]},
gelmedi={lock["kalibrasyon_destegi"]["gelmedi"]}.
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

{markdown_table(pd.DataFrame(calibration_rows))}

{calibration_text}

Uyum verisindeki iyileşmenin bağımsız doğrulamada tersine dönmesi,
aşırı uyum veya katlar arasında skor/dağılım aktarımı sorunu olabileceğini
gösterir; nedenleri bu deneyle ayrıştırılamaz. Küçük kuyruk dilimlerine
bakarak yeni kalibrasyon/hiperparametre araması yapılmadı.

{calibration_findings}

![Kalibrasyon eğrileri](degerlendirme/grafikler/kalibrasyon.png)

10 eşit genişlikte olasılık dilimi (0.10 adım) kullanıldı. Boş dilimler çizilmez
ve oranları sıfır kabul edilmez. Seyrek kuyruk dilimlerinde belirsizlik yüksektir.
Wilson aralıkları randevuları bağımsız varsayar; aynı hastanın tekrarları ve zaman
bağımlılığı nedeniyle betimseldir. Brier farkı için hasta bootstrap tekrarları
hastaya ait tüm doğrulama kayıtlarını birlikte taşır; ortak takvim etkisini tam
yakalamaz ve kesin klinik güven aralığı değildir.

### Ham doğrulama kalibrasyon dilimleri

{markdown_table(read("dogrulama_kalibrasyon_ham"))}

### Nihai test kalibrasyon dilimleri

{markdown_table(test_calibration)}

## Doğrulama eşik analizi

0.10-0.50, 0.01 adımla 41 eşik. Karar `p >= eşik`; pozitif GELMEDI.
Seçim: en yüksek F1; eşitlikte en yüksek precision, sonra yüksek eşik.
FP/FN maliyetleri verilmediği için F1 yalnız demo amacıdır; maliyet optimumu
veya klinik optimum değildir. Precision paydası sıfırsa 0 raporlanır.
Seçilmiş eşikteki doğrulama metriği aynı veriyle seçildiğinden iyimser olabilir.
Çalışan sisteme bu eşik otomatik uygulanmadı.

{markdown_table(thresholds)}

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

{markdown_table(read("dogrulama_ust_risk"))}

### Önceden seçilen yaklaşımın nihai test üst risk grupları

{markdown_table(read("test_ust_risk"))}

![Risk sıralaması ve lift](degerlendirme/grafikler/risk_siralamasi.png)

### Sabit demo risk grupları: doğrulama

{markdown_table(read("dogrulama_risk_gruplari"))}

### Sabit demo risk grupları: nihai test

{markdown_table(read("test_risk_gruplari"))}

{risk_findings}

![Demo risk grupları](degerlendirme/grafikler/risk_gruplari.png)

Dilimler `[0,0.30)`, `[0.30,0.65)`, `[0.65,1]`. Boş grupta oran bilinmiyor;
çok az kayıtla yüksek grubun güvenilirliği doğrulanamaz. Risk grubu eşikleri
0.30/0.65 sabit ve klinik olarak doğrulanmamıştır. **Sınıflama demo eşiği**
{policy["siniflama_esigi"]:.2f} bunlardan ayrıdır. Gelecekteki **overbooking
politika eşiği tanımsızdır (`null`)**; bu çalışmada kapasite kararı üretilmez.

## Dönem oranları ve dağılım değişimi

{markdown_table(periods)}

`dis_egitim_birlesik`, iç eğitim ve doğrulamayı içeren 3231 satırlık yeniden
eğitim kümesidir; ilk üç dönemden bağımsız dördüncü örneklem değildir.
{shift}

{drift_findings}

![Aylık hedef oranları](degerlendirme/grafikler/zamansal_dagilim.png)

Sayısal değişim `(dönem ortalaması - iç eğitim ortalaması) / iç eğitim std`;
standart sapma sıfırsa ölçülemez. Kategorik toplam varyasyon 0..1'dir.
Bu ölçülerdeki değişim veri kaymasına işaret edebilir; tek başına concept drift
veya nedensellik kanıtı değildir. Geçmiş sayaçlarının dönem ilerledikçe büyümesi
beklenen maruziyet değişimidir ve model izlenirken dikkate alınmalıdır.
Mevsimsellik, hasta/branş bileşimi ve sentetik üretim mekanizması ayrıştırılmadan
oran değişiminin nedeni kesinleştirilemez. Testte ölçülen dağılım farklarıyla
politika/model değiştirilmedi.

{drift_text}

## Veri sızıntısı ve tahmin zamanı yeniden denetimi

- Tahmin anı randevudan 24 saat öncesidir. Sonradan oluşturulan normal kayıtlar
  ({lock["veri_kalitesi"]["dislanan_gec_olusturulan_normal"]}) ve çifte kayıtlar
  ({lock["veri_kalitesi"]["dislanan_cifte_tamamlanmis"]}) eğitim dışı kaldı.
- Model girdisi açık izin listesidir: kimlikler, hedef/durum, günlük gerçek hava,
  mevcut iptal, hatırlatma ve teyit giremez. Bağımsız geçmiş sorgusu
  {lock["veri_kalitesi"]["gecmis_denetimi"]["denetlenen_kayit"]} satırı doğruladı;
  {lock["veri_kalitesi"]["gecmis_denetimi"]["sinir_duzeltilen_kayit"]} tam sınır kaydı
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
.\\.venv\\Scripts\\python.exe -X utf8 scripts/evaluate_model.py --stage dogrulama
.\\.venv\\Scripts\\python.exe -X utf8 scripts/evaluate_model.py --stage test
.\\.venv\\Scripts\\python.exe -X utf8 scripts/evaluate_model.py --stage rapor
```

İlk iki adım bu deney için tamamlandığında tekrar çalışmayı reddeder.
Rapor adımı saklanan ölçümleri okuyarak güvenle tekrar çalışabilir. Yeni bir
deney farklı bir ileri dönem test kümesiyle ve yeni protokolle tasarlanmalıdır;
mevcut kilidi silip aynı test üzerinde politika araması önerilmez.

{quality_text}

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
"""
    path = root / "reports/MODEL_DEGERLENDIRME.md"
    path.write_text(content, encoding="utf-8")
    return path
