"""Beş ekip üyesi için sunum bölümleri, konuşmacı notları ve uç nokta kataloğu."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PresenterSection:
    """Her bir sunum bölümünün başlık, sunucu ve rehber bilgisi."""

    index: int
    key: str
    tab_label: str
    full_title: str
    presenter: str
    data_badge: str
    purpose: str
    user_action: str
    expected_result: str
    speaker_cue: str


PRESENTATION_SECTIONS: tuple[PresenterSection, ...] = (
    PresenterSection(
        index=1,
        key="atakan",
        tab_label="1. Veri & Eğitim (Atakan)",
        full_title="Bölüm 1 — Veri Seti ve Model Eğitimi",
        presenter="Atakan Mergen",
        data_badge="Tarihsel Kilitli Rapor",
        purpose=(
            "Sentetik veri setinin büyüklüğünü, randevu durum dağılımını, "
            "zaman bazlı eğitim/test ayrımını ve LogisticRegression modelinin "
            "neden seçildiğini göstermek."
        ),
        user_action=(
            "KPI kartlarını, durum dağılımı grafiğini, zaman bazlı ayrımı ve "
            "model karşılaştırma grafiğini inceleyin."
        ),
        expected_result=(
            "1.000 hasta, 5.696 randevu, 4.066 kullanılabilir kayıt, "
            "3.231/814/21 ayrımı ve LogisticRegression AP (0.321824) > "
            "RandomForest AP (0.311616) seçimi görünür."
        ),
        speaker_cue=(
            "Vurgulanacak değerler: 1.000 hasta · 5.696 randevu · 4.066 aday · "
            "3.231 eğitim / 814 test / 21 gap · LogisticRegression AP 0.321824 · "
            "14 özellik (yeniden eğitim yapılmaz)."
        ),
    ),
    PresenterSection(
        index=2,
        key="zeynep",
        tab_label="2. Risk Tahmini (Zeynep)",
        full_title="Bölüm 2 — Hasta Risk Tahmini",
        presenter="Zeynep Berra Ürün",
        data_badge="Bağımsız Sentetik Demo",
        purpose=(
            "Farklı sentetik demo hastaları seçerek mevcut LogisticRegression "
            "modelinin gerçek No-Show olasılığını ve 24 saat kuralındaki "
            "bilinmeyen risk (null) davranışını göstermek."
        ),
        user_action=(
            "Önce 'Sentetik Vakaları Yükle' butonuna basın, listeden bir hasta "
            "seçin ve 'Tahmini Getir' ile gerçek API tahminini alın."
        ),
        expected_result=(
            "Yüksek riskli #9021 vakasında %87.67 (yuksek), #9001 vakasında "
            "%24.04 (dusuk) ve #9030 vakasında probability=null (Bilinmiyor) "
            "doğrudan API yanıtından gösterilir."
        ),
        speaker_cue=(
            "Vurgulanacak değerler: #9021 → %87.67 (yuksek) · #9010 → %54.35 "
            "(orta) · #9001 → %24.04 (dusuk) · #9030 → null (Bilinmiyor risk "
            "sıfır risk değildir)."
        ),
    ),
    PresenterSection(
        index=3,
        key="duru",
        tab_label="3. API Entegrasyonu (Duru)",
        full_title="Bölüm 3 — Streamlit / FastAPI Entegrasyonu",
        presenter="Duru Rençber",
        data_badge="Canlı HTTP API",
        purpose=(
            "Streamlit arayüzünün kendi başına tahmin üretmediğini, tüm verileri "
            "HTTP üzerinden FastAPI servisinden aldığını canlı istek/yanıt "
            "akışıyla kanıtlamak."
        ),
        user_action=(
            "API sağlık durumunu inceleyin, bir demo vaka seçin ve "
            "'Canlı HTTP İsteği Gönder' butonuna basarak gerçek uçtan uca "
            "iletişimi tetikleyin."
        ),
        expected_result=(
            "HTTP 200 durum kodu, ölçülen yanıt süresi (ms), mimari veri akışı "
            "diyagramı ve gerçek istek/yanıt JSON önizlemesi görünür."
        ),
        speaker_cue=(
            "Vurgulanacak nokta: Streamlit içinde model/SQLite yoktur; tüm "
            "hesaplar api_client.py üzerinden FastAPI'ye HTTP isteği ile gider "
            "ve gerçek JSON yanıtı döner."
        ),
    ),
    PresenterSection(
        index=4,
        key="ebrar",
        tab_label="4. Yedek Kontenjan (Ebrar)",
        full_title="Bölüm 4 — Deneysel Yedek Kontenjan",
        presenter="Ebrar Yapıcı",
        data_badge="Deneysel Simülasyon",
        purpose=(
            "No-Show olasılığı %70'in üzerine çıktığında (probability > 0.70) "
            "çakışma kontrollerinden geçen aday için insan onayına tabi deneysel "
            "yedek kontenjan taslağının nasıl üretildiğini göstermek."
        ),
        user_action=(
            "'Yedek Senaryolarını Yükle' ardından 'case-9021-yuksek-bonus' "
            "vakasını seçip 'Yedek Kuralını Değerlendir' butonuna basın."
        ),
        expected_result=(
            "%87.67 > %70 koşulu sağlanır; YEDEK-9051 HASTA_CAKISMASI ile "
            "reddedilir, YEDEK-9050 için 09:00–09:15 aralığında "
            "YEDEK_SIMULASYON taslağı üretilir (otomatik onay yok)."
        ),
        speaker_cue=(
            "Vurgulanacak nokta: Boş slota değil mevcut saatle aynı aralığa "
            "önerilen deneysel yedek taslağıdır; simulation_only=true, "
            "requires_human_approval=true, automatically_approved=false."
        ),
    ),
    PresenterSection(
        index=5,
        key="bedirhan",
        tab_label="5. Performans (Bedirhan)",
        full_title="Bölüm 5 — Model Performansı",
        presenter="Bedirhan Çetin",
        data_badge="Tarihsel Kilitli Rapor",
        purpose=(
            "Kilitli test kümesindeki (n=814) Accuracy (%77.15), F1-Score "
            "(%40.76), Confusion Matrix ve eşikten bağımsız olasılık metriklerini "
            "model sürümü karşılaştırmasıyla birlikte sunmak."
        ),
        user_action=(
            "'Performans Raporunu Getir' butonuna basarak kilitli değerlendirme "
            "grafiklerini, eşik ayrımını ve sürüm uyarısını gösterin."
        ),
        expected_result=(
            "Accuracy %77.15 ve F1 %40.76 grafiği, [[564, 111], [75, 64]] "
            "matrisi, 0.19 eşik uyarısı ve rapor/API sürüm farkı görünür."
        ),
        speaker_cue=(
            "Vurgulanacak nokta: Accuracy/F1/Precision/Recall 0.19 eşiğinde; "
            "ROC-AUC (0.7009), AP (0.3385) ve Brier (0.1315) eşikten bağımsızdır. "
            "0.19 operasyonel veya klinik karar eşiği değildir."
        ),
    ),
)

DEMO_API_ENDPOINTS: tuple[tuple[str, str, str], ...] = (
    ("GET", "/health", "Canlılık, model/DB durumu, sistem ve veri zamanı"),
    ("GET", "/api/v1/model/info", "Model sürümü, 14 özellik ve demo risk bantları"),
    (
        "GET",
        "/api/v1/doctors/{id}/schedule",
        "Sentetik SQLite doktor takvimi ve slotlar",
    ),
    (
        "GET",
        "/api/v1/appointments/{id}/risk",
        "24 saat kuralıyla bilinen veya null risk",
    ),
    ("GET", "/api/v1/demo/cases", "Seçilebilir 5 bağımsız sentetik demo vakası"),
    (
        "GET",
        "/api/v1/demo/cases/{case_id}",
        "Seçili vaka tahmini + %70 yedek kontenjan değerlendirmesi",
    ),
    ("GET", "/api/v1/demo/e2e", "Klasik bağımsız E2E demo (#9001) ve A/B öneri"),
    (
        "GET",
        "/api/v1/demo/model-performance",
        "Kilitli değerlendirme raporlarından Accuracy/F1 ve sürüm uyumu",
    ),
    ("POST", "/api/v1/simulations/compare", "Bağımsız A/B/C Monte Carlo simülasyonu"),
)
