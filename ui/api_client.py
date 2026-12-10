"""MHRS Modül 3 FastAPI servisi için salt okunur HTTP istemcisi.

Bu modül yalnızca standart kütüphane (`urllib`) kullanır; Streamlit veya
ek dış bağımlılık olmadan test edilebilir. Model yüklemez, SQLite'a doğrudan
bağlanmaz ve sahte/sabit veri üretmez.
"""

from __future__ import annotations

import json
import os
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date
from typing import Any

DEFAULT_API_BASE_URL = "http://127.0.0.1:8000"
DEFAULT_TIMEOUT_SECONDS = 10.0
SIMULATION_TIMEOUT_SECONDS = 60.0
_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1", "mhrs-module3-api"}
_NO_PROXY_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def resolve_api_base_url(override: str | None = None) -> str:
    """Ortam değişkeninden veya varsayılandan API temel adresini döndür."""
    raw = (
        override
        if override is not None and override.strip()
        else os.getenv("MHRS_API_BASE_URL", DEFAULT_API_BASE_URL)
    )
    cleaned = raw.strip().rstrip("/")
    return cleaned or DEFAULT_API_BASE_URL


@dataclass(frozen=True)
class ApiResult:
    """Başarılı bir HTTP JSON yanıtını ve ölçülen süresini taşır."""

    status_code: int
    data: dict[str, Any]
    url: str
    elapsed_ms: float | None = None


class ApiClientError(Exception):
    """FastAPI çağrılarında oluşan bağlantı, zaman aşımı veya HTTP hataları."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        error_code: str | None = None,
        details: list[dict[str, Any]] | None = None,
        is_connection_error: bool = False,
        is_timeout: bool = False,
        url: str | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_code = error_code
        self.details = details or []
        self.is_connection_error = is_connection_error
        self.is_timeout = is_timeout
        self.url = url


class MhrsApiClient:
    """MHRS Modül 3 FastAPI uç noktaları için HTTP istemcisi."""

    def __init__(
        self,
        base_url: str | None = None,
        *,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        simulation_timeout: float = SIMULATION_TIMEOUT_SECONDS,
    ) -> None:
        self.base_url = resolve_api_base_url(base_url)
        self.timeout = float(timeout)
        self.simulation_timeout = float(simulation_timeout)

    def _build_url(
        self,
        path: str,
        params: dict[str, Any] | None = None,
    ) -> str:
        normalized_path = path if path.startswith("/") else f"/{path}"
        url = f"{self.base_url}{normalized_path}"
        if params:
            encoded = urllib.parse.urlencode(
                {k: v for k, v in params.items() if v is not None}
            )
            if encoded:
                url = f"{url}?{encoded}"
        return url

    def _open(
        self,
        request: urllib.request.Request,
        timeout: float,
    ) -> Any:
        host = (urllib.parse.urlparse(request.full_url).hostname or "").lower()
        if host in _LOOPBACK_HOSTS or "." not in host:
            return _NO_PROXY_OPENER.open(request, timeout=timeout)
        return urllib.request.urlopen(request, timeout=timeout)

    def _request_json(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        payload: dict[str, Any] | None = None,
        timeout: float | None = None,
    ) -> ApiResult:
        url = self._build_url(path, params=params)
        headers = {
            "Accept": "application/json",
        }
        body: bytes | None = None
        if payload is not None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"

        request = urllib.request.Request(
            url,
            data=body,
            headers=headers,
            method=method.upper(),
        )
        effective_timeout = self.timeout if timeout is None else float(timeout)

        started = time.perf_counter()
        try:
            with self._open(request, timeout=effective_timeout) as response:
                status_code = int(response.getcode() or 200)
                raw_text = response.read().decode("utf-8")
            elapsed_ms = (time.perf_counter() - started) * 1000.0
        except urllib.error.HTTPError as exc:
            raise self._parse_http_error(exc, url) from exc
        except TimeoutError as exc:
            raise ApiClientError(
                f"API isteği zaman aşımına uğradı ({effective_timeout:.0f} sn). "
                "Sunucu yoğun olabilir veya yanıt vermiyor.",
                is_timeout=True,
                is_connection_error=True,
                url=url,
            ) from exc
        except urllib.error.URLError as exc:
            reason = exc.reason
            if isinstance(reason, (TimeoutError, socket.timeout)):
                raise ApiClientError(
                    f"API isteği zaman aşımına uğradı ({effective_timeout:.0f} sn). "
                    "Sunucu yoğun olabilir veya yanıt vermiyor.",
                    is_timeout=True,
                    is_connection_error=True,
                    url=url,
                ) from exc
            raise ApiClientError(
                f"FastAPI servisine bağlanılamadı ({self.base_url}). "
                "Sunucunun çalıştığından ve adresin doğru olduğundan emin olun.",
                is_connection_error=True,
                url=url,
            ) from exc

        try:
            parsed = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise ApiClientError(
                "API geçerli bir JSON yanıtı döndürmedi.",
                status_code=status_code,
                url=url,
            ) from exc

        if not isinstance(parsed, dict):
            raise ApiClientError(
                "API beklenmeyen bir JSON yapısı döndürdü.",
                status_code=status_code,
                url=url,
            )

        return ApiResult(
            status_code=status_code,
            data=parsed,
            url=url,
            elapsed_ms=round(elapsed_ms, 2),
        )

    @staticmethod
    def _parse_http_error(exc: urllib.error.HTTPError, url: str) -> ApiClientError:
        status_code = int(exc.code)
        error_code: str | None = None
        message = f"API HTTP {status_code} hatası döndürdü."
        details: list[dict[str, Any]] = []

        try:
            raw_body = exc.read().decode("utf-8", errors="replace")
            parsed = json.loads(raw_body) if raw_body.strip() else None
        except Exception:
            parsed = None
        finally:
            exc.close()

        if isinstance(parsed, dict):
            err = parsed.get("error")
            if isinstance(err, dict):
                if isinstance(err.get("code"), str):
                    error_code = err["code"]
                if isinstance(err.get("message"), str) and err["message"].strip():
                    message = err["message"].strip()
                if isinstance(err.get("details"), list):
                    details = [d for d in err["details"] if isinstance(d, dict)]
            elif isinstance(parsed.get("detail"), str) and parsed["detail"].strip():
                message = parsed["detail"].strip()

        return ApiClientError(
            message,
            status_code=status_code,
            error_code=error_code,
            details=details,
            url=url,
        )

    def get_health(self) -> ApiResult:
        """GET /health"""
        return self._request_json("GET", "/health")

    def get_model_info(self) -> ApiResult:
        """GET /api/v1/model/info"""
        return self._request_json("GET", "/api/v1/model/info")

    def get_doctor_schedule_dates(self, doctor_id: int) -> ApiResult:
        """GET /api/v1/doctors/{doctor_id}/schedule-dates"""
        return self._request_json(
            "GET",
            f"/api/v1/doctors/{int(doctor_id)}/schedule-dates",
        )

    def get_doctor_schedule(
        self,
        doctor_id: int,
        schedule_date: date | str,
    ) -> ApiResult:
        """GET /api/v1/doctors/{doctor_id}/schedule?date=YYYY-MM-DD"""
        date_str = (
            schedule_date.isoformat()
            if isinstance(schedule_date, date)
            else str(schedule_date)
        )
        return self._request_json(
            "GET",
            f"/api/v1/doctors/{int(doctor_id)}/schedule",
            params={"date": date_str},
        )

    def get_appointment_risk(self, appointment_id: int) -> ApiResult:
        """GET /api/v1/appointments/{appointment_id}/risk"""
        return self._request_json(
            "GET",
            f"/api/v1/appointments/{int(appointment_id)}/risk",
        )

    def get_e2e_demo(self) -> ApiResult:
        """GET /api/v1/demo/e2e"""
        return self._request_json("GET", "/api/v1/demo/e2e")

    def get_demo_cases(self) -> ApiResult:
        """GET /api/v1/demo/cases"""
        return self._request_json("GET", "/api/v1/demo/cases")

    def get_demo_case(self, case_id: str) -> ApiResult:
        """GET /api/v1/demo/cases/{case_id}"""
        encoded_id = urllib.parse.quote(str(case_id), safe="")
        return self._request_json("GET", f"/api/v1/demo/cases/{encoded_id}")

    def get_demo_model_performance(self) -> ApiResult:
        """GET /api/v1/demo/model-performance"""
        return self._request_json("GET", "/api/v1/demo/model-performance")

    def get_scheduling_recommendations(
        self,
        *,
        patient_id: int,
        doctor_id: int,
        branch_id: int,
        schedule_date: date | str,
        decision_time: str,
        risk_aware: bool = True,
        limit: int = 5,
    ) -> ApiResult:
        """POST /api/v1/scheduling/recommendations"""
        date_str = (
            schedule_date.isoformat()
            if isinstance(schedule_date, date)
            else str(schedule_date)
        )
        payload: dict[str, Any] = {
            "patient_id": int(patient_id),
            "doctor_id": int(doctor_id),
            "branch_id": int(branch_id),
            "date": date_str,
            "decision_time": str(decision_time),
            "risk_aware": bool(risk_aware),
            "limit": int(limit),
        }
        return self._request_json(
            "POST",
            "/api/v1/scheduling/recommendations",
            payload=payload,
        )

    def run_simulation_compare(
        self,
        *,
        scenario_id: str = "independent-day-v1",
        seed: int = 42,
        repeats: int = 1000,
        risk_offset: float = 0.0,
        capacity: int = 1,
        common_shock: float = 0.0,
        service_scale: float = 1.0,
    ) -> ApiResult:
        """POST /api/v1/simulations/compare"""
        payload: dict[str, Any] = {
            "scenario_id": scenario_id,
            "seed": int(seed),
            "repeats": int(repeats),
            "risk_offset": float(risk_offset),
            "capacity": int(capacity),
            "common_shock": float(common_shock),
            "service_scale": float(service_scale),
        }
        return self._request_json(
            "POST",
            "/api/v1/simulations/compare",
            payload=payload,
            timeout=self.simulation_timeout,
        )
