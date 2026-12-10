"""MHRS Modül 2 tek seferlik veritabanı kopyalama ve model eğitim hazırlığı.

- Kaynak Modül 3 SQLite dosyasını (`/source-db/mhrs.db`) salt okunur doğrular.
- `PRAGMA integrity_check` ve `PRAGMA user_version = 102` kontrollerini yapar.
- Kaynak DB'yi `/app/cikti/mhrs.db` konumuna kopyalar ve SHA-256 eşleşmesini doğrular.
- Geçerli model + manifest varsa yeniden eğitim yapmaz; DB hash'i, Modül 2 commit'i
  veya scikit-learn sürümü değişmişse `python -m triyaj.egit` ile modeli eğitir.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import sqlite3
import subprocess
import sys
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import sklearn

SOURCE_DB = Path(os.getenv("MHRS_SOURCE_DB", "/source-db/mhrs.db"))
TARGET_DIR = Path(os.getenv("MHRS_MODULE2_DATA_DIR", "/app/cikti"))
TARGET_DB = TARGET_DIR / "mhrs.db"
MODEL_PATH = TARGET_DIR / "triyaj_model.joblib"
REPORT_PATH = TARGET_DIR / "triyaj_rapor.json"
MANIFEST_PATH = TARGET_DIR / "module2_manifest.json"
MODULE2_COMMIT = os.getenv(
    "MHRS_MODULE2_COMMIT", "8d0241fd79eaa98ee9f5e7cfd4562ae4a8bda6a7"
)
EXPECTED_SCHEMA_VERSION = 102
SEED = 42


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def verify_sqlite_readonly(path: Path) -> None:
    if not path.is_file():
        raise FileNotFoundError(f"Kaynak SQLite bulunamadı: {path}")
    uri = f"file:{path.as_posix()}?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        integrity = conn.execute("PRAGMA integrity_check").fetchone()
        if integrity != ("ok",):
            raise ValueError(f"SQLite integrity_check başarısız: {integrity}")
        user_ver = conn.execute("PRAGMA user_version").fetchone()
        if user_ver != (EXPECTED_SCHEMA_VERSION,):
            raise ValueError(
                f"Beklenen SQLite user_version={EXPECTED_SCHEMA_VERSION}, "
                f"bulunan={user_ver}"
            )


def load_manifest() -> dict | None:
    if not MANIFEST_PATH.is_file():
        return None
    try:
        return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    except Exception:
        return None


def main() -> None:
    TARGET_DIR.mkdir(parents=True, exist_ok=True)

    print(f"[module2-init] Kaynak DB doğrulanıyor: {SOURCE_DB}", flush=True)
    verify_sqlite_readonly(SOURCE_DB)
    source_hash = sha256_file(SOURCE_DB)

    copy_needed = True
    if TARGET_DB.is_file():
        existing_hash = sha256_file(TARGET_DB)
        if existing_hash == source_hash:
            copy_needed = False
            print(
                "[module2-init] Ortak DB kopyası güncel (SHA-256 eşleşti).", flush=True
            )

    if copy_needed:
        tmp_db = TARGET_DIR / "mhrs.db.tmp"
        shutil.copy2(SOURCE_DB, tmp_db)
        tmp_db.replace(TARGET_DB)
        copied_hash = sha256_file(TARGET_DB)
        if copied_hash != source_hash:
            raise RuntimeError("Kopyalanan DB SHA-256 değeri kaynakla eşleşmiyor!")
        verify_sqlite_readonly(TARGET_DB)
        print(f"[module2-init] Ortak DB kopyalandı: {copied_hash}", flush=True)

    manifest = load_manifest()
    py_ver = platform.python_version()
    sk_ver = sklearn.__version__

    model_valid = (
        MODEL_PATH.is_file()
        and REPORT_PATH.is_file()
        and manifest is not None
        and manifest.get("source_db_sha256") == source_hash
        and manifest.get("module2_commit") == MODULE2_COMMIT
        and manifest.get("scikit_learn_version") == sk_ver
        and manifest.get("model_sha256") == sha256_file(MODEL_PATH)
    )

    if model_valid:
        print(
            "[module2-init] Geçerli Modül 2 modeli ve manifest bulundu; "
            "yeniden eğitim atlandı.",
            flush=True,
        )
        return

    print(
        "[module2-init] Modül 2 modeli eğitiliyor (python -m triyaj.egit)...",
        flush=True,
    )
    cmd = [
        sys.executable,
        "-m",
        "triyaj.egit",
        "--db",
        str(TARGET_DB),
        "--cikti",
        str(MODEL_PATH),
        "--rapor",
        str(REPORT_PATH),
    ]
    subprocess.run(cmd, check=True)

    if not MODEL_PATH.is_file() or not REPORT_PATH.is_file():
        raise RuntimeError("Modül 2 eğitimi sonrası model veya rapor dosyası oluşmadı.")

    report_data = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    model_hash = sha256_file(MODEL_PATH)
    manifest_payload = {
        "module2_commit": MODULE2_COMMIT,
        "python_version": py_ver,
        "scikit_learn_version": sk_ver,
        "schema_version": EXPECTED_SCHEMA_VERSION,
        "source_db_sha256": source_hash,
        "copy_db_sha256": sha256_file(TARGET_DB),
        "model_sha256": model_hash,
        "seed": SEED,
        "trained_at_utc": datetime.now(UTC).isoformat(),
        "training_report": report_data,
    }
    MANIFEST_PATH.write_text(
        json.dumps(manifest_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"[module2-init] Eğitim tamamlandı. Model SHA-256: {model_hash}", flush=True)


if __name__ == "__main__":
    main()
