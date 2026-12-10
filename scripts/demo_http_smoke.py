"""Yerel Uvicorn üzerinden opt-in demo ve eski sözleşmelerin gerçek HTTP kanıtı."""

import argparse
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("reports/e2e"))
    parser.add_argument("--demo-json", type=Path, default=Path("reports/e2e/demo.json"))
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    log_path = root / "tmp/e2e/uvicorn.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    base_url = f"http://127.0.0.1:{port}"
    records: list[dict[str, Any]] = []

    def request(path: str, body: dict | None = None) -> tuple[int, Any]:
        data = json.dumps(body).encode() if body is not None else None
        call = Request(
            base_url + path,
            data=data,
            headers={"Content-Type": "application/json"} if data else {},
        )
        try:
            response = urlopen(call, timeout=20)
        except HTTPError as error:
            response = error
        with response:
            text = response.read().decode("utf-8")
            value = (
                json.loads(text)
                if "json" in response.headers.get("Content-Type", "")
                else text
            )
            status = response.status
        # Büyük Swagger JS/CSS dosyaları kanıt dosyasına tekrar gömülmez.
        records.append(
            {
                "path": path,
                "status": status,
                "response": value
                if isinstance(value, dict)
                else {"characters": len(value)},
            }
        )
        return status, value

    with log_path.open("w", encoding="utf-8") as log:
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "mhrs_noshow.demo.app:create_demo_app",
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
            stdout=log,
            stderr=subprocess.STDOUT,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        try:
            deadline = time.monotonic() + 40
            while True:
                if process.poll() is not None:
                    raise RuntimeError(
                        "Uvicorn açılmadı; tmp/e2e/uvicorn.log incelenmeli."
                    )
                try:
                    if request("/health")[0] == 200:
                        break
                except (URLError, TimeoutError):
                    pass
                if time.monotonic() > deadline:
                    raise RuntimeError("Yerel sunucu başlangıç zaman aşımı.")
                time.sleep(0.2)
            status, demo = request("/api/v1/demo/e2e")
            assert status == 200 and demo["demo_only"]
            assert request("/api/v1/demo/e2e") == (status, demo)
            artifact = json.loads((root / args.demo_json).read_text(encoding="utf-8"))
            assert demo == artifact
            unknown = demo["reference_unknown_risk"]
            status, risk = request(
                f"/api/v1/appointments/{unknown['appointment_id']}/risk"
            )
            assert status == 200 and risk == unknown and risk["probability"] is None
            assert request("/api/v1/model/info")[0] == 200
            calendar = demo["reference_calendar"]
            doctor, day = calendar["doctor_id"], calendar["date"]
            assert request(f"/api/v1/doctors/{doctor}/schedule?date={day}") == (
                200,
                calendar,
            )
            examples = root / "integration/examples"
            body = json.loads(
                (examples / "recommendation.request.json").read_text(encoding="utf-8")
            )
            assert request("/api/v1/scheduling/recommendations", body)[0] == 200
            simulation = json.loads(
                (examples / "simulation.request.json").read_text(encoding="utf-8")
            )
            assert request("/api/v1/simulations/compare", simulation) == (
                200,
                demo["independent_abc_simulation"],
            )
            assert (
                request(f"/api/v1/doctors/{doctor}/schedule?date=2026-01-01")[0] == 400
            )
            assert request("/api/v1/appointments/2147483647/risk")[0] == 404
            assert (
                request(
                    "/api/v1/scheduling/recommendations",
                    {**body, "decision_time": "2030-01-01T09:00:00+03:00"},
                )[0]
                == 409
            )
            assert request("/api/v1/appointments/-1/risk")[0] == 422
            assert (
                request(
                    "/api/v1/simulations/compare", {"scenario_id": "real-database"}
                )[0]
                == 422
            )
            assert len(request("/openapi.json")[1]["paths"]) == 11
            status, docs = request("/docs")
            assert status == 200 and "https://" not in docs and "http://" not in docs
            for name in ("swagger-ui-bundle.js", "swagger-ui.css", "favicon.svg"):
                assert request(f"/demo-assets/{name}")[0] == 200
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
        "uvicorn_stopped": process.poll() is not None,
        "cli_http_identical": True,
        "cached_repeat_identical": True,
        "observations": records,
    }
    (args.output / "http_smoke.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    for record in records:
        if record["status"] >= 400:
            (examples / f"error-{record['status']}.response.json").write_text(
                json.dumps(record["response"], ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
    print(f"Gerçek HTTP: {len(records)} istek geçti; kendi Uvicorn süreci kapatıldı.")


if __name__ == "__main__":
    main()
