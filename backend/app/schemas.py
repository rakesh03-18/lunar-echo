from __future__ import annotations

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field

ServiceState = Literal[
    "CONNECTED",
    "DISCONNECTED",
    "READY",
    "NOT_INSTALLED",
    "MODEL_MISSING",
    "PERMISSION_DENIED",
    "ERROR",
    "NOT_TESTED",
]


class ComponentStatus(BaseModel):
    state: ServiceState
    detail: str
    path_or_endpoint: Optional[str] = None


class BackendCheck(BaseModel):
    status: ServiceState
    version: str
    uptime_seconds: float
    host: str = "127.0.0.1:8000"
    python_version: str


class DatabaseCheck(BaseModel):
    status: ServiceState
    engine: str = "sqlite"
    path: str
    mission_count: int = 0
    site_count: int = 0
    evidence_count: int = 0
    detail: str


class DataDirectoryCheck(BaseModel):
    status: ServiceState
    path: str
    writable: bool
    frontend_assets_found: int = 0
    detail: str


class AiRuntimeCheck(BaseModel):
    status: ServiceState
    provider: str = "ollama"
    endpoint: str
    required_model: str
    required_model_state: ServiceState
    required_model_available: bool = False
    model_count: int = 0
    models: list[str] = Field(default_factory=list)
    detail: str


class SpeechRuntimeCheck(BaseModel):
    whisper_state: ServiceState
    whisper_binary_present: bool
    whisper_model_present: bool
    stt_active_engine: Literal["whisper_cpp", "windows_sapi_offline_fallback", "unavailable"]
    stt_fallback_state: ServiceState
    piper_state: ServiceState
    piper_package_installed: bool
    piper_model_present: bool
    tts_active_engine: Literal["piper", "windows_sapi_offline_fallback", "unavailable"]
    tts_fallback_state: ServiceState
    wakeword_runtime_state: ServiceState
    wakeword_model_state: ServiceState
    wakeword_vad_present: bool
    wakeword_custom_pari_present: bool
    status: Literal["operational", "degraded_policy_fallback", "incomplete"]
    detail: str


class HealthResponse(BaseModel):
    overall_status: Literal["ok", "degraded"]
    pari_fully_operational: bool = False
    phase: str = "PHASE_2_OFFLINE_PARI"
    timestamp_utc: str
    components: dict[str, ComponentStatus] = Field(default_factory=dict)
    backend: BackendCheck
    database: DatabaseCheck
    local_data_dir: DataDirectoryCheck
    ai_runtime: AiRuntimeCheck
    speech_runtime: SpeechRuntimeCheck


class MissionRecord(BaseModel):
    mission_id: str
    name: str
    mode: str
    terrain_pack: str
    selected_site_id: str
    updated_at: str


class CandidateSiteRecord(BaseModel):
    id: str
    mission_id: str
    candidate_id: str
    name: str
    coordinates: str
    preview_image: str
    risk_classification: str
    risk_tone: str
    mean_slope: str
    detected_hazards: str
    plume_exposure: str
    uncertainty_range: str
    summary: str
    is_sample_data: bool = True


class EvidenceEntryCreate(BaseModel):
    mission_id: str = Field(default="LE-MISSION-001", min_length=1, max_length=64)
    site_id: Optional[str] = Field(default=None, max_length=32)
    agent_code: str = Field(default="OPERATOR", min_length=1, max_length=32)
    source: str = Field(min_length=1, max_length=255)
    finding: str = Field(min_length=1, max_length=1000)
    confidence: str = Field(default="OPERATOR NOTE", min_length=1, max_length=64)
    assumption: str = Field(default="Local SQLite entry", max_length=500)


class EvidenceEntry(EvidenceEntryCreate):
    id: int
    created_at: str


class MissionOverviewResponse(BaseModel):
    mission: MissionRecord
    candidate_sites: list[CandidateSiteRecord]
    evidence_count: int
    storage_source: str = "sqlite"


class SiteSelectionRequest(BaseModel):
    site_id: str = Field(pattern="^(alpha|beta|gamma)$")


class PariLogCreate(BaseModel):
    command_text: str = Field(min_length=1, max_length=500)


class PariLogEntry(BaseModel):
    id: int
    command_text: str
    response_text: str
    suggested_section: Optional[str] = None
    suggested_label: Optional[str] = None
    command_id: Optional[str] = None
    created_at: str


class PariCommandRequest(BaseModel):
    command_text: str = Field(min_length=1, max_length=600)
    current_page: str = Field(default="mission-control", max_length=64)
    selected_site_id: Optional[str] = Field(default="alpha", max_length=16)
    confirmed: bool = False
    session_id: str = Field(default="default", max_length=64)


class PariCommandResponse(BaseModel):
    recognized_text: str
    cleaned_command: str
    wake_word_detected: bool = False
    command_id: str
    command_label: Optional[str] = None
    target_section: Optional[str] = None
    params: dict[str, Any] = Field(default_factory=dict)
    requires_confirmation: bool = False
    executed_backend_action: bool = False
    response_text: str
    ai_engine: Literal["ollama_qwen3_4b", "deterministic_safety", "unavailable"]
    model_name: Optional[str] = None
    ollama_eval_count: int = 0
    ollama_duration_ms: int = 0
    referenced_agent: Optional[str] = None
    evidence_count_cited: int = 0
    created_at: str


class TranscribeResponse(BaseModel):
    text: str
    unclear: bool = False
    engine: Literal["whisper_cpp", "windows_sapi_offline_fallback", "unavailable"]
    whisper_blocked_by_policy: bool = False
    detail: str


class SpeakRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1500)


class PariGuideAskRequest(BaseModel):
    agent_id: str = Field(default="mission-control", max_length=64)
    question: str = Field(default="", max_length=1000)
    site_id: str = Field(default="alpha", max_length=32)
    analysis_id: Optional[str] = Field(default=None, max_length=128)
    client_status: Optional[str] = Field(default=None, max_length=64)


class PariExplainRequest(BaseModel):
    agent_id: str = Field(default="mission-control", max_length=64)
    site_id: str = Field(default="alpha", max_length=32)
    analysis_id: Optional[str] = Field(default=None, max_length=128)
    client_status: Optional[str] = Field(default=None, max_length=64)


class WakewordCheckResponse(BaseModel):
    speech_detected: bool
    wakeword_triggered: bool
    engine: str
    vad_probability: float = 0.0
    recognized_phrase: str = ""
    inline_command: str = ""
    scores: dict[str, float] = Field(default_factory=dict)
    detail: str


class A1AnalyzeRequest(BaseModel):
    site_id: str = Field(default="alpha", pattern="^(alpha|beta|gamma)$")
    run_id: Optional[str] = Field(default=None, max_length=64)
    artifact_id: Optional[str] = Field(default=None, max_length=64)
    sample_image_name: Optional[str] = Field(default=None, max_length=120)
    meters_per_pixel: float = Field(default=1.0, gt=0.01, le=500.0)
    save_to_evidence: bool = True


class A2ReconstructRequest(BaseModel):
    site_id: str = Field(default="alpha", pattern="^(alpha|beta|gamma)$")
    run_id: Optional[str] = Field(default=None, max_length=64)
    dem_artifact_id: Optional[str] = Field(default=None, max_length=64)
    use_sample_dem: bool = True
    save_to_evidence: bool = True


class A3SimulateRequest(BaseModel):
    site_id: str = Field(default="alpha", pattern="^(alpha|beta|gamma)$")
    run_id: Optional[str] = Field(default=None, max_length=64)
    scenario_name: str = Field(default="Nominal Approach", min_length=1, max_length=80)
    initial_altitude_m: float = Field(default=180.0, ge=20.0, le=2000.0)
    initial_vz_mps: float = Field(default=12.0, ge=1.0, le=60.0)
    horizontal_speed_mps: float = Field(default=5.0, ge=0.0, le=40.0)
    max_thrust_accel_mps2: float = Field(default=3.8, ge=1.8, le=12.0)
    target_x_m: float = Field(default=0.0, ge=-80.0, le=80.0)
    target_z_m: float = Field(default=0.0, ge=-80.0, le=80.0)
    drift_x_m: float = Field(default=0.0, ge=-60.0, le=60.0)
    drift_z_m: float = Field(default=0.0, ge=-60.0, le=60.0)
    dispersion_radius_m: float = Field(default=18.0, ge=3.0, le=60.0)
    max_safe_slope_deg: float = Field(default=10.0, ge=2.0, le=30.0)
    max_safe_vz_mps: float = Field(default=2.5, ge=0.5, le=10.0)
    save_to_evidence: bool = True


class PlumeAssetInput(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    x_m: float = Field(ge=-200.0, le=200.0)
    z_m: float = Field(ge=-200.0, le=200.0)
    sensitivity: str = Field(default="MODERATE", max_length=24)


class A4PlumeRequest(BaseModel):
    site_id: str = Field(default="alpha", pattern="^(alpha|beta|gamma)$")
    run_id: Optional[str] = Field(default=None, max_length=64)
    scenario_name: str = Field(default="Nominal Terminal Hover", min_length=1, max_length=80)
    thrust_n: float = Field(default=3000.0, ge=250.0, le=25000.0)
    hover_altitude_m: float = Field(default=3.5, ge=0.8, le=25.0)
    nozzle_diameter_m: float = Field(default=0.45, ge=0.15, le=2.5)
    touchdown_x_m: Optional[float] = Field(default=None, ge=-80.0, le=80.0)
    touchdown_z_m: Optional[float] = Field(default=None, ge=-80.0, le=80.0)
    regolith_type: str = Field(default="loose_south_pole_regolith", max_length=64)
    assets: Optional[list[PlumeAssetInput]] = None
    save_to_evidence: bool = True


class A5RiskRequest(BaseModel):
    site_id: str = Field(default="alpha", pattern="^(alpha|beta|gamma)$")
    run_id: Optional[str] = Field(default=None, max_length=64)
    weights: Optional[dict[str, float]] = None
    save_to_evidence: bool = True


class A6ExplainRequest(BaseModel):
    site_id: str = Field(default="alpha", pattern="^(alpha|beta|gamma)$")
    run_id: Optional[str] = Field(default=None, max_length=64)
    focus_agent: str = Field(default="all", max_length=16)
    question: str = Field(
        default="Summarize the current findings, risk drivers, recommendation rationale, and missing evidence.",
        min_length=1,
        max_length=800,
    )
    save_to_evidence: bool = False


class A7DecisionRequest(BaseModel):
    run_id: Optional[str] = Field(default=None, max_length=64)
    save_to_evidence: bool = True


class A7HumanReviewRequest(BaseModel):
    run_id: str = Field(min_length=1, max_length=64)
    recommended_site_id: Optional[str] = Field(default=None, pattern="^(alpha|beta|gamma)$")
    decision: str = Field(pattern="^(APPROVED|HOLD|REJECTED|approved|hold|rejected)$")
    reviewer: str = Field(default="OPERATOR", min_length=1, max_length=64)
    notes: str = Field(default="Human review completed.", max_length=800)


class PipelineRunRequest(BaseModel):
    site_id: Optional[str] = Field(default=None, pattern="^(alpha|beta|gamma)$")
    all_sites: bool = False
    run_id: Optional[str] = Field(default=None, max_length=64)
    image_artifact_id: Optional[str] = Field(default=None, max_length=64)
    dem_artifact_id: Optional[str] = Field(default=None, max_length=64)
    include_a6: bool = True


class IntegratedAnalysisRequest(BaseModel):
    image_artifact_id: Optional[str] = Field(default=None, max_length=64)
    sample_image_name: Optional[str] = Field(default=None, max_length=120)
    dem_artifact_id: Optional[str] = Field(default=None, max_length=64)
    meters_per_pixel: Optional[float] = Field(default=None, gt=0.01, le=500.0)
    min_separation_px: Optional[int] = Field(default=None, ge=0, le=200)
    save_to_evidence: bool = True
