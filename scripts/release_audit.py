"""Git adaylarını salt okunur incele; dosya içeriği veya sırları rapora yazma."""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def candidate_files(root: Path = ROOT) -> list[str]:
    result = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        cwd=root,
        check=True,
        capture_output=True,
    )
    return sorted(set(result.stdout.decode("utf-8").rstrip("\0").split("\0")) - {""})


def audit(root: Path = ROOT) -> dict:
    patterns = [
        rb"gh[pousr]_[A-Za-z0-9]{30,}",
        rb"github_pat_[A-Za-z0-9_]{60,}",
        rb"AKIA[A-Z0-9]{16}",
        rb"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    ]
    blocked = {
        ".venv",
        "venv",
        "data",
        "models",
        "external",
        "tmp",
        ".aws",
        ".codex",
        ".agents",
        ".idea",
        ".vscode",
        "__pycache__",
        ".pytest_cache",
        ".ruff_cache",
    }
    violations, candidates = [], []
    for relative in candidate_files(root):
        path = root / relative
        if not path.is_file():
            violations.append(
                {"path": relative, "reason": "Dosya yok veya düzenli dosya değil."}
            )
            continue
        if (
            path.resolve() != root.resolve()
            and root.resolve() not in path.resolve().parents
        ):
            violations.append(
                {"path": relative, "reason": "Çalışma alanı dışı bağlantı."}
            )
            continue
        parts = path.relative_to(root).parts
        if (
            parts[0] in blocked
            or {"__pycache__", ".pytest_cache", ".ruff_cache"}.intersection(parts)
            or path.name.startswith(".env")
            and path.name != ".env.example"
            or path.suffix.lower()
            in {".db", ".sqlite", ".sqlite3", ".joblib", ".pem", ".key", ".pfx", ".p12"}
        ):
            violations.append(
                {"path": relative, "reason": "Teslim dışında kalması gereken dosya."}
            )
        size = path.stat().st_size
        if size > 5 * 1024 * 1024:
            violations.append(
                {
                    "path": relative,
                    "reason": "5 MiB üzerinde dosya; teslim öncesi inceleme gerekli.",
                }
            )
        data = path.read_bytes()
        if any(re.search(pattern, data) for pattern in patterns):
            violations.append(
                {
                    "path": relative,
                    "reason": "Olası token/özel anahtar deseni; içerik raporlanmadı.",
                }
            )
        candidates.append(
            {
                "path": relative,
                "bytes": size,
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        )
    probes = [
        ".venv/Scripts/python.exe",
        "data/mhrs.db",
        "models/noshow.joblib",
        "external/mhrs-veri/README.md",
        "tmp/release/example.txt",
        ".env",
        ".aws/credentials",
        ".codex/config.toml",
        "secret.key",
    ]
    ignored = {}
    for path in probes:
        result = subprocess.run(
            ["git", "check-ignore", "--no-index", "-q", path], cwd=root
        )
        ignored[path] = result.returncode == 0
    return {
        "candidate_count": len(candidates),
        "total_bytes": sum(item["bytes"] for item in candidates),
        "violations": violations,
        "ignore_probes": ignored,
        "candidates": candidates,
        "secret_scan_scope": (
            "Yüksek güvenli token/özel anahtar desenleri; "
            "kapsamlı sır denetimi garantisi değildir."
        ),
        "staged_or_committed_by_script": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, default=Path("reports/teslim/github-hazirlik.json")
    )
    args = parser.parse_args()
    result = audit()
    # Rapor kendi önceki hash'ini içeren döngüsel envantere dahil edilmez.
    output = args.output.resolve()
    result["candidates"] = [
        entry
        for entry in result["candidates"]
        if (ROOT / entry["path"]).resolve() != output
    ]
    result["candidate_count"] = len(result["candidates"])
    result["total_bytes"] = sum(entry["bytes"] for entry in result["candidates"])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"Git adayları: {result['candidate_count']}; "
        f"bulgu: {len(result['violations'])}."
    )
    if result["violations"] or not all(result["ignore_probes"].values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
