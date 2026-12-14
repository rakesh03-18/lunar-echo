from __future__ import annotations

import io
import os
import subprocess
import tempfile
import time
import wave
from pathlib import Path
from typing import Literal

import numpy as np

from .config import WHISPER_CLI_PATH, WHISPER_MODEL_PATH

WhisperExecStatus = Literal["READY", "PERMISSION_DENIED", "NOT_INSTALLED", "MODEL_MISSING", "ERROR"]

_cached_whisper_probe: tuple[float, WhisperExecStatus, str] | None = None
_cached_sapi_stt_probe: tuple[float, bool, str] | None = None

_PARI_GRAMMAR_PHRASES = [
    "Hey PARI open Mission Control",
    "Hey PARI",
    "Open Mission Control",
    "Go back to Mission Control",
    "Return to Mission Control",
    "Show Mission Control",
    "Open Agent One",
    "Open Agent Two",
    "Open Agent Three",
    "Open Agent Four",
    "Open Agent Five",
    "Open Agent Six",
    "Open Agent Seven",
    "Open A1",
    "Open A2",
    "Open A3",
    "Open A4",
    "Open A5",
    "Open A6",
    "Open A7",
    "Open Terrain Intelligence",
    "Open Terrain Intelligence Agent",
    "Open A1 Terrain Intelligence",
    "Open 3D Reconstruction",
    "Open the 3D Reconstruction Agent",
    "Open A2 3D Reconstruction",
    "Open Descent Simulation",
    "Open the Descent Simulation Agent",
    "Open A3 Descent Simulation",
    "Open Plume Intelligence",
    "Open the Plume Intelligence Agent",
    "Open A4 Plume Intelligence",
    "Open Risk Assessment",
    "Open the Risk Assessment Agent",
    "Open A5 Risk Assessment",
    "Open Explainability and Voice",
    "Open the Explainability and Voice Agent",
    "Open A6 Explainability and Voice",
    "Open Decision and Recommendation",
    "Open the Decision and Recommendation Agent",
    "Open A7 Decision and Recommendation",
    "Open Mission Evidence Centre",
    "Open Evidence Centre",
    "Open Settings",
    "Open landing page",
    "Open public site",
    "Go to home page",
    "Select Site Alpha",
    "Select Site Beta",
    "Select Site Gamma",
    "Run available analysis",
    "Compare landing sites",
    "Which agent am I currently viewing",
    "What agent am I viewing",
    "What page is this",
    "Explain the purpose of this agent",
    "What is the purpose of this agent",
    "Explain this agent",
    "Explain current page",
    "Explain current agent",
    "Explain Agent One",
    "Explain Agent Two",
    "Explain Agent Three",
    "Explain Agent Four",
    "Explain Agent Five",
    "Explain Agent Six",
    "Explain Agent Seven",
    "Explain what Agent One does",
    "What does Agent One do",
    "What data does it require",
    "Explain how Agent Two uses the output from Agent One",
    "Explain the mission status",
    "Retrieve evidence",
    "Repeat last explanation",
    "Repeat your last response",
    "Return to previous page",
    "Return to the previous page",
    "Go back",
    "Stop speaking",
    "Cancel speech",
    "Quiet",
]


def probe_whisper_status(force: bool = False) -> tuple[WhisperExecStatus, str]:
    global _cached_whisper_probe

    if not WHISPER_CLI_PATH.exists():
        return "NOT_INSTALLED", f"whisper-cli.exe not found at {WHISPER_CLI_PATH}"
    if not WHISPER_MODEL_PATH.exists():
        return "MODEL_MISSING", f"Whisper model not found at {WHISPER_MODEL_PATH}"

    now = time.monotonic()
    if _cached_whisper_probe is not None and not force and (now - _cached_whisper_probe[0]) < 60.0:
        return _cached_whisper_probe[1], _cached_whisper_probe[2]

    try:
        res = subprocess.run(
            [str(WHISPER_CLI_PATH), "--help"],
            capture_output=True,
            text=True,
            timeout=3,
        )
        if res.returncode == 0 or "usage:" in (res.stdout + res.stderr).lower():
            result = ("READY", "whisper-cli.exe and ggml-base.en.bin operational.")
        else:
            combined = (res.stdout + res.stderr).strip()
            if "application control" in combined.lower():
                result = ("PERMISSION_DENIED", combined)
            else:
                result = ("ERROR", combined or f"whisper-cli.exe exited with code {res.returncode}")
    except OSError as exc:
        msg = str(exc)
        if getattr(exc, "winerror", None) == 4551 or "application control" in msg.lower():
            result = (
                "PERMISSION_DENIED",
                "Windows Application Control policy blocked unsigned whisper-cli.exe (WinError 4551).",
            )
        else:
            result = ("ERROR", msg)
    except Exception as exc:
        result = ("ERROR", str(exc))

    _cached_whisper_probe = (now, result[0], result[1])
    return result


def probe_sapi_stt_status(force: bool = False) -> tuple[bool, str]:
    global _cached_sapi_stt_probe
    if os.name != "nt":
        return False, "Windows SAPI unavailable on non-Windows host."
    now = time.monotonic()
    if _cached_sapi_stt_probe is not None and not force and (now - _cached_sapi_stt_probe[0]) < 120.0:
        return _cached_sapi_stt_probe[1], _cached_sapi_stt_probe[2]

    try:
        res = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "Add-Type -AssemblyName System.Speech; ([System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers() | Measure-Object).Count",
            ],
            capture_output=True,
            text=True,
            timeout=5,
        )
        count = int((res.stdout or "0").strip().splitlines()[-1])
        ok = count > 0
        detail = (
            f"Windows SAPI offline recognizer available ({count} installed)."
            if ok
            else "No Windows SAPI speech recognizer installed."
        )
    except Exception as exc:
        ok = False
        detail = f"Windows SAPI probe failed: {exc}"

    _cached_sapi_stt_probe = (now, ok, detail)
    return ok, detail


def _transcribe_with_whisper_cpp(wav_path: Path) -> str:
    res = subprocess.run(
        [
            str(WHISPER_CLI_PATH),
            "-m",
            str(WHISPER_MODEL_PATH),
            "-f",
            str(wav_path),
            "-nt",
            "-np",
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or f"whisper-cli exit {res.returncode}")
    lines = [line.strip() for line in res.stdout.splitlines() if line.strip()]
    return " ".join(lines).strip()


def _pad_wav_silence(wav_bytes: bytes, lead_ms: int = 280, tail_ms: int = 650) -> bytes:
    """Wrap mono PCM16 WAV audio with leading and trailing silence so offline recognizers do not clip boundaries."""
    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            nchannels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            framerate = wf.getframerate()
            frames = wf.readframes(wf.getnframes())
    except Exception:
        return wav_bytes

    if sampwidth != 2 or framerate <= 0:
        return wav_bytes

    samples = np.frombuffer(frames, dtype=np.int16)
    if nchannels > 1:
        samples = samples.reshape(-1, nchannels).mean(axis=1).astype(np.int16)

    lead_pad = np.zeros(int(framerate * (lead_ms / 1000.0)), dtype=np.int16)
    tail_pad = np.zeros(int(framerate * (tail_ms / 1000.0)), dtype=np.int16)
    padded = np.concatenate([lead_pad, samples, tail_pad])

    out = io.BytesIO()
    with wave.open(out, "wb") as wf_out:
        wf_out.setnchannels(1)
        wf_out.setsampwidth(2)
        wf_out.setframerate(framerate)
        wf_out.writeframes(padded.tobytes())
    return out.getvalue()


def _transcribe_with_windows_sapi(wav_path: Path, wakeword_only: bool = False) -> str:
    """Offline Windows SpeechRecognitionEngine fallback when whisper-cli.exe is policy-blocked."""
    phrases_ps = ",".join(f"'{p}'" for p in _PARI_GRAMMAR_PHRASES)
    escaped_wav = str(wav_path).replace("'", "''")
    dictation_block = "" if wakeword_only else """
if (-not $joined) {
  $rec2 = New-Object System.Speech.Recognition.SpeechRecognitionEngine($culture)
  $dictGrammar = New-Object System.Speech.Recognition.DictationGrammar
  $rec2.LoadGrammar($dictGrammar)
  $rec2.SetInputToWaveFile($wavPath)
  $seg2 = @()
  while ($true) {
    try {
      $r2 = $rec2.Recognize()
      if ($null -eq $r2) { break }
      if ($r2.Confidence -ge 0.12 -and $r2.Text) { $seg2 += $r2.Text }
    } catch {
      break
    }
  }
  $rec2.Dispose()
  $joined = ($seg2 -join ' ').Trim()
}
"""
    wake_only_flag = "$true" if wakeword_only else "$false"
    ps_script = f"""
Add-Type -AssemblyName System.Speech
$culture = New-Object System.Globalization.CultureInfo('en-US')
$wavPath = '{escaped_wav}'
$wakeOnly = {wake_only_flag}
$rec = New-Object System.Speech.Recognition.SpeechRecognitionEngine($culture)
$wakeChoices = New-Object System.Speech.Recognition.Choices(@('Hey PARI', 'Hey parry', 'Hey party', 'Hey perry', 'Hey barry', 'PARI', 'Parry'))
if ($wakeOnly) {{
  $gbWake = New-Object System.Speech.Recognition.GrammarBuilder($wakeChoices)
  $gbWake.Culture = $culture
  $gWake = New-Object System.Speech.Recognition.Grammar($gbWake)
  $gWake.Priority = 14
  $rec.LoadGrammar($gWake)
}} else {{
  $cmdChoices = New-Object System.Speech.Recognition.Choices(@({phrases_ps}))
  $gbCmd = New-Object System.Speech.Recognition.GrammarBuilder($cmdChoices)
  $gbCmd.Culture = $culture
  $gbWakeCmd = New-Object System.Speech.Recognition.GrammarBuilder($wakeChoices)
  $gbWakeCmd.Append($cmdChoices)
  $gbWakeCmd.Culture = $culture
  $g1 = New-Object System.Speech.Recognition.Grammar($gbCmd)
  $g1.Priority = 10
  $g2 = New-Object System.Speech.Recognition.Grammar($gbWakeCmd)
  $g2.Priority = 12
  $rec.LoadGrammar($g2)
  $rec.LoadGrammar($g1)
}}
$rec.SetInputToWaveFile($wavPath)
$minConf = if ($wakeOnly) {{ 0.18 }} else {{ 0.08 }}
$segments = @()
while ($true) {{
  try {{
    $r = $rec.Recognize()
    if ($null -eq $r) {{ break }}
    if ($r.Confidence -ge $minConf -and $r.Text) {{ $segments += $r.Text }}
  }} catch {{
    break
  }}
}}
$rec.Dispose()
$joined = ($segments -join ' ').Trim()
{dictation_block}
$joined = $joined -replace '(?i)^(hey\\s+)?(parry|party|perry|barry)\\b', 'Hey PARI'
$joined
"""
    res = subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps_script],
        capture_output=True,
        text=True,
        timeout=20,
    )
    return res.stdout.strip()


def recognize_wakeword_phrase(wav_bytes: bytes) -> tuple[str, str]:
    """Run local wake-word phrase detection (Whisper.cpp if allowed, else constrained offline SAPI grammar)."""
    padded_bytes = _pad_wav_silence(wav_bytes)
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp.write(padded_bytes)
        tmp_path = Path(tmp.name)

    try:
        whisper_status, _ = probe_whisper_status()
        if whisper_status == "READY":
            try:
                return _transcribe_with_whisper_cpp(tmp_path), "whisper_cpp"
            except Exception:
                pass
        try:
            return _transcribe_with_windows_sapi(tmp_path, wakeword_only=True), "sapi_wakeword_grammar"
        except Exception:
            return "", "unavailable"
    finally:
        tmp_path.unlink(missing_ok=True)


def transcribe_wav_bytes(wav_bytes: bytes) -> dict:
    if len(wav_bytes) < 64:
        return {
            "text": "",
            "unclear": True,
            "engine": "unavailable",
            "whisper_blocked_by_policy": False,
            "detail": "Audio payload too short. Please speak clearly.",
        }

    padded_bytes = _pad_wav_silence(wav_bytes)
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp.write(padded_bytes)
        tmp_path = Path(tmp.name)

    try:
        whisper_status, whisper_detail = probe_whisper_status()
        if whisper_status == "READY":
            try:
                text = _transcribe_with_whisper_cpp(tmp_path)
                return {
                    "text": text,
                    "unclear": len(text.strip()) < 2,
                    "engine": "whisper_cpp",
                    "whisper_blocked_by_policy": False,
                    "detail": (
                        "Transcribed locally via Whisper.cpp (ggml-base.en.bin)."
                        if text
                        else "Speech was unclear or silent. Please repeat."
                    ),
                }
            except Exception as exc:
                whisper_detail = str(exc)

        # Offline Windows SAPI fallback when whisper-cli.exe is policy-blocked
        try:
            text = _transcribe_with_windows_sapi(tmp_path)
            return {
                "text": text,
                "unclear": len(text.strip()) < 2,
                "engine": "windows_sapi_offline_fallback",
                "whisper_blocked_by_policy": whisper_status == "PERMISSION_DENIED",
                "detail": (
                    f"{whisper_detail} Used local Windows SAPI offline fallback."
                    if text
                    else f"{whisper_detail} Audio was unclear; please repeat."
                ),
            }
        except Exception as exc:
            return {
                "text": "",
                "unclear": True,
                "engine": "unavailable",
                "whisper_blocked_by_policy": whisper_status == "PERMISSION_DENIED",
                "detail": f"Whisper unavailable ({whisper_detail}); SAPI fallback failed: {exc}",
            }
    finally:
        tmp_path.unlink(missing_ok=True)
