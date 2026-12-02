"""Salt okunur mevcut servislerle model → risk → normal öneri kanıtı."""

from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Literal

from mhrs_noshow.api.schemas import (
    Provenance,
    RecommendationRequest,
    RecommendationResponse,
    RiskResponse,
    ScheduleResponse,
    Schema,
    SimulationRequest,
    SimulationResponse,
    TimeWindow,
    aware,
)
from mhrs_noshow.api.service import ApiService
from mhrs_noshow.api.settings import Settings
from mhrs_noshow.data.repository import audited_frame, connect
from mhrs_noshow.demo.fixture import (
    APPOINTMENT_ID,
    DAY,
    DOCTOR_ID,
    FIXTURE_ID,
    PATIENT_ID,
    SNAPSHOT,
    create_fixture,
)
from mhrs_noshow.features.schema import FEATURES, feature_frame
from mhrs_noshow.scheduling.domain import Request, Window, usable_risk
from mhrs_noshow.scheduling.engine import slot_rejections
from mhrs_noshow.scheduling.repository import default_day, load_patient


class ConflictEvidence(Schema):
    window: TimeWindow
    rejection_codes: list[str]


class FixtureFlow(Schema):
    fixture_id: Literal["independent-e2e-v1"] = FIXTURE_ID
    provenance: Provenance
    feature_schema: list[str]
    feature_values: dict[str, str | int | float | None]
    history_audit: dict[str, Any]
    calendar: ScheduleResponse
    prediction: RiskResponse
    engine_input_risks: list[RiskResponse]
    chronological_recommendation: RecommendationResponse
    risk_aware_recommendation: RecommendationResponse
    conflicts: list[ConflictEvidence]
    alternative_probability: None = None
    alternative_risk_reason: str
    handoff_explanation: str


class DemoResponse(Schema):
    demo_only: Literal[True] = True
    fixture_id: Literal["independent-e2e-v1"] = FIXTURE_ID
    contract_status: Literal["onerilen"] = "onerilen"
    reference_calendar: ScheduleResponse
    reference_unknown_risk: RiskResponse
    independent_model_flow: FixtureFlow
    independent_abc_simulation: SimulationResponse
    limitations: list[str]
    requires_human_approval: Literal[True] = True
    automatically_approved: Literal[False] = False


def fixture_provenance(value: Schema) -> dict[str, Any]:
    """Mevcut SQLite adaptör çıktısını bağımsız girdisiyle açıkça etiketle."""

    def convert(item: Any) -> Any:
        if isinstance(item, dict):
            return {
                key: "bagimsiz_fixture" if key == "data_source" else convert(child)
                for key, child in item.items()
            }
        if isinstance(item, list):
            return [convert(child) for child in item]
        return item

    return convert(value.model_dump(mode="json"))


def model_flow(database: Path, settings: Settings) -> FixtureFlow:
    service = ApiService(replace(settings, database=database))
    provider = service.require_model()
    with connect(database) as connection:
        frame, audit = audited_frame(connection, APPOINTMENT_ID)
    features = feature_frame(frame)
    expected = list(FEATURES)
    if (
        list(features.columns) != expected
        or provider.service.metadata["features"] != expected
    ):
        raise ValueError("Demo özellikleri eğitim şemasıyla uyuşmuyor.")
    pipeline_columns = list(provider.service.pipeline.feature_names_in_)
    if pipeline_columns != expected:
        raise ValueError("Pipeline giriş şeması uyuşmuyor.")
    prediction = RiskResponse.model_validate(
        fixture_provenance(service.risk(APPOINTMENT_ID))
    )
    if prediction.status != "known":
        raise ValueError("Bağımsız fixture tahmin üretmedi; olasılık uydurulmadı.")
    state = service.state(DOCTOR_ID, DAY, enrich=True)
    target = next(b for b in state.bookings if b.booking_id == str(APPOINTMENT_ID))
    if target.risk.probability != prediction.probability:
        raise ValueError("Model olasılığı çizelgeleme girdisine aktarılmadı.")
    body = RecommendationRequest(
        patient_id=PATIENT_ID,
        doctor_id=DOCTOR_ID,
        branch_id=1,
        date=DAY,
        decision_time=aware(SNAPSHOT),
        limit=3,
        allowed_window=TimeWindow(
            start=aware(SNAPSHOT.replace(day=7, hour=8, minute=30)),
            end=aware(SNAPSHOT.replace(day=7, hour=9, minute=45)),
        ),
    )
    chronological = service.recommend(body.model_copy(update={"risk_aware": False}))
    recommendation = service.recommend(body)
    if not recommendation.proposals:
        raise ValueError("Demo çakışmasız öneri üretmedi.")
    request = Request(
        "patient-alternatives",
        load_patient(database, str(PATIENT_ID)),
        1,
        risk=target.risk,
    )
    evidence = []
    for minute in (0, 15):
        start = target.window.start.replace(minute=minute)
        window = Window(start, start + timedelta(minutes=15))
        evidence.append(
            ConflictEvidence(
                window=TimeWindow(start=aware(window.start), end=aware(window.end)),
                rejection_codes=list(slot_rejections(state, request, window)),
            )
        )
    option_start = recommendation.proposals[0].window.start.replace(tzinfo=None)
    alternative_risk = usable_risk(target.risk, option_start, state.as_of)
    inputs = [
        RiskResponse.model_validate(fixture_provenance(service.risk(int(b.booking_id))))
        for b in state.bookings
        if b.doctor_id == DOCTOR_ID and b.risk.source == "model"
    ]
    return FixtureFlow(
        provenance=Provenance(
            source="model",
            data_source="bagimsiz_fixture",
            data_time=aware(SNAPSHOT),
            decision_time=aware(SNAPSHOT),
            model_version=prediction.model_version,
        ),
        feature_schema=expected,
        feature_values=features.iloc[0].to_dict(),
        history_audit=audit,
        calendar=ScheduleResponse.model_validate(
            fixture_provenance(service.schedule(DOCTOR_ID, DAY))
        ),
        prediction=prediction,
        engine_input_risks=inputs,
        chronological_recommendation=RecommendationResponse.model_validate(
            fixture_provenance(chronological)
        ),
        risk_aware_recommendation=RecommendationResponse.model_validate(
            fixture_provenance(recommendation)
        ),
        conflicts=evidence,
        alternative_risk_reason=alternative_risk.reason,
        handoff_explanation=(
            "ModelRiskProvider mevcut randevuların gerçek model olasılıklarını "
            "komşuluk yüküne sum(1-p) olarak verir. A kronolojik, B düşük komşu "
            "yükünü seçer. Yeni alternatifin kendi olasılığı hesaplanmadı; "
            "09:00 skoru başka saate taşınmaz. Hiçbir kayıt yazılmaz."
        ),
    )


def build_demo(service: ApiService) -> DemoResponse:
    """Geçici bağımsız DB; mevcut kaynaklar yalnız salt okunur açılır."""
    doctor, day = default_day(service.settings.database)
    calendar = service.schedule(doctor, day)
    with service.database() as connection:
        appointment = connection.execute(
            "SELECT randevu_id FROM randevular WHERE durum='BEKLIYOR' "
            "AND randevu_zamani > datetime(?, '+24 hours') "
            "ORDER BY randevu_zamani, randevu_id LIMIT 1",
            (service.snapshot().isoformat(sep=" "),),
        ).fetchone()
    if appointment is None:
        raise ValueError("Kaynak veri anında risk_unknown örneği bulunamadı.")
    unknown = service.risk(appointment[0])
    if unknown.status != "risk_unknown":
        raise ValueError("Kaynak risk davranışı beklenen veri anına uymuyor.")
    with TemporaryDirectory(prefix="mhrs-independent-e2e-") as directory:
        database = Path(directory) / "demo.db"
        create_fixture(database)
        flow = model_flow(database, service.settings)
    return DemoResponse(
        reference_calendar=calendar,
        reference_unknown_risk=unknown,
        independent_model_flow=flow,
        independent_abc_simulation=service.compare(
            SimulationRequest(
                scenario_id="independent-day-v1",
                seed=42,
                repeats=100,
            )
        ),
        limitations=[
            "Kohort kayıtları kopyalanmadı. "
            "Fixture bir model performans testi değildir.",
            "Referans takvim sqlite_sentetik; model demosu independent-e2e-v1; "
            "A/B/C ise ayrı independent-day-v1 ve elle tanımlı senaryo riskleridir.",
            "Tahmin kesimi randevu eksi 24 saat; "
            "sonuçlar ve gelecek bilgi özellik değildir.",
            "Geçmiş sonuçların randevu anında bilindiği varsayılır; olay kayıt zamanı "
            "ve profil sürümleri eksik olduğundan gerçek zaman güveni sınırlıdır.",
            "Hastane 901 görülmemiş kategoridir; "
            "mevcut encoder handle_unknown=ignore uygular.",
            "Risk etiketi, sınıflandırma eşiği ve overbooking politikası farklıdır; "
            ".30/.65 demo etiketleri klinik doğrulama değildir.",
            "Yalnız yerel sentetik eğitim/simülasyon; "
            "insan onayı gerekir, işlem yazılmaz.",
        ],
    )
