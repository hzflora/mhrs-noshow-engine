"""Teslim taramasının veri modülünü dışlamadığı ve sır içeriği yazmadığı testi."""

import importlib.util
import json
import subprocess
from pathlib import Path

from contract_support import ROOT

specification = importlib.util.spec_from_file_location(
    "release_audit", ROOT / "scripts/release_audit.py"
)
assert specification is not None and specification.loader is not None
release_audit = importlib.util.module_from_spec(specification)
specification.loader.exec_module(release_audit)


def test_source_data_module_allowed_but_artifacts_blocked(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    source = tmp_path / "src/mhrs_noshow/data/repository.py"
    source.parent.mkdir(parents=True)
    source.write_text('"""Kod modülü."""', encoding="utf-8")
    model = tmp_path / "models/accidental.joblib"
    model.parent.mkdir()
    model.write_bytes(b"not-a-real-model")
    result = release_audit.audit(tmp_path)
    assert {entry["path"] for entry in result["violations"]} == {
        "models/accidental.joblib"
    }


def test_secret_scan_reports_only_location(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    token = "ghp_" + "A" * 36
    (tmp_path / "accidental.txt").write_text(token, encoding="utf-8")
    result = release_audit.audit(tmp_path)
    assert result["violations"][0]["path"] == "accidental.txt"
    assert token not in json.dumps(result)


def test_git_ignore_rules_cover_generated_files(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / ".gitignore").write_bytes((ROOT / ".gitignore").read_bytes())
    result = release_audit.audit(tmp_path)
    assert all(result["ignore_probes"].values())
