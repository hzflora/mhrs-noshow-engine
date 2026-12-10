"""MHRS Modül 3 tek seferlik temiz kurulum veri ve model hazırlığı.

Temiz bir `git clone` ortamında `data/mhrs.db` ve `models/noshow.joblib`
dosyaları bulunmayabilir. Bu script kalıcı Docker volume'u (`/app/runtime`)
içinde şunları otomatik ve tekrarlanabilir biçimde hazırlar:

1. Geçerli `mhrs.db` (`PRAGMA integrity_check=ok`, `user_version=102`,
   `foreign_key_check=[]`) yoksa dahil edilmiş sentetik üretici
   (`integrations/module2/uretici/uret.py` + `schema/kurulum.py`) ile üretir.
2. Geçerli `noshow.joblib` + `module3_manifest.json` yoksa (veya DB hash'i /
   `scikit-learn` sürümü değişmişse) mevcut `scripts/train.py` ile eğitir.
3. Sonraki çalıştırmalarda geçerli artefaktlar varsa yeniden üretimi atlar.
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
import tempfile
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import sklearn

RUNTIME_DIR = Path(os.getenv("MHRS_RUNTIME_DIR", "/app/runtime"))
DB_PATH = RUNTIME_DIR / "mhrs.db"
MODEL_PATH = RUNTIME_DIR / "noshow.joblib"
REPORT_PATH = RUNTIME_DIR / "egitim.json"
MANIFEST_PATH = RUNTIME_DIR / "module3_manifest.json"
GENERATOR_ROOT = Path(os.getenv("MHRS_GENERATOR_ROOT", "/app/integrations/module2"))
TRAIN_SCRIPT = Path(os.getenv("MHRS_TRAIN_SCRIPT", "/app/scripts/train.py"))
EXPECTED_SCHEMA_VERSION = 102
SEED = 42
SNAPSHOT_TIME = "2026-11-06 09:00:00"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def is_valid_sqlite(path: Path) -> bool:
    if not path.is_file():
        return False
    try:
        uri = f"file:{path.as_posix()}?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as conn:
            integrity = conn.execute("PRAGMA integrity_check").fetchall()
            user_ver = conn.execute("PRAGMA user_version").fetchone()
            fk_errors = conn.execute("PRAGMA foreign_key_check").fetchall()
            return (
                integrity == [("ok",)]
                and user_ver == (EXPECTED_SCHEMA_VERSION,)
                and not fk_errors
            )
    except sqlite3.Error:
        return False


def load_manifest() -> dict | None:
    if not MANIFEST_PATH.is_file():
        return None
    try:
        return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    except Exception:
        return None


def ensure_database() -> str:
    if is_valid_sqlite(DB_PATH):
        db_hash = sha256_file(DB_PATH)
        print(
            f"[module3-init] Geçerli SQLite veritabanı mevcut ({db_hash}); "
            "yeniden üretim atlandı.",
            flush=True,
        )
        return db_hash

    print(
        "[module3-init] Sentetik SQLite veritabanı üretiliyor (tohum=42, "
        f"veri_ani={SNAPSHOT_TIME})...",
        flush=True,
    )
    csv_dir = Path(tempfile.gettempdir()) / "mhrs-bootstrap-csv"
    if csv_dir.exists():
        shutil.rmtree(csv_dir)
    csv_dir.mkdir(parents=True, exist_ok=True)

    uret_py = GENERATOR_ROOT / "uretici" / "uret.py"
    kurulum_py = GENERATOR_ROOT / "schema" / "kurulum.py"
    if not uret_py.is_file() or not kurulum_py.is_file():
        raise FileNotFoundError(
            f"Veri üretici/şema script'leri bulunamadı: {GENERATOR_ROOT}"
        )

    subprocess.run(
        [
            sys.executable,
            "-B",
            str(uret_py),
            "--hasta",
            "1000",
            "--ay",
            "12",
            "--tohum",
            str(SEED),
            "--veri-ani",
            SNAPSHOT_TIME,
            "--cikti",
            str(csv_dir),
        ],
        check=True,
    )
    tmp_db = RUNTIME_DIR / "mhrs.db.tmp"
    if tmp_db.exists():
        tmp_db.unlink()
    subprocess.run(
        [
            sys.executable,
            "-B",
            str(kurulum_py),
            "--csv",
            str(csv_dir),
            "--db",
            str(tmp_db),
        ],
        check=True,
    )
    if not is_valid_sqlite(tmp_db):
        raise RuntimeError(
            "Üretilen SQLite veritabanı bütünlük/şema testinden geçemedi."
        )
    tmp_db.replace(DB_PATH)
    shutil.rmtree(csv_dir, ignore_errors=True)
    db_hash = sha256_file(DB_PATH)
    print(f"[module3-init] SQLite hazır: {db_hash}", flush=True)
    return db_hash


def main() -> None:
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    db_hash = ensure_database()

    py_ver = platform.python_version()
    sk_ver = sklearn.__version__
    manifest = load_manifest()

    model_valid = (
        MODEL_PATH.is_file()
        and manifest is not None
        and manifest.get("db_sha256") == db_hash
        and manifest.get("scikit_learn_version") == sk_ver
        and manifest.get("model_sha256") == sha256_file(MODEL_PATH)
    )
    if model_valid:
        print(
            "[module3-init] Geçerli No-Show modeli ve manifest bulundu; "
            "yeniden eğitim atlandı.",
            flush=True,
        )
        return

    print(
        "[module3-init] Modül 3 No-Show modeli eğitiliyor (scripts/train.py)...",
        flush=True,
    )
    subprocess.run(
        [
            sys.executable,
            "-B",
            str(TRAIN_SCRIPT),
            "--db",
            str(DB_PATH),
            "--model",
            str(MODEL_PATH),
            "--report",
            str(REPORT_PATH),
        ],
        check=True,
    )
    if not MODEL_PATH.is_file():
        raise RuntimeError("Modül 3 eğitimi sonrası noshow.joblib oluşmadı.")

    model_hash = sha256_file(MODEL_PATH)
    payload = {
        "python_version": py_ver,
        "scikit_learn_version": sk_ver,
        "schema_version": EXPECTED_SCHEMA_VERSION,
        "snapshot_time": SNAPSHOT_TIME,
        "seed": SEED,
        "db_sha256": db_hash,
        "model_sha256": model_hash,
        "trained_at_utc": datetime.now(UTC).isoformat(),
    }
    MANIFEST_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"[module3-init] Eğitim tamamlandı. Model SHA-256: {model_hash}", flush=True)


if __name__ == "__main__":
    main()
