"""Factory; kaynakları lifespan'da bir kez yükle, import sırasında I/O yapma."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from mhrs_noshow.api.exceptions import register_handlers
from mhrs_noshow.api.routes import router
from mhrs_noshow.api.service import ApiService
from mhrs_noshow.api.settings import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    configuration = settings or Settings.from_workspace()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.service = ApiService(configuration)
        try:
            yield
        finally:
            app.state.service = None

    app = FastAPI(
        title="MHRS No-Show ve Çizelgeleme Demo API",
        version="1.0.0",
        description=(
            "Önerilen grup 5/6 sözleşmesi. Yalnız sentetik eğitim/simülasyon; "
            "hiçbir randevu yazılmaz veya otomatik onaylanmaz."
        ),
        lifespan=lifespan,
    )
    register_handlers(app)
    app.include_router(router)
    return app
