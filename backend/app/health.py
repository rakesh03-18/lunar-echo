from __future__ import annotations

import platform
import time

import httpx

from .config import (
    APP_VERSION,
    DATA_DIR,
    DB_PATH,
    FRONTEND_ASSETS_DIR,
    IS_VERCEL,
    OLLAMA_BASE_URL,
    OLLAMA_MODEL,
    PIPER_VOICE_MODEL_PATH,
    WAKEWORD_CUSTOM_PARI_PATH,
    WHISPER_CLI_PATH,
    WHISPER_MODEL_PATH,
)
from .database import get_connection, utc_now_iso
from .schemas import (
    AiRuntimeCheck,
    BackendCheck,
    ComponentStatus,
    DatabaseCheck,
    DataDirectoryCheck,
    HealthResponse,
    ServiceState,
    SpeechRuntimeCheck,
)
from .stt_service import probe_sapi_stt_status, probe_whisper_status
from .tts_service import probe_piper_status, probe_sapi_tts_status
from .wakeword_service import probe_wakeword_status

SERVER_START_MONOTONIC = time.monotonic()


def _check_database() -> DatabaseCheck:
    try:
        with get_connection() as conn:
            conn.execute("SELECT 1").fetchone()
            mission_count = conn.execute("SELECT COUNT(*) AS cnt FROM missions").fetchone()["cnt"]
            site_count = conn.execute("SELECT COUNT(*) AS cnt FROM candidate_sites").fetchone()["cnt"]
            evidence_count = conn.execute("SELECT COUNT(*) AS cnt FROM evidence_entries").fetchone()["cnt"]

        return DatabaseCheck(
            status="CONNECTED",
            path=str(DB_PATH),
            mission_count=mission_count,
            site_count=site_count,
            evidence_count=evidence_count,
            detail="SQLite operational (WAL mode enabled).",
        )
    except Exception as exc:
        return DatabaseCheck(
            status="ERROR",
            path=str(DB_PATH),
            detail=f"SQLite check failed: {exc}",
        )


def _check_data_directory() -> DataDirectoryCheck:
    try:
        if not DATA_DIR.exists():
            return DataDirectoryCheck(
                status="NOT_INSTALLED",
                path=str(DATA_DIR),
                writable=False,
                detail="Local data directory does not exist.",
            )

        probe_file = DATA_DIR / ".health_write_probe"
        writable = False
        try:
            probe_file.write_text("ok", encoding="utf-8")
            probe_file.unlink(missing_ok=True)
            writable = True
        except OSError:
            writable = False

        asset_count = 0
        if FRONTEND_ASSETS_DIR.exists():
            asset_count = sum(1 for p in FRONTEND_ASSETS_DIR.iterdir() if p.is_file())

        return DataDirectoryCheck(
            status="READY" if writable else "PERMISSION_DENIED",
            path=str(DATA_DIR),
            writable=writable,
            frontend_assets_found=asset_count,
            detail=(
                f"Local data directory writable; {asset_count} static frontend assets verified."
                if writable
                else "Local data directory exists but is not writable."
            ),
        )
    except Exception as exc:
        return DataDirectoryCheck(
            status="ERROR",
            path=str(DATA_DIR),
            writable=False,
            detail=f"Data directory inspection failed: {exc}",
        )


def _check_ollama_runtime() -> AiRuntimeCheck:
    if IS_VERCEL:
        return AiRuntimeCheck(
            status="DISCONNECTED",
            endpoint=OLLAMA_BASE_URL,
            required_model=OLLAMA_MODEL,
            required_model_state="DISCONNECTED",
            detail="Local Ollama is offline in Vercel serverless runtime; cloud Gemini API handles AI analysis when configured.",
        )
    tags_url = f"{OLLAMA_BASE_URL.rstrip('/')}/api/tags"
    try:
        with httpx.Client(timeout=1.2, trust_env=False) as client:
            resp = client.get(tags_url)
        if resp.status_code == 200:
            payload = resp.json()
            models = [m.get("name", "") for m in payload.get("models", []) if m.get("name")]
            has_qwen = any(m == OLLAMA_MODEL or m.get if False else (m == OLLAMA_MODEL or m.startswith(f"{OLLAMA_MODEL}:")) for m in models)
            return AiRuntimeCheck(
                status="CONNECTED",
                endpoint=OLLAMA_BASE_URL,
                required_model=OLLAMA_MODEL,
                required_model_state="READY" if has_qwen else "MODEL_MISSING",
                required_model_available=has_qwen,
                model_count=len(models),
                models=models[:12],
                detail=(
                    f"Ollama connected; {OLLAMA_MODEL} available locally."
                    if has_qwen
                    else f"Ollama connected, but required model {OLLAMA_MODEL} is missing."
                ),
            )
        return AiRuntimeCheck(
            status="ERROR",
            endpoint=OLLAMA_BASE_URL,
            required_model=OLLAMA_MODEL,
            required_model_state="ERROR",
            detail=f"Ollama endpoint returned HTTP {resp.status_code}.",
        )
    except Exception:
        return AiRuntimeCheck(
            status="DISCONNECTED",
            endpoint=OLLAMA_BASE_URL,
            required_model=OLLAMA_MODEL,
            required_model_state="DISCONNECTED",
            detail="Local Ollama server is not running on 127.0.0.1:11434.",
        )


def _check_speech_runtime() -> tuple[SpeechRuntimeCheck, dict[str, ComponentStatus]]:
    whisper_bin = WHISPER_CLI_PATH.exists()
    whisper_model = WHISPER_MODEL_PATH.exists()
    whisper_state, whisper_detail = probe_whisper_status()
    sapi_stt_ok, sapi_stt_detail = probe_sapi_stt_status()

    piper_pkg, piper_model, piper_state, piper_detail = probe_piper_status()
    sapi_tts_ok, sapi_tts_detail = probe_sapi_tts_status()

    wake_ready, vad_present, custom_pari, wake_detail = probe_wakeword_status()

    stt_fallback_state: ServiceState = "READY" if sapi_stt_ok else "NOT_INSTALLED"
    tts_fallback_state: ServiceState = "READY" if sapi_tts_ok else "NOT_INSTALLED"

    stt_active = (
        "whisper_cpp"
        if whisper_state == "READY"
        else ("windows_sapi_offline_fallback" if sapi_stt_ok else "unavailable")
    )
    tts_active = (
        "piper"
        if piper_state == "READY"
        else ("windows_sapi_offline_fallback" if sapi_tts_ok else "unavailable")
    )

    wake_runtime_state: ServiceState = "READY" if wake_ready else "NOT_INSTALLED"
    wake_model_state: ServiceState = "READY" if custom_pari else "MODEL_MISSING"

    if whisper_state == "READY" and piper_state == "READY" and wake_ready and custom_pari:
        overall_speech = "operational"
    elif whisper_state == "PERMISSION_DENIED" or piper_state == "PERMISSION_DENIED":
        overall_speech = "degraded_policy_fallback"
    else:
        overall_speech = "incomplete"

    speech_check = SpeechRuntimeCheck(
        whisper_state=whisper_state,
        whisper_binary_present=whisper_bin,
        whisper_model_present=whisper_model,
        stt_active_engine=stt_active,
        stt_fallback_state=stt_fallback_state,
        piper_state=piper_state,
        piper_package_installed=piper_pkg,
        piper_model_present=piper_model,
        tts_active_engine=tts_active,
        tts_fallback_state=tts_fallback_state,
        wakeword_runtime_state=wake_runtime_state,
        wakeword_model_state=wake_model_state,
        wakeword_vad_present=vad_present,
        wakeword_custom_pari_present=custom_pari,
        status=overall_speech,
        detail=f"STT: {whisper_detail} | TTS: {piper_detail} | WakeWord: {wake_detail}",
    )

    extra_components = {
        "whisper": ComponentStatus(
            state=whisper_state,
            detail=whisper_detail,
            path_or_endpoint=str(WHISPER_CLI_PATH),
        ),
        "stt_fallback": ComponentStatus(
            state=stt_fallback_state,
            detail=sapi_stt_detail,
            path_or_endpoint="Windows System.Speech (MS-1033-80-DESK)",
        ),
        "piper": ComponentStatus(
            state=piper_state,
            detail=piper_detail,
            path_or_endpoint=str(PIPER_VOICE_MODEL_PATH),
        ),
        "tts_fallback": ComponentStatus(
            state=tts_fallback_state,
            detail=sapi_tts_detail,
            path_or_endpoint="Windows System.Speech.Synthesis",
        ),
        "wakeword_runtime": ComponentStatus(
            state=wake_runtime_state,
            detail=wake_detail,
            path_or_endpoint="openwakeword + onnxruntime + silero_vad.onnx",
        ),
        "wakeword_model": ComponentStatus(
            state=wake_model_state,
            detail=(
                "Custom hey_pari.onnx model loaded."
                if custom_pari
                else "Custom hey_pari.onnx missing; only generic hey_jarvis_v0.1.onnx exists."
            ),
            path_or_endpoint=str(WAKEWORD_CUSTOM_PARI_PATH),
        ),
    }
    return speech_check, extra_components


def build_health_report() -> HealthResponse:
    db_check = _check_database()
    dir_check = _check_data_directory()
    ai_check = _check_ollama_runtime()
    speech_check, speech_components = _check_speech_runtime()

    core_ok = db_check.status == "CONNECTED" and dir_check.status == "READY"
    pari_full = (
        core_ok
        and ai_check.status == "CONNECTED"
        and ai_check.required_model_state == "READY"
        and speech_check.status == "operational"
    )

    components: dict[str, ComponentStatus] = {
        "fastapi": ComponentStatus(
            state="CONNECTED",
            detail=f"FastAPI {APP_VERSION} running locally (Python {platform.python_version()}).",
            path_or_endpoint="http://127.0.0.1:8000",
        ),
        "sqlite": ComponentStatus(
            state=db_check.status,
            detail=db_check.detail,
            path_or_endpoint=db_check.path,
        ),
        "local_data_dir": ComponentStatus(
            state=dir_check.status,
            detail=dir_check.detail,
            path_or_endpoint=dir_check.path,
        ),
        "ollama": ComponentStatus(
            state=ai_check.status,
            detail=ai_check.detail,
            path_or_endpoint=ai_check.endpoint,
        ),
        "qwen3_4b": ComponentStatus(
            state=ai_check.required_model_state,
            detail=ai_check.detail,
            path_or_endpoint=ai_check.required_model,
        ),
        **speech_components,
    }

    return HealthResponse(
        overall_status="ok" if core_ok else "degraded",
        pari_fully_operational=pari_full,
        timestamp_utc=utc_now_iso(),
        components=components,
        backend=BackendCheck(
            status="CONNECTED",
            version=APP_VERSION,
            uptime_seconds=round(time.monotonic() - SERVER_START_MONOTONIC, 2),
            python_version=platform.python_version(),
        ),
        database=db_check,
        local_data_dir=dir_check,
        ai_runtime=ai_check,
        speech_runtime=speech_check,
    )
