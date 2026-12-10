"""Streamlit arayüzü için saf biçimlendirme ve tablo dönüştürme yardımcıları.

Bu modül Streamlit bağımlılığı içermez; çekirdek test ortamında doğrudan
birim testleriyle doğrulanabilir.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

RISK_LEVEL_DISPLAY: dict[str, str] = {
    "dusuk": "Düşük (dusuk)",
    "orta": "Orta (orta)",
    "yuksek": "Yüksek (yuksek)",
}

SLOT_STATUS_DISPLAY: dict[str, str] = {
    "free": "Boş",
    "occupied": "Dolu",
    "past": "Geçmiş",
}

REJECTION_CODE_DISPLAY: dict[str, str] = {
    "HASTA_CAKISMASI": "Hasta çakışması (aynı hastanın başka randevusu var)",
    "DOLU_SLOT": "Doktor slotu dolu (doktor çakışması)",
    "MOLA_CAKISMASI": "Doktor mola saatiyle çakışıyor",
    "MESAI_DISI": "Doktor çalışma saatleri dışında",
    "GECMIS_ZAMAN": "Geçmiş zaman aralığı",
}

SIMULATION_METRIC_SPECS: list[tuple[str, str, str, float]] = [
    ("kapasite_kullanim_orani", "Kapasite kullanımı", "%", 100.0),
    ("bos_doktor_dk", "Boş hekim süresi", "dk", 1.0),
    ("ortalama_bekleme_dk", "Ortalama hasta beklemesi", "dk", 1.0),
    ("cakisma_sayisi", "Kuyruk / çakışma olayı", "adet", 1.0),
    ("fazla_mesai_dk", "Fazla mesai", "dk", 1.0),
    ("atanamayan_talep", "Atanamayan aday sayısı", "adet", 1.0),
    ("yedek_oneri_sayisi", "Yedek taslağı sayısı", "adet", 1.0),
    ("demo_maliyet", "Soyut demo maliyeti", "puan", 1.0),
]


def parse_iso_datetime(value: str | None) -> datetime | None:
    """ISO-8601 tarih-saat metnini datetime nesnesine çevir."""
    if not value:
        return None
    normalized = value.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(normalized)
    except ValueError:
        return None


def format_datetime_tr(value: str | None) -> str:
    """ISO-8601 zaman damgasını okunaklı biçimde göster."""
    parsed = parse_iso_datetime(value)
    if parsed is None:
        return "Bilinmiyor"
    offset = parsed.strftime("%z")
    offset_text = f" ({offset[:3]}:{offset[3:]})" if len(offset) == 5 else ""
    return f"{parsed.strftime('%Y-%m-%d %H:%M:%S')}{offset_text}"


def format_hhmm(value: str | None) -> str:
    """ISO-8601 zaman damgasından HH:MM saat bilgisini çıkar."""
    parsed = parse_iso_datetime(value)
    if parsed is None:
        return "-"
    return parsed.strftime("%H:%M")


def format_time_window(window: dict[str, Any] | None) -> str:
    """TimeWindow sözlüğünü 'HH:MM – HH:MM' biçiminde göster."""
    if not window:
        return "-"
    return f"{format_hhmm(window.get('start'))} – {format_hhmm(window.get('end'))}"


def compute_appointment_time_from_prediction(
    prediction_time: str | None,
    horizon_hours: int = 24,
) -> str | None:
    """24 saatlik tahmin kesiminden hedef randevu zamanını ISO biçiminde türet."""
    parsed = parse_iso_datetime(prediction_time)
    if parsed is None:
        return None
    return (parsed + timedelta(hours=horizon_hours)).isoformat()


def format_probability_pct(probability: float | None) -> str:
    """Olasılığı yüzdeye çevir; None ise asla %0 gösterme."""
    if probability is None:
        return "Bilinmiyor (null)"
    return f"%{probability * 100:.2f}"


def format_probability_raw(probability: float | None) -> str:
    """Ham olasılığı göster; None ise açıkça null belirt."""
    if probability is None:
        return "null (bilinmiyor)"
    return f"{probability:.8f}"


def format_risk_label(risk_level: str | None) -> str:
    """API risk etiketini yeniden hesaplamadan yalnızca görünüm metnine çevir."""
    if risk_level is None:
        return "Bilinmiyor (null)"
    return RISK_LEVEL_DISPLAY.get(risk_level, str(risk_level))


def format_rejection_code(code: str) -> str:
    """Çakışma/ret kodunu Türkçe açıklamaya çevir."""
    return REJECTION_CODE_DISPLAY.get(code, code)


def extract_simulation_rows(
    metrics: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Simülasyon metrics listesinden 8 temel metriği doğru birimleriyle çıkar."""
    lookup: dict[tuple[str, str], dict[str, Any]] = {}
    for item in metrics:
        strategy = str(item.get("strateji", ""))
        metric_key = str(item.get("metrik", ""))
        lookup[(strategy, metric_key)] = item

    rows: list[dict[str, Any]] = []
    for metric_key, label, unit, scale in SIMULATION_METRIC_SPECS:
        row: dict[str, Any] = {
            "metrik_kodu": metric_key,
            "Metrik": label,
            "Birim": unit,
        }
        for strategy in ("A", "B", "C"):
            entry = lookup.get((strategy, metric_key))
            if entry is None:
                row[strategy] = None
                row[f"{strategy}_se"] = None
                row[f"{strategy}_p05"] = None
                row[f"{strategy}_p95"] = None
            else:
                row[strategy] = float(entry["ortalama"]) * scale
                row[f"{strategy}_se"] = float(entry["mc_standart_hata"]) * scale
                row[f"{strategy}_p05"] = float(entry["gun_p05"]) * scale
                row[f"{strategy}_p95"] = float(entry["gun_p95"]) * scale
        rows.append(row)
    return rows
