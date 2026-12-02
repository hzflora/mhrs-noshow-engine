"""Salt okunur SQLite erişimi; kaynak görünümü bağımsız sorguyla denetle."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pandas as pd

from mhrs_noshow.features.schema import EXCLUDED_FEATURES, FEATURES

SCHEMA_VERSION = 102
SOURCE_SHA = "c75fd386030f21a8b5e9efaa863e88177b78c426"
QUERY = """
SELECT v.*, r.randevu_zamani, r.olusturma_zamani, r.durum, r.cifte_randevu
FROM v_noshow_ozellikleri v
JOIN randevular r ON r.randevu_id = v.randevu_id
ORDER BY r.randevu_zamani, r.randevu_id
"""
COUNTERS = (
    "onceki_randevu_sayisi",
    "onceki_gelmeme_sayisi",
    "onceki_iptal_sayisi",
)


@contextmanager
def connect(database: Path) -> Iterator[sqlite3.Connection]:
    """Olmayan dosyayı yaratma; bilinmeyen şemayı kabul etme."""
    database = database.resolve(strict=True)
    connection = sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version != SCHEMA_VERSION:
            raise ValueError(f"Şema sürümü {version}; beklenen {SCHEMA_VERSION}")
        yield connection
    finally:
        connection.close()


def snapshot_time(connection: sqlite3.Connection) -> pd.Timestamp:
    """Duvar saati yerine verinin simülasyon anını kullan."""
    rows = connection.execute("SELECT veri_ani FROM veri_bilgisi").fetchall()
    if len(rows) != 1:
        raise ValueError("veri_bilgisi tek veri_ani kaydı içermeli.")
    return pd.Timestamp(rows[0][0])


def audited_frame(
    connection: sqlite3.Connection,
    appointment_id: int | None = None,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Pencere sayaçlarını doğrula, tam 24 saat sınırını modelden çıkar."""
    query, parameters = QUERY, ()
    if appointment_id is not None:
        query = QUERY.replace("ORDER BY", "WHERE r.randevu_id = ? ORDER BY")
        parameters = (appointment_id,)
    frame = pd.read_sql_query(query, connection, params=parameters)
    for column in ("randevu_zamani", "olusturma_zamani"):
        frame[column] = pd.to_datetime(frame[column], errors="raise")
    frame["tahmin_zamani"] = frame["randevu_zamani"] - pd.Timedelta(hours=24)
    if frame["randevu_id"].duplicated().any():
        raise ValueError("Görünüm JOIN sonucu randevu_id tekil değil.")
    audit = {"denetlenen_kayit": len(frame), "sinir_duzeltilen_kayit": 0}
    # <= bağımsız korelasyon sorgusu, görünümün pencere hesabını kontrol eder.
    # < sorgusu, modelin 'tahmin anından önce' sözleşmesini uygular.
    sql = """
        SELECT COALESCE(SUM(durum IN ('GELDI','GELMEDI')), 0),
               COALESCE(SUM(durum = 'GELMEDI'), 0),
               COALESCE(SUM(durum = 'IPTAL'), 0)
        FROM randevular
        WHERE hasta_id = ? AND randevu_zamani {operator} ?
    """
    known_until = snapshot_time(connection).strftime("%Y-%m-%d %H:%M:%S")
    strict_counts = []
    for row in frame.itertuples(index=False):
        values = (row.hasta_id, row.tahmin_zamani.strftime("%Y-%m-%d %H:%M:%S"))
        inclusive = connection.execute(sql.format(operator="<="), values).fetchone()
        actual = tuple(getattr(row, column) for column in COUNTERS)
        if actual != inclusive:
            raise ValueError(f"Geçmiş sayaç denetimi başarısız: {row.randevu_id}")
        strict = connection.execute(
            sql.format(operator="<") + " AND randevu_zamani <= ?",
            (*values, known_until),
        ).fetchone()
        strict_counts.append(strict)
        audit["sinir_duzeltilen_kayit"] += int(strict != inclusive)
    if strict_counts:
        frame[list(COUNTERS)] = strict_counts
    return frame, audit


def training_data(database: Path) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Yalnız uygun, sonuçlanmış normal randevular ve kalite raporu."""
    with connect(database) as connection:
        frame, audit = audited_frame(connection)
        snapshot = snapshot_time(connection)
        statuses = dict(
            connection.execute(
                "SELECT durum, COUNT(*) FROM randevular GROUP BY durum"
            ).fetchall()
        )
    completed = frame["durum"].isin(["GELDI", "GELMEDI"])
    normal = frame["cifte_randevu"].eq(0)
    existed = frame["olusturma_zamani"].le(frame["tahmin_zamani"])
    if (frame.loc[completed, "randevu_zamani"] > snapshot).any():
        raise ValueError("Veri anından sonra sonuçlanmış randevu bulundu.")
    expected = frame["durum"].map({"GELDI": 0, "GELMEDI": 1})
    if not frame["hedef_gelmedi"].equals(expected.astype(float)):
        # SQLite yalnız tamamlanmış satırlarda int dtype döndürebilir.
        if not frame["hedef_gelmedi"].fillna(-1).eq(expected.fillna(-1)).all():
            raise ValueError("hedef_gelmedi durum ile tutarsız.")
    selected = frame.loc[completed & normal & existed].copy()
    if selected.empty:
        raise ValueError("Eğitime uygun GELDI/GELMEDI kaydı yok.")
    selected["hedef_gelmedi"] = selected["hedef_gelmedi"].astype(int)
    report: dict[str, Any] = {
        "sema_surumu": SCHEMA_VERSION,
        "veri_ani": str(snapshot),
        "toplam_randevu": sum(statuses.values()),
        "durum_dagilimi": statuses,
        "gorunum_kayit": len(frame),
        "tamamlanmis_kayit": int(completed.sum()),
        "dislanan_cifte_tamamlanmis": int((completed & ~normal).sum()),
        "dislanan_gec_olusturulan_normal": int((completed & normal & ~existed).sum()),
        "egitim_adayi": len(selected),
        "sinif_dagilimi": {
            str(key): int(value)
            for key, value in selected["hedef_gelmedi"].value_counts().items()
        },
        "eksik_degerler_gorunum": frame.isna().sum().to_dict(),
        "veri_turleri_gorunum": frame.dtypes.astype(str).to_dict(),
        "eksik_degerler_egitim": selected.isna().sum().to_dict(),
        "veri_turleri_egitim": selected.dtypes.astype(str).to_dict(),
        "gecmis_denetimi": audit,
        "model_ozellikleri": list(FEATURES),
        "dislanan_ozellikler": list(EXCLUDED_FEATURES),
    }
    return selected.reset_index(drop=True), report
