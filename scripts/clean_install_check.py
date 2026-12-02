"""Git teslim adaylarını yeni dizinde sıfırdan kur; mevcut model/DB kullanılmaz."""

import argparse
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path
from shutil import copy2

from release_audit import ROOT, candidate_files


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def table_hashes(path: Path) -> dict[str, str]:
    """SQLite fiziksel başlığından bağımsız salt okunur tablo karşılaştırması."""
    with closing(
        sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    ) as connection:
        names = [
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        ]
        hashes = {}
        for name in names:
            quoted = '"' + name.replace('"', '""') + '"'
            rows = connection.execute(
                "SELECT * FROM " + quoted + " ORDER BY rowid"
            ).fetchall()
            hashes[name] = hashlib.sha256(
                json.dumps(rows, ensure_ascii=False).encode()
            ).hexdigest()
        return hashes


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, default=Path("reports/teslim/temiz-kurulum.json")
    )
    args = parser.parse_args()
    parent = ROOT / "tmp/release"
    parent.mkdir(parents=True, exist_ok=True)
    destination = Path(tempfile.mkdtemp(prefix="clean-", dir=parent))
    files = candidate_files()
    for relative in files:
        source = ROOT / relative
        if not source.is_file():
            continue
        target = destination / relative
        if destination not in target.resolve().parents:
            raise ValueError("Teslim yolu çalışma alanı dışında.")
        target.parent.mkdir(parents=True, exist_ok=True)
        copy2(source, target)
    forbidden = [".venv", "data", "models", "external"]
    if any((destination / name).exists() for name in forbidden):
        raise ValueError("Temiz kurulum girdisinde yerel artifact bulundu.")
    protected = {
        p.relative_to(destination).as_posix(): sha(p)
        for p in (destination / "reports").rglob("*")
        if p.is_file()
    }
    logs = destination / "tmp/release/logs"
    logs.mkdir(parents=True)
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("MHRS_") and key not in {"PYTHONPATH", "VIRTUAL_ENV"}
    }
    environment.update(PYTHONIOENCODING="utf-8", PIP_DISABLE_PIP_VERSION_CHECK="1")
    result = {
        "workspace": str(destination),
        "input_artifacts_absent": forbidden,
        "steps": [],
        "success": False,
    }

    def run(name: str, command: list[str]) -> None:
        start = time.monotonic()
        log = logs / f"{name}.log"
        with log.open("w", encoding="utf-8") as output:
            process = subprocess.run(
                command,
                cwd=destination,
                env=environment,
                stdout=output,
                stderr=subprocess.STDOUT,
                timeout=900,
            )
        result["steps"].append(
            {
                "name": name,
                "command": command,
                "exit_code": process.returncode,
                "seconds": round(time.monotonic() - start, 3),
                "log": str(log),
                "log_sha256": sha(log),
            }
        )
        print(f"{name}: exit={process.returncode}", flush=True)
        if process.returncode:
            raise RuntimeError(f"Temiz kurulum adımı başarısız: {name}; {log}")

    python = (
        destination
        / ".venv"
        / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    )
    executable = str(python)
    try:
        run("venv", [sys.executable, "-m", "venv", str(destination / ".venv")])
        run(
            "locked-install",
            [
                executable,
                "-m",
                "pip",
                "install",
                "--no-cache-dir",
                "-r",
                "requirements-lock.txt",
            ],
        )
        run(
            "project-install",
            [
                executable,
                "-m",
                "pip",
                "install",
                "--no-cache-dir",
                "--no-deps",
                "-e",
                ".",
            ],
        )
        environment_check = """
import importlib.metadata as md,json,platform,sqlite3,sys,site
from pathlib import Path
import mhrs_noshow
locked={}
for line in Path('requirements-lock.txt').read_text().splitlines():
 if line and not line.startswith('#'):
  name,expected=line.split('==')
  locked[name]=expected
installed={name:md.version(name) for name in locked}
assert installed==locked,(installed,locked)
assert Path.cwd() in Path(mhrs_noshow.__file__).resolve().parents
assert not site.ENABLE_USER_SITE
Path('tmp/release/environment.json').write_text(json.dumps({'python':sys.version,'platform':platform.platform(),'sqlite':sqlite3.sqlite_version,'locked_versions_verified':True,'packages':installed,'module_path':mhrs_noshow.__file__},indent=2)+'\\n',encoding='utf-8')
"""
        run("environment", [executable, "-c", environment_check])
        run(
            "bootstrap",
            [
                executable,
                "-X",
                "utf8",
                "scripts/bootstrap.py",
                "--report",
                "tmp/release/bootstrap.json",
            ],
        )
        run(
            "training",
            [
                executable,
                "-X",
                "utf8",
                "scripts/train.py",
                "--report",
                "tmp/release/training.json",
            ],
        )
        run("demo", [executable, "scripts/demo_e2e.py", "--output", "tmp/release/demo"])
        run(
            "api-smoke",
            [executable, "scripts/api_smoke.py", "--output", "tmp/release/api-smoke"],
        )
        run(
            "demo-smoke",
            [
                executable,
                "scripts/demo_http_smoke.py",
                "--output",
                "tmp/release/demo-smoke",
                "--demo-json",
                "tmp/release/demo/demo.json",
            ],
        )
        run("ruff", [executable, "-m", "ruff", "check", "src", "scripts", "tests"])
        run(
            "format",
            [executable, "-m", "ruff", "format", "--check", "src", "scripts", "tests"],
        )
        run(
            "compileall",
            [executable, "-m", "compileall", "-q", "src", "scripts", "tests"],
        )
        run("pip-check", [executable, "-m", "pip", "check"])
        run(
            "pytest",
            [
                executable,
                "-m",
                "pytest",
                "-q",
                "-W",
                "error",
                "--junitxml",
                "tmp/release/pytest.xml",
            ],
        )
        result["environment"] = json.loads(
            (destination / "tmp/release/environment.json").read_text(encoding="utf-8")
        )
        result["source_manifest"] = json.loads(
            (destination / "data/manifest.json").read_text(encoding="utf-8")
        )
        original_manifest = ROOT / "data/manifest.json"
        original_database = ROOT / "data/mhrs.db"
        if original_manifest.exists() and original_database.exists():
            previous = json.loads(original_manifest.read_text(encoding="utf-8"))
            result["csv_hashes_equal"] = (
                previous["csv_sha256"] == result["source_manifest"]["csv_sha256"]
            )
            new_database = destination / "data/mhrs.db"
            old_bytes, new_bytes = (
                original_database.read_bytes(),
                new_database.read_bytes(),
            )
            result["database_comparison"] = {
                "old_sha256": sha(original_database),
                "new_sha256": sha(new_database),
                "old_sqlite_writer": int.from_bytes(old_bytes[96:100], "big"),
                "new_sqlite_writer": int.from_bytes(new_bytes[96:100], "big"),
                "differing_byte_offsets": [
                    i
                    for i, (a, b) in enumerate(zip(old_bytes, new_bytes, strict=False))
                    if a != b
                ],
                "byte_lengths_equal": len(old_bytes) == len(new_bytes),
                "logical_tables_equal": table_hashes(original_database)
                == table_hashes(new_database),
            }
        result["new_model_sha256"] = sha(destination / "models/noshow.joblib")
        result["existing_model_sha256"] = (
            sha(ROOT / "models/noshow.joblib")
            if (ROOT / "models/noshow.joblib").exists()
            else None
        )
        result["model_bytes_equal"] = (
            result["new_model_sha256"] == result["existing_model_sha256"]
        )
        result["demo_prediction"] = json.loads(
            (destination / "tmp/release/demo/demo.json").read_text(encoding="utf-8")
        )["independent_model_flow"]["prediction"]
        result["success"] = True
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        result["error"] = str(error)
    finally:
        result["historical_reports_changed"] = [
            name
            for name, expected in protected.items()
            if not (destination / name).is_file() or sha(destination / name) != expected
        ]
        if result["historical_reports_changed"]:
            result["success"] = False
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    print(f"Temiz kurulum: {result['success']}; {destination}")
    if not result["success"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
