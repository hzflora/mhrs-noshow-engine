"""Dış ağa ve referans depoya ihtiyaç duymayan küçük test verisi."""

import sqlite3
from pathlib import Path

import pytest


@pytest.fixture
def database(tmp_path: Path) -> Path:
    """Kaynak görünümün sınır davranışını taklit eden bağımsız test fixture'ı."""
    path = tmp_path / "test.db"
    with sqlite3.connect(path) as connection:
        connection.executescript("""
            PRAGMA user_version = 102;
            CREATE TABLE veri_bilgisi (veri_ani TEXT);
            INSERT INTO veri_bilgisi VALUES ('2026-11-06 09:00:00');
            CREATE TABLE randevular (
                randevu_id INTEGER PRIMARY KEY, hasta_id INTEGER,
                randevu_zamani TEXT, olusturma_zamani TEXT, durum TEXT,
                cifte_randevu INTEGER, mesafe_km REAL
            );
            CREATE VIEW v_noshow_ozellikleri AS
            SELECT r.randevu_id, r.hasta_id, 1 AS brans_id, 1 AS hastane_id,
                35 AS yas, 'K' AS cinsiyet, 0 AS kronik_var, 10 AS bekleme_gun,
                1 AS haftanin_gunu, 10 AS saat, 'YAGMURLU' AS hava,
                0 AS tatil_yakin, r.mesafe_km, 1 AS hatirlatma_gonderildi,
                'NORMAL' AS kaynak,
                (SELECT COUNT(*) FROM randevular p WHERE p.hasta_id=r.hasta_id
                 AND p.randevu_zamani <= datetime(r.randevu_zamani, '-24 hours')
                 AND p.durum IN ('GELDI','GELMEDI')) AS onceki_randevu_sayisi,
                (SELECT COUNT(*) FROM randevular p WHERE p.hasta_id=r.hasta_id
                 AND p.randevu_zamani <= datetime(r.randevu_zamani, '-24 hours')
                 AND p.durum='GELMEDI') AS onceki_gelmeme_sayisi,
                (SELECT COUNT(*) FROM randevular p WHERE p.hasta_id=r.hasta_id
                 AND p.randevu_zamani <= datetime(r.randevu_zamani, '-24 hours')
                 AND p.durum='IPTAL') AS onceki_iptal_sayisi,
                CASE r.durum WHEN 'GELDI' THEN 0 WHEN 'GELMEDI' THEN 1 END
                    AS hedef_gelmedi
            FROM randevular r WHERE r.durum <> 'IPTAL';
        """)
        # Gün başına 3 kayıt, her iki sınıf her dönemde mevcut.
        import datetime as dt

        start = dt.datetime(2026, 8, 1, 10)
        rows = []
        for index in range(120):
            appointment = start + dt.timedelta(days=index // 3, hours=index % 3)
            rows.append(
                (
                    index + 1,
                    index % 7 + 1,
                    str(appointment),
                    str(appointment - dt.timedelta(days=10)),
                    "GELMEDI" if index % 3 == 0 else "GELDI",
                    0,
                    None if index % 13 == 0 else float(index % 20),
                )
            )
        rows.extend(
            [
                (
                    201,
                    1,
                    "2026-11-06 14:00:00",
                    "2026-10-30 10:00:00",
                    "BEKLIYOR",
                    0,
                    4.0,
                ),
                (
                    202,
                    1,
                    "2026-11-10 14:00:00",
                    "2026-10-30 10:00:00",
                    "BEKLIYOR",
                    0,
                    4.0,
                ),
                (203, 1, "2026-09-15 10:00:00", "2026-09-01 10:00:00", "IPTAL", 0, 4.0),
                (
                    204,
                    2,
                    "2026-09-16 10:00:00",
                    "2026-09-01 10:00:00",
                    "GELMEDI",
                    1,
                    4.0,
                ),
                (205, 2, "2026-09-17 10:00:00", "2026-09-17 09:00:00", "GELDI", 0, 4.0),
            ]
        )
        connection.executemany("INSERT INTO randevular VALUES (?,?,?,?,?,?,?)", rows)
    return path
