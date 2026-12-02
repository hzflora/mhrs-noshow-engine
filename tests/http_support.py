"""TestClient/mocking kullanmadan kendi yerel Uvicorn süreçlerini yönet."""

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

from contract_support import ROOT, Contract


class LocalServer:
    def __init__(
        self, directory: Path, database: Path, model: Path, demo: bool = False
    ) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        self.directory, self.database, self.model = directory, database, model
        self.demo = demo
        self.contract = Contract(demo)
        self.records: list[dict[str, Any]] = []

    def __enter__(self) -> "LocalServer":
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        self.base = f"http://127.0.0.1:{port}"
        environment = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith("MHRS_") and key != "PYTHONPATH"
        }
        environment.update(
            MHRS_DATABASE_PATH=str(self.database),
            MHRS_MODEL_PATH=str(self.model),
            MHRS_RISK_CONFIG_PATH=str(ROOT / "config/risk.toml"),
            MHRS_POLICY_PATH=str(ROOT / "config/scheduling.toml"),
            PYTHONIOENCODING="utf-8",
        )
        factory = (
            "mhrs_noshow.demo.app:create_demo_app"
            if self.demo
            else "mhrs_noshow.api.app:create_app"
        )
        self.log = (self.directory / "uvicorn.log").open("w", encoding="utf-8")
        self.process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                factory,
                "--factory",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--workers",
                "1",
                "--no-access-log",
            ],
            cwd=ROOT,
            env=environment,
            stdout=self.log,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        deadline = time.monotonic() + 40
        try:
            while True:
                if self.process.poll() is not None:
                    raise RuntimeError(f"Yerel Uvicorn başlatılamadı: {self.directory}")
                try:
                    self.call("GET", "/health")
                    break
                except (URLError, TimeoutError):
                    if time.monotonic() >= deadline:
                        raise RuntimeError(
                            "Yerel HTTP başlangıç zaman aşımı."
                        ) from None
                    time.sleep(0.1)
        except BaseException:
            self.__exit__(None, None, None)
            raise
        return self

    def call(
        self,
        method: str,
        path: str,
        body: dict | None = None,
        *,
        status: int = 200,
        schema_path: str | None = None,
    ) -> dict:
        request = Request(
            self.base + path,
            method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type": "application/json"},
        )
        try:
            response = urlopen(request, timeout=20)
        except HTTPError as error:
            response = error
        with response:
            value = json.loads(response.read().decode("utf-8"))
            actual = response.status
        self.records.append(
            {
                "method": method,
                "path": path,
                "status": actual,
                "request": body,
                "response": value,
            }
        )
        assert actual == status, self.records[-1]
        operation = schema_path or path.split("?", 1)[0]
        self.contract.response(operation, method, actual, value)
        if body is not None and actual == 200:
            self.contract.request(operation, body)
        return value

    def __exit__(self, *_: object) -> None:
        self.process.terminate()
        try:
            self.process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=5)
        self.log.close()
