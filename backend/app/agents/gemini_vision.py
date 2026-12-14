"""Gemini Vision integration with 2D spatial localization for LUNAR ECHO A1 Terrain Intelligence."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, Literal, Optional

import cv2
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, Field

from ..config import GEMINI_MODEL

from .a1_taxonomy import resolve_lunar_class
from .box_fusion import (
    compute_overlapping_tiles,
    fuse_and_deduplicate_detections,
    validate_and_clip_bbox,
)

PREFERRED_VISION_MODELS = [
    "gemini-2.5-flash",
    "gemini-3.7-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash",
]
_RESOLVED_MODEL_CACHE: Optional[str] = None


class GeminiHazardItem(BaseModel):
    category: Literal[
        "Crater",
        "Large crater",
        "Medium crater",
        "Complex crater",
        "Small crater",
        "Boulder",
        "Large boulder",
        "Small boulder",
        "Rock",
        "Rock cluster",
        "Surface depression",
        "Irregular terrain feature",
        "Unknown Terrain Feature",
        "Surface Hazard",
    ] = Field(
        description="Hazard class strictly chosen from the supported lunar taxonomy."
    )
    description: str = Field(description="Concise observation of this specific feature.")
    severity: Literal["low", "medium", "high"] = Field(description="Estimated hazard severity.")
    approximate_image_region: str = Field(
        description="Qualitative sector description (e.g., 'upper-left', 'center', 'lower-right')."
    )
    box_2d: Optional[list[int]] = Field(
        default=None,
        description=(
            "Tight 2D bounding box hugging the exact outer rim/edge of the individual object in [ymin, xmin, ymax, xmax] "
            "integers normalized 0..1000. Do NOT mark an interior crater shadow separately from its crater rim. "
            "Return null if exact boundaries cannot be visually localized."
        ),
    )


class GeminiTileDetections(BaseModel):
    hazards: list[GeminiHazardItem] = Field(
        default_factory=list,
        description="Distinct visible small craters, boulders, rocks, and rock clusters in this tile crop with tight box_2d.",
    )


class GeminiTerrainReport(BaseModel):
    is_lunar_surface: bool = Field(
        default=True,
        description="True only if the uploaded image actually depicts lunar or planetary regolith/cratered terrain.",
    )
    terrain_summary: str = Field(
        description="Overall qualitative visual summary of the lunar surface."
    )
    visible_features: list[str] = Field(
        default_factory=list,
        description="Bullet observations of visible craters, boulders, rocks, ridges, and shadows.",
    )
    landing_suitability_insights: list[str] = Field(
        default_factory=list,
        description="Qualitative insights explaining why smoother or shadowed areas warrant further inspection.",
    )
    key_risks: list[str] = Field(
        default_factory=list,
        description="Visible surface risks such as crater rims, boulder clusters, roughness, and shadows.",
    )
    limitations: list[str] = Field(
        default_factory=list,
        description="Limitations of 2D optical imagery (no DEM elevation, slope, or calibrated physical scale).",
    )
    hazards: list[GeminiHazardItem] = Field(
        default_factory=list,
        description="Distinct visible hazards (craters, boulders, rocks) localized with box_2d [ymin, xmin, ymax, xmax].",
    )
    candidate_regions: list[str] = Field(
        default_factory=list,
        description="Qualitative notes on relatively smooth areas appearing less hazardous.",
    )


def _get_api_key() -> str:
    return (os.getenv("GEMINI_API_KEY") or "").strip()


def _scrub_secret(msg: str) -> str:
    key = _get_api_key()
    if key and key in msg:
        return msg.replace(key, "[REDACTED]")
    return msg


def _strip_model_prefix(name: str) -> str:
    return name.removeprefix("models/").strip()


def _candidate_vision_models(client: genai.Client, allow_network_list: bool = False) -> list[str]:
    """Return ordered list of vision-capable Gemini models without blocking every call on models.list()."""
    global _RESOLVED_MODEL_CACHE
    configured = _strip_model_prefix(GEMINI_MODEL)
    base = [configured] + [m for m in PREFERRED_VISION_MODELS if m != configured]
    if _RESOLVED_MODEL_CACHE:
        return [_RESOLVED_MODEL_CACHE] + [m for m in base if m != _RESOLVED_MODEL_CACHE]
    if not allow_network_list and configured:
        return base
    try:
        available_names: list[str] = []
        for m in client.models.list():
            m_name = _strip_model_prefix(getattr(m, "name", "") or "")
            methods = set(getattr(m, "supported_actions", None) or [])
            if m_name and (not methods or "generateContent" in methods):
                available_names.append(m_name)
        filtered = [m for m in base if m in available_names]
        for candidate in available_names:
            if (
                candidate not in filtered
                and "gemini" in candidate
                and not any(skip in candidate for skip in ("embedding", "tts", "-image", "nano-banana"))
            ):
                filtered.append(candidate)
        if filtered:
            _RESOLVED_MODEL_CACHE = filtered[0]
            return filtered
    except Exception:
        pass
    return base


def select_supported_gemini_vision_model(client: genai.Client) -> str:
    """Inspect available Gemini models for the configured API key and pick the best vision-capable one."""
    return _candidate_vision_models(client)[0]


def inspect_gemini_status() -> dict[str, Any]:
    """Return non-secret Gemini configuration readiness without exposing the API key."""
    key = _get_api_key()
    configured = bool(key)
    active_model = _RESOLVED_MODEL_CACHE or _strip_model_prefix(GEMINI_MODEL)
    return {
        "configured": configured,
        "provider": "gemini_cloud",
        "model": active_model,
        "requires_internet": True,
        "status": "READY" if configured else "API_KEY_MISSING",
        "ui_status": "Online" if configured else "Offline",
        "message": (
            f"Cloud Gemini Vision API configured ({active_model}; requires internet connectivity)."
            if configured
            else "GEMINI_API_KEY is not set in backend/.env."
        ),
    }


def _classify_gemini_exception(exc: Exception) -> tuple[str, str]:
    raw = _scrub_secret(str(exc))
    lower = raw.lower()
    code = getattr(exc, "code", None)

    if code in (401, 403) or "api_key" in lower or "api key" in lower or "permission_denied" in lower or "unauthenticated" in lower:
        return "INVALID_API_KEY", "Gemini API key was rejected or lacks permission."
    if code == 429 or "quota" in lower or "resource_exhausted" in lower or "rate limit" in lower:
        return "QUOTA_EXCEEDED", "Gemini API quota or rate limit exceeded."
    if code == 404 or "not_found" in lower or "not found" in lower:
        return "MODEL_UNAVAILABLE", f"Configured Gemini model '{GEMINI_MODEL}' is unavailable for this API key."
    if code == 400 and ("image" in lower or "mime" in lower or "invalid" in lower):
        return "UNSUPPORTED_IMAGE_FORMAT", f"Gemini rejected the image payload: {raw[:220]}"
    if code in (408, 504) or "timeout" in lower or "timed out" in lower or "deadline" in lower or isinstance(exc, TimeoutError):
        return "TIMEOUT", "Gemini API request timed out."
    if any(k in lower for k in ("connect", "dns", "getaddrinfo", "name resolution", "network", "unreachable", "ssl")):
        return "NETWORK_UNAVAILABLE", "Network unavailable — could not reach Gemini cloud API."
    if isinstance(exc, genai_errors.APIError):
        return "API_ERROR", f"Gemini API error ({code}): {raw[:220]}"
    return "API_ERROR", f"Gemini inference failed: {raw[:220]}"


def _prepare_image_bytes(image_path: Path, max_dim: int = 2048) -> tuple[bytes, str]:
    """Encode image cleanly for Gemini API up to 2048px while preserving TIFF conversion."""
    img = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Unsupported or unreadable image format for Gemini vision input.")
    ih, iw = img.shape[:2]
    ext = image_path.suffix.lower()
    if ext in {".jpg", ".jpeg", ".png"} and max(iw, ih) <= max_dim:
        raw = image_path.read_bytes()
        if len(raw) <= 6 * 1024 * 1024:
            return raw, ("image/jpeg" if ext in {".jpg", ".jpeg"} else "image/png")
    if max(iw, ih) > max_dim:
        scale = float(max_dim) / float(max(iw, ih))
        img = cv2.resize(img, (int(round(iw * scale)), int(round(ih * scale))), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 92])
    if not ok:
        raise ValueError("Failed to encode image for Gemini API.")
    return buf.tobytes(), "image/jpeg"


def _encode_bgr_crop(crop_bgr: np.ndarray, max_dim: int = 1024) -> bytes:
    ih, iw = crop_bgr.shape[:2]
    if max(iw, ih) > max_dim:
        scale = float(max_dim) / float(max(iw, ih))
        crop_bgr = cv2.resize(crop_bgr, (int(round(iw * scale)), int(round(ih * scale))), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", crop_bgr, [cv2.IMWRITE_JPEG_QUALITY, 92])
    if not ok:
        raise ValueError("Failed to encode tile crop for Gemini Vision.")
    return buf.tobytes()


def _sanitize_box_2d(raw_box: Optional[list[int]], max_frac: float = 0.72) -> Optional[list[int]]:
    if not raw_box or len(raw_box) != 4:
        return None
    try:
        ymin, xmin, ymax, xmax = [int(v) for v in raw_box]
    except (TypeError, ValueError):
        return None
    ymin = max(0, min(995, ymin))
    xmin = max(0, min(995, xmin))
    ymax = max(ymin + 5, min(1000, ymax))
    xmax = max(xmin + 5, min(1000, xmax))
    if (ymax - ymin) < 6 or (xmax - xmin) < 6:
        return None
    # Reject degenerate oversized boxes covering most of the frame (>max_frac)
    if (ymax - ymin) > int(max_frac * 1000) and (xmax - xmin) > int(max_frac * 1000):
        return None
    return [ymin, xmin, ymax, xmax]


def _build_legacy_sections(report: GeminiTerrainReport) -> dict[str, str]:
    craters = [h for h in report.hazards if "crater" in h.category.lower()]
    boulders = [h for h in report.hazards if any(k in h.category.lower() for k in ("boulder", "rock"))]
    return {
        "visible_craters": (
            "; ".join(f"{h.description} ({h.approximate_image_region}, {h.severity})" for h in craters)
            if craters
            else "No discrete craters emphasized in Gemini detections."
        ),
        "visible_boulders_and_rocks": (
            "; ".join(f"{h.description} ({h.approximate_image_region}, {h.severity})" for h in boulders)
            if boulders
            else "No isolated boulders/rocks emphasized in Gemini detections."
        ),
        "surface_irregularities": "; ".join(report.visible_features[:6]) or report.terrain_summary,
        "potential_landing_concerns": "; ".join(report.key_risks) or report.terrain_summary,
        "areas_for_further_inspection": "; ".join(report.landing_suitability_insights) or "Inspect smooth optical patches.",
        "image_limitations": " | ".join(report.limitations),
        "candidate_regions_commentary": "; ".join(report.candidate_regions),
        "summary_text": report.terrain_summary,
    }


def explain_lunar_terrain_with_gemini(
    image_path: Path,
    a1_summary: dict[str, Any],
    candidates: list[dict[str, Any]],
    timeout_seconds: float = 45.0,
    mode: str = "standard",
) -> dict[str, Any]:
    """
    Send the uploaded image to Gemini Vision for structured terrain explanation and 2D box grounding
    [ymin, xmin, ymax, xmax] in 0..1000 coordinates. Returns validated structured JSON without inventing
    YOLO detector probabilities or DEM measurements.
    """
    t0 = time.perf_counter()
    api_key = _get_api_key()
    if not api_key:
        return {
            "provider": "gemini_cloud",
            "available": False,
            "status": "API_KEY_MISSING",
            "model": GEMINI_MODEL,
            "requires_internet": True,
            "duration_ms": 0,
            "error_code": "API_KEY_MISSING",
            "message": "GEMINI_API_KEY is not configured in backend/.env.",
            "structured_report": None,
            "sections": None,
            "explanation": None,
        }

    try:
        img_bytes, mime_type = _prepare_image_bytes(image_path)
    except ValueError as exc:
        return {
            "provider": "gemini_cloud",
            "available": False,
            "status": "UNSUPPORTED_IMAGE_FORMAT",
            "model": GEMINI_MODEL,
            "requires_internet": True,
            "duration_ms": 0,
            "error_code": "UNSUPPORTED_IMAGE_FORMAT",
            "message": str(exc),
            "structured_report": None,
            "sections": None,
            "explanation": None,
        }

    yolo_context = {
        "image_dimensions_px": a1_summary.get("image_dimensions_px"),
        "yolo_inference_ran": bool(a1_summary.get("yolo_inference_ran")),
        "yolo_model_status": a1_summary.get("yolo_status"),
        "yolo_detections_count": len(a1_summary.get("yolo_detections", [])),
    }

    prompt = (
        "You are A1 Terrain Intelligence Agent for LUNAR ECHO.\n"
        "Inspect the uploaded lunar image carefully with precision localization.\n"
        "1. First set is_lunar_surface=true ONLY if this image actually shows lunar/planetary surface terrain "
        "(craters, regolith, boulders, rocks). If it is a chart, UI screenshot, document, or unrelated scene, "
        "set is_lunar_surface=false, return hazards=[], candidate_regions=[], and explain honestly in terrain_summary and limitations.\n"
        "2. If it IS lunar surface terrain, localize BOTH MAJOR LARGE/COMPLEX CRATERS (hundreds of pixels wide, including deep "
        "central depressions, bright ejecta rims, and irregular crater chains) AND distinct small craters, boulders, rocks, and rock clusters "
        "(Large crater, Medium crater, Complex crater, Small crater, Boulder, Large boulder, Small boulder, Rock, Rock cluster, "
        "Surface depression, Irregular terrain feature, or Unknown Terrain Feature) — up to 24 distinct hazards. "
        "Each box_2d [ymin, xmin, ymax, xmax] (0..1000) MUST enclose the FULL visible crater rim (never just an inner shadow pocket), "
        "tightly hug that single object's boundary, never merge separate nearby objects, and not mark interior shadow separately from its rim.\n"
        "3. Populate clear bullet lists for visible_features, landing_suitability_insights, key_risks, candidate_regions, and limitations.\n"
        "4. STRICT HONESTY RULES: Never invent physical meters, DEM elevation, slopes, or geographic lat/lon.\n\n"
        f"Detector Context:\n{json.dumps(yolo_context)}"
    )

    chosen_model = _strip_model_prefix(GEMINI_MODEL)
    try:
        client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=int(timeout_seconds * 1000)),
        )
        candidate_models = _candidate_vision_models(client)
        chosen_model = candidate_models[0]
        response = None
        last_exc: Optional[Exception] = None

        for idx, model_candidate in enumerate(candidate_models[:4]):
            chosen_model = model_candidate
            try:
                response = client.models.generate_content(
                    model=model_candidate,
                    contents=[
                        types.Part.from_bytes(data=img_bytes, mime_type=mime_type),
                        prompt,
                    ],
                    config=types.GenerateContentConfig(
                        temperature=0.1,
                        max_output_tokens=3072,
                        response_mime_type="application/json",
                        response_schema=GeminiTerrainReport,
                    ),
                )
                break
            except Exception as exc:
                last_exc = exc
                err_code_tmp = getattr(exc, "code", None)
                lower_msg = _scrub_secret(str(exc)).lower()
                is_retriable = (
                    err_code_tmp in (404, 500, 502, 503, 504)
                    or "unavailable" in lower_msg
                    or "high demand" in lower_msg
                    or "not found" in lower_msg
                )
                if is_retriable and idx + 1 < len(candidate_models[:4]):
                    time.sleep(0.8)
                    continue
                raise

        if response is None and last_exc is not None:
            raise last_exc
        assert response is not None
        raw_text = (response.text or "").strip()
        if not raw_text:
            raise ValueError("Empty response from Gemini API.")

        parsed = json.loads(raw_text)
        validated = GeminiTerrainReport(**parsed)
        report_dict = validated.model_dump()

        # Sanitize bounding boxes strictly & keep backward-compatible 'type' alias
        clean_hazards: list[dict[str, Any]] = []
        for hz in report_dict.get("hazards", []):
            san_box = _sanitize_box_2d(hz.get("box_2d"))
            if not report_dict.get("is_lunar_surface", True):
                san_box = None
            hz_clean = {
                "category": hz["category"],
                "type": hz["category"],
                "description": hz["description"],
                "severity": hz["severity"],
                "approximate_image_region": hz["approximate_image_region"],
                "box_2d": san_box,
                "tile_id": "tile-full",
                "scale": 1.0,
                "confidence": None,
            }
            clean_hazards.append(hz_clean)

        # Optional 2x2 overlapping tiled Gemini visual sweep in high_recall mode for small craters/boulders/rocks
        tiles_scanned = 1
        raw_bgr = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
        if (
            mode == "high_recall"
            and report_dict.get("is_lunar_surface", True)
            and raw_bgr is not None
        ):
            orig_h, orig_w = raw_bgr.shape[:2]
            sub_w = max(256, int(round(orig_w * 0.62)))
            sub_h = max(256, int(round(orig_h * 0.62)))
            tile_defs = compute_overlapping_tiles(orig_w, orig_h, tile_size=max(sub_w, sub_h), overlap_ratio=0.25, max_tiles=5)
            local_tiles = [t for t in tile_defs if t.tile_id != "tile-full"][:4]
            if not local_tiles and max(orig_w, orig_h) >= 480:
                xs = [0, max(0, orig_w - sub_w)]
                ys = [0, max(0, orig_h - sub_h)]
                idx_t = 1
                for ty in sorted(set(ys)):
                    for tx in sorted(set(xs)):
                        local_tiles.append(
                            type(tile_defs[0])(
                                tile_id=f"tile-{idx_t:03d}",
                                x_offset=tx,
                                y_offset=ty,
                                width=min(sub_w, orig_w - tx),
                                height=min(sub_h, orig_h - ty),
                                scale=1.0,
                            )
                        )
                        idx_t += 1

            tile_client = genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(timeout=20000),
            )
            for tile in local_tiles:
                crop = raw_bgr[tile.y_offset : tile.y_offset + tile.height, tile.x_offset : tile.x_offset + tile.width]
                if crop.size == 0:
                    continue
                try:
                    crop_bytes = _encode_bgr_crop(crop, max_dim=1024)
                    tile_prompt = (
                        f"Tile crop {tile.tile_id} ({tile.width}x{tile.height} px) from a lunar surface image.\n"
                        "Find SMALL or MEDIUM individual craters, small boulders, isolated rocks, and rock clusters in THIS crop.\n"
                        "Return tight box_2d [ymin, xmin, ymax, xmax] (0..1000 in this tile) hugging each distinct object. "
                        "Avoid giant boxes (>55% of crop) and avoid marking crater shadow interiors separately from the crater rim."
                    )
                    t_resp = tile_client.models.generate_content(
                        model=chosen_model,
                        contents=[
                            types.Part.from_bytes(data=crop_bytes, mime_type="image/jpeg"),
                            tile_prompt,
                        ],
                        config=types.GenerateContentConfig(
                            temperature=0.1,
                            max_output_tokens=1536,
                            response_mime_type="application/json",
                            response_schema=GeminiTileDetections,
                        ),
                    )
                    t_raw = (t_resp.text or "").strip()
                    if not t_raw:
                        continue
                    t_valid = GeminiTileDetections(**json.loads(t_raw))
                    tiles_scanned += 1
                    for thz in t_valid.hazards:
                        sbox = _sanitize_box_2d(thz.box_2d, max_frac=0.60)
                        if not sbox:
                            continue
                        ty1, tx1, ty2, tx2 = sbox
                        # Map tile 0..1000 -> original image pixels -> original 0..1000 box_2d
                        ox1 = tile.x_offset + (tx1 / 1000.0) * tile.width
                        oy1 = tile.y_offset + (ty1 / 1000.0) * tile.height
                        ox2 = tile.x_offset + (tx2 / 1000.0) * tile.width
                        oy2 = tile.y_offset + (ty2 / 1000.0) * tile.height
                        clipped = validate_and_clip_bbox(ox1, oy1, ox2, oy2, orig_w, orig_h, min_side_px=6)
                        if clipped is None:
                            continue
                        gx1, gy1, gx2, gy2 = clipped
                        clean_hazards.append(
                            {
                                "category": thz.category,
                                "type": thz.category,
                                "description": thz.description,
                                "severity": thz.severity,
                                "approximate_image_region": thz.approximate_image_region or tile.tile_id,
                                "box_2d": [
                                    int(round((gy1 / orig_h) * 1000.0)),
                                    int(round((gx1 / orig_w) * 1000.0)),
                                    int(round((gy2 / orig_h) * 1000.0)),
                                    int(round((gx2 / orig_w) * 1000.0)),
                                ],
                                "tile_id": tile.tile_id,
                                "scale": round(max(orig_w / tile.width, orig_h / tile.height), 2),
                                "confidence": None,
                            }
                        )
                except Exception:
                    continue

            # Deduplicate overlapping boxes across full frame + tiles while keeping tightest distinct detections
            if len(clean_hazards) > 1:
                fusible: list[dict[str, Any]] = []
                for hz_c in clean_hazards:
                    b = hz_c.get("box_2d")
                    if not b:
                        continue
                    px_box = validate_and_clip_bbox(
                        (b[1] / 1000.0) * orig_w,
                        (b[0] / 1000.0) * orig_h,
                        (b[3] / 1000.0) * orig_w,
                        (b[2] / 1000.0) * orig_h,
                        orig_w,
                        orig_h,
                    )
                    if px_box is None:
                        continue
                    tax = resolve_lunar_class(hz_c["category"], list(px_box), (orig_w, orig_h))
                    # Slightly prefer local tile coordinates for tight boundaries when overlapping
                    pseudo_wt = 0.65 if hz_c.get("tile_id") != "tile-full" else 0.45
                    fusible.append(
                        {
                            **hz_c,
                            "class_group": tax["group"],
                            "source": "gemini_vision",
                            "x_min": px_box[0],
                            "y_min": px_box[1],
                            "x_max": px_box[2],
                            "y_max": px_box[3],
                            "confidence": pseudo_wt,  # Temporary weight only for WBF tie-breaking, stripped below!
                        }
                    )
                fused_g, _ = fuse_and_deduplicate_detections(
                    fusible,
                    image_width=orig_w,
                    image_height=orig_h,
                    wbf_iou_threshold=0.48,
                    nms_iou_threshold=0.45,
                )
                merged_hazards: list[dict[str, Any]] = []
                for fg in fused_g:
                    merged_hazards.append(
                        {
                            "category": fg["category"],
                            "type": fg["category"],
                            "description": fg["description"],
                            "severity": fg["severity"],
                            "approximate_image_region": fg["approximate_image_region"],
                            "box_2d": [
                                int(round((fg["y_min"] / orig_h) * 1000.0)),
                                int(round((fg["x_min"] / orig_w) * 1000.0)),
                                int(round((fg["y_max"] / orig_h) * 1000.0)),
                                int(round((fg["x_max"] / orig_w) * 1000.0)),
                            ],
                            "tile_id": fg.get("tile_id", "tile-full"),
                            "scale": fg.get("scale", 1.0),
                            "confidence": None,  # Gemini never fabricates YOLO confidence
                        }
                    )
                clean_hazards = merged_hazards

        report_dict["hazards"] = clean_hazards
        report_dict["tiles_scanned"] = tiles_scanned

        duration_ms = round((time.perf_counter() - t0) * 1000.0, 1)

        return {
            "provider": "gemini_cloud",
            "available": True,
            "status": "GEMINI_READY",
            "model": chosen_model,
            "requires_internet": True,
            "duration_ms": duration_ms,
            "error_code": None,
            "message": f"Cloud Gemini Vision analysis generated using {chosen_model}.",
            "structured_report": report_dict,
            "sections": _build_legacy_sections(validated),
            "explanation": validated.terrain_summary,
        }
    except (json.JSONDecodeError, ValueError) as exc:
        return {
            "provider": "gemini_cloud",
            "available": False,
            "status": "INVALID_MODEL_RESPONSE",
            "model": chosen_model,
            "requires_internet": True,
            "duration_ms": round((time.perf_counter() - t0) * 1000.0, 1),
            "error_code": "INVALID_MODEL_RESPONSE",
            "message": f"Gemini returned invalid or unparseable JSON: {_scrub_secret(str(exc))[:200]}",
            "structured_report": None,
            "sections": None,
            "explanation": None,
        }
    except Exception as exc:
        err_code, err_msg = _classify_gemini_exception(exc)
        return {
            "provider": "gemini_cloud",
            "available": False,
            "status": err_code,
            "model": chosen_model,
            "requires_internet": True,
            "duration_ms": round((time.perf_counter() - t0) * 1000.0, 1),
            "error_code": err_code,
            "message": err_msg,
            "structured_report": None,
            "sections": None,
            "explanation": None,
        }
