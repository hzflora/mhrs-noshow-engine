"""HTTP sınırındaki Pydantic girdi/çıktı ve zaman sözleşmeleri."""

from datetime import date, datetime
from typing import Annotated, Literal, Self
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

ISTANBUL = ZoneInfo("Europe/Istanbul")
BodyID = Annotated[int, Field(strict=True, gt=0)]
Probability = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]


def local(value: datetime) -> datetime:
    """Açık ofseti motorun saat dilimsiz İstanbul zamanına dönüştür."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("HTTP zamanında açık ofset gerekli.")
    return value.astimezone(ISTANBUL).replace(tzinfo=None)


def aware(value: datetime) -> datetime:
    return (
        value.replace(tzinfo=ISTANBUL)
        if value.tzinfo is None
        else value.astimezone(ISTANBUL)
    )


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Provenance(Schema):
    source: Literal["model", "senaryo", "bilinmiyor"]
    data_source: Literal["sqlite_sentetik", "bagimsiz_fixture"]
    data_time: AwareDatetime | None
    decision_time: AwareDatetime | None
    timezone: Literal["Europe/Istanbul"] = "Europe/Istanbul"
    model_version: str | None = None
    simulation_only: Literal[True] = True


class ErrorDetail(Schema):
    location: list[str | int]
    message: str
    type: str


class ErrorContent(Schema):
    code: str
    message: str
    details: list[ErrorDetail] = Field(default_factory=list)


class ErrorResponse(Schema):
    error: ErrorContent


class HealthResponse(Schema):
    status: Literal["ok", "degraded"]
    service: str = "mhrs-noshow"
    system_time: AwareDatetime
    data_snapshot_time: AwareDatetime | None
    timezone: str = "Europe/Istanbul"
    model_loaded: bool
    database_ready: bool
    simulation_only: Literal[True] = True


class RiskLabels(Schema):
    low_threshold: Probability
    high_threshold: Probability
    low_label: str
    medium_label: str
    high_label: str
    clinically_validated: Literal[False] = False


class ModelInfoResponse(Schema):
    model_version: str
    model_name: str
    supported_features: list[str]
    prediction_horizon_hours: Literal[24]
    risk_labels: RiskLabels
    evaluation_date: date | None
    contract_status: Literal["onerilen"] = "onerilen"
    limitations: list[str]
    provenance: Provenance


class RiskResponse(Schema):
    appointment_id: int
    prediction_time: AwareDatetime
    status: Literal["known", "risk_unknown"]
    probability: Probability | None
    risk_level: str | None
    model_version: str | None
    reason_code: str
    reason: str
    provenance: Provenance

    @model_validator(mode="after")
    def consistent_risk(self) -> Self:
        if self.status == "known" and (
            self.probability is None or self.risk_level is None
        ):
            raise ValueError("Bilinen risk olasılık ve etiket gerektirir.")
        if self.status == "risk_unknown" and (
            self.probability is not None or self.risk_level is not None
        ):
            raise ValueError("Bilinmeyen risk sayısal tahmin taşıyamaz.")
        return self


class TimeWindow(Schema):
    start: AwareDatetime
    end: AwareDatetime

    @model_validator(mode="after")
    def ordered(self) -> Self:
        if self.end <= self.start:
            raise ValueError("Pencere sonu başlangıcından sonra olmalı.")
        return self


class SlotResponse(TimeWindow):
    status: Literal["occupied", "free", "past"]
    booking_count: int
    available_for_booking: bool


class CapacityResponse(Schema):
    computed_slots: int
    declared_slots: int
    declared_capacity_matches: bool
    active_bookings: int
    cancelled_bookings: int
    occupied_slots: int
    free_slots: int
    scheduled_occupancy: Probability | None
    conflict_count: int
    outside_or_off_grid_count: int


class ScheduleResponse(Schema):
    doctor_id: int
    date: date
    working: bool
    active: bool
    hours: TimeWindow
    breaks: list[TimeWindow]
    slot_minutes: int
    capacity: CapacityResponse
    slots: list[SlotResponse]
    reason: str
    provenance: Provenance


class ScheduleDateEntry(Schema):
    date: date
    working: bool
    active: bool
    total_slots: int
    slot_minutes: int
    holiday_closed: bool = False
    bookable: bool


class ScheduleDatesResponse(Schema):
    doctor_id: int
    branch_id: int
    active: bool
    data_snapshot_time: AwareDatetime
    dates: list[ScheduleDateEntry]
    provenance: Provenance


class CandidateReference(Schema):
    request_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    patient_id: BodyID
    duration_minutes: Annotated[int, Field(strict=True, gt=0, le=120)] | None = None
    allowed_window: TimeWindow | None = None


class RecommendationRequest(Schema):
    patient_id: BodyID | None = None
    candidates: list[CandidateReference] | None = Field(
        default=None, min_length=1, max_length=20
    )
    doctor_id: BodyID
    branch_id: BodyID
    date: date
    decision_time: AwareDatetime
    duration_minutes: Annotated[int, Field(strict=True, gt=0, le=120)] | None = None
    allowed_window: TimeWindow | None = None
    risk_aware: bool = True
    limit: Annotated[int, Field(strict=True, ge=1, le=50)] = 10

    @model_validator(mode="after")
    def one_input_mode(self) -> Self:
        if (self.patient_id is None) == (self.candidates is None):
            raise ValueError(
                "patient_id veya candidates alanlarından yalnız biri gerekli."
            )
        if self.candidates:
            if self.duration_minutes is not None or self.allowed_window is not None:
                raise ValueError("Batch süre/pencere alanları aday içinde verilmeli.")
            if len({c.patient_id for c in self.candidates}) != len(
                self.candidates
            ) or len({c.request_id for c in self.candidates}) != len(self.candidates):
                raise ValueError("Aday hasta/talep referansları tekil olmalı.")
        windows = [self.allowed_window] + [
            c.allowed_window for c in self.candidates or []
        ]
        if any(
            w is not None
            and (local(w.start).date() != self.date or local(w.end).date() != self.date)
            for w in windows
        ):
            raise ValueError("Aday penceresi istenen İstanbul gününde olmalı.")
        return self


class PairResponse(Schema):
    both_show: Probability
    exactly_one: Probability
    neither_show: Probability
    joint_upper: Probability
    expected_cost: float
    cost_difference: float
    independence_assumed: bool
    costs_are_demo: Literal[True] = True


class ProposalResponse(Schema):
    request_id: str
    doctor_id: int
    window: TimeWindow
    kind: Literal["NORMAL", "YEDEK_SIMULASYON"]
    reason: str
    provenance: Provenance
    pressure: float | None = None
    pair_analysis: PairResponse | None = None
    requires_human_approval: Literal[True] = True
    automatically_approved: Literal[False] = False
    simulation_only: Literal[True] = True


class RecommendationResponse(Schema):
    mode: Literal["alternatives", "batch_plan"]
    proposals: list[ProposalResponse]
    unassigned_request_ids: list[str]
    reason: str
    provenance: Provenance
    automatically_approved: Literal[False] = False
    requires_human_approval: Literal[True] = True
    simulation_only: Literal[True] = True


FixtureID = Literal["Q01", "Q02", "Q03", "Q04", "Q05", "Q06", "Q07", "Q08"]


class SimulationRequest(Schema):
    scenario_id: Literal["independent-day-v1"]
    seed: Annotated[int, Field(strict=True, ge=0, le=4294967295)] = 42
    repeats: Annotated[int, Field(strict=True, ge=2, le=1000)] = 100
    risk_offset: Annotated[float, Field(ge=-1, le=1)] = 0.0
    capacity: Annotated[int, Field(strict=True, ge=1, le=2)] = 1
    common_shock: Probability = 0.0
    service_scale: Annotated[float, Field(ge=0.5, le=2)] = 1.0
    candidate_order: list[FixtureID] | None = Field(
        default=None, min_length=1, max_length=8
    )

    @model_validator(mode="after")
    def unique_order(self) -> Self:
        if self.candidate_order and len(set(self.candidate_order)) != len(
            self.candidate_order
        ):
            raise ValueError("Fixture aday sırası tekil olmalı.")
        return self


class MetricResponse(Schema):
    strateji: str
    metrik: str
    ortalama: float
    mc_standart_hata: float
    gun_p05: float
    gun_p95: float


class DifferenceResponse(Schema):
    strateji: str
    metrik: str
    ortalama_fark: float
    mc_alt95: float
    mc_ust95: float


class SimulationPlanResponse(Schema):
    strategy: Literal["A", "B", "C"]
    proposals: list[ProposalResponse]
    unassigned_count: int


class SimulationResponse(Schema):
    schema_version: str = "mhrs-api/v1"
    scenario_id: str
    seed: int
    repeats: int
    capacity: int
    risk_offset: float
    common_shock: float
    service_scale: float
    planning: list[SimulationPlanResponse]
    metrics: list[MetricResponse]
    differences: list[DifferenceResponse]
    assumptions: list[str]
    provenance: Provenance
    new_forward_holdout: Literal[False] = False
    automatically_approved: Literal[False] = False
    requires_human_approval: Literal[True] = True
    simulation_only: Literal[True] = True
