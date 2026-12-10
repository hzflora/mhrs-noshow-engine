"""Geçici yerel Uvicorn üzerinde gerçek HTTP testi; eski deneyleri yazmaz."""

import argparse
import json
import os
import socket
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from mhrs_noshow.scheduling.repository import default_day


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("reports/api"))
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    doctor, day = default_day(root / "data/mhrs.db")
    with sqlite3.connect(
        f"{(root / 'data/mhrs.db').as_uri()}?mode=ro", uri=True
    ) as connection:
        branch = connection.execute(
            "SELECT brans_id FROM doktorlar WHERE doktor_id=?", (doctor,)
        ).fetchone()[0]
        appointment, patient = connection.execute(
            "SELECT randevu_id,hasta_id FROM randevular WHERE doktor_id=? "
            "AND date(randevu_zamani)=? AND iptal_zamani IS NULL "
            "ORDER BY randevu_zamani LIMIT 1",
            (doctor, day.isoformat()),
        ).fetchone()
        data_time = connection.execute("SELECT veri_ani FROM veri_bilgisi").fetchone()[
            0
        ]
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    log_path = root / "tmp/api/uvicorn-smoke.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    environment = os.environ.copy()
    environment["PYTHONIOENCODING"] = "utf-8"
    observations = []

    def request(path: str, body: dict | None = None) -> tuple[int, object]:
        encoded = json.dumps(body).encode("utf-8") if body is not None else None
        req = Request(
            base + path, data=encoded, headers={"Content-Type": "application/json"}
        )
        try:
            with urlopen(req, timeout=10) as response:
                status, text = response.status, response.read().decode("utf-8")
        except HTTPError as error:
            status, text = error.code, error.read().decode("utf-8")
        try:
            value = json.loads(text)
        except ValueError:
            value = {"html_contains_swagger": "swagger-ui" in text.lower()}
        observations.append(
            {
                "method": "POST" if body is not None else "GET",
                "path": path,
                "request": body,
                "status": status,
                "response": value,
            }
        )
        return status, value

    with log_path.open("w", encoding="utf-8") as log:
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "mhrs_noshow.api.app:create_app",
                "--factory",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--workers",
                "1",
                "--no-access-log",
            ],
            cwd=root,
            env=environment,
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        try:
            deadline = time.monotonic() + 40
            while True:
                if process.poll() is not None:
                    raise RuntimeError(
                        "Uvicorn başlatılamadı; "
                        "tmp/api/uvicorn-smoke.log kaydına bakın."
                    )
                try:
                    status, health = request("/health")
                    if status == 200:
                        break
                except (URLError, TimeoutError):
                    pass
                if time.monotonic() >= deadline:
                    raise RuntimeError("Yerel API başlangıç süresi aşıldı.")
                time.sleep(0.2)
            assert health["model_loaded"] and health["database_ready"], health
            assert request("/api/v1/model/info")[0] == 200
            assert request(f"/api/v1/appointments/{appointment}/risk")[0] == 200
            assert request(f"/api/v1/doctors/{doctor}/schedule?date={day}")[0] == 200
            body = {
                "patient_id": patient,
                "doctor_id": doctor,
                "branch_id": branch,
                "date": day.isoformat(),
                "decision_time": data_time.replace(" ", "T") + "+03:00",
                "limit": 3,
            }
            assert request("/api/v1/scheduling/recommendations", body)[0] == 200
            simulation = {
                "scenario_id": "independent-day-v1",
                "seed": 42,
                "repeats": 10,
            }
            first = request("/api/v1/simulations/compare", simulation)
            second = request("/api/v1/simulations/compare", simulation)
            assert first[0] == 200 and first == second
            assert request("/api/v1/appointments/2147483647/risk")[0] == 404
            assert (
                request(f"/api/v1/doctors/{doctor}/schedule?date=2026-02-30")[0] == 422
            )
            assert (
                request(
                    "/api/v1/scheduling/recommendations",
                    {**body, "decision_time": "2030-01-01T09:00:00+03:00"},
                )[0]
                == 409
            )
            assert (
                request(
                    "/api/v1/simulations/compare", {"scenario_id": "real-database"}
                )[0]
                == 422
            )
            status, schema = request("/openapi.json")
            assert status == 200 and len(schema["paths"]) == 7
            assert request("/docs")[0] == 200
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
    args.output.mkdir(parents=True, exist_ok=True)
    payload = {
        "transport": "real_http_loopback",
        "base_url": base,
        "uvicorn_stopped": process.poll() is not None,
        "scenario_repeat_identical": first == second,
        "observations": observations,
    }
    (args.output / "http_smoke.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (args.output / "openapi.json").write_text(
        json.dumps(schema, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Gerçek HTTP smoke geçti: {len(observations)} istek; Uvicorn kapatıldı.")


if __name__ == "__main__":
    main()
