"""HTTP doğrulamasını mevcut tahmin/çizelgeleme işlevlerine bağlayan adaptör."""

import json
import logging
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from datetime import date, datetime, timedelta
from threading import BoundedSemaphore

from mhrs_noshow.api.exceptions import ApiError
from mhrs_noshow.api.schemas import (
    ISTANBUL,
    CandidateReference,
    CapacityResponse,
    HealthResponse,
    ModelInfoResponse,
    PairResponse,
    ProposalResponse,
    Provenance,
    RecommendationRequest,
    RecommendationResponse,
    RiskLabels,
    RiskResponse,
    ScheduleDateEntry,
    ScheduleDatesResponse,
    ScheduleResponse,
    SimulationPlanResponse,
    SimulationRequest,
    SimulationResponse,
    SlotResponse,
    TimeWindow,
    aware,
    local,
)
from mhrs_noshow.api.settings import Settings
from mhrs_noshow.data.repository import connect, snapshot_time
from mhrs_noshow.prediction.service import RiskBands
from mhrs_noshow.scheduling.domain import DayState, Proposal, Request, Window
from mhrs_noshow.scheduling.engine import (
    Policy,
    alternatives,
    build_plan,
    capacity_status,
    slots,
)
from mhrs_noshow.scheduling.fixtures import independent_day, strategies
from mhrs_noshow.scheduling.repository import ModelRiskProvider, load_day, load_patient
from mhrs_noshow.scheduling.simulation import monte_carlo

LOGGER = logging.getLogger(__name__)
LIMITATIONS = [
    "Yalnız sentetik eğitim ve demonstrasyon; gerçek MHRS bağlantısı yok.",
    "24 saatlik tahmin ve sabit veri anı; eksik risk sayısal tahminle doldurulmaz.",
    "Risk etiketleri klinik eşik değildir; otomatik overbooking onayı yok.",
    "Sonuç olay zamanı ve profil sürümleri eksik; kalibrasyon sınırlamaları sürer.",
]


class ApiService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.provider: ModelRiskProvider | None = None
        self.policy: Policy | None = None
        self.simulation_lock = BoundedSemaphore(1)
        try:
            self.provider = ModelRiskProvider(settings.database, settings.model)
            self.provider.service.risk_bands = RiskBands.from_toml(settings.risk_config)
            metadata = self.provider.service.metadata
            if not all(
                isinstance(metadata.get(key), str) and metadata[key]
                for key in ("model_version", "selected_model")
            ):
                raise ValueError("Model tanımlama metadatası geçersiz.")
        except Exception:
            self.provider = None
            LOGGER.exception("Model veya risk konfigürasyonu yüklenemedi")
        try:
            self.policy = Policy.from_toml(settings.policy_config)
        except (OSError, ValueError, TypeError):
            LOGGER.exception("Çizelgeleme konfigürasyonu yüklenemedi")

    @contextmanager
    def database(self) -> Iterator[sqlite3.Connection]:
        try:
            with connect(self.settings.database) as connection:
                yield connection
        except (OSError, sqlite3.Error, ValueError) as error:
            raise ApiError(
                503, "DATA_UNAVAILABLE", "Sentetik veri kaynağı kullanılamıyor."
            ) from error

    def snapshot(self) -> datetime:
        with self.database() as connection:
            return snapshot_time(connection).to_pydatetime()

    def require_model(self) -> ModelRiskProvider:
        if self.provider is None:
            raise ApiError(503, "MODEL_UNAVAILABLE", "Tahmin modeli kullanılamıyor.")
        return self.provider

    def require_policy(self) -> Policy:
        if self.policy is None:
            raise ApiError(
                503, "POLICY_UNAVAILABLE", "Çizelgeleme ayarları kullanılamıyor."
            )
        return self.policy

    def provenance(self, when: datetime, source: str = "bilinmiyor") -> Provenance:
        version = (
            self.provider.service.metadata["model_version"] if self.provider else None
        )
        return Provenance(
            source=source,
            data_source="sqlite_sentetik",
            data_time=aware(when),
            decision_time=aware(when),
            model_version=version,
        )

    def health(self) -> HealthResponse:
        try:
            when = aware(self.snapshot())
        except ApiError:
            when = None
        ready = when is not None
        return HealthResponse(
            status="ok"
            if ready and self.provider is not None and self.policy is not None
            else "degraded",
            system_time=datetime.now(ISTANBUL),
            data_snapshot_time=when,
            model_loaded=self.provider is not None,
            database_ready=ready,
        )

    def model_info(self) -> ModelInfoResponse:
        provider = self.require_model()
        metadata = provider.service.metadata
        evaluation_date = None
        try:
            record = json.loads(
                self.settings.evaluation_record.read_text(encoding="utf-8")
            )
            if not isinstance(record, dict):
                raise ValueError("Değerlendirme kaydı nesne olmalı.")
            value = record.get("tarih", record.get("date"))
            evaluation_date = date.fromisoformat(value) if value else None
        except (OSError, ValueError, TypeError):
            pass  # Tarih uydurulmaz; null ve açıklama döner.
        limitations = list(LIMITATIONS)
        if evaluation_date is None:
            limitations.append("Kayıtlı değerlendirme tarihi kullanılamıyor.")
        return ModelInfoResponse(
            model_version=metadata["model_version"],
            model_name=metadata["selected_model"],
            supported_features=metadata["features"],
            prediction_horizon_hours=metadata["prediction_horizon_hours"],
            risk_labels=RiskLabels(**asdict(provider.service.risk_bands)),
            evaluation_date=evaluation_date,
            limitations=limitations,
            provenance=self.provenance(self.snapshot(), "model"),
        )

    def risk(self, appointment_id: int) -> RiskResponse:
        with self.database() as connection:
            when = snapshot_time(connection).to_pydatetime()
            exists = connection.execute(
                "SELECT randevu_zamani FROM randevular WHERE randevu_id=?",
                (appointment_id,),
            ).fetchone()
        if exists is None:
            raise ApiError(404, "APPOINTMENT_NOT_FOUND", "Randevu bulunamadı.")
        try:
            prediction_time = aware(
                datetime.fromisoformat(exists[0]) - timedelta(hours=24)
            )
        except (ValueError, TypeError) as error:
            raise ApiError(
                503, "DATA_UNAVAILABLE", "Randevu zamanı doğrulanamadı."
            ) from error
        predictor = self.require_model().service
        try:
            result = predictor.predict(appointment_id)
        except ValueError as error:
            text = str(error)
            allowed = (
                (
                    "Eksik model özellikleri",
                    "FEATURES_UNAVAILABLE",
                    "Gerekli model özellikleri eksik; risk bilinmiyor.",
                ),
                (
                    "henüz ulaşılmadı",
                    "PREDICTION_WINDOW_NOT_REACHED",
                    "24 saat önceki tahmin anına henüz ulaşılmadı.",
                ),
                (
                    "mevcut değildi",
                    "NOT_CREATED_AT_PREDICTION_TIME",
                    "Randevu 24 saat önceki tahmin anında mevcut değildi.",
                ),
                (
                    "çifte randevu",
                    "DOUBLE_BOOKING_UNSUPPORTED",
                    "Başlangıç modeli çifte randevuyu desteklemiyor.",
                ),
                (
                    "Model eğitimi",
                    "MODEL_TIME_CONFLICT",
                    "Model eğitim dönemi tahmin anına uygun değil.",
                ),
                (
                    "BEKLIYOR",
                    "APPOINTMENT_INELIGIBLE",
                    "Randevu gelecekte bekleyen bir normal kayıt değil.",
                ),
                (
                    "iptal edilmiş",
                    "APPOINTMENT_INELIGIBLE",
                    "Randevu tahmin için uygun değil.",
                ),
            )
            for marker, code, message in allowed:
                if marker in text:
                    return RiskResponse(
                        appointment_id=appointment_id,
                        prediction_time=prediction_time,
                        status="risk_unknown",
                        probability=None,
                        risk_level=None,
                        model_version=predictor.metadata["model_version"],
                        reason_code=code,
                        reason=message,
                        provenance=self.provenance(when),
                    )
            raise ApiError(
                503, "PREDICTION_UNAVAILABLE", "Tahmin girdileri doğrulanamadı."
            ) from error
        except (OSError, sqlite3.Error) as error:
            raise ApiError(
                503, "DATA_UNAVAILABLE", "Tahmin veri kaynağı kullanılamıyor."
            ) from error
        return RiskResponse(
            appointment_id=appointment_id,
            prediction_time=prediction_time,
            status="known",
            probability=result["probability"],
            risk_level=result["risk_level"],
            model_version=result["model_version"],
            reason_code="PREDICTION_AVAILABLE",
            reason="Mevcut modelin 24 saatlik sözleşmesiyle hesaplandı.",
            provenance=self.provenance(when, "model"),
        )

    def schedule_dates(self, doctor_id: int) -> ScheduleDatesResponse:
        with self.database() as connection:
            connection.row_factory = sqlite3.Row
            when = snapshot_time(connection).to_pydatetime()
            doc = connection.execute(
                "SELECT doktor_id, brans_id, aktif FROM doktorlar WHERE doktor_id=?",
                (doctor_id,),
            ).fetchone()
            if doc is None:
                raise ApiError(404, "DOCTOR_NOT_FOUND", "Doktor bulunamadı.")
            rows = connection.execute(
                """
                SELECT dt.tarih, dt.calisiyor, dt.toplam_slot, dt.slot_dk,
                       t.tur AS tatil_turu
                FROM doktor_takvimi dt
                LEFT JOIN tatiller t ON t.tarih = dt.tarih
                WHERE dt.doktor_id = ? AND dt.tarih >= ?
                ORDER BY dt.tarih ASC
                """,
                (doctor_id, when.date().isoformat()),
            ).fetchall()
        doc_active = bool(doc["aktif"])
        entries = []
        for row in rows:
            working = bool(row["calisiyor"])
            total_slots = int(row["toplam_slot"] or 0)
            slot_minutes = int(row["slot_dk"] or 0)
            holiday_closed = row["tatil_turu"] in ("RESMI", "BAYRAM")
            bookable = doc_active and working and not holiday_closed and total_slots > 0
            entries.append(
                ScheduleDateEntry(
                    date=date.fromisoformat(row["tarih"]),
                    working=working,
                    active=doc_active,
                    total_slots=total_slots,
                    slot_minutes=slot_minutes,
                    holiday_closed=holiday_closed,
                    bookable=bookable,
                )
            )
        return ScheduleDatesResponse(
            doctor_id=int(doc["doktor_id"]),
            branch_id=int(doc["brans_id"]),
            active=doc_active,
            data_snapshot_time=aware(when),
            dates=entries,
            provenance=self.provenance(when),
        )

    def state(self, doctor_id: int, day: date, enrich: bool = False) -> DayState:
        with self.database() as connection:
            when = snapshot_time(connection).to_pydatetime()
            exists = connection.execute(
                "SELECT 1 FROM doktorlar WHERE doktor_id=?", (doctor_id,)
            ).fetchone()
            calendar = connection.execute(
                "SELECT 1 FROM doktor_takvimi WHERE doktor_id=? AND tarih=?",
                (doctor_id, day.isoformat()),
            ).fetchone()
        if exists is None:
            raise ApiError(404, "DOCTOR_NOT_FOUND", "Doktor bulunamadı.")
        if day < when.date():
            raise ApiError(
                400, "PAST_DAY_UNSUPPORTED", "Geçmiş takvim durumu yeniden kurulamaz."
            )
        if calendar is None:
            raise ApiError(
                404, "SCHEDULE_NOT_FOUND", "Doktorun bu güne ait takvim kaydı yok."
            )
        try:
            state = load_day(self.settings.database, doctor_id, day)
            if enrich and self.provider is not None:
                state = self.provider.enrich(state)
            return state
        except (OSError, sqlite3.Error, ValueError) as error:
            raise ApiError(
                503, "DATA_UNAVAILABLE", "Takvim verisi doğrulanamadı."
            ) from error

    def schedule(self, doctor_id: int, day: date) -> ScheduleResponse:
        state = self.state(doctor_id, day)
        capacity = capacity_status(state)
        own = [
            b for b in state.bookings if b.doctor_id == doctor_id and not b.cancelled
        ]
        response_slots = []
        for window in slots(state.calendar):
            count = sum(b.window.overlaps(window) for b in own)
            response_slots.append(
                SlotResponse(
                    start=aware(window.start),
                    end=aware(window.end),
                    status="occupied"
                    if count
                    else ("past" if window.start <= state.as_of else "free"),
                    booking_count=count,
                    available_for_booking=not count and window.start > state.as_of,
                )
            )
        return ScheduleResponse(
            doctor_id=doctor_id,
            date=day,
            working=state.calendar.working and state.calendar.closure_reason is None,
            active=state.calendar.active,
            hours=TimeWindow(
                start=aware(state.calendar.hours.start),
                end=aware(state.calendar.hours.end),
            ),
            breaks=[
                TimeWindow(start=aware(p.start), end=aware(p.end))
                for p in state.calendar.breaks
            ],
            slot_minutes=state.calendar.slot_minutes,
            capacity=CapacityResponse(
                computed_slots=capacity["calculated_slots"],
                declared_slots=capacity["declared_slots"],
                declared_capacity_matches=capacity["declared_capacity_matches"],
                active_bookings=capacity["active_bookings"],
                cancelled_bookings=capacity["cancelled_bookings"],
                occupied_slots=capacity["occupied_slots"],
                free_slots=capacity["free_slots"],
                scheduled_occupancy=capacity["scheduled_occupancy"],
                conflict_count=len(capacity["existing_conflicts"]),
                outside_or_off_grid_count=len(capacity["off_grid_or_outside"]),
            ),
            slots=response_slots,
            reason=(
                "Plan doluluğu; gerçek hekim hizmet kullanımı değildir. "
                "Süre doktor-gün slot_dk alanından çıkarıldı."
            ),
            provenance=self.provenance(state.as_of),
        )

    def request_from_reference(
        self, candidate: CandidateReference, branch_id: int
    ) -> Request:
        with self.database() as connection:
            exists = connection.execute(
                "SELECT 1 FROM hastalar WHERE hasta_id=?", (candidate.patient_id,)
            ).fetchone()
        if exists is None:
            raise ApiError(404, "PATIENT_NOT_FOUND", "Aday hasta bulunamadı.")
        try:
            patient = load_patient(self.settings.database, str(candidate.patient_id))
        except (OSError, sqlite3.Error, ValueError) as error:
            raise ApiError(
                503, "DATA_UNAVAILABLE", "Aday uygunluk bilgileri doğrulanamadı."
            ) from error
        allowed = candidate.allowed_window
        return Request(
            candidate.request_id,
            patient,
            branch_id,
            duration_minutes=candidate.duration_minutes,
            allowed_window=Window(local(allowed.start), local(allowed.end))
            if allowed
            else None,
        )

    @staticmethod
    def proposal(value: Proposal, provenance: Provenance) -> ProposalResponse:
        pair = None
        if value.analysis:
            pair = PairResponse(
                **{
                    key: value.analysis[key]
                    for key in (
                        "both_show",
                        "exactly_one",
                        "neither_show",
                        "joint_upper",
                        "expected_cost",
                        "cost_difference",
                        "independence_assumed",
                    )
                }
            )
        return ProposalResponse(
            request_id=value.request_id,
            doctor_id=value.doctor_id,
            window=TimeWindow(
                start=aware(value.window.start), end=aware(value.window.end)
            ),
            kind=value.kind,
            reason=" ".join(value.reasons),
            provenance=provenance,
            pressure=value.pressure,
            pair_analysis=pair,
        )

    def recommend(self, body: RecommendationRequest) -> RecommendationResponse:
        policy = self.require_policy()
        when = self.snapshot()
        if local(body.decision_time) != when:
            raise ApiError(
                409,
                "DECISION_TIME_MISMATCH",
                "Karar zamanı sentetik veri anıyla aynı olmalı; "
                "gelecekteki olaylar varsayılmadı.",
            )
        state = self.state(body.doctor_id, body.date, body.risk_aware)
        if local(body.decision_time) != state.as_of:
            raise ApiError(
                409, "DECISION_TIME_MISMATCH", "Veri anı değişti; istek yenilenmeli."
            )
        with self.database() as connection:
            branch = connection.execute(
                "SELECT 1 FROM branslar WHERE brans_id=?", (body.branch_id,)
            ).fetchone()
        if branch is None:
            raise ApiError(404, "BRANCH_NOT_FOUND", "Branş bulunamadı.")
        if state.calendar.branch_id != body.branch_id:
            raise ApiError(409, "BRANCH_MISMATCH", "Doktor ve istenen branş uyuşmuyor.")
        provenance = self.provenance(state.as_of)
        if body.candidates is None:
            candidate = CandidateReference(
                request_id="patient-alternatives",
                patient_id=body.patient_id,
                duration_minutes=body.duration_minutes,
                allowed_window=body.allowed_window,
            )
            request = self.request_from_reference(candidate, body.branch_id)
            options = alternatives(state, request, body.risk_aware, policy)
            proposals = options[: body.limit]
            mode, unassigned = "alternatives", [] if options else [candidate.request_id]
        else:
            requests = tuple(
                self.request_from_reference(candidate, body.branch_id)
                for candidate in body.candidates
            )
            plan = build_plan(state, requests, "B" if body.risk_aware else "A", policy)
            proposals = plan.proposals
            assigned = {proposal.request_id for proposal in proposals}
            mode, unassigned = (
                "batch_plan",
                [r.request_id for r in requests if r.request_id not in assigned],
            )
        # Yeni hasta olasılığı hesaplanmadı; risk kaynağı bilinmiyor kalır.
        return RecommendationResponse(
            mode=mode,
            proposals=[self.proposal(p, provenance) for p in proposals],
            unassigned_request_ids=unassigned,
            reason="Normal, çakışmasız öneriler; mevcut kayıtlar değiştirilmedi."
            if proposals
            else "Tüm sert kısıtları sağlayan boş zaman dilimi yok.",
            provenance=provenance,
        )

    def compare(self, body: SimulationRequest) -> SimulationResponse:
        policy = self.require_policy()
        if not self.simulation_lock.acquire(blocking=False):
            raise ApiError(
                503,
                "SIMULATION_BUSY",
                "Bir senaryo hesaplanıyor; daha sonra tekrar deneyin.",
            )
        try:
            state, requests = independent_day(body.risk_offset)
            if body.candidate_order is not None:
                by_id = {r.request_id: r for r in requests}
                requests = tuple(by_id[key] for key in body.candidate_order)
            plans = strategies(state, requests, policy)
            result = monte_carlo(
                plans,
                body.repeats,
                body.seed,
                body.capacity,
                body.common_shock,
                body.service_scale,
                policy.costs,
            )
            provenance = Provenance(
                source="senaryo",
                data_source="bagimsiz_fixture",
                data_time=None,
                decision_time=aware(state.as_of),
            )
            return SimulationResponse(
                scenario_id=body.scenario_id,
                seed=body.seed,
                repeats=body.repeats,
                capacity=body.capacity,
                risk_offset=body.risk_offset,
                common_shock=body.common_shock,
                service_scale=body.service_scale,
                planning=[
                    SimulationPlanResponse(
                        strategy=plan.strategy,
                        proposals=[
                            self.proposal(p, provenance) for p in plan.proposals
                        ],
                        unassigned_count=len(plan.unassigned),
                    )
                    for plan in plans
                ],
                metrics=result["summaries"],
                differences=result["differences"],
                provenance=provenance,
                assumptions=[
                    "Bağımsız fixture; DB/test kohortu kullanılmadı. "
                    "Riskler senaryo girdisidir.",
                    "Planlar çekilişten önce üretildi; "
                    "stratejiler ortak rastgele sayılar kullanır.",
                    "Hizmet slotun 0.8/1.0/1.4 katı (0.25/0.50/0.25), "
                    "sonra service_scale uygulanır.",
                    "common_shock=0 bağımsız katılım; "
                    "pozitif değer ortak gün şoku karışımıdır.",
                    "capacity=2 iki sanal hekimdir; kaynak doktor kaydı değiştirilmez.",
                    "C deneysel yedek taslağıdır; bütün öneriler insan onayı ister.",
                    "Maliyetler demo birimleridir; klinik başarı kanıtı değildir.",
                ],
            )
        finally:
            self.simulation_lock.release()
