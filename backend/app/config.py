from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_ROOT = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_ROOT.parent
IS_VERCEL = bool(os.getenv("VERCEL") or os.getenv("VERCEL_ENV"))
SHIPPED_MODELS_DIR = (BACKEND_ROOT / "data" / "models").resolve()

# Load backend/.env without overriding explicit process environment variables
load_dotenv(BACKEND_ROOT / ".env", override=False)

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

_default_data_dir = "/tmp/lunar_echo_data" if IS_VERCEL else str(BACKEND_ROOT / "data")
DATA_DIR = Path(os.getenv("LUNAR_ECHO_DATA_DIR", _default_data_dir)).resolve()
DB_PATH = Path(os.getenv("LUNAR_ECHO_DB_PATH", str(DATA_DIR / "lunar_echo.db"))).resolve()
FRONTEND_ASSETS_DIR = PROJECT_ROOT / "public" / "assets"
SPEECH_DIR = DATA_DIR / "speech"
WAKEWORD_DIR = DATA_DIR / "wakeword"
UPLOADS_DIR = DATA_DIR / "uploads"
IMAGES_UPLOAD_DIR = UPLOADS_DIR / "images"
DEMS_UPLOAD_DIR = UPLOADS_DIR / "dems"
MODELS_DIR = DATA_DIR / "models"
REPORTS_DIR = DATA_DIR / "reports"

# Keep ultralytics config & cache inside writable data directory for serverless/offline reliability
_YOLO_CFG_BASE = (DATA_DIR / ".ultralytics") if IS_VERCEL else (MODELS_DIR / ".ultralytics")
(_YOLO_CFG_BASE / "Ultralytics").mkdir(parents=True, exist_ok=True)
os.environ.setdefault("YOLO_CONFIG_DIR", str(_YOLO_CFG_BASE))


def resolve_model_file(filename: str) -> Path:
    """Resolve model artifact from writable MODELS_DIR first, falling back to shipped models."""
    writable_candidate = MODELS_DIR / filename
    if writable_candidate.exists():
        return writable_candidate
    shipped_candidate = SHIPPED_MODELS_DIR / filename
    if shipped_candidate.exists():
        return shipped_candidate
    return writable_candidate

OLLAMA_BASE_URL = os.getenv("LUNAR_ECHO_OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.getenv("LUNAR_ECHO_OLLAMA_MODEL", "qwen3:4b")

WHISPER_CLI_PATH = Path(
    os.getenv(
        "LUNAR_ECHO_WHISPER_CLI",
        r"C:\Users\Rakesh maganageri\PARI\whisper.cpp\build\bin\Release\whisper-cli.exe",
    )
)
WHISPER_MODEL_PATH = Path(
    os.getenv(
        "LUNAR_ECHO_WHISPER_MODEL",
        r"C:\Users\Rakesh maganageri\PARI\whisper.cpp\models\ggml-base.en.bin",
    )
)

PIPER_VOICE_MODEL_PATH = Path(
    os.getenv(
        "LUNAR_ECHO_PIPER_MODEL",
        str(SPEECH_DIR / "en_US-lessac-medium.onnx"),
    )
)
PIPER_VOICE_CONFIG_PATH = Path(f"{PIPER_VOICE_MODEL_PATH}.json")
PIPER_EXE_PATH = Path(
    os.getenv("LUNAR_ECHO_PIPER_EXE", str(SPEECH_DIR / "piper.exe"))
)

WAKEWORD_MELSPEC_PATH = WAKEWORD_DIR / "melspectrogram.onnx"
WAKEWORD_EMBEDDING_PATH = WAKEWORD_DIR / "embedding_model.onnx"
WAKEWORD_VAD_PATH = WAKEWORD_DIR / "silero_vad.onnx"
WAKEWORD_CUSTOM_PARI_PATH = WAKEWORD_DIR / "hey_pari.onnx"
WAKEWORD_FALLBACK_MODEL_PATH = WAKEWORD_DIR / "hey_jarvis_v0.1.onnx"

ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:5174",
    "http://127.0.0.1:5174",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
    "https://lunar-echo-five.vercel.app",
    "https://lunar-echo-rakesh03-18s-projects.vercel.app",
]

APP_VERSION = "0.2.0-offline-pari"
DEFAULT_MISSION_ID = "LE-MISSION-001"
