"""MHRS Modül 3 statik sunum prova sitesini kanonik kaynaklardan üretir.

Tek doğruluk kaynağı:
- `ui/presentation.py` (`PRESENTATION_SECTIONS`, `DEMO_API_ENDPOINTS`)
- `ui/training_summary.py` (`reports/veri_uretimi.json`, `reports/egitim.json`)
- `reports/degerlendirme/nihai_sonuc.json`

Yalnızca Python standart kütüphanesini kullanır; Docker, FastAPI veya Streamlit
kurulumu gerektirmez. Çıktı doğrudan GitHub Pages proje yolu
(`https://hzflora.github.io/mhrs-noshow-engine/`) ile uyumlu göreli bağlantılar
kullanır.
"""

from __future__ import annotations

import argparse
import html
import json
import shutil
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ui.presentation import DEMO_API_ENDPOINTS, PRESENTATION_SECTIONS  # noqa: E402
from ui.training_summary import TrainingSummary, load_training_summary  # noqa: E402

DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "presentation"
PUBLISHED_URL = "https://hzflora.github.io/mhrs-noshow-engine/"
REPO_URL = "https://github.com/hzflora/mhrs-noshow-engine"


def _fmt_int_tr(value: int) -> str:
    return f"{value:,}".replace(",", ".")


def _badge_slug(badge_text: str) -> str:
    if "Tarihsel" in badge_text:
        return "historical"
    if "Canlı" in badge_text:
        return "live"
    if "Simülasyon" in badge_text:
        return "simulation"
    return "synthetic"


def _load_locked_evaluation(root: Path) -> dict[str, Any]:
    path = root / "reports" / "degerlendirme" / "nihai_sonuc.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    metrics = raw["test_metrikleri"]
    policy = raw["kilit"]["politika"]
    cm = metrics["confusion_matrix"]
    tn, fp = int(cm[0][0]), int(cm[0][1])
    fn, tp = int(cm[1][0]), int(cm[1][1])
    total = tn + fp + fn + tp
    accuracy = (tn + tp) / total if total else 0.0
    return {
        "test_count": total,
        "accuracy_pct": round(accuracy * 100.0, 2),
        "f1_pct": round(float(metrics["f1"]) * 100.0, 2),
        "precision_pct": round(float(metrics["precision"]) * 100.0, 2),
        "recall_pct": round(float(metrics["recall"]) * 100.0, 2),
        "roc_auc": round(float(metrics["roc_auc"]), 4),
        "pr_auc_ap": round(float(metrics["pr_auc_ap"]), 4),
        "brier_score": round(float(metrics["brier_score"]), 4),
        "confusion_matrix": [[tn, fp], [fn, tp]],
        "classification_threshold": float(policy["siniflama_esigi"]),
        "risk_low_threshold": float(policy["risk_esikleri"]["low_threshold"]),
        "risk_high_threshold": float(policy["risk_esikleri"]["high_threshold"]),
        "source": "reports/degerlendirme/nihai_sonuc.json",
    }


def _section_guides(
    training: TrainingSummary,
    evaluation: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    """Her sunucu için `ui/streamlit_app.py` ile birebir uyumlu prova rehberi."""
    total_appts = training.total_appointments
    geldi = training.status_distribution["GELDI"]
    iptal = training.status_distribution["IPTAL"]
    gelmedi = training.status_distribution["GELMEDI"]
    bekliyor = training.status_distribution["BEKLIYOR"]
    cm = evaluation["confusion_matrix"]
    eval_thr = evaluation["classification_threshold"]

    return {
        "atakan": {
            "duration_hint": "~1 dakika",
            "app_navigation": {
                "entry_url": "http://127.0.0.1:8502 (ui/streamlit_app.py)",
                "presentation_mode_path": (
                    "Sol yan menü → 'Sunum Modu (5 Dakikalık Akış)' anahtarını açın "
                    "→ Üst seçicide '1/5 · 1. Veri & Eğitim (Atakan)' adımını açın."
                ),
                "normal_mode_path": (
                    "Ana sekme 'Teknik Sunum / Geliştirici Paneli' → Alt sekme "
                    "'1. Veri & Eğitim (Atakan)'."
                ),
            },
            "action_steps": [
                (
                    "Üst bölümde yer alan üç KPI kartını gösterin: "
                    f"{_fmt_int_tr(training.synthetic_patients)} sentetik hasta, "
                    f"{_fmt_int_tr(total_appts)} toplam randevu ve "
                    f"{_fmt_int_tr(training.usable_records)} kullanılabilir kayıt."
                ),
                (
                    "Sol grafikte Randevu Durumu Dağılımını açıklayın "
                    f"(GELDI {_fmt_int_tr(geldi)}, IPTAL {_fmt_int_tr(iptal)}, "
                    f"GELMEDI {_fmt_int_tr(gelmedi)}, "
                    f"BEKLIYOR {_fmt_int_tr(bekliyor)})."
                ),
                (
                    "Sağ grafikte iç doğrulama PR-AUC (AP) karşılaştırmasını "
                    "vurgulayın: LogisticRegression "
                    f"({training.logreg_val_ap:.6f}) > RandomForestClassifier "
                    f"({training.rf_val_ap:.6f})."
                ),
                (
                    "Alt bölümdeki zaman bazlı veri ayrımını gösterin: "
                    f"{_fmt_int_tr(training.outer_train)} eğitim, "
                    f"{_fmt_int_tr(training.outer_test)} test ve "
                    f"{_fmt_int_tr(training.outer_gap)} kayıt 24 saat boşluk (gap)."
                ),
                (
                    "İsteğe bağlı olarak 'İç Doğrulama Ayrımı Detayı "
                    "(2.553 / 647 / 31)' ve 'Kullanılan 14 Model Özelliği' "
                    "açılır kutularını açıp kapatın."
                ),
            ],
            "important_values": [
                {
                    "label": "Sentetik Hasta",
                    "value": f"{_fmt_int_tr(training.synthetic_patients)} hasta",
                },
                {
                    "label": "Toplam Randevu",
                    "value": f"{_fmt_int_tr(total_appts)} adet",
                },
                {
                    "label": "Kullanılabilir Kayıt",
                    "value": f"{_fmt_int_tr(training.usable_records)} kayıt",
                },
                {
                    "label": "Zaman Bazlı Ayrım",
                    "value": (
                        f"{_fmt_int_tr(training.outer_train)} eğitim / "
                        f"{_fmt_int_tr(training.outer_test)} test / "
                        f"{_fmt_int_tr(training.outer_gap)} gap"
                    ),
                },
                {
                    "label": "Seçilen Model (İç Doğrulama AP)",
                    "value": (
                        f"{training.selected_model}: {training.logreg_val_ap:.6f} "
                        f"(RF: {training.rf_val_ap:.6f})"
                    ),
                },
                {
                    "label": "Özellik Sayısı & Şema",
                    "value": (
                        f"{training.feature_count} özellik · Şema v1.2 "
                        f"(user_version={training.schema_version})"
                    ),
                },
            ],
            "endpoints_used": [
                ("Kilitli Dosya", "reports/veri_uretimi.json", "Sentetik veri özeti"),
                ("Kilitli Dosya", "reports/egitim.json", "Eğitim ve doğrulama özeti"),
                (
                    "GET",
                    "/api/v1/doctors/{id}/schedule",
                    "Ek görünüm açılır kutusundaki doktor takvimi (Dr. #15)",
                ),
            ],
            "caveats": [
                (
                    "Bu ekran kilitli rapor dosyalarından okuma yapar "
                    "(reports/veri_uretimi.json, reports/egitim.json); canlı "
                    "arayüzde yeniden eğitim butonu yoktur."
                ),
                (
                    "Veri seti tamamen sentetiktir (1.000 hasta, 12 ay, tohum 42, "
                    f"veri anı {training.data_snapshot_time})."
                ),
                (
                    "IPTAL, BEKLIYOR, çifte randevular ve 24 saat önce "
                    "oluşturulmamış kayıtlar eğitim kümesi dışında bırakılmıştır."
                ),
            ],
            "claims_not_to_make": [
                "Gerçek MHRS veya gerçek hasta verisi kullanıldığı iddia edilmemeli.",
                "Ekranda canlı olarak modelin yeniden eğitildiği söylenmemeli.",
                (
                    "İç doğrulama AP değerleri (0.321824) final test sonucu gibi "
                    "sunulmamalı."
                ),
            ],
            "checklist": [
                "Sunum Modu açık veya '1. Veri & Eğitim (Atakan)' sekmesi hazır.",
                "1.000 / 5.696 / 4.066 sayıları ve 3.231 / 814 / 21 ayrımı vurgulandı.",
                (
                    "LogisticRegression AP (0.321824) > RandomForest AP (0.311616) "
                    "açıklandı."
                ),
                "14 özellik ve yeniden eğitim yapılmadığı net biçimde belirtildi.",
            ],
            "schematic": {
                "title": "Şematik Arayüz Diyagramı — Bölüm 1 (ui/streamlit_app.py)",
                "tab_bar": (
                    "Teknik Sunum / Geliştirici Paneli → 1. Veri & Eğitim (Atakan)"
                ),
                "blocks": [
                    {
                        "step": "1",
                        "title": "Üç KPI Kartı",
                        "detail": (
                            "1.000 hasta · 5.696 randevu · 4.066 kullanılabilir kayıt"
                        ),
                    },
                    {
                        "step": "2",
                        "title": "Sol Grafik — Randevu Durumu Dağılımı",
                        "detail": (
                            "GELDI 3.936 · IPTAL 888 · GELMEDI 691 · BEKLIYOR 181"
                        ),
                    },
                    {
                        "step": "3",
                        "title": "Sağ Grafik — Model Karşılaştırması (AP)",
                        "detail": "LogisticRegression 0.321824 > RandomForest 0.311616",
                    },
                    {
                        "step": "4",
                        "title": "Zaman Bazlı Veri Ayrımı + Açılır Detaylar",
                        "detail": (
                            "3.231 eğitim / 814 test / 21 gap · İç doğrulama "
                            "(2.553 / 647 / 31) ve 14 model özelliği"
                        ),
                    },
                ],
            },
        },
        "zeynep": {
            "duration_hint": "~1 dakika",
            "app_navigation": {
                "entry_url": "http://127.0.0.1:8502 (ui/streamlit_app.py)",
                "presentation_mode_path": (
                    "Sunum Modu → 'Sonraki Bölüm →' veya üst seçicide "
                    "'2/5 · 2. Risk Tahmini (Zeynep)'."
                ),
                "normal_mode_path": (
                    "Ana sekme 'Teknik Sunum / Geliştirici Paneli' → Alt sekme "
                    "'2. Risk Tahmini (Zeynep)'."
                ),
            },
            "action_steps": [
                (
                    "Önce 'Sentetik Vakaları Yükle' butonuna basarak "
                    "`GET /api/v1/demo/cases` listesini yükleyin."
                ),
                (
                    "Açılan 'Sentetik Demo Hastası / Randevu Seçin' listesinden "
                    "yüksek riskli `case-9021-yuksek-bonus` (#9021) vakasını "
                    "seçip 'Tahmini Getir' butonuna basın."
                ),
                (
                    "Karşılaştırma için düşük riskli `case-9001-dusuk` (#9001) "
                    "ve orta riskli `case-9010-orta` (#9010) vakalarını gösterin."
                ),
                (
                    "Son olarak `case-9030-bilinmiyor` (#9030) vakasını seçip "
                    "'Tahmini Getir' ile `probability=null` (Bilinmiyor) "
                    "davranışını açıklayın."
                ),
                (
                    "İsteğe bağlı olarak 'Ek Görünüm — Kaynak SQLite Bilinmeyen "
                    "Risk Örneği (#5512)' kutusunu açıp 24 saat kesim kuralını "
                    "gerçek kaynak DB üzerinden de gösterin."
                ),
            ],
            "important_values": [
                {"label": "#9021 (case-9021-yuksek-bonus)", "value": "%87.67 · yuksek"},
                {"label": "#9010 (case-9010-orta)", "value": "%54.35 · orta"},
                {"label": "#9001 (case-9001-dusuk)", "value": "%24.04 · dusuk"},
                {
                    "label": "#9030 (case-9030-bilinmiyor)",
                    "value": "probability = null (Bilinmiyor)",
                },
                {
                    "label": "Demo Risk Bantları",
                    "value": "< 0.30 düşük · 0.30–0.65 orta · >= 0.65 yüksek",
                },
                {
                    "label": "Kaynak DB Örneği (#5512)",
                    "value": "status = risk_unknown, probability = null",
                },
            ],
            "endpoints_used": [
                ("GET", "/api/v1/demo/cases", "5 seçilebilir sentetik demo vakası"),
                (
                    "GET",
                    "/api/v1/demo/cases/{case_id}",
                    "Seçili vakanın gerçek model tahmini",
                ),
                (
                    "GET",
                    "/api/v1/appointments/{id}/risk",
                    "Kaynak SQLite #5512 için 24 saat kuralı (ek görünüm)",
                ),
            ],
            "caveats": [
                (
                    "Demo vakaları (`independent-cases-v1`) bağımsız sentetik "
                    "girdilerdir; gerçek hasta kaydı değildir ve eğitim/test "
                    "kohortundan kopyalanmaz."
                ),
                (
                    "`probability = null` (Bilinmiyor) sonucu asla `%0` veya "
                    "'düşük risk' demek değildir; 24 saatlik özellik kesimi "
                    "sağlanmadığı için tahmin üretilmediğini belirtir."
                ),
                (
                    "Arayüz risk etiketini kendisi hesaplamaz; `dusuk / orta / "
                    "yuksek` etiketi doğrudan FastAPI yanıtından gösterilir."
                ),
            ],
            "claims_not_to_make": [
                "`null` olasılık için 'risk sıfır' veya 'hasta kesin gelir' denmemeli.",
                (
                    "Demo vakalarındaki olasılıkların sabit/elle yazıldığı "
                    "söylenmemeli (mevcut LogisticRegression pipeline'ı çalıştırılır)."
                ),
                (
                    "0.30 / 0.65 demo risk bantlarının klinik doğrulamalı karar "
                    "eşiği olduğu iddia edilmemeli."
                ),
            ],
            "checklist": [
                "'Sentetik Vakaları Yükle' butonu ile 5 vaka listelendi.",
                "#9021 (%87.67), #9010 (%54.35) ve #9001 (%24.04) gösterildi.",
                (
                    "#9030 vakasında `probability = null` (Bilinmiyor ≠ sıfır risk) "
                    "vurgulandı."
                ),
                (
                    "Bağımsız sentetik demo olduğu ve gerçek hasta verisi olmadığı "
                    "belirtildi."
                ),
            ],
            "schematic": {
                "title": "Şematik Arayüz Diyagramı — Bölüm 2 (ui/streamlit_app.py)",
                "tab_bar": (
                    "Teknik Sunum / Geliştirici Paneli → 2. Risk Tahmini (Zeynep)"
                ),
                "blocks": [
                    {
                        "step": "1",
                        "title": "Buton: Sentetik Vakaları Yükle",
                        "detail": (
                            "GET /api/v1/demo/cases ile 5 bağımsız sentetik vaka gelir"
                        ),
                    },
                    {
                        "step": "2",
                        "title": "Seçici + Buton: Tahmini Getir",
                        "detail": (
                            "case-9021-yuksek-bonus · case-9010-orta · "
                            "case-9001-dusuk · case-9030-bilinmiyor"
                        ),
                    },
                    {
                        "step": "3",
                        "title": "API Tahmin Kartları",
                        "detail": (
                            "Olasılık (%) · API Risk Etiketi · Model Sürümü · "
                            "24 Saat Kesimi"
                        ),
                    },
                    {
                        "step": "4",
                        "title": "Ek Görünüm — Kaynak SQLite (#5512)",
                        "detail": (
                            "GET /api/v1/appointments/5512/risk → risk_unknown / null"
                        ),
                    },
                ],
            },
        },
        "duru": {
            "duration_hint": "~1 dakika",
            "app_navigation": {
                "entry_url": "http://127.0.0.1:8502 (ui/streamlit_app.py)",
                "presentation_mode_path": (
                    "Sunum Modu → 'Sonraki Bölüm →' veya üst seçicide "
                    "'3/5 · 3. API Entegrasyonu (Duru)'."
                ),
                "normal_mode_path": (
                    "Ana sekme 'Teknik Sunum / Geliştirici Paneli' → Alt sekme "
                    "'3. API Entegrasyonu (Duru)'."
                ),
            },
            "action_steps": [
                (
                    "Üstteki Genel Bakış alanında canlı `/health` ve "
                    "`/api/v1/model/info` durum kartlarını (sistem zamanı, sabit "
                    "veri anı, model yüklü/DB hazır bilgisi) gösterin."
                ),
                (
                    "Alt bölümdeki 'Canlı HTTP İstek / Yanıt İletişim Kanıtı' "
                    "alanında 'Test Edilecek Demo Vakası' seçicisini "
                    "(varsayılan: `case-9021-yuksek-bonus`) kontrol edin."
                ),
                (
                    "'Canlı HTTP İsteği Gönder' butonuna basarak gerçek "
                    "`GET /api/v1/demo/cases/{case_id}` çağrısını tetikleyin."
                ),
                (
                    "Mimari akış şeridini (Streamlit UI → ui/api_client.py → "
                    "HTTP GET → FastAPI → Model / Prediction → HTTP JSON Yanıtı "
                    "→ Streamlit), HTTP 200 kodunu, ölçülen yanıt süresini (ms) "
                    "ve sol/sağ istek-yanıt JSON önizlemelerini gösterin."
                ),
                (
                    "İsteğe bağlı olarak 'Kullanılan Demo FastAPI Endpoint "
                    "Kataloğu' açılır kutusunu açıp 9 uç noktayı özetleyin."
                ),
            ],
            "important_values": [
                {
                    "label": "Mimari Zincir",
                    "value": (
                        "Streamlit → ui/api_client.py → HTTP GET → FastAPI → "
                        "Model → JSON"
                    ),
                },
                {"label": "Beklenen HTTP Durumu", "value": "HTTP 200 OK"},
                {
                    "label": "Ölçülen Yanıt Süresi",
                    "value": "Canlı ortamda gerçek ölçüm (ms)",
                },
                {
                    "label": "Katalogdaki Uç Nokta",
                    "value": f"{len(DEMO_API_ENDPOINTS)} FastAPI uç noktası",
                },
                {
                    "label": "Ayrım Kuralı",
                    "value": "Streamlit içinde model yükleme / SQLite erişimi yok",
                },
            ],
            "endpoints_used": [
                (
                    "GET",
                    "/health",
                    "Canlılık, model/DB durumu, sistem ve veri zamanı",
                ),
                (
                    "GET",
                    "/api/v1/model/info",
                    "Model sürümü, 14 özellik, risk bantları",
                ),
                (
                    "GET",
                    "/api/v1/demo/cases/{case_id}",
                    "Canlı HTTP istek/yanıt ve süre (ms) kanıtı",
                ),
            ],
            "caveats": [
                (
                    "Bu statik prova sitesi canlı API çağrısı yapmaz; HTTP 200 "
                    "ve yanıt süresi (ms) gerçek sunum sırasında çalışan "
                    "FastAPI/Streamlit ortamında canlı ölçülür."
                ),
                (
                    "`/health` yanıtındaki `system_time` bilgisayar saatidir, "
                    "`data_snapshot_time` ise sabit sentetik veri anıdır "
                    "(2026-11-06T09:00:00+03:00)."
                ),
                (
                    "Docker içinde Streamlit, FastAPI'ye iç DNS üzerinden "
                    "`http://mhrs-module3-api:8000` adresinden bağlanır; yerel "
                    "host üzerinde Swagger `http://127.0.0.1:8000/docs` adresindedir."
                ),
            ],
            "claims_not_to_make": [
                (
                    "Streamlit arayüzünün doğrudan veritabanına bağlandığı veya "
                    "modeli belleğe yüklediği söylenmemeli."
                ),
                (
                    "Canlı ölçüm yapmadan sabit bir milisaniye (ms) değeri varmış "
                    "gibi sunulmamalı."
                ),
                (
                    "Kimlik doğrulama veya dış internete açık üretim API'si olduğu "
                    "iddia edilmemeli (yalnız 127.0.0.1 yerel demo)."
                ),
            ],
            "checklist": [
                "Canlı `/health` ve `/api/v1/model/info` kartları gösterildi.",
                "'Canlı HTTP İsteği Gönder' butonuyla gerçek HTTP 200 yanıtı alındı.",
                (
                    "Ölçülen yanıt süresi (ms) ve ham istek/yanıt JSON blokları "
                    "gösterildi."
                ),
                "Streamlit içinde model/SQLite olmadığı açıkça vurgulandı.",
            ],
            "schematic": {
                "title": "Şematik Arayüz Diyagramı — Bölüm 3 (ui/streamlit_app.py)",
                "tab_bar": (
                    "Teknik Sunum / Geliştirici Paneli → 3. API Entegrasyonu (Duru)"
                ),
                "blocks": [
                    {
                        "step": "1",
                        "title": "API Sağlık ve Model Özeti",
                        "detail": (
                            "GET /health + GET /api/v1/model/info canlı durum kartları"
                        ),
                    },
                    {
                        "step": "2",
                        "title": "Seçici + Buton: Canlı HTTP İsteği Gönder",
                        "detail": (
                            "GET /api/v1/demo/cases/case-9021-yuksek-bonus tetiklenir"
                        ),
                    },
                    {
                        "step": "3",
                        "title": "Mimari Veri Akışı Şeridi + 4 Ölçüm Kartı",
                        "detail": (
                            "HTTP 200 · Ölçülen ms · Dönen Olasılık · API Risk Etiketi"
                        ),
                    },
                    {
                        "step": "4",
                        "title": "İki Sütunlu JSON Önizleme + Endpoint Kataloğu",
                        "detail": (
                            "Sol: Gönderilen HTTP İsteği · Sağ: FastAPI JSON Yanıtı"
                        ),
                    },
                ],
            },
        },
        "ebrar": {
            "duration_hint": "~1 dakika",
            "app_navigation": {
                "entry_url": "http://127.0.0.1:8502 (ui/streamlit_app.py)",
                "presentation_mode_path": (
                    "Sunum Modu → 'Sonraki Bölüm →' veya üst seçicide "
                    "'4/5 · 4. Yedek Kontenjan (Ebrar)'."
                ),
                "normal_mode_path": (
                    "Ana sekme 'Teknik Sunum / Geliştirici Paneli' → Alt sekme "
                    "'4. Yedek Kontenjan (Ebrar)'."
                ),
            },
            "action_steps": [
                (
                    "Vaka listesi henüz yüklenmediyse 'Yedek Senaryolarını Yükle' "
                    "butonuna basın (`GET /api/v1/demo/cases`)."
                ),
                (
                    "Seçicide `case-9021-yuksek-bonus` (#9021) vakasının seçili "
                    "olduğunu doğrulayın ve 'Yedek Kuralını Değerlendir' butonuna "
                    "basın."
                ),
                (
                    "%87.67 > %70 (kesin koşul: `probability > 0.70`) kuralının "
                    "tetiklendiğini gösterin."
                ),
                (
                    "Yan yana aday çakışma denetimini açıklayın: `YEDEK-9051` "
                    "adayı `HASTA_CAKISMASI` nedeniyle reddedilir; `YEDEK-9050` "
                    "adayı için `09:00–09:15` aralığında `YEDEK_SIMULASYON` "
                    "taslağı oluşturulur."
                ),
                (
                    "İsteğe bağlı olarak 'Eşik Sınır Davranışları (Kesin Kural: "
                    "probability > 0.70)' ve 'Ek Görünüm — A/B/C Monte Carlo "
                    "Strateji Simülasyonu' açılır kutularını özetleyin."
                ),
            ],
            "important_values": [
                {
                    "label": "Kesin Yedek Eşiği",
                    "value": (
                        "probability > 0.70 (0.7000 tetiklenmez, 0.7001 tetiklenir)"
                    ),
                },
                {
                    "label": "Örnek Yüksek Risk (#9021)",
                    "value": "%87.67 > %70 → Eşik aşıldı",
                },
                {
                    "label": "Reddedilen Aday",
                    "value": "YEDEK-9051 → HASTA_CAKISMASI",
                },
                {
                    "label": "Önerilen Yedek Taslağı",
                    "value": "YEDEK-9050 · 09:00–09:15 · YEDEK_SIMULASYON",
                },
                {
                    "label": "Güvenlik Bayrakları",
                    "value": (
                        "simulation_only=true · requires_human_approval=true · "
                        "automatically_approved=false"
                    ),
                },
            ],
            "endpoints_used": [
                ("GET", "/api/v1/demo/cases", "Yedek senaryo listesi"),
                (
                    "GET",
                    "/api/v1/demo/cases/{case_id}",
                    "%70 yedek kuralı ve aday çakışma değerlendirmesi",
                ),
                (
                    "POST",
                    "/api/v1/simulations/compare",
                    "A/B/C Monte Carlo strateji karşılaştırması (ek görünüm)",
                ),
            ],
            "caveats": [
                (
                    "Yedek önerisi boş bir slota değil, yüksek riskli mevcut "
                    "randevuyla aynı saat aralığına (`09:00–09:15`) önerilen "
                    "deneysel bir yedek taslağıdır."
                ),
                (
                    "`0.70` yedek kuralı; `0.30 / 0.65` demo risk bantlarından "
                    "ve `0.19` değerlendirme eşiğinden tamamen bağımsızdır."
                ),
                (
                    "Üretilen çıktı hiçbir zaman otomatik onaylanmaz ve "
                    "veritabanına yazılmaz; mutlaka insan onayı gerektirir."
                ),
            ],
            "claims_not_to_make": [
                (
                    "Sistemin otomatik çifte randevu (overbooking) onayladığı "
                    "veya DB'ye kayıt yazdığı söylenmemeli."
                ),
                (
                    "%70 eşiğinde (`0.7000`) kuralın tetiklendiği iddia edilmemeli "
                    "(kesin eşitsizlik `>` uygulanır)."
                ),
                (
                    "Monte Carlo A/B/C simülasyonunun gerçek hastane klinik "
                    "başarısı kanıtladığı iddia edilmemeli."
                ),
            ],
            "checklist": [
                "`case-9021-yuksek-bonus` (%87.67 > %70) değerlendirildi.",
                (
                    "YEDEK-9051 (`HASTA_CAKISMASI`) vs YEDEK-9050 (`09:00–09:15`) "
                    "farkı gösterildi."
                ),
                (
                    "`simulation_only=true`, `requires_human_approval=true`, "
                    "`automatically_approved=false` vurgulandı."
                ),
                (
                    "Boş slot değil mevcut saat aralığı için deneysel yedek taslağı "
                    "olduğu belirtildi."
                ),
            ],
            "schematic": {
                "title": "Şematik Arayüz Diyagramı — Bölüm 4 (ui/streamlit_app.py)",
                "tab_bar": (
                    "Teknik Sunum / Geliştirici Paneli → 4. Yedek Kontenjan (Ebrar)"
                ),
                "blocks": [
                    {
                        "step": "1",
                        "title": "Kural Kutusu + Yedek Senaryolarını Yükle",
                        "detail": (
                            "BONUS_BACKUP_THRESHOLD = 0.70 "
                            "(kesin koşul: probability > 0.70)"
                        ),
                    },
                    {
                        "step": "2",
                        "title": "Vaka Seçici + Yedek Kuralını Değerlendir",
                        "detail": "case-9021-yuksek-bonus (%87.67) → EŞİK AŞILDI",
                    },
                    {
                        "step": "3",
                        "title": "Aday Çakışma Karşılaştırması",
                        "detail": (
                            "YEDEK-9051 (HASTA_CAKISMASI red) · "
                            "YEDEK-9050 (09:00–09:15 taslak)"
                        ),
                    },
                    {
                        "step": "4",
                        "title": "Güvenlik Bayrakları + A/B/C Simülasyon",
                        "detail": (
                            "İnsan onayı zorunlu · Otomatik onay yok · "
                            "POST /simulations/compare"
                        ),
                    },
                ],
            },
        },
        "bedirhan": {
            "duration_hint": "~1 dakika",
            "app_navigation": {
                "entry_url": "http://127.0.0.1:8502 (ui/streamlit_app.py)",
                "presentation_mode_path": (
                    "Sunum Modu → 'Sonraki Bölüm →' veya üst seçicide "
                    "'5/5 · 5. Performans (Bedirhan)'."
                ),
                "normal_mode_path": (
                    "Ana sekme 'Teknik Sunum / Geliştirici Paneli' → Alt sekme "
                    "'5. Performans (Bedirhan)'."
                ),
            },
            "action_steps": [
                (
                    "Sağ üstteki 'Performans Raporunu Getir' butonuna basarak "
                    "`GET /api/v1/demo/model-performance` yanıtını yükleyin."
                ),
                (
                    "Üstteki sürüm uyumu bildirimini gösterin (kilitli rapor "
                    "model sürümü ile çalışan API model sürümü karşılaştırması)."
                ),
                (
                    f"Ana KPI kartlarında kilitli test kümesi "
                    f"(n = {evaluation['test_count']}) sonuçlarını okuyun: "
                    f"Accuracy %{evaluation['accuracy_pct']:.2f}, "
                    f"F1-Score %{evaluation['f1_pct']:.2f} "
                    f"(Precision %{evaluation['precision_pct']:.2f}, "
                    f"Recall %{evaluation['recall_pct']:.2f})."
                ),
                (
                    "Confusion Matrix değerlerini açıklayın: "
                    f"[[{cm[0][0]}, {cm[0][1]}], [{cm[1][0]}, {cm[1][1]}]] "
                    "(TN=564, FP=111, FN=75, TP=64)."
                ),
                (
                    "'Diğer Test Metrikleri (Eşikten Bağımsız Olasılık Ölçüleri)' "
                    "açılır kutusunu açıp ROC-AUC "
                    f"({evaluation['roc_auc']:.4f}), AP "
                    f"({evaluation['pr_auc_ap']:.4f}) ve Brier Score "
                    f"({evaluation['brier_score']:.4f}) değerlerini gösterin."
                ),
            ],
            "important_values": [
                {
                    "label": "Kilitli Test Kümesi",
                    "value": f"n = {evaluation['test_count']} randevu",
                },
                {
                    "label": f"Accuracy (Eşik: {eval_thr:.2f})",
                    "value": f"%{evaluation['accuracy_pct']:.2f}",
                },
                {
                    "label": f"F1-Score (Eşik: {eval_thr:.2f})",
                    "value": f"%{evaluation['f1_pct']:.2f}",
                },
                {
                    "label": "Precision / Recall (0.19)",
                    "value": (
                        f"%{evaluation['precision_pct']:.2f} / "
                        f"%{evaluation['recall_pct']:.2f}"
                    ),
                },
                {
                    "label": "Confusion Matrix [[TN, FP], [FN, TP]]",
                    "value": f"[[{cm[0][0]}, {cm[0][1]}], [{cm[1][0]}, {cm[1][1]}]]",
                },
                {
                    "label": "Eşikten Bağımsız Metrikler",
                    "value": (
                        f"ROC-AUC {evaluation['roc_auc']:.4f} · "
                        f"AP {evaluation['pr_auc_ap']:.4f} · "
                        f"Brier {evaluation['brier_score']:.4f}"
                    ),
                },
            ],
            "endpoints_used": [
                (
                    "GET",
                    "/api/v1/demo/model-performance",
                    "Kilitli değerlendirme raporlarından Accuracy/F1 ve sürüm uyumu",
                ),
                (
                    "Kilitli Dosya",
                    evaluation["source"],
                    "Kilitli final test metrikleri ve politika kilidi",
                ),
            ],
            "caveats": [
                (
                    "Accuracy (%77.15), F1-Score (%40.76), Precision (%36.57) "
                    "ve Recall (%46.04) değerleri doğrulama kümesinde F1 için "
                    "seçilen `0.19` değerlendirme eşiğinde ölçülmüştür."
                ),
                (
                    "ROC-AUC (0.7009), Average Precision (0.3385) ve Brier Score "
                    "(0.1315) eşikten bağımsız olasılık kalitesi metrikleridir."
                ),
                (
                    "Rapor model sürümü ile çalışan API model sürümü farklı "
                    "platform/yeniden kurulumda ayrışabilir; arayüz bu farkı "
                    "gizlemeden açık uyarı bandıyla gösterir."
                ),
            ],
            "claims_not_to_make": [
                (
                    "`0.19` değerlendirme eşiğinin operasyonel veya klinik karar "
                    "eşiği olduğu söylenmemeli."
                ),
                (
                    "Metriklerin canlı sunum sırasında yeniden hesaplandığı veya "
                    "yeni veri üzerinde test edildiği iddia edilmemeli."
                ),
                (
                    "Accuracy (%77.15) tek başına model başarısı olarak "
                    "sunulmamalı (sınıf dengesizliği nedeniyle F1, AP ve Brier "
                    "birlikte okunmalı)."
                ),
            ],
            "checklist": [
                (
                    "'Performans Raporunu Getir' butonuyla kilitli test sonuçları "
                    "yüklendi."
                ),
                (
                    "Accuracy %77.15, F1 %40.76 ve [[564, 111], [75, 64]] matrisi "
                    "açıklandı."
                ),
                (
                    "0.19 eşiği ile eşikten bağımsız metrikler "
                    "(ROC-AUC 0.7009, AP 0.3385, Brier 0.1315) ayrıştırıldı."
                ),
                (
                    "0.19 eşiğinin operasyonel/klinik karar eşiği olmadığı ve "
                    "sürüm uyumu uyarısı vurgulandı."
                ),
            ],
            "schematic": {
                "title": "Şematik Arayüz Diyagramı — Bölüm 5 (ui/streamlit_app.py)",
                "tab_bar": (
                    "Teknik Sunum / Geliştirici Paneli → 5. Performans (Bedirhan)"
                ),
                "blocks": [
                    {
                        "step": "1",
                        "title": "Buton: Performans Raporunu Getir",
                        "detail": "GET /api/v1/demo/model-performance çağrısı yapılır",
                    },
                    {
                        "step": "2",
                        "title": "Model Sürümü Uyum Bandı",
                        "detail": (
                            "Kilitli rapor sürümü ile aktif API model sürümü "
                            "karşılaştırması"
                        ),
                    },
                    {
                        "step": "3",
                        "title": "Ana KPI Kartları + Confusion Matrix",
                        "detail": (
                            "Accuracy %77.15 · F1 %40.76 · "
                            "[[564, 111], [75, 64]] (n=814)"
                        ),
                    },
                    {
                        "step": "4",
                        "title": "Eşikten Bağımsız Metrikler + 0.19 Eşik Uyarısı",
                        "detail": (
                            "ROC-AUC 0.7009 · AP 0.3385 · Brier 0.1315 "
                            "(klinik eşik değildir)"
                        ),
                    },
                ],
            },
        },
    }


def build_payload(root: Path = PROJECT_ROOT) -> dict[str, Any]:
    """Kanonik Python kaynaklarından statik site JSON yükünü oluştur."""
    training = load_training_summary(root)
    evaluation = _load_locked_evaluation(root)
    guides = _section_guides(training, evaluation)

    sections: list[dict[str, Any]] = []
    for sec in PRESENTATION_SECTIONS:
        base = asdict(sec)
        guide = guides[sec.key]
        sections.append(
            {
                **base,
                "badge_slug": _badge_slug(sec.data_badge),
                "page_href": f"./{sec.key}.html",
                **guide,
            }
        )

    for idx, sec in enumerate(sections):
        sec["prev_href"] = sections[idx - 1]["page_href"] if idx > 0 else None
        sec["prev_label"] = sections[idx - 1]["tab_label"] if idx > 0 else None
        sec["next_href"] = (
            sections[idx + 1]["page_href"] if idx + 1 < len(sections) else None
        )
        sec["next_label"] = (
            sections[idx + 1]["tab_label"] if idx + 1 < len(sections) else None
        )

    return {
        "site": {
            "title": "MHRS Modül 3 — Sunum Prova Rehberi",
            "subtitle": (
                "Akıllı Randevu Çizelgeleme ve No-Show Tahmin Motoru · "
                "5 Kişilik Ekip Sunumu Statik Rehberi"
            ),
            "published_url": PUBLISHED_URL,
            "repository_url": REPO_URL,
            "canonical_sources": [
                "ui/presentation.py",
                "ui/streamlit_app.py",
                "ui/training_summary.py",
                "reports/veri_uretimi.json",
                "reports/egitim.json",
                "reports/degerlendirme/nihai_sonuc.json",
            ],
            "static_notice": (
                "Bu web sitesi yalnızca ekip sunumu provası için hazırlanmış "
                "statik bir rehberdir. Canlı MHRS uygulaması değildir; Docker, "
                "FastAPI veya Streamlit arka ucu çalıştırmaz ve gerçek API "
                "isteği göndermez."
            ),
        },
        "data_source_taxonomy": [
            {
                "slug": "historical",
                "badge": "Tarihsel Kilitli Rapor",
                "presenters": "Bölüm 1 (Atakan Mergen), Bölüm 5 (Bedirhan Çetin)",
                "sources": (
                    "reports/veri_uretimi.json, reports/egitim.json, "
                    "reports/degerlendirme/nihai_sonuc.json"
                ),
                "meaning": (
                    "Önceden üretilmiş ve kilitlenmiş veri/eğitim/değerlendirme "
                    "ölçümleri. Canlı demo sırasında yeniden eğitim veya test "
                    "yapılmaz."
                ),
            },
            {
                "slug": "synthetic",
                "badge": "Bağımsız Sentetik Demo",
                "presenters": "Bölüm 2 (Zeynep Berra Ürün)",
                "sources": "independent-cases-v1, independent-e2e-v1",
                "meaning": (
                    "Eğitim/test kohortundan kopyalanmayan sentetik hasta "
                    "girdileri üzerinde mevcut LogisticRegression modelinin "
                    "gerçek tahmini (ve 24 saat kuralındaki null davranışı)."
                ),
            },
            {
                "slug": "live",
                "badge": "Canlı HTTP API",
                "presenters": "Bölüm 3 (Duru Rençber)",
                "sources": ("GET /health, /api/v1/model/info, /api/v1/demo/cases/{id}"),
                "meaning": (
                    "Canlı uygulamada Streamlit'in ui/api_client.py üzerinden "
                    "FastAPI'ye gönderdiği gerçek HTTP isteği, HTTP 200 kodu ve "
                    "ölçülen yanıt süresi (ms). Bu statik sitede canlı istek "
                    "atılmaz."
                ),
            },
            {
                "slug": "simulation",
                "badge": "Deneysel Simülasyon",
                "presenters": "Bölüm 4 (Ebrar Yapıcı)",
                "sources": (
                    "probability > 0.70 yedek kuralı · independent-day-v1 (A/B/C)"
                ),
                "meaning": (
                    "İnsan onayına tabi taslak yedek kontenjan ve Monte Carlo "
                    "karşılaştırması. Tüm çıktılar simulation_only=true, "
                    "requires_human_approval=true, automatically_approved=false "
                    "sınırındadır."
                ),
            },
        ],
        "demo_api_endpoints": [
            {"method": m, "path": p, "description": d} for m, p, d in DEMO_API_ENDPOINTS
        ],
        "sections": sections,
    }


def _e(text: Any) -> str:
    return html.escape(str(text), quote=True)


def _render_nav(active_page: str, sections: list[dict[str, Any]]) -> str:
    items = [("./index.html", "Genel Bakış", active_page == "index")]
    for sec in sections:
        short = sec["presenter"].split()[0]
        items.append(
            (
                sec["page_href"],
                f"{sec['index']}. {short}",
                active_page == sec["key"],
            )
        )
    items.append(("./full-flow.html", "Tam Sunum Akışı", active_page == "full-flow"))

    link_lines: list[str] = []
    for href, label, is_active in items:
        cls = "nav-link is-active" if is_active else "nav-link"
        aria = ' aria-current="page"' if is_active else ""
        link_lines.append(
            f'          <a class="{cls}" href="{_e(href)}"{aria}>{_e(label)}</a>'
        )
    links_html = "\n".join(link_lines)

    return "\n".join(
        [
            '    <header class="site-header">',
            '      <div class="disclaimer-bar" role="note">',
            '        <div class="container disclaimer-inner">',
            '          <span class="disclaimer-pill">STATİK PROVA REHBERİ</span>',
            (
                "          <span>Canlı MHRS uygulaması değildir — Docker, FastAPI "
                "veya gerçek API isteği çalıştırmaz.</span>"
            ),
            "        </div>",
            "      </div>",
            '      <div class="brand-bar">',
            '        <div class="container brand-inner">',
            '          <a class="brand-title" href="./index.html">',
            (
                '            <img src="./assets/favicon.svg" alt="" width="34" '
                'height="34" class="brand-icon" />'
            ),
            "            <span>",
            "              <strong>MHRS Modül 3</strong>",
            "              <small>5 Kişilik Sunum Prova Rehberi</small>",
            "            </span>",
            "          </a>",
            '          <button type="button" class="nav-toggle"',
            '            aria-expanded="false" aria-controls="primary-nav"',
            "            data-nav-toggle>Menü</button>",
            '          <nav id="primary-nav" class="primary-nav"',
            '            aria-label="Sunum bölümleri">',
            links_html,
            "          </nav>",
            "        </div>",
            "      </div>",
            "    </header>",
        ]
    )


def _render_timeline(
    sections: list[dict[str, Any]],
    current_index: int | None,
) -> str:
    steps_html: list[str] = []
    for sec in sections:
        idx = int(sec["index"])
        state = ""
        if current_index is not None:
            if idx == current_index:
                state = " is-current"
            elif idx < current_index:
                state = " is-complete"
        badge_cls = f"badge badge-{_e(sec['badge_slug'])}"
        steps_html.append(
            "\n".join(
                [
                    f'          <li class="timeline-item{state}">',
                    (
                        f'            <a href="{_e(sec["page_href"])}" '
                        'class="timeline-link">'
                    ),
                    f'              <span class="timeline-step">{idx}/5</span>',
                    (
                        '              <span class="timeline-presenter">'
                        f"{_e(sec['presenter'])}</span>"
                    ),
                    (
                        '              <span class="timeline-topic">'
                        f"{_e(sec['tab_label'])}</span>"
                    ),
                    (
                        f'              <span class="{badge_cls}">'
                        f"{_e(sec['data_badge'])}</span>"
                    ),
                    "            </a>",
                    "          </li>",
                ]
            )
        )

    lines = [
        '      <section class="timeline-panel"',
        '        aria-label="Beş adımlı sunum zaman çizelgesi">',
    ]
    if current_index is not None:
        total = len(sections)
        pct = int(round((current_index / total) * 100))
        lines.extend(
            [
                '        <div class="progress-header">',
                (
                    "          <span>Sunum İlerlemesi: "
                    f"<strong>Bölüm {current_index} / {total}</strong></span>"
                ),
                f"          <span>%{pct}</span>",
                "        </div>",
                (
                    '        <div class="progress-track" role="progressbar" '
                    f'aria-valuenow="{current_index}" aria-valuemin="1" '
                    f'aria-valuemax="{total}">'
                ),
                f'          <div class="progress-fill" style="width: {pct}%;"></div>',
                "        </div>",
            ]
        )

    lines.append('        <ol class="timeline-list">')
    lines.extend(steps_html)
    lines.append("        </ol>")
    lines.append("      </section>")
    return "\n".join(lines)


def _render_schematic(schematic: dict[str, Any]) -> str:
    blocks_html = "\n".join(
        "\n".join(
            [
                '            <div class="wire-block">',
                f'              <span class="wire-step">{_e(block["step"])}</span>',
                "              <div>",
                f"                <strong>{_e(block['title'])}</strong>",
                f"                <p>{_e(block['detail'])}</p>",
                "              </div>",
                "            </div>",
            ]
        )
        for block in schematic["blocks"]
    )
    return "\n".join(
        [
            '        <section class="card schematic-card"',
            f'          aria-label="{_e(schematic["title"])}">',
            '          <div class="card-head">',
            f"            <h2>{_e(schematic['title'])}</h2>",
            (
                '            <span class="schematic-tag">'
                "Şematik Diyagram · Ekran Görüntüsü Değildir</span>"
            ),
            "          </div>",
            '          <p class="muted-note">',
            "            Bu diyagram gerçek uygulama ekran görüntüsü değildir;",
            "            <code>ui/streamlit_app.py</code> içindeki gerçek sekme",
            "            ve kontrol yerleşiminin sunum provası için şematik özetidir.",
            "          </p>",
            '          <div class="wireframe">',
            '            <div class="wire-topbar">',
            (
                "              <span>MHRS Akıllı Otomasyon — Modül 3 "
                "(127.0.0.1:8502)</span>"
            ),
            f'              <span class="wire-tab">{_e(schematic["tab_bar"])}</span>',
            "            </div>",
            '            <div class="wire-grid">',
            blocks_html,
            "            </div>",
            "          </div>",
            "        </section>",
        ]
    )


def _render_section_body(
    sec: dict[str, Any],
    *,
    compact_heading: bool = False,
) -> str:
    h_tag = "h2" if compact_heading else "h1"
    s_tag = "h3" if compact_heading else "h2"
    badge_cls = f"badge badge-{_e(sec['badge_slug'])}"

    action_items = "\n".join(
        f"            <li>{_e(step)}</li>" for step in sec["action_steps"]
    )
    value_cards = "\n".join(
        "\n".join(
            [
                '            <div class="metric-chip">',
                f'              <span class="metric-label">{_e(item["label"])}</span>',
                (
                    '              <strong class="metric-value">'
                    f"{_e(item['value'])}</strong>"
                ),
                "            </div>",
            ]
        )
        for item in sec["important_values"]
    )
    endpoint_rows = "\n".join(
        "\n".join(
            [
                "              <tr>",
                f'                <td><span class="method-pill">{_e(m)}</span></td>',
                f"                <td><code>{_e(p)}</code></td>",
                f"                <td>{_e(d)}</td>",
                "              </tr>",
            ]
        )
        for m, p, d in sec["endpoints_used"]
    )
    caveat_items = "\n".join(
        f"            <li>{_e(item)}</li>" for item in sec["caveats"]
    )
    forbidden_items = "\n".join(
        f"            <li>{_e(item)}</li>" for item in sec["claims_not_to_make"]
    )
    checklist_items = "\n".join(
        "\n".join(
            [
                "            <li>",
                '              <label class="check-row">',
                (
                    '                <input type="checkbox" '
                    f'data-check-id="{_e(sec["key"])}-{idx}" />'
                ),
                f"                <span>{_e(item)}</span>",
                "              </label>",
                "            </li>",
            ]
        )
        for idx, item in enumerate(sec["checklist"], start=1)
    )

    lines = [
        f'      <article class="presenter-article" id="section-{_e(sec["key"])}">',
        '        <div class="hero-card">',
        '          <div class="hero-meta">',
        (
            '            <span class="step-pill">'
            f"Bölüm {sec['index']} / 5 · {_e(sec['duration_hint'])}</span>"
        ),
        f'            <span class="{badge_cls}">{_e(sec["data_badge"])}</span>',
        "          </div>",
        f"          <{h_tag}>{_e(sec['full_title'])}</{h_tag}>",
        '          <p class="presenter-line">',
        f"            <strong>Sunan:</strong> {_e(sec['presenter'])}",
        '            <span class="dot-sep">·</span>',
        f"            <span>Sekme: <code>{_e(sec['tab_label'])}</code></span>",
        "          </p>",
    ]
    if compact_heading:
        lines.append(
            '          <a class="btn btn-secondary btn-sm no-print" '
            f'href="{_e(sec["page_href"])}">Tekil Sunucu Sayfasını Aç →</a>'
        )
    lines.extend(
        [
            "        </div>",
            (
                '        <section class="card highlight-cue" '
                'aria-label="Konuşmacı notları">'
            ),
            f"          <{s_tag}>Konuşmacı Notları (ui/presentation.py)</{s_tag}>",
            f'          <p class="cue-text">{_e(sec["speaker_cue"])}</p>',
            "        </section>",
            '        <div class="two-col">',
            '          <section class="card">',
            f"            <{s_tag}>Bu Bölüm Ne Gösterir?</{s_tag}>",
            f"            <p>{_e(sec['purpose'])}</p>",
            '            <div class="inline-callout">',
            "              <strong>Veri Kapsamı:</strong>",
            f'              <span class="{badge_cls}">{_e(sec["data_badge"])}</span>',
            "            </div>",
            "          </section>",
            '          <section class="card">',
            f"            <{s_tag}>Uygulamada Hangi Ekran / Sekme Açılır?</{s_tag}>",
            '            <dl class="nav-dl">',
            "              <dt>Uygulama Girişi</dt>",
            (
                "              <dd><code>"
                f"{_e(sec['app_navigation']['entry_url'])}</code></dd>"
            ),
            "              <dt>Sunum Modu (Önerilen)</dt>",
            (
                "              <dd>"
                f"{_e(sec['app_navigation']['presentation_mode_path'])}</dd>"
            ),
            "              <dt>Normal Mod Yolu</dt>",
            f"              <dd>{_e(sec['app_navigation']['normal_mode_path'])}</dd>",
            "            </dl>",
            "          </section>",
            "        </div>",
            _render_schematic(sec["schematic"]),
            '        <div class="two-col">',
            '          <section class="card">',
            f"            <{s_tag}>Yapılacak İşlem Sırası</{s_tag}>",
            (
                '            <p class="summary-lead">'
                f"<strong>Özet (Kanonik):</strong> {_e(sec['user_action'])}</p>"
            ),
            '            <ol class="action-list">',
            action_items,
            "            </ol>",
            "          </section>",
            '          <section class="card">',
            f"            <{s_tag}>Beklenen Çıktı</{s_tag}>",
            f'            <p class="expected-box">{_e(sec["expected_result"])}</p>',
            '            <div class="table-wrap">',
            '              <table class="data-table">',
            "                <thead>",
            "                  <tr>",
            "                    <th>Kaynak / Yöntem</th>",
            "                    <th>Uç Nokta veya Dosya</th>",
            "                    <th>Rolü</th>",
            "                  </tr>",
            "                </thead>",
            "                <tbody>",
            endpoint_rows,
            "                </tbody>",
            "              </table>",
            "            </div>",
            "          </section>",
            "        </div>",
            '        <section class="card">',
            f"          <{s_tag}>Vurgulanacak Önemli Değerler</{s_tag}>",
            '          <div class="metric-grid">',
            value_cards,
            "          </div>",
            "        </section>",
            '        <div class="two-col">',
            '          <section class="card caveat-card">',
            f"            <{s_tag}>Teknik Uyarılar ve Sınırlar</{s_tag}>",
            '            <ul class="bullet-list">',
            caveat_items,
            "            </ul>",
            "          </section>",
            '          <section class="card forbidden-card">',
            f"            <{s_tag}>Söylenmemesi Gereken İddialar</{s_tag}>",
            '            <ul class="bullet-list">',
            forbidden_items,
            "            </ul>",
            "          </section>",
            "        </div>",
            (
                '        <section class="card checklist-card" '
                f'data-checklist-group="{_e(sec["key"])}">'
            ),
            '          <div class="card-head">',
            (
                f"            <{s_tag}>Sunum Öncesi Kontrol Listesi "
                f"({_e(sec['presenter'])})</{s_tag}>"
            ),
            (
                '            <button type="button" '
                'class="btn btn-ghost btn-sm no-print" '
                f'data-reset-checks="{_e(sec["key"])}">Sıfırla</button>'
            ),
            "          </div>",
            '          <ul class="checklist">',
            checklist_items,
            "          </ul>",
            "        </section>",
            "      </article>",
        ]
    )
    return "\n".join(lines)


def _render_footer() -> str:
    return "\n".join(
        [
            '    <footer class="site-footer">',
            '      <div class="container footer-inner">',
            "        <div>",
            "          <strong>MHRS Modül 3 — Statik Sunum Prova Rehberi</strong>",
            "          <p>",
            "            Kanonik kaynak: <code>ui/presentation.py</code> · Gerçek UI:",
            "            <code>ui/streamlit_app.py</code> · Statik JSON:",
            '            <a href="./data/presentation.json">data/presentation.json</a>',
            "          </p>",
            "        </div>",
            '        <div class="footer-links no-print">',
            (
                '          <button type="button" class="btn btn-secondary btn-sm" '
                "data-print-page>Sayfayı Yazdır / PDF</button>"
            ),
            (
                f'          <a class="btn btn-ghost btn-sm" href="{_e(REPO_URL)}" '
                'target="_blank" rel="noopener noreferrer">GitHub Deposu</a>'
            ),
            "        </div>",
            "      </div>",
            "    </footer>",
        ]
    )


def _wrap_page(
    *,
    title: str,
    description: str,
    active_page: str,
    sections: list[dict[str, Any]],
    main_html: str,
    prev_href: str | None = None,
    next_href: str | None = None,
) -> str:
    data_attrs = ""
    if prev_href:
        data_attrs += f' data-prev-href="{_e(prev_href)}"'
    if next_href:
        data_attrs += f' data-next-href="{_e(next_href)}"'

    return "\n".join(
        [
            "<!DOCTYPE html>",
            '<html lang="tr">',
            "  <head>",
            '    <meta charset="utf-8" />',
            (
                '    <meta name="viewport" '
                'content="width=device-width, initial-scale=1" />'
            ),
            f'    <meta name="description" content="{_e(description)}" />',
            f"    <title>{_e(title)}</title>",
            '    <link rel="icon" type="image/svg+xml" href="./assets/favicon.svg" />',
            '    <link rel="stylesheet" href="./styles.css" />',
            "  </head>",
            f"  <body{data_attrs}>",
            '    <a class="skip-link" href="#main-content">İçeriğe geç</a>',
            _render_nav(active_page, sections),
            '    <main id="main-content" class="container main-content">',
            main_html,
            "    </main>",
            _render_footer(),
            '    <script src="./app.js" defer></script>',
            "  </body>",
            "</html>",
            "",
        ]
    )


def _render_index_page(payload: dict[str, Any]) -> str:
    sections = payload["sections"]
    taxonomy = payload["data_source_taxonomy"]

    cards_html = "\n".join(
        "\n".join(
            [
                '          <article class="presenter-card">',
                '            <div class="presenter-card-top">',
                (
                    '              <span class="step-pill">'
                    f"Bölüm {sec['index']} / 5</span>"
                ),
                (
                    f'              <span class="badge badge-{_e(sec["badge_slug"])}">'
                    f"{_e(sec['data_badge'])}</span>"
                ),
                "            </div>",
                f"            <h3>{_e(sec['presenter'])}</h3>",
                f'            <p class="card-subtitle">{_e(sec["full_title"])}</p>',
                f'            <p class="card-desc">{_e(sec["purpose"])}</p>',
                (
                    '            <p class="card-cue"><strong>Vurgu:</strong> '
                    f"{_e(sec['speaker_cue'])}</p>"
                ),
                '            <div class="card-actions">',
                (
                    f'              <a class="btn btn-primary" '
                    f'href="{_e(sec["page_href"])}">'
                    f"Bölüm {sec['index']} Provasını Aç →</a>"
                ),
                "            </div>",
                "          </article>",
            ]
        )
        for sec in sections
    )

    tax_html = "\n".join(
        "\n".join(
            [
                f'          <div class="taxonomy-card taxonomy-{_e(item["slug"])}">',
                (
                    f'            <span class="badge badge-{_e(item["slug"])}">'
                    f"{_e(item['badge'])}</span>"
                ),
                f"            <h3>{_e(item['presenters'])}</h3>",
                (
                    '            <p class="tax-source"><strong>Kaynak:</strong> '
                    f"<code>{_e(item['sources'])}</code></p>"
                ),
                f"            <p>{_e(item['meaning'])}</p>",
                "          </div>",
            ]
        )
        for item in taxonomy
    )

    main_html = "\n".join(
        [
            '      <section class="hero-card hero-landing">',
            '        <div class="hero-meta">',
            (
                '          <span class="step-pill">'
                "5 Kişilik Ekip Sunumu · ~5 Dakika</span>"
            ),
            '          <span class="badge badge-historical">Statik Prova Sitesi</span>',
            "        </div>",
            f"        <h1>{_e(payload['site']['title'])}</h1>",
            f'        <p class="hero-lead">{_e(payload["site"]["subtitle"])}</p>',
            (
                '        <p class="hero-notice">'
                f"{_e(payload['site']['static_notice'])}</p>"
            ),
            '        <div class="hero-actions no-print">',
            (
                '          <a class="btn btn-primary" href="./atakan.html">'
                "1. Bölüm ile Başla (Atakan) →</a>"
            ),
            (
                '          <a class="btn btn-secondary" href="./full-flow.html">'
                "Tam Sunum Akışını Gör (1–5)</a>"
            ),
            "        </div>",
            "      </section>",
            _render_timeline(sections, current_index=None),
            (
                '      <section class="section-block" '
                'aria-labelledby="presenters-heading">'
            ),
            '        <div class="section-head">',
            (
                '          <h2 id="presenters-heading">'
                "Ekip Üyeleri ve Sunum Bölümleri</h2>"
            ),
            "          <p>",
            "            Her sayfa <code>ui/presentation.py</code> dosyasındaki",
            "            kanonik <code>PRESENTATION_SECTIONS</code> kaydından",
            "            otomatik üretilir.",
            "          </p>",
            "        </div>",
            '        <div class="presenter-grid">',
            cards_html,
            "        </div>",
            "      </section>",
            '      <section class="section-block" aria-labelledby="taxonomy-heading">',
            '        <div class="section-head">',
            '          <h2 id="taxonomy-heading">Veri Kaynağı ve Kapsam Ayrımı</h2>',
            "          <p>",
            "            Sunum boyunca dört farklı veri/çalışma kaynağı birbirinden",
            "            açıkça ayrılır; kilitli rapor metrikleri canlı API yanıtı",
            "            veya gerçek hasta verisi gibi sunulmaz.",
            "          </p>",
            "        </div>",
            '        <div class="taxonomy-grid">',
            tax_html,
            "        </div>",
            "      </section>",
            (
                '      <section class="card rehearsal-tools no-print" '
                'aria-label="Prova yardımcısı">'
            ),
            '        <div class="card-head">',
            "          <h2>5 Dakikalık Prova Zamanlayıcısı (İsteğe Bağlı)</h2>",
            (
                '          <span class="muted-note">'
                "Yalnızca tarayıcı içinde çalışır; sunucu gerektirmez.</span>"
            ),
            "        </div>",
            '        <div class="timer-row">',
            '          <div class="timer-display" data-timer-display>00:00</div>',
            '          <div class="timer-actions">',
            (
                '            <button type="button" class="btn btn-primary btn-sm" '
                "data-timer-start>Başlat</button>"
            ),
            (
                '            <button type="button" class="btn btn-secondary btn-sm" '
                "data-timer-pause>Duraklat</button>"
            ),
            (
                '            <button type="button" class="btn btn-ghost btn-sm" '
                "data-timer-reset>Sıfırla</button>"
            ),
            "          </div>",
            (
                '          <p class="muted-note">'
                "Hedef: her sunucu ~1 dakika · toplam ~5 dakika.</p>"
            ),
            "        </div>",
            "      </section>",
        ]
    )

    return _wrap_page(
        title=payload["site"]["title"],
        description=payload["site"]["subtitle"],
        active_page="index",
        sections=sections,
        main_html=main_html,
        next_href="./atakan.html",
    )


def _render_presenter_page(
    payload: dict[str, Any],
    sec: dict[str, Any],
) -> str:
    sections = payload["sections"]
    if sec["prev_href"]:
        prev_btn = (
            f'<a class="btn btn-secondary" href="{_e(sec["prev_href"])}">'
            f"← Önceki: {_e(sec['prev_label'])}</a>"
        )
    else:
        prev_btn = '<a class="btn btn-secondary" href="./index.html">← Genel Bakış</a>'

    if sec["next_href"]:
        next_btn = (
            f'<a class="btn btn-primary" href="{_e(sec["next_href"])}">'
            f"Sonraki: {_e(sec['next_label'])} →</a>"
        )
    else:
        next_btn = (
            '<a class="btn btn-primary" href="./full-flow.html">'
            "Tam Sunum Akışına Geç →</a>"
        )

    pager_html = "\n".join(
        [
            '      <nav class="pager no-print" aria-label="Bölümler arası gezinme">',
            f"        {prev_btn}",
            (
                '        <a class="btn btn-ghost" href="./full-flow.html">'
                "Tam Sunum Akışı</a>"
            ),
            f"        {next_btn}",
            "      </nav>",
        ]
    )

    main_html = "\n".join(
        [
            _render_timeline(sections, current_index=int(sec["index"])),
            pager_html,
            _render_section_body(sec, compact_heading=False),
            pager_html,
        ]
    )

    return _wrap_page(
        title=f"{sec['full_title']} ({sec['presenter']}) — MHRS Modül 3",
        description=sec["purpose"],
        active_page=sec["key"],
        sections=sections,
        main_html=main_html,
        prev_href=sec["prev_href"] or "./index.html",
        next_href=sec["next_href"] or "./full-flow.html",
    )


def _render_full_flow_page(payload: dict[str, Any]) -> str:
    sections = payload["sections"]
    taxonomy = payload["data_source_taxonomy"]

    jump_links = "\n".join(
        (
            '          <a class="btn btn-secondary btn-sm" '
            f'href="#section-{_e(sec["key"])}">'
            f"{sec['index']}. {_e(sec['presenter'].split()[0])}</a>"
        )
        for sec in sections
    )

    tax_rows = "\n".join(
        "\n".join(
            [
                "              <tr>",
                (
                    '                <td><span class="badge '
                    f'badge-{_e(item["slug"])}">{_e(item["badge"])}</span></td>'
                ),
                f"                <td>{_e(item['presenters'])}</td>",
                f"                <td><code>{_e(item['sources'])}</code></td>",
                f"                <td>{_e(item['meaning'])}</td>",
                "              </tr>",
            ]
        )
        for item in taxonomy
    )

    all_sections_html = '\n<hr class="flow-divider" />\n'.join(
        _render_section_body(sec, compact_heading=True) for sec in sections
    )

    main_html = "\n".join(
        [
            '      <section class="hero-card">',
            '        <div class="hero-meta">',
            '          <span class="step-pill">Tam Sunum Akışı · Bölüm 1–5</span>',
            (
                '          <span class="badge badge-historical">'
                "Yazdırmaya Uygun Tek Sayfa</span>"
            ),
            "        </div>",
            "        <h1>Tam Sunum Akışı (5 Ekip Üyesi)</h1>",
            '        <p class="hero-lead">',
            "          Beş bölümün tamamını sırayla prova etmek veya tek seferde",
            "          yazdırmak / PDF almak için birleşik akış sayfası.",
            "        </p>",
            '        <div class="hero-actions no-print">',
            jump_links,
            (
                '          <button type="button" class="btn btn-primary btn-sm" '
                "data-print-page>Tüm Akışı Yazdır / PDF</button>"
            ),
            "        </div>",
            "      </section>",
            '      <section class="card">',
            "        <h2>Veri Kaynağı ve Kapsam Ayrımı Özeti</h2>",
            '        <div class="table-wrap">',
            '          <table class="data-table">',
            "            <thead>",
            "              <tr>",
            "                <th>Etiket</th>",
            "                <th>İlgili Bölümler</th>",
            "                <th>Kaynaklar</th>",
            "                <th>Açıklama</th>",
            "              </tr>",
            "            </thead>",
            "            <tbody>",
            tax_rows,
            "            </tbody>",
            "          </table>",
            "        </div>",
            "      </section>",
            all_sections_html,
            '      <nav class="pager no-print" aria-label="Akış sonu gezinme">',
            (
                '        <a class="btn btn-secondary" href="./index.html">'
                "← Genel Bakışa Dön</a>"
            ),
            (
                '        <a class="btn btn-primary" href="./atakan.html">'
                "Bölüm 1 ile Yeniden Başla →</a>"
            ),
            "      </nav>",
        ]
    )

    return _wrap_page(
        title="Tam Sunum Akışı (1–5) — MHRS Modül 3",
        description="MHRS Modül 3 beş kişilik sunumunun tüm bölümleri sırayla.",
        active_page="full-flow",
        sections=sections,
        main_html=main_html,
        prev_href="./bedirhan.html",
        next_href="./index.html",
    )


def generate_site(
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    *,
    root: Path = PROJECT_ROOT,
) -> dict[str, Any]:
    """Statik JSON, HTML sayfaları ve favicon dosyasını üret."""
    payload = build_payload(root)
    output_dir.mkdir(parents=True, exist_ok=True)
    data_dir = output_dir / "data"
    assets_dir = output_dir / "assets"
    data_dir.mkdir(parents=True, exist_ok=True)
    assets_dir.mkdir(parents=True, exist_ok=True)

    json_text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    (data_dir / "presentation.json").write_text(
        json_text, encoding="utf-8", newline="\n"
    )

    favicon_src = root / "src" / "mhrs_noshow" / "demo" / "assets" / "favicon.svg"
    if favicon_src.is_file():
        shutil.copyfile(favicon_src, assets_dir / "favicon.svg")

    (output_dir / ".nojekyll").write_text("", encoding="utf-8", newline="\n")

    pages: dict[str, str] = {
        "index.html": _render_index_page(payload),
        "full-flow.html": _render_full_flow_page(payload),
    }
    for sec in payload["sections"]:
        pages[f"{sec['key']}.html"] = _render_presenter_page(payload, sec)

    for filename, content in pages.items():
        (output_dir / filename).write_text(content, encoding="utf-8", newline="\n")

    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Üretilen statik site dizini (varsayılan: presentation/)",
    )
    args = parser.parse_args()
    payload = generate_site(args.output)
    print(
        f"Statik sunum sitesi üretildi: {args.output} "
        f"({len(payload['sections'])} bölüm + Genel Bakış + Tam Akış)"
    )


if __name__ == "__main__":
    main()
