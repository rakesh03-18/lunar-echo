from __future__ import annotations

import base64
import json
import re
import shutil
from pathlib import Path
from typing import Any, Optional

import cv2
import httpx

from ..config import DATA_DIR, OLLAMA_BASE_URL, OLLAMA_MODEL

VISION_NAME_HINTS = ("vl", "vision", "llava", "minicpm-v", "moondream", "bakllava", "gemma3", "pixtral")
THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


def inspect_ollama_vision_status() -> dict[str, Any]:
    """
    Probe local Ollama service, installed models, vision capabilities, and free disk space.
    Does not trigger any model downloads.
    """
    base = OLLAMA_BASE_URL.rstrip("/")
    try:
        usage = shutil.disk_usage(str(DATA_DIR.anchor or Path.cwd()))
        disk_free_gb = round(usage.free / 1e9, 2)
    except Exception:
        disk_free_gb = None

    installed_models: list[str] = []
    vision_models: list[str] = []
    model_capabilities: dict[str, list[str]] = {}
    ollama_running = False
    error_detail: Optional[str] = None

    try:
        with httpx.Client(timeout=3.0, trust_env=False) as client:
            tags_resp = client.get(f"{base}/api/tags")
            tags_resp.raise_for_status()
            ollama_running = True
            for item in tags_resp.json().get("models", []):
                name = str(item.get("name", "")).strip()
                if not name:
                    continue
                installed_models.append(name)
                caps: list[str] = []
                try:
                    show_resp = client.post(f"{base}/api/show", json={"name": name})
                    if show_resp.status_code == 200:
                        raw_caps = show_resp.json().get("capabilities") or []
                        caps = [str(c).lower() for c in raw_caps]
                except Exception:
                    caps = []
                model_capabilities[name] = caps
                is_vision = ("vision" in caps) or any(h in name.lower() for h in VISION_NAME_HINTS)
                if is_vision:
                    vision_models.append(name)
    except Exception as exc:
        error_detail = str(exc)

    text_model_available = any(
        m == OLLAMA_MODEL or m.startswith(f"{OLLAMA_MODEL}:") for m in installed_models
    )

    if not ollama_running:
        return {
            "ollama_running": False,
            "vision_available": False,
            "status": "OLLAMA_DISCONNECTED",
            "installed_models": [],
            "vision_models": [],
            "active_vision_model": None,
            "text_model_available": False,
            "model_capabilities": {},
            "disk_free_gb": disk_free_gb,
            "recommended_vision_model": "qwen2.5vl:3b",
            "install_command": "ollama pull qwen2.5vl:3b",
            "storage_requirement": "~3.2 GB (qwen2.5vl:3b) or ~6.0 GB (qwen2.5vl:7b)",
            "message": f"Local Ollama server is not reachable at {base}: {error_detail}",
        }

    if vision_models:
        return {
            "ollama_running": True,
            "vision_available": True,
            "status": "VISION_READY",
            "installed_models": installed_models,
            "vision_models": vision_models,
            "active_vision_model": vision_models[0],
            "text_model_available": text_model_available,
            "model_capabilities": model_capabilities,
            "disk_free_gb": disk_free_gb,
            "recommended_vision_model": vision_models[0],
            "install_command": None,
            "storage_requirement": None,
            "message": f"Local vision-capable Ollama model ready ({vision_models[0]}).",
        }

    return {
        "ollama_running": True,
        "vision_available": False,
        "status": "VISION_MODEL_NOT_INSTALLED",
        "installed_models": installed_models,
        "vision_models": [],
        "active_vision_model": None,
        "text_model_available": text_model_available,
        "model_capabilities": model_capabilities,
        "disk_free_gb": disk_free_gb,
        "recommended_vision_model": "qwen2.5vl:3b",
        "install_command": "ollama pull qwen2.5vl:3b",
        "storage_requirement": "~3.2 GB (qwen2.5vl:3b) or ~6.0 GB (qwen2.5vl:7b)",
        "message": (
            f"Ollama is running with {', '.join(installed_models) or 'no models'}, "
            "none of which support direct image input (qwen3:4b is text-only). "
            "Install a vision-capable model such as qwen2.5vl:3b (~3.2 GB) or qwen2.5vl:7b (~6.0 GB) before enabling visual AI explanations."
        ),
    }


def generate_vision_terrain_explanation(
    image_path: Path,
    a1_detections_summary: dict[str, Any],
    candidate_zones: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    If a vision-capable local Ollama model is installed, send the uploaded lunar image + structured A1 detections
    to generate a grounded terrain explanation. Never fabricates an explanation if no vision model is available.
    """
    status = inspect_ollama_vision_status()
    if not status["vision_available"] or not status["active_vision_model"]:
        return {
            **status,
            "explanation": None,
            "sections": None,
            "duration_ms": 0,
        }

    model_name = str(status["active_vision_model"])
    # Resize vision input to <= 448px JPEG in memory so 3B multimodal inference stays fast & low-RAM
    img = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if img is not None:
        ih, iw = img.shape[:2]
        if max(iw, ih) > 448:
            scale = 448.0 / float(max(iw, ih))
            img = cv2.resize(img, (int(round(iw * scale)), int(round(ih * scale))), interpolation=cv2.INTER_AREA)
        ok, jpg_buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])
        raw_for_vlm = jpg_buf.tobytes() if ok else image_path.read_bytes()
    else:
        raw_for_vlm = image_path.read_bytes()
    image_b64 = base64.b64encode(raw_for_vlm).decode("ascii")

    compact_context = {
        "image_dimensions_px": a1_detections_summary.get("image_dimensions_px"),
        "detection_mode": a1_detections_summary.get("detection_mode"),
        "total_hazards": a1_detections_summary.get("total_hazards"),
        "crater_count": a1_detections_summary.get("crater_count"),
        "boulder_count": a1_detections_summary.get("boulder_count"),
        "other_hazard_count": a1_detections_summary.get("other_hazard_count"),
        "sample_detections": [
            {
                "id": d["id"],
                "label": d["label"],
                "center_px": d["center_px"],
                "confidence": d["confidence"],
            }
            for d in a1_detections_summary.get("all_detections", [])[:15]
        ],
        "candidate_regions": [
            {
                "name": z["name"],
                "center_px": z["center_px"],
                "nearby_hazards": z["nearby_hazard_count"],
                "nearest_hazard_px": z.get("nearest_hazard_px", z.get("nearest_hazard_edge_px")),
            }
            for z in candidate_zones
        ],
    }

    system_prompt = (
        "You are A1's local multimodal Terrain Intelligence explainer for LUNAR ECHO. "
        "Inspect the uploaded lunar image alongside the structured detector results. "
        "Return clear readable text covering: "
        "(1) What hazards were detected and visible terrain characteristics, "
        "(2) Where hazards appear in the image, "
        "(3) Why those hazards may be dangerous to a lunar lander, "
        "(4) Which areas need additional investigation, and "
        "(5) Limitations of 2D image analysis. "
        "STRICT RULES: Never invent crater counts, boulder counts, coordinates, physical meters, elevation values, or landing safety percentages not present in the structured data."
    )
    user_prompt = f"Structured A1 Detection Context:\n{json.dumps(compact_context)}"

    try:
        with httpx.Client(timeout=120.0, trust_env=False) as client:
            resp = client.post(
                f"{OLLAMA_BASE_URL.rstrip('/')}/api/chat",
                json={
                    "model": model_name,
                    "stream": False,
                    "keep_alive": "5m",
                    "options": {"num_predict": 200, "num_ctx": 2048, "temperature": 0.15},
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt, "images": [image_b64]},
                    ],
                },
            )
            resp.raise_for_status()
            payload = resp.json()
            text = THINK_RE.sub("", payload.get("message", {}).get("content", "")).strip()
            duration_ms = int((payload.get("total_duration") or 0) / 1_000_000)
            return {
                **status,
                "explanation": text or "Vision model returned an empty response.",
                "duration_ms": duration_ms,
            }
    except Exception as exc:
        return {
            **status,
            "vision_available": False,
            "status": "VISION_INFERENCE_ERROR",
            "message": f"Ollama vision inference failed on {model_name}: {exc}",
            "explanation": None,
            "duration_ms": 0,
        }
