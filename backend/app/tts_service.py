from __future__ import annotations

import importlib.util
import io
import os
import subprocess
import tempfile
import time
import wave
from pathlib import Path
from typing import Literal

from .config import PIPER_VOICE_CONFIG_PATH, PIPER_VOICE_MODEL_PATH

PiperExecStatus = Literal["READY", "PERMISSION_DENIED", "NOT_INSTALLED", "MODEL_MISSING", "ERROR"]

_cached_piper_voice = None
_cached_piper_probe: tuple[PiperExecStatus, str] | None = None
_cached_sapi_tts_probe: tuple[float, bool, str] | None = None


def probe_piper_status(force: bool = False) -> tuple[bool, bool, PiperExecStatus, str]:
    global _cached_piper_voice, _cached_piper_probe

    pkg_installed = importlib.util.find_spec("piper_tts") is not None or importlib.util.find_spec("piper") is not None
    model_present = PIPER_VOICE_MODEL_PATH.exists() and PIPER_VOICE_CONFIG_PATH.exists()

    if not pkg_installed:
        return False, model_present, "NOT_INSTALLED", "piper-tts Python package is not installed."
    if not model_present:
        return True, False, "MODEL_MISSING", f"Piper voice model missing at {PIPER_VOICE_MODEL_PATH}"

    if _cached_piper_probe is not None and not force:
        status, detail = _cached_piper_probe
        return True, True, status, detail

    try:
        from piper_tts import PiperVoice  # type: ignore

        voice = PiperVoice.load(str(PIPER_VOICE_MODEL_PATH))
        voice.phonemize("ok")
        _cached_piper_voice = voice
        _cached_piper_probe = ("READY", "Piper TTS operational with en_US-lessac-medium.onnx.")
    except (ImportError, OSError) as exc:
        msg = str(exc)
        if "application control" in msg.lower() or "espeakbridge" in msg.lower():
            _cached_piper_probe = (
                "PERMISSION_DENIED",
                f"Windows Application Control blocked unsigned espeakbridge.pyd: {msg}",
            )
        else:
            _cached_piper_probe = ("ERROR", msg)
    except Exception as exc:
        _cached_piper_probe = ("ERROR", str(exc))

    status, detail = _cached_piper_probe
    return True, True, status, detail


def probe_sapi_tts_status(force: bool = False) -> tuple[bool, str]:
    global _cached_sapi_tts_probe
    if os.name != "nt":
        return False, "Windows SAPI unavailable on non-Windows host."
    now = time.monotonic()
    if _cached_sapi_tts_probe is not None and not force and (now - _cached_sapi_tts_probe[0]) < 120.0:
        return _cached_sapi_tts_probe[1], _cached_sapi_tts_probe[2]

    try:
        res = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; ($s.GetInstalledVoices() | Measure-Object).Count; $s.Dispose()",
            ],
            capture_output=True,
            text=True,
            timeout=5,
        )
        count = int((res.stdout or "0").strip().splitlines()[-1])
        ok = count > 0
        detail = (
            f"Windows SAPI offline TTS ready ({count} desktop voices installed)."
            if ok
            else "No Windows SAPI desktop voices installed."
        )
    except Exception as exc:
        ok = False
        detail = f"Windows SAPI TTS probe failed: {exc}"

    _cached_sapi_tts_probe = (now, ok, detail)
    return ok, detail


def _synthesize_with_windows_sapi(text: str) -> bytes:
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp_path = Path(tmp.name)

    try:
        safe_text = text.replace("'", "''")
        safe_path = str(tmp_path).replace("'", "''")
        ps_script = f"""
Add-Type -AssemblyName System.Speech
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {{ $synth.SelectVoice('Microsoft Zira Desktop') }} catch {{}}
$synth.Rate = 0
$synth.SetOutputToWaveFile('{safe_path}')
$synth.Speak('{safe_text}')
$synth.Dispose()
"""
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=20,
        )
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip() or f"SAPI exit {res.returncode}")
        return tmp_path.read_bytes()
    finally:
        tmp_path.unlink(missing_ok=True)


def synthesize_speech_wav(text: str) -> tuple[bytes, str, str]:
    """Return (wav_bytes, engine_used, detail)."""
    clean_text = " ".join(text.strip().split())
    if not clean_text:
        clean_text = "No response text available."

    _, _, status, detail = probe_piper_status()
    if status == "READY" and _cached_piper_voice is not None:
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wav_file:
            _cached_piper_voice.synthesize_wav(clean_text, wav_file)
        return buf.getvalue(), "piper", "Synthesized locally via Piper (en_US-lessac-medium.onnx)."

    if os.name != "nt":
        raise RuntimeError("Offline TTS (Piper/Windows SAPI) is unavailable in Linux serverless runtime.")

    wav_bytes = _synthesize_with_windows_sapi(clean_text)
    return (
        wav_bytes,
        "windows_sapi_offline_fallback",
        f"Piper unavailable ({detail}); synthesized locally offline via Windows SAPI.",
    )
