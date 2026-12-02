"""Gerçek v1.2 şemasından sonuç etiketlerini planlayıcıya taşımadan okuma."""

import sqlite3
from dataclasses import replace
from datetime import date, datetime, time, timedelta
from pathlib import Path

from mhrs_noshow.data.repository import connect, snapshot_time
from mhrs_noshow.prediction.service import PredictionService
from mhrs_noshow.scheduling.domain import (
    Booking,
    DayState,
    DoctorDay,
    Patient,
    Risk,
    Window,
)


def default_day(database: Path) -> tuple[int, date]:
    """Veri anından sonraki ilk oluşturulmuş, iptal edilmemiş günü seç."""
    with connect(database) as connection:
        result = connection.execute("""
            SELECT r.doktor_id, date(r.randevu_zamani)
            FROM randevular r JOIN doktorlar d USING(doktor_id), veri_bilgisi v
            WHERE r.randevu_zamani > v.veri_ani
              AND r.olusturma_zamani <= v.veri_ani AND d.aktif=1
              AND (r.iptal_zamani IS NULL OR r.iptal_zamani > v.veri_ani)
            ORDER BY r.randevu_zamani, r.randevu_id LIMIT 1
        """).fetchone()
    if result is None:
        raise ValueError("İleri tarihli uygun örnek doktor günü yok.")
    return int(result[0]), date.fromisoformat(result[1])


def load_day(database: Path, doctor_id: int, day: date) -> DayState:
    """Karar anı veri_ani; tarihsel replay veya gelecekteki veri anı uydurulmaz."""
    with connect(database) as connection:
        connection.row_factory = sqlite3.Row
        as_of = snapshot_time(connection).to_pydatetime()
        row = connection.execute(
            """
            SELECT dt.*, d.brans_id, d.hastane_id, d.aktif,
                   b.yas_min, b.yas_max, b.cinsiyet_kisiti
            FROM doktor_takvimi dt JOIN doktorlar d USING(doktor_id)
            JOIN branslar b USING(brans_id)
            WHERE dt.doktor_id=? AND dt.tarih=?
        """,
            (doctor_id, day.isoformat()),
        ).fetchone()
        if row is None:
            raise ValueError("İstenen doktor-gün için takvim kaydı yok.")
        at = lambda text: datetime.combine(day, time.fromisoformat(text))  # noqa: E731
        holiday = connection.execute(
            "SELECT tur FROM tatiller WHERE tarih=?", (day.isoformat(),)
        ).fetchone()
        closure = (
            "Resmî tatil/bayram"
            if holiday and holiday[0] in ("RESMI", "BAYRAM")
            else None
        )
        end = at(row["bitis_saat"])
        if holiday and holiday[0] == "ARIFE":
            end = min(end, datetime.combine(day, time(13)))
        pauses = ()
        if row["ogle_baslangic"] is not None:
            pause = Window(at(row["ogle_baslangic"]), at(row["ogle_bitis"]))
            if pause.start < end:
                pauses = (Window(pause.start, min(pause.end, end)),)
        calendar = DoctorDay(
            doctor_id,
            row["brans_id"],
            row["hastane_id"],
            Window(at(row["baslangic_saat"]), end),
            pauses,
            row["slot_dk"],
            row["toplam_slot"],
            bool(row["calisiyor"]),
            bool(row["aktif"]),
            row["yas_min"],
            row["yas_max"],
            row["cinsiyet_kisiti"],
            closure,
        )
        # Tüm doktorların aynı gündeki kayıtları, hasta çakışması kontrolü içindir.
        # GELDI/GELMEDI ve hedef sütunu SELECT edilmez.
        rows = connection.execute(
            """
            SELECT r.randevu_id, r.hasta_id, r.doktor_id, r.randevu_zamani,
                   r.olusturma_zamani, r.cifte_randevu, dt.slot_dk,
                   CASE WHEN r.iptal_zamani <= ? THEN 1 ELSE 0 END AS iptal
            FROM randevular r LEFT JOIN doktor_takvimi dt
              ON dt.doktor_id=r.doktor_id AND dt.tarih=date(r.randevu_zamani)
            WHERE r.randevu_zamani >= ? AND r.randevu_zamani < ?
              AND r.olusturma_zamani <= ?
            ORDER BY r.randevu_zamani, r.randevu_id
        """,
            (
                str(as_of),
                day.isoformat(),
                (day + timedelta(days=1)).isoformat(),
                str(as_of),
            ),
        ).fetchall()
    bookings = []
    for record in rows:
        if record["slot_dk"] is None:
            raise ValueError(
                "Randevu süresi için doktor-gün slot_dk yok; varsayılmadı."
            )
        start = datetime.fromisoformat(record["randevu_zamani"])
        bookings.append(
            Booking(
                str(record["randevu_id"]),
                str(record["hasta_id"]),
                record["doktor_id"],
                Window(start, start + timedelta(minutes=record["slot_dk"])),
                datetime.fromisoformat(record["olusturma_zamani"]),
                bool(record["iptal"]),
                bool(record["cifte_randevu"]),
                origin="veritabani",
            )
        )
    return DayState(calendar, tuple(bookings), as_of)


def load_patient(database: Path, patient_id: str) -> Patient:
    """Kimlik sadece takvim uygunluğu içindir; model özelliği değildir."""
    with connect(database) as connection:
        row = connection.execute(
            "SELECT dogum_tarihi,cinsiyet,kayit_tarihi FROM hastalar WHERE hasta_id=?",
            (patient_id,),
        ).fetchone()
    if row is None:
        raise ValueError("Hasta bulunamadı.")
    return Patient(
        patient_id, date.fromisoformat(row[0]), row[1], date.fromisoformat(row[2])
    )


class ModelRiskProvider:
    """Mevcut servisi bir kez yükle; erken veya geçersiz tahminler bilinmiyor."""

    def __init__(self, database: Path, model_path: Path) -> None:
        self.service = PredictionService(database, model_path)

    def enrich(self, state: DayState) -> DayState:
        """Yalnız seçili doktorun gelecekteki aktif kayıtlarını skorla."""
        enriched = []
        for booking in state.bookings:
            risk = Risk(reason="Bu doktorun gelecekteki aktif normal kaydı değil.")
            if (
                booking.doctor_id == state.calendar.doctor_id
                and not booking.cancelled
                and not booking.extra
                and booking.window.start > state.as_of
            ):
                try:
                    result = self.service.predict(int(booking.booking_id))
                    risk = Risk(
                        result["probability"],
                        "model",
                        booking.window.start - timedelta(hours=24),
                        booking.window.start,
                        result["model_version"],
                        "PredictionService; erken/frozen tahmin kullanılmadı.",
                    )
                except ValueError as error:
                    risk = Risk(reason=str(error))
            enriched.append(replace(booking, risk=risk))
        return replace(state, bookings=tuple(enriched))
