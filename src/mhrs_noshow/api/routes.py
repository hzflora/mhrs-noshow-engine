"""Sürümlenmiş, tipli ve yalnız hesaplama yapan route'lar."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request

from mhrs_noshow.api.exceptions import ApiError
from mhrs_noshow.api.schemas import (
    ErrorResponse,
    HealthResponse,
    ModelInfoResponse,
    RecommendationRequest,
    RecommendationResponse,
    RiskResponse,
    ScheduleDatesResponse,
    ScheduleResponse,
    SimulationRequest,
    SimulationResponse,
)
from mhrs_noshow.api.service import ApiService


def get_service(request: Request) -> ApiService:
    service = getattr(request.app.state, "service", None)
    if service is None:
        raise ApiError(503, "SERVICE_NOT_READY", "Servis henüz hazır değil.")
    return service


Service = Annotated[ApiService, Depends(get_service)]
ID = Annotated[int, Path(gt=0)]
ERRORS = {status: {"model": ErrorResponse} for status in (400, 404, 409, 422, 503, 500)}
router = APIRouter(responses=ERRORS)


@router.get(
    "/health",
    response_model=HealthResponse,
    tags=["Sağlık"],
    summary="Servis canlılığı ve ayrı sistem/veri zamanı",
)
def health(service: Service) -> HealthResponse:
    return service.health()


@router.get(
    "/api/v1/model/info",
    response_model=ModelInfoResponse,
    tags=["Model"],
    summary="Mevcut model ve demo sınırları",
)
def model_info(service: Service) -> ModelInfoResponse:
    return service.model_info()


@router.get(
    "/api/v1/appointments/{appointment_id}/risk",
    response_model=RiskResponse,
    tags=["Model"],
    summary="Bilinen veya açıkça bilinmeyen randevu riski",
)
def appointment_risk(appointment_id: ID, service: Service) -> RiskResponse:
    return service.risk(appointment_id)


@router.get(
    "/api/v1/doctors/{doctor_id}/schedule-dates",
    response_model=ScheduleDatesResponse,
    tags=["Çizelgeleme"],
    summary="Doktorun mevcut ve ileri tarihli salt okunur takvim günleri",
)
def schedule_dates(doctor_id: ID, service: Service) -> ScheduleDatesResponse:
    return service.schedule_dates(doctor_id)


@router.get(
    "/api/v1/doctors/{doctor_id}/schedule",
    response_model=ScheduleResponse,
    tags=["Çizelgeleme"],
    summary="Salt okunur doktor-gün takvimi",
)
def schedule(
    doctor_id: ID, day: Annotated[date, Query(alias="date")], service: Service
) -> ScheduleResponse:
    return service.schedule(doctor_id, day)


@router.post(
    "/api/v1/scheduling/recommendations",
    response_model=RecommendationResponse,
    tags=["Çizelgeleme"],
    summary="Normal alternatifler veya sıralı batch taslakları",
)
def recommendations(
    body: RecommendationRequest, service: Service
) -> RecommendationResponse:
    return service.recommend(body)


@router.post(
    "/api/v1/simulations/compare",
    response_model=SimulationResponse,
    tags=["Simülasyon"],
    summary="Açık bağımsız fixture üzerinde A/B/C karşılaştırması",
)
def simulations(body: SimulationRequest, service: Service) -> SimulationResponse:
    return service.compare(body)
