"""Sabit kaynak ve ayarlarla CSV üret, SQLite kur ve bütünlüğü denetle."""

import argparse
import hashlib
import os
import sqlite3
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

from mhrs_noshow.data.repository import SCHEMA_VERSION, SOURCE_SHA
from mhrs_noshow.training.model import write_json

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = ROOT / "external" / "mhrs-veri"
DATA = ROOT / "data"
SOURCE_URL = "https://github.com/Xaena53/mhrs-veri"


def run(arguments: list[str], cwd: Path = ROOT) -> str:
    """Alt süreç başarısızlığını çıktısıyla birlikte görünür kıl."""
    environment = os.environ.copy()
    environment.update(PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    result = subprocess.run(
        arguments,
        cwd=cwd,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if result.stdout:
        print(result.stdout, end="")
    if result.stderr:
        print(result.stderr, end="", file=sys.stderr)
    if result.returncode:
        raise RuntimeError(f"Komut başarısız ({result.returncode}): {arguments}")
    return result.stdout.strip()


def main() -> None:
    """Kaynak depoyu değiştirmeden tekrar edilebilir veri hazırlığı."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--report", type=Path, default=ROOT / "reports/veri_uretimi.json"
    )
    arguments = parser.parse_args()
    if version("faker") != "40.43.0":
        raise RuntimeError("Deterministik üretim için faker==40.43.0 gerekli.")
    if not REPOSITORY.exists():
        REPOSITORY.parent.mkdir(parents=True, exist_ok=True)
        run(["git", "clone", "--no-checkout", SOURCE_URL, str(REPOSITORY)])
        run(["git", "checkout", "--detach", SOURCE_SHA], cwd=REPOSITORY)
    actual_sha = run(["git", "rev-parse", "HEAD"], cwd=REPOSITORY)
    if actual_sha != SOURCE_SHA:
        raise RuntimeError(
            f"Kaynak commit farklı: {actual_sha}; beklenen {SOURCE_SHA}. "
            "Kaynak güncellemesini inceleyip sözleşmeyi bilinçli güncelleyin."
        )
    if run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=REPOSITORY):
        raise RuntimeError("Referans depo temiz değil; işlem durduruldu.")
    DATA.mkdir(exist_ok=True)
    commands = [
        [
            sys.executable,
            "-B",
            str(REPOSITORY / "uretici/uret.py"),
            "--hasta",
            "1000",
            "--ay",
            "12",
            "--tohum",
            "42",
            "--veri-ani",
            "2026-11-06 09:00:00",
            "--cikti",
            str(DATA / "csv"),
        ],
        [
            sys.executable,
            "-B",
            str(REPOSITORY / "schema/kurulum.py"),
            "--csv",
            str(DATA / "csv"),
            "--db",
            str(DATA / "mhrs.db"),
        ],
    ]
    for command in commands:
        run(command)
    with sqlite3.connect(DATA / "mhrs.db") as connection:
        schema_version = connection.execute("PRAGMA user_version").fetchone()[0]
        integrity = connection.execute("PRAGMA integrity_check").fetchall()
        foreign_keys = connection.execute("PRAGMA foreign_key_check").fetchall()
        if schema_version != SCHEMA_VERSION or integrity != [("ok",)] or foreign_keys:
            raise RuntimeError("SQLite şema/bütünlük denetimi başarısız.")
    run([sys.executable, "-B", "-m", "unittest", "discover", "tests", "-v"], REPOSITORY)
    if run(["git", "status", "--porcelain", "--untracked-files=all"], REPOSITORY):
        raise RuntimeError("Referans depo işlem sonrası temiz değil.")
    manifest = {
        "kaynak_url": SOURCE_URL,
        "kaynak_commit": actual_sha,
        "sema_surumu": schema_version,
        "faker_surumu": version("faker"),
        "python": sys.version,
        "hasta": 1000,
        "ay": 12,
        "tohum": 42,
        "veri_ani": "2026-11-06 09:00:00",
        "butunluk": "ok",
        "csv_sha256": {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted((DATA / "csv").glob("*.csv"))
        },
    }
    write_json(DATA / "manifest.json", manifest)
    write_json(arguments.report, manifest)
    print("Bootstrap tamamlandı: data/mhrs.db ve data/manifest.json")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, sqlite3.Error) as error:
        print(f"HAZIRLIK BAŞARISIZ: {error}", file=sys.stderr)
        sys.exit(1)
