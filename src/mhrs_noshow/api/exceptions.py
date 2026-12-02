"""İstemciye iç kaynak/traceback sızdırmayan tutarlı hata zarfı."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from mhrs_noshow.api.schemas import ErrorContent, ErrorDetail, ErrorResponse

LOGGER = logging.getLogger(__name__)


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def error_body(
    code: str, message: str, details: list[ErrorDetail] | None = None
) -> dict:
    return ErrorResponse(
        error=ErrorContent(code=code, message=message, details=details or [])
    ).model_dump(mode="json")


def register_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def application_error(request: Request, error: ApiError) -> JSONResponse:
        headers = {"Retry-After": "1"} if error.code == "SIMULATION_BUSY" else None
        return JSONResponse(
            status_code=error.status,
            content=error_body(error.code, error.message),
            headers=headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(
        request: Request, error: RequestValidationError
    ) -> JSONResponse:
        details = [
            ErrorDetail(
                location=list(item["loc"]), message=item["msg"], type=item["type"]
            )
            for item in error.errors()
        ]
        return JSONResponse(
            status_code=422,
            content=error_body("VALIDATION_ERROR", "İstek doğrulanamadı.", details),
        )

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, error: HTTPException) -> JSONResponse:
        code = "NOT_FOUND" if error.status_code == 404 else "HTTP_ERROR"
        return JSONResponse(
            status_code=error.status_code,
            content=error_body(code, "İstenen HTTP işlemi kullanılamıyor."),
            headers=error.headers,
        )

    @app.exception_handler(Exception)
    async def internal_error(request: Request, error: Exception) -> JSONResponse:
        LOGGER.error("Beklenmeyen API hatası", exc_info=error)
        return JSONResponse(
            status_code=500,
            content=error_body("INTERNAL_ERROR", "İşlem tamamlanamadı."),
        )
