"""MHRS Modül 2 (AI Triyaj) FastAPI servisi için salt okunur HTTP istemcisi.

Yalnızca standart kütüphane (`urllib`) kullanır; Modül 2 kaynak kodunu veya
model dosyalarını Streamlit içine aktarmaz.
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
from typing import Any

DEFAULT_TRIYAJ_API_BASE_URL = "http://127.0.0.1:8001"
DEFAULT_MODULE2_UI_URL = "http://127.0.0.1:8501"
DEFAULT_TIMEOUT_SECONDS = 15.0
_DIRECT_HOSTS = {"127.0.0.1", "localhost", "::1", "mhrs-module2-api"}
_NO_PROXY_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def resolve_module2_ui_url(override: str | None = None) -> str:
    """Tarayıcının Modül 2 ana arayüzüne döneceği host adresini döndür."""
    raw = (
        override
        if override is not None and override.strip()
        else os.getenv("MHRS_MODULE2_UI_URL", DEFAULT_MODULE2_UI_URL)
    )
    cleaned = raw.strip().rstrip("/")
    return cleaned or DEFAULT_MODULE2_UI_URL


def resolve_triyaj_api_base_url(override: str | None = None) -> str:
    """Ortam değişkeninden veya varsayılandan Modül 2 API temel adresini döndür."""
    raw = (
        override
        if override is not None and override.strip()
        else os.getenv("MHRS_TRIYAJ_API_BASE_URL", DEFAULT_TRIYAJ_API_BASE_URL)
    )
    cleaned = raw.strip().rstrip("/")
    return cleaned or DEFAULT_TRIYAJ_API_BASE_URL


@dataclass(frozen=True)
class TriyajApiResult:
    """Başarılı bir Modül 2 HTTP JSON yanıtını taşır."""

    status_code: int
    data: Any
    url: str
    elapsed_ms: float | None = None


class TriyajClientError(Exception):
    """Modül 2 FastAPI çağrılarında oluşan bağlantı, zaman aşımı veya HTTP hataları."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        is_connection_error: bool = False,
        is_timeout: bool = False,
        url: str | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.is_connection_error = is_connection_error
        self.is_timeout = is_timeout
        self.url = url


class MhrsTriyajClient:
    """MHRS Modül 2 (AI Triyaj) HTTP istemcisi."""

    def __init__(
        self,
        base_url: str | None = None,
        *,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        self.base_url = resolve_triyaj_api_base_url(base_url)
        self.timeout = float(timeout)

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
        if host in _DIRECT_HOSTS or "." not in host:
            return _NO_PROXY_OPENER.open(request, timeout=timeout)
        return urllib.request.urlopen(request, timeout=timeout)

    def _request_json(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        payload: dict[str, Any] | None = None,
    ) -> TriyajApiResult:
        url = self._build_url(path, params=params)
        headers = {"Accept": "application/json"}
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
        started = time.perf_counter()
        try:
            with self._open(request, timeout=self.timeout) as response:
                status_code = int(response.getcode() or 200)
                raw_text = response.read().decode("utf-8")
            elapsed_ms = (time.perf_counter() - started) * 1000.0
        except urllib.error.HTTPError as exc:
            raise self._parse_http_error(exc, url) from exc
        except TimeoutError as exc:
            raise TriyajClientError(
                f"Modül 2 API isteği zaman aşımına uğradı ({self.timeout:.0f} sn).",
                is_connection_error=True,
                is_timeout=True,
                url=url,
            ) from exc
        except urllib.error.URLError as exc:
            reason = exc.reason
            if isinstance(reason, (TimeoutError, socket.timeout)):
                raise TriyajClientError(
                    f"Modül 2 API isteği zaman aşımına uğradı ({self.timeout:.0f} sn).",
                    is_connection_error=True,
                    is_timeout=True,
                    url=url,
                ) from exc
            raise TriyajClientError(
                f"Modül 2 AI Triyaj servisine bağlanılamadı ({self.base_url}). "
                "Container veya yerel servisin çalıştığından emin olun.",
                is_connection_error=True,
                url=url,
            ) from exc

        try:
            parsed = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise TriyajClientError(
                "Modül 2 API geçerli bir JSON yanıtı döndürmedi.",
                status_code=status_code,
                url=url,
            ) from exc

        return TriyajApiResult(
            status_code=status_code,
            data=parsed,
            url=url,
            elapsed_ms=round(elapsed_ms, 2),
        )

    @staticmethod
    def _parse_http_error(exc: urllib.error.HTTPError, url: str) -> TriyajClientError:
        status_code = int(exc.code)
        message = f"Modül 2 API HTTP {status_code} hatası döndürdü."
        try:
            raw_body = exc.read().decode("utf-8", errors="replace")
            parsed = json.loads(raw_body) if raw_body.strip() else None
        except Exception:
            parsed = None
        finally:
            exc.close()

        if isinstance(parsed, dict):
            detail = parsed.get("detail")
            if isinstance(detail, str) and detail.strip():
                if status_code == 503 and "triyaj_model" in detail.lower():
                    message = (
                        "Modül 2 AI Triyaj modeli henüz eğitilmemiş veya yüklenemedi. "
                        "Hazırlık servisini (mhrs-module2-init) çalıştırın."
                    )
                else:
                    # İç dosya yolu sızıntısını gizle
                    message = (
                        "Modül 2 servisi isteği işleyemedi."
                        if ("/" in detail or "\\" in detail)
                        else detail.strip()
                    )

        return TriyajClientError(message, status_code=status_code, url=url)

    def get_health(self) -> TriyajApiResult:
        """GET /saglik"""
        return self._request_json("GET", "/saglik")

    def get_patients(self, *, limit: int = 30) -> TriyajApiResult:
        """GET /triyaj/hastalar?limit=..."""
        return self._request_json("GET", "/triyaj/hastalar", params={"limit": limit})

    def get_branches(self) -> TriyajApiResult:
        """GET /triyaj/branslar"""
        return self._request_json("GET", "/triyaj/branslar")

    def analyze_complaint(
        self,
        metin: str,
        *,
        hasta_id: int | None = None,
        yas: int | None = None,
        cinsiyet: str | None = None,
        il: str | None = None,
        doktor_onerisi_getir: bool = True,
    ) -> TriyajApiResult:
        """POST /triyaj/analiz"""
        payload: dict[str, Any] = {
            "metin": metin.strip(),
            "doktor_onerisi_getir": bool(doktor_onerisi_getir),
        }
        if hasta_id is not None:
            payload["hasta_id"] = int(hasta_id)
        if yas is not None:
            payload["yas"] = int(yas)
        if cinsiyet is not None:
            payload["cinsiyet"] = cinsiyet
        if il is not None and il.strip():
            payload["il"] = il.strip()
        return self._request_json("POST", "/triyaj/analiz", payload=payload)

    def consume_handoff(self, token: str) -> TriyajApiResult:
        """GET /triyaj/handoff/{token} (tek kullanımlık, kısa ömürlü bağlam)."""
        safe_token = urllib.parse.quote(token.strip(), safe="")
        return self._request_json("GET", f"/triyaj/handoff/{safe_token}")
