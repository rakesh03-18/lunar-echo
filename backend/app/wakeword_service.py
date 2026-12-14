from __future__ import annotations

import importlib.util
import io
import re
import wave
from typing import Any

import numpy as np

from .config import (
    WAKEWORD_CUSTOM_PARI_PATH,
    WAKEWORD_EMBEDDING_PATH,
    WAKEWORD_FALLBACK_MODEL_PATH,
    WAKEWORD_MELSPEC_PATH,
    WAKEWORD_VAD_PATH,
)
from .stt_service import recognize_wakeword_phrase

_cached_oww_model: Any = None
_cached_vad_session: Any = None
_WAKE_PHRASE_RE = re.compile(r"\b(?:hey[\s,]+)?(pari|parry|party|perry|barry)\b", re.IGNORECASE)
_WAKE_PREFIX_STRIP_RE = re.compile(
    r"^\s*(?:hey[\s,]+)?(?:pari|parry|party|perry|barry)[\s,:;.-]*",
    re.IGNORECASE,
)


def probe_wakeword_status() -> tuple[bool, bool, bool, str]:
    pkg_ok = importlib.util.find_spec("openwakeword") is not None
    models_ok = (
        WAKEWORD_MELSPEC_PATH.exists()
        and WAKEWORD_EMBEDDING_PATH.exists()
        and (WAKEWORD_CUSTOM_PARI_PATH.exists() or WAKEWORD_FALLBACK_MODEL_PATH.exists())
    )
    vad_ok = WAKEWORD_VAD_PATH.exists()
    custom_pari = WAKEWORD_CUSTOM_PARI_PATH.exists()

    if not pkg_ok or not models_ok:
        return (
            False,
            vad_ok,
            custom_pari,
            "openWakeWord package or feature ONNX files missing in backend/data/wakeword/.",
        )

    if custom_pari:
        return (
            True,
            vad_ok,
            True,
            "openWakeWord + Silero VAD ONNX ready with custom hey_pari.onnx model.",
        )

    return (
        True,
        vad_ok,
        False,
        "Silero VAD ONNX + offline phrase gate ready for 'Hey PARI' (custom hey_pari.onnx slot awaits training).",
    )


def _get_oww_model():
    global _cached_oww_model
    if _cached_oww_model is not None:
        return _cached_oww_model

    from openwakeword.model import Model

    target_model = (
        WAKEWORD_CUSTOM_PARI_PATH
        if WAKEWORD_CUSTOM_PARI_PATH.exists()
        else WAKEWORD_FALLBACK_MODEL_PATH
    )
    _cached_oww_model = Model(
        wakeword_models=[str(target_model)],
        melspec_model_path=str(WAKEWORD_MELSPEC_PATH),
        embedding_model_path=str(WAKEWORD_EMBEDDING_PATH),
        inference_framework="onnx",
    )
    return _cached_oww_model


def _get_vad_session():
    global _cached_vad_session
    if _cached_vad_session is not None:
        return _cached_vad_session
    if not WAKEWORD_VAD_PATH.exists():
        return None
    import onnxruntime as ort

    _cached_vad_session = ort.InferenceSession(
        str(WAKEWORD_VAD_PATH),
        providers=["CPUExecutionProvider"],
    )
    return _cached_vad_session


def _compute_silero_vad_max_prob(samples_int16: np.ndarray, sample_rate: int = 16000) -> float:
    sess = _get_vad_session()
    if sess is None or samples_int16.size == 0:
        return 0.0

    # Silero VAD expects 16kHz float32 in [-1, 1] processed in 512-sample windows
    if sample_rate != 16000 and sample_rate > 0:
        target_len = max(512, int(round(samples_int16.size * (16000.0 / sample_rate))))
        x_old = np.linspace(0.0, 1.0, samples_int16.size)
        x_new = np.linspace(0.0, 1.0, target_len)
        audio_f32 = np.interp(x_new, x_old, samples_int16.astype(np.float32) / 32768.0).astype(np.float32)
    else:
        audio_f32 = (samples_int16.astype(np.float32) / 32768.0).astype(np.float32)

    h = np.zeros((2, 1, 64), dtype=np.float32)
    c = np.zeros((2, 1, 64), dtype=np.float32)
    sr = np.array(16000, dtype=np.int64)

    max_prob = 0.0
    win = 512
    for idx in range(0, len(audio_f32), win):
        chunk = audio_f32[idx : idx + win]
        if chunk.size < win:
            chunk = np.pad(chunk, (0, win - chunk.size))
        out, h, c = sess.run(
            None,
            {
                "input": chunk[np.newaxis, :],
                "sr": sr,
                "h": h,
                "c": c,
            },
        )
        prob = float(out[0][0])
        if prob > max_prob:
            max_prob = prob
    return round(max_prob, 4)


def check_wakeword_wav(wav_bytes: bytes) -> dict:
    """Analyze a short PCM audio clip locally with Silero VAD ONNX, openWakeWord, and offline wake-word gate."""
    ready, vad_present, custom_pari, detail = probe_wakeword_status()
    if len(wav_bytes) < 128:
        return {
            "speech_detected": False,
            "wakeword_triggered": False,
            "engine": "silero_vad_onnx" if vad_present else "unavailable",
            "vad_probability": 0.0,
            "recognized_phrase": "",
            "inline_command": "",
            "scores": {},
            "detail": "Audio chunk too small.",
        }

    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            framerate = wf.getframerate()
            nchannels = wf.getnchannels()
            frames = wf.readframes(wf.getnframes())
        samples = np.frombuffer(frames, dtype=np.int16)
        if nchannels > 1:
            samples = samples.reshape(-1, nchannels).mean(axis=1).astype(np.int16)
    except Exception:
        return {
            "speech_detected": False,
            "wakeword_triggered": False,
            "engine": "unavailable",
            "vad_probability": 0.0,
            "recognized_phrase": "",
            "inline_command": "",
            "scores": {},
            "detail": "Invalid WAV audio frame.",
        }

    if samples.size == 0:
        return {
            "speech_detected": False,
            "wakeword_triggered": False,
            "engine": "silero_vad_onnx" if vad_present else "unavailable",
            "vad_probability": 0.0,
            "recognized_phrase": "",
            "inline_command": "",
            "scores": {},
            "detail": "Empty audio frame.",
        }

    rms = float(np.sqrt(np.mean(np.square(samples.astype(np.float32) / 32768.0))))
    vad_prob = _compute_silero_vad_max_prob(samples, framerate) if vad_present else 0.0
    speech_detected = (vad_prob >= 0.35) or (rms >= 0.015)

    scores: dict[str, float] = {
        "rms_energy": round(rms, 4),
        "silero_vad": vad_prob,
    }
    wakeword_triggered = False
    recognized_phrase = ""
    inline_command = ""
    engine_used = "silero_vad_onnx"

    if not speech_detected:
        return {
            "speech_detected": False,
            "wakeword_triggered": False,
            "engine": engine_used,
            "vad_probability": vad_prob,
            "recognized_phrase": "",
            "inline_command": "",
            "scores": scores,
            "detail": detail,
        }

    if ready:
        try:
            model = _get_oww_model()
            chunk_size = 1280
            max_scores: dict[str, float] = {}
            for idx in range(0, len(samples), chunk_size):
                chunk = samples[idx : idx + chunk_size]
                if len(chunk) < chunk_size:
                    chunk = np.pad(chunk, (0, chunk_size - len(chunk)))
                pred = model.predict(chunk)
                for k, v in pred.items():
                    max_scores[k] = max(max_scores.get(k, 0.0), float(v))
            scores.update({k: round(v, 4) for k, v in max_scores.items()})
            if custom_pari and max_scores.get("hey_pari", 0.0) >= 0.5:
                wakeword_triggered = True
                recognized_phrase = "Hey PARI"
                engine_used = "openwakeword_onnx"
        except Exception as exc:
            detail = f"{detail} (inference warning: {exc})"

    if not wakeword_triggered:
        phrase_text, gate_engine = recognize_wakeword_phrase(wav_bytes)
        recognized_phrase = phrase_text.strip()
        if recognized_phrase and _WAKE_PHRASE_RE.search(recognized_phrase):
            wakeword_triggered = True
            inline_command = _WAKE_PREFIX_STRIP_RE.sub("", recognized_phrase, count=1).strip()
            engine_used = f"silero_vad+{gate_engine}"

    return {
        "speech_detected": speech_detected,
        "wakeword_triggered": wakeword_triggered,
        "engine": engine_used,
        "vad_probability": vad_prob,
        "recognized_phrase": recognized_phrase,
        "inline_command": inline_command,
        "scores": scores,
        "detail": detail,
    }
