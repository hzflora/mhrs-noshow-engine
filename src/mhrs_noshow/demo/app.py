"""İsteğe bağlı demo factory: asıl altı iş endpoint'i korunur."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from mhrs_noshow.api.app import create_app
from mhrs_noshow.api.exceptions import ApiError
from mhrs_noshow.api.schemas import ErrorResponse
from mhrs_noshow.api.settings import Settings
from mhrs_noshow.demo.service import DemoResponse, build_demo

LOGGER = logging.getLogger(__name__)


def create_demo_app(settings: Settings | None = None) -> FastAPI:
    app = create_app(settings)
    original_lifespan = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        async with original_lifespan(application):
            application.state.e2e_demo = None
            try:
                application.state.e2e_demo = build_demo(application.state.service)
            except Exception:
                LOGGER.exception("Bağımsız E2E demosu hazırlanamadı")
            try:
                yield
            finally:
                application.state.e2e_demo = None

    app.router.lifespan_context = lifespan
    # Değişiklik yalnız bu opt-in factory'de: yerel dosyalı Swagger, CDN gerektirmez.
    app.router.routes[:] = [
        route
        for route in app.router.routes
        if getattr(route, "path", None) not in ("/docs", "/redoc")
    ]
    app.mount(
        "/demo-assets",
        StaticFiles(directory=Path(__file__).with_name("assets")),
        name="demo-assets",
    )

    @app.get("/docs", include_in_schema=False)
    def offline_docs() -> HTMLResponse:
        return get_swagger_ui_html(
            openapi_url="/openapi.json",
            title="MHRS Yerel Sentetik Demo",
            swagger_js_url="/demo-assets/swagger-ui-bundle.js",
            swagger_css_url="/demo-assets/swagger-ui.css",
            swagger_favicon_url="/demo-assets/favicon.svg",
            swagger_ui_parameters={"validatorUrl": None},
        )

    @app.get(
        "/api/v1/demo/e2e",
        response_model=DemoResponse,
        tags=["Bağımsız sentetik demo"],
        responses={503: {"model": ErrorResponse}},
        summary="Bağımsız fixture ile gerçek model ve normal öneri demosu",
    )
    def demo(request: Request) -> DemoResponse:
        result = request.app.state.e2e_demo
        if result is None:
            raise ApiError(
                503, "DEMO_UNAVAILABLE", "Bağımsız sentetik demo hazırlanamadı."
            )
        return result

    return app
