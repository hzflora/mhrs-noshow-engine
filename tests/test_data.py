"""Okuma, etiket ve tahmin anındaki geçmiş doğruluğu."""

import sqlite3
from pathlib import Path

import pytest

from mhrs_noshow.data.repository import audited_frame, connect, training_data


def test_training_filters_and_target(database: Path) -> None:
    frame, report = training_data(database)
    assert len(frame) == 120
    assert set(frame["durum"]) == {"GELDI", "GELMEDI"}
    assert frame["hedef_gelmedi"].eq(frame["durum"].eq("GELMEDI").astype(int)).all()
    assert report["toplam_randevu"] == 125
    assert report["dislanan_cifte_tamamlanmis"] == 1
    assert report["dislanan_gec_olusturulan_normal"] == 1
    assert report["eksik_degerler_egitim"]["mesafe_km"] > 0


def test_wrong_schema_and_missing_database(database: Path, tmp_path: Path) -> None:
    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA user_version=101")
    with pytest.raises(ValueError, match="Şema sürümü"):
        with connect(database):
            pass
    missing = tmp_path / "yok.db"
    with pytest.raises(FileNotFoundError):
        with connect(missing):
            pass
    assert not missing.exists()


def test_history_cutoff_and_future_invariance(database: Path) -> None:
    with sqlite3.connect(database) as connection:
        # Tam sınır, sınırdan önce, sınırdan sonra ve gelecekteki sonuç.
        connection.executemany(
            "INSERT INTO randevular VALUES (?,?,?,?,?,?,?)",
            [
                (
                    301,
                    99,
                    "2026-11-04 13:59:59",
                    "2026-10-01 10:00:00",
                    "GELMEDI",
                    0,
                    1,
                ),
                (
                    302,
                    99,
                    "2026-11-05 14:00:00",
                    "2026-10-01 10:00:00",
                    "GELMEDI",
                    0,
                    1,
                ),
                (
                    303,
                    99,
                    "2026-11-05 14:00:01",
                    "2026-10-01 10:00:00",
                    "GELMEDI",
                    0,
                    1,
                ),
                (
                    304,
                    99,
                    "2026-11-06 14:00:00",
                    "2026-10-01 10:00:00",
                    "BEKLIYOR",
                    0,
                    1,
                ),
            ],
        )
        before, audit = audited_frame(connection, 304)
        assert before.iloc[0]["onceki_gelmeme_sayisi"] == 1
        assert audit["sinir_duzeltilen_kayit"] == 1
        connection.execute("UPDATE randevular SET durum='GELDI' WHERE randevu_id=303")
        after, _ = audited_frame(connection, 304)
        assert before["onceki_gelmeme_sayisi"].equals(after["onceki_gelmeme_sayisi"])


def test_corrupt_target_fails(database: Path) -> None:
    with sqlite3.connect(database) as connection:
        sql = connection.execute(
            "SELECT sql FROM sqlite_master WHERE name='v_noshow_ozellikleri'"
        ).fetchone()[0]
        connection.execute("DROP VIEW v_noshow_ozellikleri")
        connection.execute(
            sql.replace("WHEN 'GELMEDI' THEN 1", "WHEN 'GELMEDI' THEN 0")
        )
    with pytest.raises(ValueError, match="hedef_gelmedi"):
        training_data(database)


def test_corrupt_history_fails(database: Path) -> None:
    with sqlite3.connect(database) as connection:
        sql = connection.execute(
            "SELECT sql FROM sqlite_master WHERE name='v_noshow_ozellikleri'"
        ).fetchone()[0]
        connection.execute("DROP VIEW v_noshow_ozellikleri")
        connection.execute(
            sql.replace(") AS onceki_gelmeme_sayisi", ")+100 AS onceki_gelmeme_sayisi")
        )
    with pytest.raises(ValueError, match="sayaç denetimi"):
        training_data(database)


def test_frozen_simulation_ignores_unknown_future_results(database: Path) -> None:
    with sqlite3.connect(database) as connection:
        before, _ = audited_frame(connection, 202)
        connection.execute(
            "INSERT INTO randevular VALUES "
            "(400,1,'2026-11-07 14:00:00','2026-10-01 10:00:00','GELMEDI',0,1)"
        )
        after, _ = audited_frame(connection, 202)
        assert before["onceki_gelmeme_sayisi"].equals(after["onceki_gelmeme_sayisi"])
    with pytest.raises(ValueError, match="Veri anından sonra"):
        training_data(database)
