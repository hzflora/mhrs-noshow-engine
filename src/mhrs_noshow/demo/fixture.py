"""Kohortlardan kayıt almayan, sabit ve bağımsız SQLite demo girdileri."""

import sqlite3
from contextlib import closing
from datetime import date, datetime
from pathlib import Path

FIXTURE_ID = "independent-e2e-v1"
SNAPSHOT = datetime(2030, 1, 6, 9)
DAY = date(2030, 1, 7)
DOCTOR_ID = 901
APPOINTMENT_ID = 9001
PATIENT_ID = 9001


def create_fixture(path: Path) -> None:
    """Yalnız yeni dosya oluştur; kaynak DB veya var olan dosyayı asla ezme."""
    with path.open("xb"):
        pass
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.executescript(
            Path(__file__).with_name("schema_v102.sql").read_text(encoding="utf-8")
        )
        connection.execute(
            "INSERT INTO veri_bilgisi VALUES (1, ?, 42)",
            (SNAPSHOT.isoformat(sep=" "),),
        )
        connection.execute(
            "INSERT INTO branslar VALUES (1, 'Demo Dahiliye', 15, 18, NULL, NULL)"
        )
        connection.execute(
            "INSERT INTO hastaneler VALUES "
            "(901, 'Bağımsız Demo Hastanesi', 'DEVLET', 'Ankara', 'Demo', 39.9, 32.8)"
        )
        connection.executemany(
            "INSERT INTO doktorlar VALUES (?, 'Sentetik', 'Demo', "
            "'Uzm. Dr.', 1, 901, 1)",
            [(901,), (902,)],
        )
        connection.executemany(
            "INSERT INTO hastalar VALUES (?, 'Sentetik', 'Demo', ?, ?, NULL, "
            "'Ankara', 'Demo', 39.9, 32.8, ?, 'WEB', '2029-01-01')",
            [
                (9001, "E", "1994-06-10", None),
                (9002, "K", "1975-02-12", "Diyabet"),
                (9003, "E", "2000-03-20", None),
                (9004, "K", "1985-04-15", None),
            ],
        )
        connection.executemany(
            "INSERT INTO doktor_takvimi VALUES "
            "(?, ?, '08:00', '16:00', '12:00', '13:00', 15, 28, 1)",
            [
                (doctor, day)
                for doctor in (901, 902)
                for day in ("2030-01-03", "2030-01-04", DAY.isoformat())
            ],
        )
        # Geçmiş olaylar da elle tanımlanmış bağımsız fixture'dır; kohort okunmaz.
        rows = [
            (8801, 9001, 901, "2030-01-03 08:00:00", "GELDI", None, None),
            (8802, 9001, 901, "2030-01-04 08:00:00", "GELMEDI", None, None),
            (
                8803,
                9001,
                901,
                "2030-01-04 08:15:00",
                "IPTAL",
                "2030-01-02 10:00:00",
                "WEB",
            ),
            (9001, 9001, 901, "2030-01-07 09:00:00", "BEKLIYOR", None, None),
            (9002, 9002, 901, "2030-01-07 08:15:00", "BEKLIYOR", None, None),
            (9003, 9003, 901, "2030-01-07 08:45:00", "BEKLIYOR", None, None),
            (
                9004,
                9004,
                901,
                "2030-01-07 08:30:00",
                "IPTAL",
                "2030-01-05 10:00:00",
                "WEB",
            ),
            (9005, 9001, 902, "2030-01-07 09:15:00", "BEKLIYOR", None, None),
        ]
        connection.executemany(
            "INSERT INTO randevular (randevu_id, hasta_id, doktor_id, brans_id, "
            "hastane_id, olusturma_zamani, randevu_zamani, durum, iptal_zamani, "
            "iptal_kanali, kaynak, mesafe_km) "
            "VALUES (?, ?, ?, 1, 901, '2029-12-20 10:00:00', ?, ?, ?, ?, "
            "'NORMAL', 7.5)",
            rows,
        )
        if connection.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise ValueError("Demo SQLite bütünlük kontrolü başarısız.")
        if connection.execute("PRAGMA foreign_key_check").fetchall():
            raise ValueError("Demo SQLite yabancı anahtar kontrolü başarısız.")
        if connection.execute("PRAGMA user_version").fetchone() != (102,):
            raise ValueError("Demo şeması v1.2 olmalı.")
