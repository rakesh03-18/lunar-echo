"""Unified A1 Terrain Intelligence Service: Multi-Scale Tiled YOLO + Gemini Verification + SQLite Persistence."""
from __future__ import annotations

import base64
import json
import math
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import cv2
import numpy as np

from ..config import REPORTS_DIR
from ..store import (
    ensure_analysis_run,
    generate_run_id,
    get_artifact,
    list_agent_outputs,
    save_agent_output,
)
from ..store_a1 import get_a1_detections_from_db, save_a1_normalized_records
from ..training.lunar_dataset import (
    get_training_pipeline_status,
    save_unverified_gemini_preannotation,
)
from .a1_taxonomy import (
    CANONICAL_CLASSES,
    DEFAULT_CLASS_CONF_THRESHOLDS,
    HIGH_CONFIDENCE_FLOOR,
    HIGH_RECALL_CLASS_CONF_THRESHOLDS,
    get_inference_config,
    resolve_lunar_class,
)
from .a1_terrain import store_uploaded_lunar_image
from .a2_registration import extract_image_georeferencing
from .box_fusion import compute_iou, validate_and_clip_bbox
from .candidate_validator import validate_and_generate_candidates
from .gemini_vision import explain_lunar_terrain_with_gemini, inspect_gemini_status
from .integrated_analysis import _compute_image_masks_for_zones
from .ollama_vision import generate_vision_terrain_explanation, inspect_ollama_vision_status
from .verification import cross_verify_detections, extract_opencv_visual_observations
from .yolo_detector import (
    CATEGORY_COLORS_BGR,
    assess_image_quality_and_views,
    compute_sha256_bytes,
    draw_yolo_detections_on_image,
    inspect_lunar_yolo_model,
    run_lunar_yolo_detection,
)

MAX_IMAGE_BYTES = 25 * 1024 * 1024  # 25 MB upload limit
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}
CANDIDATE_NAMES = ["Site Alpha", "Site Bravo", "Site Charlie"]


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _encode_image_data_url(path: Path, max_dim: int = 1280, quality: int = 82) -> Optional[str]:
    """Encode a compact web-safe JPEG data URL so serverless images survive ephemeral /tmp across microVMs."""
    try:
        if not path.exists():
            return None
        img = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if img is None:
            return None
        h, w = img.shape[:2]
        if max(h, w) > max_dim:
            scale = max_dim / float(max(h, w))
            img = cv2.resize(img, (max(1, int(round(w * scale))), max(1, int(round(h * scale)))), interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)])
        if not ok:
            return None
        b64 = base64.b64encode(buf.tobytes()).decode("ascii")
        return f"data:image/jpeg;base64,{b64}"
    except Exception:
        return None


def _build_a1_image_data_urls(orig_path: Path, rendered_files: dict[str, str]) -> dict[str, Optional[str]]:
    """Build compact JPEG data URLs bounded safely below serverless response limits without duplicate payloads."""
    orig_url = _encode_image_data_url(orig_path, max_dim=1152, quality=80)
    ann_path = REPORTS_DIR / rendered_files["annotated"]
    ann_url = _encode_image_data_url(ann_path, max_dim=1152, quality=80)
    ovl_path = REPORTS_DIR / rendered_files["overlay"]
    ovl_url = _encode_image_data_url(ovl_path, max_dim=1152, quality=78)

    total_len = sum(len(x) for x in (orig_url, ann_url, ovl_url) if x)
    if total_len > 1_400_000:
        ovl_url = None
        total_len = sum(len(x) for x in (orig_url, ann_url) if x)
    if total_len > 1_400_000:
        orig_url = _encode_image_data_url(orig_path, max_dim=900, quality=72)
        ann_url = _encode_image_data_url(ann_path, max_dim=900, quality=72)

    return {
        "original": orig_url,
        "hazard_overlay": ovl_url,
        "annotated": ann_url,
    }


def _draw_dashed_rect(
    canvas: np.ndarray,
    pt1: tuple[int, int],
    pt2: tuple[int, int],
    color: tuple[int, int, int],
    thickness: int = 2,
    dash_len: int = 10,
) -> None:
    x1, y1 = pt1
    x2, y2 = pt2
    edges = [
        ((x1, y1), (x2, y1)),
        ((x2, y1), (x2, y2)),
        ((x2, y2), (x1, y2)),
        ((x1, y2), (x1, y1)),
    ]
    for (sx, sy), (ex, ey) in edges:
        dist = math.hypot(ex - sx, ey - sy)
        if dist <= 1:
            continue
        steps = max(1, int(dist / dash_len))
        for i in range(0, steps, 2):
            t0 = i / steps
            t1 = min(1.0, (i + 1) / steps)
            p0 = (int(round(sx + (ex - sx) * t0)), int(round(sy + (ey - sy) * t0)))
            p1 = (int(round(sx + (ex - sx) * t1)), int(round(sy + (ey - sy) * t1)))
            cv2.line(canvas, p0, p1, color, thickness, cv2.LINE_AA)


def _compute_optical_texture_stats(mask_flags: np.ndarray) -> tuple[np.ndarray, dict[str, float]]:
    h, w = mask_flags.shape
    total = max(1, h * w)
    shadow = (mask_flags & 1) > 0
    rough = (mask_flags & 2) > 0

    seg = np.zeros((h, w), dtype=np.uint8)
    seg[rough] = 2
    seg[shadow] = 1

    shadow_pct = round(float(np.sum(seg == 1)) / total * 100.0, 2)
    rough_pct = round(float(np.sum(seg == 2)) / total * 100.0, 2)
    nominal_pct = round(max(0.0, 100.0 - shadow_pct - rough_pct), 2)
    return seg, {
        "nominal_pct": nominal_pct,
        "deep_shadow_pct": shadow_pct,
        "high_roughness_pct": rough_pct,
        "hazard_footprint_pct": round(shadow_pct + rough_pct, 2),
    }


def _convert_gemini_hazards_to_detections(
    gemini_hazards: list[dict[str, Any]],
    orig_w: int,
    orig_h: int,
    model_name: Optional[str],
) -> list[dict[str, Any]]:
    """
    Convert Gemini [ymin, xmin, ymax, xmax] (0..1000) into authoritative original-image pixel records.
    Always preserves source='gemini_vision' and confidence=None (never imitates YOLO confidence).
    """
    localized: list[dict[str, Any]] = []
    min_dim = max(1, min(orig_w, orig_h))

    for idx, hz in enumerate(gemini_hazards, start=1):
        box_2d = hz.get("box_2d")
        if not box_2d or len(box_2d) != 4:
            continue
        ymin_n, xmin_n, ymax_n, xmax_n = box_2d
        clipped = validate_and_clip_bbox(
            (xmin_n / 1000.0) * orig_w,
            (ymin_n / 1000.0) * orig_h,
            (xmax_n / 1000.0) * orig_w,
            (ymax_n / 1000.0) * orig_h,
            orig_w,
            orig_h,
            min_side_px=6,
        )
        if clipped is None:
            continue

        x1, y1, x2, y2 = clipped
        raw_cat = str(hz.get("category") or hz.get("type") or "unknown_terrain_feature").strip()
        tax = resolve_lunar_class(raw_cat, [x1, y1, x2, y2], (orig_w, orig_h))
        cx = round((x1 + x2) / 2.0, 1)
        cy = round((y1 + y2) / 2.0, 1)
        diam_px = round(float(max(x2 - x1, y2 - y1)), 1)
        rel_diam = diam_px / float(min_dim)
        if rel_diam > 0.78:
            # Skip unlocalized giant image-wide guesses cleanly
            continue

        det_id = f"GEM-{idx:04d}"
        norm_bbox = {
            "x_min": round(x1 / orig_w, 5),
            "y_min": round(y1 / orig_h, 5),
            "x_max": round(x2 / orig_w, 5),
            "y_max": round(y2 / orig_h, 5),
        }

        localized.append(
            {
                "detection_id": det_id,
                "id": det_id,
                "class_id": tax["class_id"],
                "class_name": tax["class_name"],
                "kind": tax["class_name"],
                "label": tax["display_name"],
                "raw_model_class": raw_cat,
                "severity": str(hz.get("severity") or "medium").lower(),
                "bbox": {"x_min": x1, "y_min": y1, "x_max": x2, "y_max": y2},
                "bbox_px": [x1, y1, x2, y2],
                "image_width": orig_w,
                "image_height": orig_h,
                "scale_type": tax["size_tier"],
                "normalized_bbox": norm_bbox,
                "center_px": [cx, cy],
                "normalized_center": [round(cx / orig_w, 5), round(cy / orig_h, 5)],
                "diameter_px": diam_px,
                "diameter_m": None,
                "confidence": None,
                "confidence_available": False,
                "source": "gemini_vision",
                "detection_source": f"Gemini Vision ({model_name or 'cloud'})",
                "detector": f"Gemini Vision ({model_name or 'cloud'})",
                "model_version": model_name,
                "tile_id": hz.get("tile_id", "tile-full"),
                "scale": float(hz.get("scale", 1.0)),
                "segmentation_available": False,
                "segmentation_mask_ref": None,
                "verification_status": "unverified",
                "review_required": True,
                "uncertain": True,
                "uncertainty_reasons": [
                    "Localized via Gemini Vision rather than calibrated YOLO weights (no pixel segmentation mask)."
                ],
                "segmentation_mask": None,
                "attributes": {
                    "size_tier": tax["size_tier"],
                    "approximate_image_region": hz.get("approximate_image_region", ""),
                },
                "approximate_image_region": hz.get("approximate_image_region", ""),
                "observation": hz.get("description", ""),
            }
        )
    return localized


def _find_preliminary_candidates(
    orig_w: int,
    orig_h: int,
    mask_flags_scaled: np.ndarray,
    detections: list[dict[str, Any]],
    is_lunar_surface: bool,
    analysis_ran: bool,
    min_separation_px: Optional[int] = None,
) -> dict[str, Any]:
    """
    Evaluate candidate regions strictly in original image coordinates [0..orig_w, 0..orig_h]
    against actual hazard bounding boxes with exclusion margins, counting nearby large craters
    and boulder clusters cleanly. Never fabricates candidates when evidence is insufficient.
    """
    min_dim = max(1, min(orig_w, orig_h))
    r_zone = max(24, min(96, int(min_dim * 0.055)))
    min_sep = int(min_separation_px) if min_separation_px is not None else max(12, int(min_dim * 0.025))
    min_site_spacing = max(int(r_zone * 2.5), int(min_dim * 0.18))

    if not analysis_ran or not is_lunar_surface:
        return {
            "zones": [],
            "zone_radius_px": r_zone,
            "min_separation_px": min_sep,
            "clearance_basis": "UNSUPPORTED_TERRAIN",
            "insufficiency_reason": "No suitable candidate regions identified. Further analysis required.",
        }

    if len(detections) == 0:
        return {
            "zones": [],
            "zone_radius_px": r_zone,
            "min_separation_px": min_sep,
            "clearance_basis": "INSUFFICIENT_HAZARD_EVIDENCE",
            "insufficiency_reason": (
                "No hazards detected to anchor clearance validation (zero detections cannot verify terrain safety). "
                "Further analysis or trained lunar YOLO model required."
            ),
        }

    margin = r_zone + 10
    if orig_w <= margin * 2 or orig_h <= margin * 2:
        return {
            "zones": [],
            "zone_radius_px": r_zone,
            "min_separation_px": min_sep,
            "clearance_basis": "IMAGE_TOO_SMALL",
            "insufficiency_reason": "No suitable candidate regions identified. Further analysis required.",
        }

    mh, mw = mask_flags_scaled.shape
    sx = mw / float(orig_w)
    sy = mh / float(orig_h)

    step = max(14, int(min_dim / 26))
    xs = list(range(margin, orig_w - margin + 1, step))
    ys = list(range(margin, orig_h - margin + 1, step))

    haz_records: list[dict[str, Any]] = []
    for d in detections:
        b = d["bbox"]
        diam = float(max(b["x_max"] - b["x_min"], b["y_max"] - b["y_min"]))
        haz_records.append(
            {
                "id": d.get("detection_id") or d.get("id"),
                "x1": float(b["x_min"]),
                "y1": float(b["y_min"]),
                "x2": float(b["x_max"]),
                "y2": float(b["y_max"]),
                "cname": str(d.get("class_name", "")),
                "label": str(d.get("label", d.get("class_name", "Hazard"))),
                "sev": str(d.get("severity", "medium")),
                "source": str(d.get("source", "unknown")),
                "confidence": d.get("confidence"),
                "diam": diam,
            }
        )

    large_crater_cutoff = min_dim * 0.12
    scored_candidates: list[dict[str, Any]] = []

    for cy in ys:
        for cx in xs:
            zx1 = max(0, int(cx - r_zone))
            zy1 = max(0, int(cy - r_zone))
            zx2 = min(orig_w, int(cx + r_zone))
            zy2 = min(orig_h, int(cy + r_zone))

            mx1 = max(0, min(mw - 1, int(round(zx1 * sx))))
            my1 = max(0, min(mh - 1, int(round(zy1 * sy))))
            mx2 = max(mx1 + 1, min(mw, int(round(zx2 * sx))))
            my2 = max(my1 + 1, min(mh, int(round(zy2 * sy))))
            patch = mask_flags_scaled[my1:my2, mx1:mx2]
            area_px = max(1, int(patch.size))
            shadow_pct = float(np.sum((patch & 1) > 0)) / area_px * 100.0
            rough_pct = float(np.sum((patch & 2) > 0)) / area_px * 100.0
            if shadow_pct >= 35.0:
                continue

            overlap_major_cnt = 0
            overlap_minor_cnt = 0
            nearby_cnt = 0
            nearby_large_craters = 0
            nearby_boulder_clusters = 0
            nearest_edge = float(min_dim)
            nearby_hazards_here: list[dict[str, Any]] = []

            for hr in haz_records:
                dx = max(0.0, max(hr["x1"] - zx2, zx1 - hr["x2"]))
                dy = max(0.0, max(hr["y1"] - zy2, zy1 - hr["y2"]))
                box_dist = math.hypot(dx, dy)
                if box_dist < nearest_edge:
                    nearest_edge = box_dist

                conf_v = hr["confidence"]
                is_major = (
                    hr["sev"] == "high"
                    or hr["diam"] >= large_crater_cutoff
                    or conf_v is None
                    or float(conf_v) >= 0.55
                )
                req_buffer = float(min_sep if is_major else max(3, min_sep // 3))
                if box_dist <= req_buffer:
                    if is_major:
                        overlap_major_cnt += 1
                    else:
                        overlap_minor_cnt += 1
                if box_dist <= float(max(min_sep * 2, r_zone * 1.25)):
                    nearby_cnt += 1
                    nearby_hazards_here.append(
                        {
                            "detection_id": hr["id"],
                            "class_name": hr["cname"],
                            "label": hr["label"],
                            "source": hr["source"],
                            "distance_px": round(box_dist, 1),
                        }
                    )
                    if "crater" in hr["cname"] and (hr["cname"] == "large_crater" or hr["diam"] >= large_crater_cutoff):
                        nearby_large_craters += 1
                    if "boulder" in hr["cname"] or hr["cname"] == "rock_cluster":
                        nearby_boulder_clusters += 1

            # Require strict zero overlap with major/high-confidence hazards
            if overlap_major_cnt > 0:
                continue

            suitability_score = (
                min(60.0, nearest_edge * 0.8)
                - overlap_minor_cnt * 12.0
                - nearby_cnt * 6.5
                - nearby_large_craters * 6.0
                - rough_pct * 0.75
                - shadow_pct * 1.1
            )
            suitability_level = (
                "High"
                if overlap_minor_cnt == 0 and nearby_cnt <= 1 and shadow_pct < 12.0 and rough_pct < 16.0
                else ("Moderate" if shadow_pct < 24.0 else "Low")
            )
            classification = "Preliminary image-based candidate region — requires terrain and DEM validation."

            advantages = [
                f"Zero overlap with major/high-confidence hazards (nearest hazard edge {nearest_edge:.1f} px).",
                f"Optical shadow inside region is {shadow_pct:.1f}% (<35% cutoff) with texture roughness {rough_pct:.1f}%.",
            ]
            concerns = []
            if nearby_cnt > 0:
                concerns.append(f"{nearby_cnt} detected hazard(s) lie within proximity search margin around this region.")
            if overlap_minor_cnt > 0:
                concerns.append(f"{overlap_minor_cnt} lower-confidence feature(s) touch the boundary and require closer inspection.")
            if not concerns:
                concerns.append("Zero nearby boxes detected, though sub-resolution rocks or undetected hazards cannot be ruled out without DEM.")

            reasons = advantages + [
                f"Nearby large craters: {nearby_large_craters}; nearby boulders/clusters: {nearby_boulder_clusters}."
            ]

            scored_candidates.append(
                {
                    "center_px": [int(cx), int(cy)],
                    "normalized_center": [round(cx / orig_w, 5), round(cy / orig_h, 5)],
                    "bbox_px": [zx1, zy1, zx2, zy2],
                    "bbox": {"x_min": zx1, "y_min": zy1, "x_max": zx2, "y_max": zy2},
                    "radius_px": r_zone,
                    "nearby_hazard_count": nearby_cnt,
                    "inside_hazard_count": overlap_major_cnt + overlap_minor_cnt,
                    "nearby_large_craters": nearby_large_craters,
                    "nearby_boulder_clusters": nearby_boulder_clusters,
                    "nearby_hazards": sorted(nearby_hazards_here, key=lambda h: h["distance_px"])[:10],
                    "nearest_hazard_px": round(nearest_edge, 1),
                    "shadow_pct": round(shadow_pct, 2),
                    "roughness_pct": round(rough_pct, 2),
                    "suitability_level": suitability_level,
                    "suitability_classification": classification,
                    "assessment_status": classification,
                    "suitability_score": round(suitability_score, 2),
                    "selection_reasons": reasons,
                    "advantages": advantages,
                    "concerns": concerns,
                }
            )

    scored_candidates.sort(key=lambda c: c["suitability_score"], reverse=True)
    selected: list[dict[str, Any]] = []
    for cand in scored_candidates:
        cx, cy = cand["center_px"]
        if any(math.hypot(cx - s["center_px"][0], cy - s["center_px"][1]) < min_site_spacing for s in selected):
            continue
        idx = len(selected)
        missing_lims = [
            "DEM elevation and slope angle unavailable from 2D optical image (run A2 with DEM upload)",
            "Calibrated meters-per-pixel physical scale & lunar coordinates unavailable",
            "Missing detections do not prove safety — sub-resolution rocks require closer validation",
        ]
        selected.append(
            {
                "candidate_id": f"SITE-{idx + 1:03d}",
                "display_name": CANDIDATE_NAMES[idx],
                "name": CANDIDATE_NAMES[idx],
                "image_bbox": cand["bbox"],
                "center_px": cand["center_px"],
                "normalized_center": cand["normalized_center"],
                "bbox": cand["bbox"],
                "bbox_px": cand["bbox_px"],
                "radius_px": cand["radius_px"],
                "nearby_hazard_count": cand["nearby_hazard_count"],
                "inside_hazard_count": cand["inside_hazard_count"],
                "nearby_large_craters": cand["nearby_large_craters"],
                "nearby_boulder_clusters": cand["nearby_boulder_clusters"],
                "nearby_hazards": cand["nearby_hazards"],
                "nearest_hazard_px": cand["nearest_hazard_px"],
                "clearance_basis": "EXCLUSION_MARGIN_BBOX_CLEARANCE",
                "shadow_pct": cand["shadow_pct"],
                "roughness_pct": cand["roughness_pct"],
                "suitability_status": "preliminary",
                "data_quality": "available",
                "suitability_level": cand["suitability_level"],
                "suitability_classification": cand["suitability_classification"],
                "assessment_status": cand["assessment_status"],
                "evidence": cand["selection_reasons"],
                "advantages": cand["advantages"],
                "concerns": cand["concerns"],
                "selection_reasons": cand["selection_reasons"],
                "missing_terrain_info": missing_lims,
                "limitations": missing_lims,
                "note": "Preliminary image-based candidate region — requires terrain and DEM validation.",
            }
        )
        if len(selected) >= 3:
            break

    insufficiency_reason: Optional[str] = None
    if len(selected) == 0:
        insufficiency_reason = "No suitable candidate regions identified. Further analysis required."
    elif len(selected) < 3:
        insufficiency_reason = (
            f"Only {len(selected)} non-overlapping candidate region(s) satisfied the {min_sep}px hazard exclusion margin."
        )

    return {
        "zones": selected,
        "zone_radius_px": r_zone,
        "min_separation_px": min_sep,
        "clearance_basis": "EXCLUSION_MARGIN_BBOX_CLEARANCE",
        "insufficiency_reason": insufficiency_reason,
    }


def _render_visual_annotations(
    analysis_id: str,
    orig_bgr: np.ndarray,
    detections: list[dict[str, Any]],
    candidates: list[dict[str, Any]],
    seg_scaled: np.ndarray,
    exclusion_zones: Optional[list[dict[str, Any]]] = None,
) -> dict[str, str]:
    """Render annotated PNG in original dimensions with major exclusion buffers & passing green candidates only."""
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    h, w = orig_bgr.shape[:2]

    base_canvas = orig_bgr.copy()
    if exclusion_zones:
        excl_layer = base_canvas.copy()
        for ez in exclusion_zones:
            if not ez.get("is_major"):
                continue
            eb = ez["exclusion_bbox"]
            cv2.rectangle(excl_layer, (eb["x_min"], eb["y_min"]), (eb["x_max"], eb["y_max"]), (45, 45, 220), -1)
        base_canvas = cv2.addWeighted(base_canvas, 0.84, excl_layer, 0.16, 0)

    hazard_canvas = draw_yolo_detections_on_image(base_canvas, detections)
    overlay_name = f"a1_overlay_{analysis_id}.png"
    cv2.imwrite(str(REPORTS_DIR / overlay_name), hazard_canvas)

    combined = hazard_canvas.copy()
    green = (94, 197, 34)
    if candidates:
        fill_layer = combined.copy()
        for cand in candidates:
            x1, y1, x2, y2 = cand["bbox_px"]
            cv2.rectangle(fill_layer, (x1, y1), (x2, y2), green, -1)
        combined = cv2.addWeighted(combined, 0.85, fill_layer, 0.15, 0)

        for cand in candidates:
            x1, y1, x2, y2 = cand["bbox_px"]
            _draw_dashed_rect(combined, (x1, y1), (x2, y2), green, thickness=max(2, w // 450), dash_len=10)
            label = f"{cand['name']} (Preliminary Candidate)"
            (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.44, 1)
            lx = max(4, min(w - tw - 8, x1))
            ly = max(th + 6, y1 - 4)
            cv2.rectangle(combined, (lx, ly - th - 5), (min(w - 1, lx + tw + 6), ly + 2), (22, 110, 42), -1)
            cv2.putText(combined, label, (lx + 3, ly - 2), cv2.FONT_HERSHEY_SIMPLEX, 0.44, (235, 255, 240), 1, cv2.LINE_AA)

    cand_name = f"a1_annotated_{analysis_id}.png"
    cv2.imwrite(str(REPORTS_DIR / cand_name), combined)

    seg_full = cv2.resize(seg_scaled, (w, h), interpolation=cv2.INTER_NEAREST)
    seg_bgr = np.zeros((h, w, 3), dtype=np.uint8)
    seg_bgr[seg_full == 0] = (34, 22, 12)
    seg_bgr[seg_full == 1] = (22, 115, 249)
    seg_bgr[seg_full == 2] = (238, 211, 34)
    seg_blend = cv2.addWeighted(orig_bgr, 0.40, seg_bgr, 0.60, 0)
    seg_name = f"a1_texture_{analysis_id}.png"
    cv2.imwrite(str(REPORTS_DIR / seg_name), seg_blend)

    return {
        "overlay": overlay_name,
        "annotated": cand_name,
        "segmentation": seg_name,
    }


def _build_combined_comparison(
    gemini_report: Optional[dict[str, Any]],
    yolo_res: dict[str, Any],
    verification: dict[str, Any],
) -> Optional[dict[str, Any]]:
    if not gemini_report or not yolo_res.get("yolo_inference_ran"):
        return None
    yolo_dets = yolo_res.get("detections", [])
    gemini_hazards = gemini_report.get("hazards", [])
    yolo_classes = {str(d.get("label", "")).lower() for d in yolo_dets}
    gemini_types = [str(h.get("category") or h.get("type") or "").lower() for h in gemini_hazards]

    agreements: list[str] = []
    gemini_only: list[str] = []
    yolo_only: list[str] = []
    for gh in gemini_hazards:
        g_type = str(gh.get("category") or gh.get("type") or "").lower()
        if any(g_type in yc or yc in g_type for yc in yolo_classes):
            agreements.append(
                f"Corroborated '{gh.get('category', gh.get('type'))}' in {gh.get('approximate_image_region')}."
            )
        else:
            gemini_only.append(
                f"Gemini observed '{gh.get('category', gh.get('type'))}' ({gh.get('approximate_image_region')}) without a matching YOLO box."
            )
    for yc in sorted(yolo_classes):
        if not any(yc in gt or gt in yc for gt in gemini_types):
            cnt = sum(1 for d in yolo_dets if str(d.get("label", "")).lower() == yc)
            yolo_only.append(f"YOLO detected {cnt} '{yc}' object(s) not enumerated in Gemini text list.")

    return {
        "mode": "COMBINED ANALYSIS",
        "yolo_total_boxes": len(yolo_dets),
        "gemini_hazard_notes": len(gemini_hazards),
        "corroborated_count": verification.get("corroborated_count", 0),
        "disputed_count": verification.get("disputed_count", 0),
        "agreements": agreements,
        "gemini_only_observations": gemini_only,
        "yolo_only_detections": yolo_only,
        "disagreements": verification.get("disagreements", []),
        "summary": (
            f"Combined analysis checked {len(yolo_dets)} YOLO detection(s) vs {len(gemini_hazards)} Gemini observation(s): "
            f"{verification.get('corroborated_count', 0)} corroborated, {verification.get('disputed_count', 0)} disputed."
        ),
    }


def run_yolo_only_detection(
    file_bytes: Optional[bytes] = None,
    filename: Optional[str] = None,
    mime_type: Optional[str] = None,
    artifact_id: Optional[str] = None,
    conf_threshold: float = 0.20,
    mode: str = "standard",
) -> dict[str, Any]:
    if file_bytes is not None:
        if not file_bytes:
            raise ValueError("Uploaded image file is empty.")
        if len(file_bytes) > MAX_IMAGE_BYTES:
            raise ValueError(f"Image exceeds max size ({MAX_IMAGE_BYTES // (1024 * 1024)} MB).")
        safe_name = Path(filename or "lunar_image.png").name
        if Path(safe_name).suffix.lower() not in ALLOWED_EXTENSIONS:
            raise ValueError("Unsupported format. Supported formats: JPG, JPEG, PNG, TIFF.")
        art = store_uploaded_lunar_image(
            file_bytes=file_bytes,
            filename=safe_name,
            mime_type=mime_type or "image/png",
            site_id="alpha",
        )
        resolved_artifact_id = art["artifact_id"]
    elif artifact_id:
        art = get_artifact(artifact_id)
        if art is None or art["kind"] != "lunar_image":
            raise FileNotFoundError("Uploaded lunar image artifact not found.")
        resolved_artifact_id = artifact_id
    else:
        raise ValueError("Provide an uploaded image file or artifact_id.")

    orig_path = Path(art["stored_path"])
    yolo_res = run_lunar_yolo_detection(orig_path, conf_threshold=conf_threshold, mode=mode)

    if not yolo_res["yolo_inference_ran"]:
        return {
            "artifact_id": resolved_artifact_id,
            "analysis_mode": "YOLO_UNAVAILABLE",
            **yolo_res,
        }

    detection_id = generate_run_id("YLO")
    image_bgr = cv2.imread(str(orig_path), cv2.IMREAD_COLOR)
    if image_bgr is None:
        raise ValueError("Failed to decode image for YOLO visualization.")
    annotated = draw_yolo_detections_on_image(image_bgr, yolo_res["detections"])
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    out_file = f"a1_yolo_{detection_id}.png"
    cv2.imwrite(str(REPORTS_DIR / out_file), annotated)

    return {
        "detection_id": detection_id,
        "artifact_id": resolved_artifact_id,
        "analysis_mode": "YOLO LUNAR DETECTOR",
        "annotated_image_url": f"/api/v1/artifacts/report/{out_file}",
        **yolo_res,
    }


def validate_and_run_a1_analysis(
    file_bytes: Optional[bytes] = None,
    filename: Optional[str] = None,
    mime_type: Optional[str] = None,
    artifact_id: Optional[str] = None,
    min_separation_px: Optional[int] = None,
    ai_provider: str = "gemini",
    allow_ollama_fallback: bool = False,
    mode: str = "standard",
) -> dict[str, Any]:
    t0 = time.perf_counter()
    started_at = _utc_now()
    resolved_mode = "high_recall" if (mode or "").strip().lower() == "high_recall" else "standard"
    inf_cfg = get_inference_config(resolved_mode)

    if file_bytes is not None:
        if len(file_bytes) == 0:
            raise ValueError("Uploaded image file is empty.")
        if len(file_bytes) > MAX_IMAGE_BYTES:
            raise ValueError(f"Image exceeds maximum allowed size ({MAX_IMAGE_BYTES // (1024 * 1024)} MB).")
        safe_name = Path(filename or "lunar_image.png").name
        ext = Path(safe_name).suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise ValueError(f"Unsupported image format '{ext}'. Supported formats: JPG, JPEG, PNG, TIFF.")
        art = store_uploaded_lunar_image(
            file_bytes=file_bytes,
            filename=safe_name,
            mime_type=mime_type or "image/png",
            site_id="alpha",
        )
        resolved_artifact_id = art["artifact_id"]
    elif artifact_id:
        art = get_artifact(artifact_id)
        if art is None or art["kind"] != "lunar_image":
            raise FileNotFoundError("Uploaded lunar image artifact not found.")
        resolved_artifact_id = artifact_id
    else:
        raise ValueError("Provide an uploaded lunar image file (JPG, JPEG, PNG, TIFF) or artifact_id.")

    analysis_id = generate_run_id("A1")
    ensure_analysis_run(analysis_id, "alpha", title=f"A1 Terrain Intelligence ({art['filename']})", status="IN_PROGRESS")

    orig_path = Path(art["stored_path"])
    raw_bytes = orig_path.read_bytes()
    sha256_hex = compute_sha256_bytes(raw_bytes)
    raw_bgr = cv2.imread(str(orig_path), cv2.IMREAD_COLOR)
    if raw_bgr is None:
        raise ValueError("Uploaded file could not be decoded as a valid lunar image.")
    if raw_bgr.ndim == 2:
        raw_bgr = cv2.cvtColor(raw_bgr, cv2.COLOR_GRAY2BGR)
    elif raw_bgr.ndim == 3 and raw_bgr.shape[2] == 1:
        raw_bgr = cv2.cvtColor(raw_bgr[:, :, 0], cv2.COLOR_GRAY2BGR)
    orig_h, orig_w = raw_bgr.shape[:2]
    channels = int(raw_bgr.shape[2]) if raw_bgr.ndim == 3 else 1
    orientation = "landscape" if orig_w > orig_h else ("portrait" if orig_h > orig_w else "square")
    img_fmt = Path(art["filename"]).suffix.lstrip(".").upper() or "PNG"
    quality = assess_image_quality_and_views(raw_bgr)

    # Step 1: Multi-scale tiled YOLO detection directly on ORIGINAL image resolution (honestly reports missing if weights absent)
    yolo_res = run_lunar_yolo_detection(orig_path, mode=resolved_mode)
    yolo_ran = bool(yolo_res.get("yolo_inference_ran"))
    yolo_detections = list(yolo_res.get("detections", []))

    # Step 2: Scaled texture/shadow mask (only used for fast local shadow/roughness percentages)
    mask_w = min(orig_w, 640)
    mask_h = max(64, int(round(orig_h * (mask_w / float(orig_w)))))
    _, _, mask_flags_scaled = _compute_image_masks_for_zones(orig_path, mask_w, mask_h)
    seg_scaled, seg_stats = _compute_optical_texture_stats(mask_flags_scaled)

    # Step 3: Second-stage OpenCV visual cues (labeled source='opencv', never relabeled as YOLO)
    opencv_observations = extract_opencv_visual_observations(raw_bgr)

    # Step 4: Gemini Vision / Ollama visual intelligence
    provider_choice = (ai_provider or "gemini").strip().lower()
    if provider_choice not in {"gemini", "ollama", "auto", "yolo"}:
        provider_choice = "gemini"

    gemini_vision: Optional[dict[str, Any]] = None
    ollama_vision: dict[str, Any]
    used_offline_fallback = False

    a1_context = {
        "image_dimensions_px": {"width": orig_w, "height": orig_h},
        "inference_mode": resolved_mode,
        "yolo_inference_ran": yolo_ran,
        "yolo_status": yolo_res.get("status"),
        "yolo_detections": [
            {"id": d["detection_id"], "class_name": d["class_name"], "bbox": d["bbox"], "confidence": d["confidence"]}
            for d in yolo_detections[:30]
        ],
    }

    if provider_choice == "yolo":
        ollama_vision = inspect_ollama_vision_status()
        ai_explanation: dict[str, Any] = {
            "provider": "none",
            "available": False,
            "status": "SKIPPED_YOLO_ONLY_MODE",
            "model": None,
            "requires_internet": False,
            "duration_ms": 0,
            "error_code": None,
            "message": "Gemini Vision skipped (YOLO-only mode).",
            "structured_report": None,
            "sections": None,
            "explanation": None,
            "used_offline_fallback": False,
        }
    elif provider_choice == "ollama":
        ollama_vision = generate_vision_terrain_explanation(
            image_path=orig_path,
            a1_detections_summary={
                **a1_context,
                "detection_mode": "YOLO_LUNAR_DETECTOR" if yolo_ran else "OLLAMA_VISION",
                "total_hazards": len(yolo_detections),
                "crater_count": yolo_res.get("crater_count", 0),
                "boulder_count": yolo_res.get("boulder_count", 0),
                "other_hazard_count": yolo_res.get("surface_hazard_count", 0),
                "all_detections": yolo_detections,
            },
            candidate_zones=[],
        )
        ollama_ok = bool(ollama_vision.get("vision_available") and ollama_vision.get("explanation"))
        ollama_model_name = ollama_vision.get("active_vision_model") or ollama_vision.get("recommended_vision_model")
        ai_explanation = {
            "provider": "ollama_local",
            "available": ollama_ok,
            "status": str(ollama_vision.get("status", "UNAVAILABLE")),
            "model": ollama_model_name,
            "requires_internet": False,
            "duration_ms": ollama_vision.get("duration_ms"),
            "error_code": None if ollama_ok else ollama_vision.get("status"),
            "message": ollama_vision.get("message") or "",
            "structured_report": None,
            "sections": {},
            "explanation": ollama_vision.get("explanation"),
            "used_offline_fallback": False,
        }
    else:
        gemini_vision = explain_lunar_terrain_with_gemini(
            image_path=orig_path,
            a1_summary=a1_context,
            candidates=[],
            mode=resolved_mode,
        )
        if gemini_vision.get("available"):
            ollama_vision = inspect_ollama_vision_status()
            ai_explanation = {**gemini_vision, "used_offline_fallback": False}
            g_haz = (gemini_vision.get("structured_report") or {}).get("hazards", [])
            if g_haz:
                try:
                    save_unverified_gemini_preannotation(art["filename"], g_haz)
                except Exception:
                    pass
        elif allow_ollama_fallback or provider_choice == "auto":
            ollama_vision = generate_vision_terrain_explanation(
                image_path=orig_path,
                a1_detections_summary={
                    **a1_context,
                    "detection_mode": "OLLAMA_FALLBACK",
                    "total_hazards": len(yolo_detections),
                    "crater_count": yolo_res.get("crater_count", 0),
                    "boulder_count": yolo_res.get("boulder_count", 0),
                    "other_hazard_count": yolo_res.get("surface_hazard_count", 0),
                    "all_detections": yolo_detections,
                },
                candidate_zones=[],
            )
            ollama_ok = bool(ollama_vision.get("vision_available") and ollama_vision.get("explanation"))
            ollama_model_name = ollama_vision.get("active_vision_model") or ollama_vision.get("recommended_vision_model")
            if ollama_ok:
                used_offline_fallback = True
                ai_explanation = {
                    "provider": "ollama_local",
                    "available": True,
                    "status": str(ollama_vision.get("status", "READY")),
                    "model": ollama_model_name,
                    "requires_internet": False,
                    "duration_ms": ollama_vision.get("duration_ms"),
                    "error_code": None,
                    "message": (
                        f"Gemini unavailable ({gemini_vision.get('error_code') or gemini_vision.get('status')}); "
                        f"served via local Ollama fallback ({ollama_model_name})."
                    ),
                    "structured_report": None,
                    "sections": {},
                    "explanation": ollama_vision.get("explanation"),
                    "used_offline_fallback": True,
                }
            else:
                ai_explanation = {**gemini_vision, "used_offline_fallback": False}
        else:
            ollama_vision = inspect_ollama_vision_status()
            ai_explanation = {**gemini_vision, "used_offline_fallback": False}

    gemini_available = bool(gemini_vision and gemini_vision.get("available"))
    gemini_report = (gemini_vision or {}).get("structured_report") if gemini_available else None
    is_lunar_surface = bool(gemini_report.get("is_lunar_surface", True)) if gemini_report else True
    gemini_hazards: list[dict[str, Any]] = list((gemini_report or {}).get("hazards", []))

    gemini_localized_detections = (
        _convert_gemini_hazards_to_detections(
            gemini_hazards,
            orig_w,
            orig_h,
            model_name=(gemini_vision or {}).get("model"),
        )
        if gemini_available and is_lunar_surface
        else []
    )

    # Preserve source separation strictly: YOLO detections keep source='yolo', while Gemini Vision large craters
    # or major structures not covered by YOLO are included cleanly with source='gemini_vision' & confidence=None
    min_dim = max(1, min(orig_w, orig_h))
    if yolo_ran:
        active_detections: list[dict[str, Any]] = list(yolo_detections)
        for g in gemini_localized_detections:
            gb = g["bbox"]
            gdiam = max(gb["x_max"] - gb["x_min"], gb["y_max"] - gb["y_min"])
            is_major_gemini = g["scale_type"] == "large" or g["class_name"] in {"large_crater", "complex_crater", "surface_depression"} or gdiam >= min_dim * 0.12
            if not is_major_gemini:
                continue
            gbox = (gb["x_min"], gb["y_min"], gb["x_max"], gb["y_max"])
            overlaps_large_yolo = any(
                compute_iou(gbox, (y["bbox"]["x_min"], y["bbox"]["y_min"], y["bbox"]["x_max"], y["bbox"]["y_max"])) >= 0.45
                for y in yolo_detections
            )
            if not overlaps_large_yolo:
                active_detections.append(g)
    else:
        active_detections = list(gemini_localized_detections)

    # Cross-source verification layer (records corroboration & explicit disputes without fabricating human confirmation)
    verification = cross_verify_detections(
        primary_detections=active_detections,
        gemini_detections=gemini_localized_detections,
        opencv_observations=opencv_observations if is_lunar_surface else [],
        yolo_ran=yolo_ran,
    )

    # Step 5: Rebuild strict candidate landing regions with proportional hazard exclusion buffers
    zone_search = validate_and_generate_candidates(
        orig_w=orig_w,
        orig_h=orig_h,
        mask_flags_scaled=mask_flags_scaled,
        primary_detections=active_detections,
        gemini_observations=gemini_localized_detections,
        opencv_observations=opencv_observations if is_lunar_surface else [],
        is_lunar_surface=is_lunar_surface,
        analysis_ran=bool(gemini_available or yolo_ran),
        yolo_lunar_trained=bool(yolo_res.get("lunar_trained", False)),
        segmentation_available=bool(yolo_res.get("segmentation_available", False)),
        min_separation_px=min_separation_px,
        calibrated_mpp=None,
        dem_available=False,
    )
    candidates = zone_search["zones"]
    rejected_candidates = zone_search["rejected_candidates"]
    exclusion_zones = zone_search["exclusion_zones"]

    # Step 6: Render annotated images cleanly in original resolution
    rendered_files = _render_visual_annotations(
        analysis_id=analysis_id,
        orig_bgr=raw_bgr,
        detections=active_detections,
        candidates=candidates,
        seg_scaled=seg_scaled,
        exclusion_zones=exclusion_zones,
    )

    # Compute exact summary counts directly from authoritative detection records
    by_class_counter: Counter[str] = Counter()
    by_source_counter: Counter[str] = Counter()
    for d in active_detections:
        by_class_counter[d["class_name"]] += 1
        by_source_counter[d["source"]] += 1

    crater_cnt = sum(v for k, v in by_class_counter.items() if "crater" in k)
    boulder_cnt = sum(v for k, v in by_class_counter.items() if "boulder" in k)
    rock_cnt = sum(v for k, v in by_class_counter.items() if "rock" in k)
    unknown_cnt = sum(v for k, v in by_class_counter.items() if k in {"surface_depression", "irregular_terrain_feature", "unknown_terrain_feature"})
    major_hazard_cnt = sum(
        1
        for d in active_detections
        if d.get("scale_type") == "large" or d.get("class_name") in {"large_crater", "complex_crater", "large_boulder", "surface_depression"} or d.get("severity") == "high"
    )
    small_hazard_cnt = max(0, len(active_detections) - major_hazard_cnt)

    high_conf_cnt = sum(
        1
        for d in active_detections
        if d.get("confidence_available") and float(d.get("confidence") or 0.0) >= HIGH_CONFIDENCE_FLOOR
    )
    uncertain_cnt = sum(
        1
        for d in active_detections
        if d.get("review_required") or not d.get("confidence_available") or float(d.get("confidence") or 0.0) < HIGH_CONFIDENCE_FLOOR
    )

    avg_conf = yolo_res.get("average_confidence") if yolo_ran else None
    tiles_processed = (
        int(yolo_res.get("tiles_processed", 0))
        if yolo_ran
        else int((gemini_report or {}).get("tiles_scanned", 1 if gemini_available else 0))
    )
    dup_removed = int(yolo_res.get("duplicate_count_removed", 0))

    if gemini_available and yolo_ran:
        analysis_mode = "COMBINED ANALYSIS"
        combined_state = "COMPLETE"
    elif gemini_available:
        analysis_mode = "GEMINI VISION"
        combined_state = "PARTIAL"
    elif yolo_ran:
        analysis_mode = "YOLO LUNAR DETECTOR"
        combined_state = "PARTIAL"
    elif ai_explanation.get("available") and ai_explanation.get("provider") == "ollama_local":
        analysis_mode = "OLLAMA VISION"
        combined_state = "PARTIAL"
    else:
        analysis_mode = "FAILED"
        combined_state = "FAILED"

    pipeline_steps = [
        {"key": "image_upload", "label": "Image Upload", "status": "Completed"},
        {"key": "image_preprocessing", "label": "Image Preprocessing & Quality Check", "status": "Completed"},
        {
            "key": "gemini_vision_analysis",
            "label": "Gemini Vision Verification",
            "status": "Completed"
            if gemini_available
            else ("Unavailable" if provider_choice in {"yolo", "ollama"} else "Failed"),
        },
        {
            "key": "yolo_hazard_detection",
            "label": "Multi-Scale Tiled YOLO Detector",
            "status": "Completed" if yolo_ran else "Unavailable",
        },
        {
            "key": "candidate_region_identification",
            "label": "Candidate Site Clearance",
            "status": "Completed" if len(candidates) > 0 else "Unavailable",
        },
        {
            "key": "combined_analysis",
            "label": "Combined Analysis",
            "status": combined_state,
        },
    ]

    service_statuses = {
        "gemini_vision": "Online" if gemini_available else ("Offline" if provider_choice == "ollama" else "Error"),
        "yolo_detector": "Model Installed" if yolo_ran else "Model Missing",
        "combined_analysis": combined_state,
    }

    combined_comparison = _build_combined_comparison(gemini_report, yolo_res, verification)

    observations_text = [
        f"Original image preserved at {orig_w}×{orig_h} px ({img_fmt}, {channels}ch, sha256={sha256_hex[:12]}…).",
        f"Inference mode: {resolved_mode} | Tiles processed: {tiles_processed} | Preprocessing views: {', '.join(yolo_res.get('preprocessing_views', ['original']))}.",
        f"Active detection source: {yolo_res['model_name'] if yolo_ran else ('Gemini Vision Localization (YOLO Missing)' if gemini_available else 'Unavailable')}.",
        f"Detected {len(active_detections)} hazard(s): craters={crater_cnt}, boulders={boulder_cnt}, rocks={rock_cnt}, unknown/irregular={unknown_cnt}.",
    ]
    warnings: list[str] = []
    if not yolo_res.get("segmentation_available"):
        warnings.append(
            "Segmentation model unavailable (no lunar segmentation weights installed); hazard clearance uses bounding boxes and optical shadow masks."
        )
    if yolo_ran and yolo_detections and all(d.get("scale_type") != "large" for d in yolo_detections):
        warnings.append(
            "YOLO weights (trained mainly on OHRC small/medium craters) did not detect giant complex craters (>14% image width); large crater localization relies on multi-source Gemini Vision & OpenCV shadow cavities."
        )
    if not yolo_ran:
        warnings.append(
            "Lunar-trained YOLO weights missing at backend/data/models/lunar_hazards_yolo.pt; "
            "localized hazards shown come from Gemini Vision with confidence=null and require YOLO/human verification."
        )
    if quality.get("low_contrast_detected"):
        warnings.append(
            f"Low image contrast detected (RMS={quality['rms_contrast']}, range={quality['dynamic_range_p5_p95']}); contrast-enhanced CLAHE view enabled."
        )
    if not is_lunar_surface:
        warnings.append("Uploaded image was classified as non-lunar imagery; terrain hazards and candidate regions were withheld.")
    if zone_search["insufficiency_reason"]:
        warnings.append(zone_search["insufficiency_reason"])

    total_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    created_at = _utc_now()
    yolo_clean = {k: v for k, v in yolo_res.items() if k not in {"detections", "_resolved_path", "_model_obj", "_seg_model_obj"}}

    limitations = list((gemini_report or {}).get("limitations") or [])
    base_lims = [
        "Analysis is based on a 2D image without DEM elevation, slope angle, or calibrated physical meter scale.",
        "Candidate regions are preliminary image-based hazard clearances — requires A2 DEM validation before landing.",
        "YOLO confidence scores are uncalibrated detector scores, not certified probabilities of hazard presence.",
    ]
    for bl in base_lims:
        if bl not in limitations:
            limitations.append(bl)

    image_meta_schema = {
        "image_id": resolved_artifact_id,
        "original_filename": art["filename"],
        "width": orig_w,
        "height": orig_h,
        "format": img_fmt,
        "orientation": orientation,
        "channels": channels,
        "sha256": sha256_hex,
        "quality_metrics": quality,
    }
    model_status_schema = {
        "yolo_available": yolo_ran,
        "yolo_model_name": yolo_res.get("model_name"),
        "yolo_model_version": yolo_res.get("model_version"),
        "lunar_trained": bool(yolo_res.get("lunar_trained", False)),
        "gemini_available": gemini_available,
        "segmentation_available": bool(yolo_res.get("segmentation_available", False)),
        "device": yolo_res.get("device", "cpu"),
    }
    inference_schema = {
        "mode": resolved_mode,
        "tiling_enabled": inf_cfg.tiling_enabled,
        "tile_size": inf_cfg.tile_size,
        "tile_overlap": inf_cfg.tile_overlap,
        "multi_scale_enabled": inf_cfg.multi_scale_enabled,
        "preprocessing": yolo_res.get("preprocessing_views", ["original"]),
        "processing_time_ms": total_ms,
        "tiles_processed": tiles_processed,
    }
    structured_summary = {
        "total_detections": len(active_detections),
        "total_major_hazards": major_hazard_cnt,
        "small_hazards": small_hazard_cnt,
        "total_yolo_detections": len(yolo_detections) if yolo_ran else 0,
        "total_gemini_observations": len(gemini_localized_detections) if gemini_available else 0,
        "total_confirmed_detections": high_conf_cnt if yolo_ran else 0,
        "total_uncertain_detections": uncertain_cnt,
        "craters": crater_cnt,
        "boulders": boulder_cnt,
        "rocks": rock_cnt,
        "unknown_features": unknown_cnt,
        "uncertain_features": uncertain_cnt,
        "candidate_sites": len(candidates),
        "preliminary_candidate_regions": len(candidates),
        "rejected_candidate_regions": len(rejected_candidates),
        "by_class": {
            "crater": crater_cnt,
            "boulder": boulder_cnt,
            "rock": rock_cnt,
            "unknown_terrain_feature": unknown_cnt,
            **{k: v for k, v in by_class_counter.items()},
        },
        "by_source": dict(by_source_counter),
        "high_confidence_count": high_conf_cnt,
        "uncertain_count": uncertain_cnt,
        "duplicate_count_removed": dup_removed,
        "tiles_processed": tiles_processed,
        "processing_time_ms": total_ms,
        # Backwards-compatible summary keys preserved
        "total_hazards": len(active_detections),
        "yolo_total_hazards": len(yolo_detections) if yolo_ran else None,
        "gemini_hazard_count": len(gemini_localized_detections) if gemini_available else 0,
        "crater_count": crater_cnt,
        "boulder_count": boulder_cnt,
        "rock_count": rock_cnt,
        "surface_hazard_count": unknown_cnt,
        "other_hazard_count": unknown_cnt,
        "detection_confidence": avg_conf,
        "a1_inference_time_ms": yolo_res.get("processing_time_ms", 0.0),
        "terrain_observations": observations_text,
        "landing_concerns": warnings,
    }

    models_block = {
        "yolo": {
            "status": (
                "ready"
                if yolo_ran
                else (
                    "error"
                    if yolo_res.get("lifecycle_status") == "MODEL_ERROR"
                    else (
                        "not_lunar_trained"
                        if yolo_res.get("lifecycle_status") == "MODEL_NOT_LUNAR_TRAINED"
                        else "missing"
                    )
                )
            ),
            "lifecycle_status": yolo_res.get("lifecycle_status"),
            "model_name": yolo_res.get("model_name"),
            "lunar_trained": bool(yolo_res.get("lunar_trained", False)),
            "architecture": yolo_res.get("architecture"),
            "classes": yolo_res.get("detected_classes", []),
        },
        "gemini": {
            "status": "ready" if gemini_available else ("unavailable" if provider_choice in {"yolo", "ollama"} else "error"),
            "model_name": (ai_explanation or {}).get("model"),
        },
    }

    terrain_summary_block = {
        "overall_summary": (gemini_report or {}).get("terrain_summary")
        or (ai_explanation or {}).get("explanation")
        or (observations_text[-1] if observations_text else ""),
        "key_risks": list((gemini_report or {}).get("key_risks") or warnings),
        "limitations": limitations,
    }

    processing_block = {
        "started_at": started_at,
        "completed_at": created_at,
        "processing_time_ms": total_ms,
    }

    overall_status = "completed" if (gemini_available or yolo_ran or ai_explanation.get("available")) else "failed"

    sanitized_result: dict[str, Any] = {
        "schema_version": "1.0",
        "analysis_id": analysis_id,
        "artifact_id": resolved_artifact_id,
        "status": "COMPLETED" if overall_status == "completed" else "FAILED",
        "schema_status": overall_status,
        "analysis_mode": analysis_mode,
        "is_lunar_surface": is_lunar_surface,
        "image": image_meta_schema,
        "models": models_block,
        "model_status": model_status_schema,
        "inference": inference_schema,
        "terrain_summary": terrain_summary_block,
        "processing": processing_block,
        "service_statuses": service_statuses,
        "pipeline_steps": pipeline_steps,
        "created_at": created_at,
        "georeferencing": extract_image_georeferencing(orig_path),
        "image_info": {
            "filename": art["filename"],
            "width": orig_w,
            "height": orig_h,
            "original_width": orig_w,
            "original_height": orig_h,
            "size_bytes": art["size_bytes"],
            "sha256": sha256_hex,
            "format": img_fmt,
            "orientation": orientation,
            "channels": channels,
        },
        "image_urls": {
            "original": f"/api/a1/image/{analysis_id}/original",
            "hazard_overlay": f"/api/a1/image/{analysis_id}/overlay",
            "candidate_map": f"/api/a1/image/{analysis_id}/annotated",
            "annotated": f"/api/a1/annotated/{analysis_id}",
            "segmentation": f"/api/a1/image/{analysis_id}/segmentation",
        },
        "image_data_urls": _build_a1_image_data_urls(orig_path, rendered_files),
        "yolo_model": yolo_clean,
        "yolo_inference_ran": yolo_ran,
        "hazard_detection_validated": yolo_ran,
        "detection_mode": analysis_mode,
        "detections": active_detections,
        "gemini_observations": gemini_localized_detections,
        "observations": {
            "opencv": opencv_observations if is_lunar_surface else [],
            "gemini_vision": gemini_localized_detections,
            "verification": verification,
        },
        "gemini_hazards": gemini_hazards,
        "combined_comparison": combined_comparison,
        "summary": structured_summary,
        "segmentation_stats": seg_stats,
        "ai_explanation": ai_explanation,
        "gemini_vision": gemini_vision,
        "ollama_vision": ollama_vision,
        "used_offline_fallback": used_offline_fallback,
        "candidate_sites": candidates,
        "rejected_candidates": rejected_candidates,
        "exclusion_zones": exclusion_zones,
        "candidate_regions": candidates,
        "initial_candidates": candidates,
        "zone_search_meta": {
            "min_separation_px": zone_search["min_separation_px"],
            "zone_radius_px": zone_search["zone_radius_px"],
            "clearance_basis": zone_search["clearance_basis"],
            "insufficiency_reason": zone_search["insufficiency_reason"],
        },
        "warnings": warnings,
        "limitations": limitations,
        "report_urls": {
            "json": f"/api/a1/report/{analysis_id}?format=json",
            "markdown": f"/api/a1/report/{analysis_id}?format=markdown",
        },
    }

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    internal_files = {
        "original": str(orig_path),
        "overlay": str(REPORTS_DIR / rendered_files["overlay"]),
        "annotated": str(REPORTS_DIR / rendered_files["annotated"]),
        "landing_map": str(REPORTS_DIR / rendered_files["annotated"]),
        "segmentation": str(REPORTS_DIR / rendered_files["segmentation"]),
    }
    (REPORTS_DIR / f"a1_mc_{analysis_id}.json").write_text(
        json.dumps({"result": sanitized_result, "files": internal_files}, indent=2),
        encoding="utf-8",
    )

    save_a1_normalized_records(
        analysis_id=analysis_id,
        image_meta=image_meta_schema,
        original_path=str(orig_path),
        annotated_path=internal_files["annotated"],
        model_version=model_status_schema.get("yolo_model_version") or ai_explanation.get("model"),
        inference_config=inference_schema,
        summary_payload=structured_summary,
        detections=active_detections,
        candidate_regions=candidates,
        processing_time_ms=total_ms,
        status=overall_status,
    )

    conf_for_db = float(avg_conf) if avg_conf is not None else 0.0
    raw_ev_src = f"Agent A1 ({art['filename']})"
    safe_ev_src = raw_ev_src if len(raw_ev_src) <= 120 else f"{raw_ev_src[:117]}..."
    save_agent_output(
        run_id=analysis_id,
        site_id="alpha",
        agent_code="A1",
        status=sanitized_result["status"],
        model_info=f"{analysis_mode} [{resolved_mode}] | Gemini={ai_explanation.get('model')} | YOLO={yolo_res.get('status')}",
        confidence=conf_for_db,
        assumptions=observations_text,
        inputs={
            "artifact_id": resolved_artifact_id,
            "filename": art["filename"],
            "min_separation_px": min_separation_px,
            "analysis_mode": analysis_mode,
            "inference_mode": resolved_mode,
        },
        output=sanitized_result,
        evidence_finding=(
            f"A1 {analysis_mode} ({resolved_mode}) {analysis_id} ({art['filename']}): "
            f"{len(active_detections)} hazards ({crater_cnt} craters, {boulder_cnt} boulders, {rock_cnt} rocks), "
            f"{len(candidates)} candidate region(s)."
        ),
        evidence_source=safe_ev_src,
        evidence_confidence_label=(
            f"YOLO conf={avg_conf:.2f}" if avg_conf is not None else f"{analysis_mode} (conf N/A)"
        ),
    )
    ensure_analysis_run(analysis_id, "alpha", status="COMPLETED" if overall_status == "completed" else "FAILED")
    return sanitized_result


def _merge_human_reviews_into_result(res: dict[str, Any]) -> dict[str, Any]:
    """Attach latest operator review & manually marked missed-hazards from SQLite cleanly without erasing originals."""
    aid = res.get("analysis_id")
    if not aid:
        return res
    db_dets = get_a1_detections_from_db(aid)
    if not db_dets:
        return res

    by_id = {d.get("detection_id"): d for d in res.get("detections", [])}
    merged_list: list[dict[str, Any]] = []
    for dbd in db_dets:
        did = dbd["detection_id"]
        if did in by_id:
            item = dict(by_id[did])
            item["verification_status"] = dbd["verification_status"]
            item["human_review"] = dbd.get("human_review")
            merged_list.append(item)
        else:
            # Manually added missed hazard (source='human_review')
            tax = resolve_lunar_class(dbd["class_name"])
            box = dbd["bbox"]
            merged_list.append(
                {
                    "detection_id": did,
                    "id": did,
                    "class_id": dbd["class_id"],
                    "class_name": dbd["class_name"],
                    "kind": dbd["class_name"],
                    "label": tax["display_name"],
                    "severity": "medium",
                    "bbox": box,
                    "bbox_px": [box["x_min"], box["y_min"], box["x_max"], box["y_max"]],
                    "normalized_bbox": dbd["normalized_bbox"],
                    "center_px": [round((box["x_min"] + box["x_max"]) / 2.0, 1), round((box["y_min"] + box["y_max"]) / 2.0, 1)],
                    "diameter_px": round(float(max(box["x_max"] - box["x_min"], box["y_max"] - box["y_min"])), 1),
                    "confidence": None,
                    "confidence_available": False,
                    "source": dbd["source"],
                    "detection_source": f"Human Review ({dbd.get('model_version') or 'OPERATOR'})",
                    "model_version": dbd.get("model_version"),
                    "tile_id": dbd.get("tile_id"),
                    "scale": dbd.get("scale", 1.0),
                    "verification_status": dbd["verification_status"],
                    "review_required": False,
                    "attributes": dbd.get("attributes", {}),
                    "human_review": dbd.get("human_review"),
                    "observation": (dbd.get("attributes") or {}).get("notes") or "Manually annotated missed hazard.",
                }
            )
    updated = dict(res)
    updated["detections"] = merged_list
    return updated


def get_a1_result(analysis_id: str) -> Optional[dict[str, Any]]:
    record_file = REPORTS_DIR / f"a1_mc_{Path(analysis_id).name}.json"
    if record_file.exists():
        raw = json.loads(record_file.read_text(encoding="utf-8"))["result"]
        return _merge_human_reviews_into_result(raw)
    outputs = list_agent_outputs(agent_code="A1", run_id=analysis_id, limit=1)
    if outputs and "analysis_id" in outputs[0]["output"]:
        return _merge_human_reviews_into_result(outputs[0]["output"])
    return None


def get_a1_image_path(analysis_id: str, kind: str) -> Optional[Path]:
    if kind not in {"original", "overlay", "annotated", "landing_map", "segmentation"}:
        return None
    record_file = REPORTS_DIR / f"a1_mc_{Path(analysis_id).name}.json"
    if not record_file.exists():
        return None
    files = json.loads(record_file.read_text(encoding="utf-8")).get("files", {})
    raw_path = files.get(kind) or (files.get("annotated") if kind == "landing_map" else None)
    if not raw_path:
        return None
    p = Path(raw_path)
    return p if p.exists() else None


def list_a1_results(limit: int = 15) -> list[dict[str, Any]]:
    outputs = list_agent_outputs(agent_code="A1", limit=limit)
    results: list[dict[str, Any]] = []
    for rec in outputs:
        out = rec["output"]
        if "analysis_id" in out:
            results.append(out)
    return results


def build_downloadable_a1_report(analysis_id: str, fmt: str = "json") -> Optional[tuple[str, str, str]]:
    res = get_a1_result(analysis_id)
    if res is None:
        return None

    fmt_clean = (fmt or "json").strip().lower()
    if fmt_clean in {"md", "markdown"}:
        g = (res.get("gemini_vision") or {}).get("structured_report") or {}
        inf = res.get("inference") or {}
        md_lines = [
            f"# LUNAR ECHO — A1 Terrain Intelligence Report ({res['analysis_id']})",
            "",
            f"- **Timestamp (UTC):** {res.get('created_at')}",
            f"- **Active Mode:** {res.get('analysis_mode')} ({inf.get('mode', 'standard')})",
            f"- **Image:** {res['image_info']['filename']} ({res['image_info']['width']}×{res['image_info']['height']} px, sha256={res.get('image', {}).get('sha256', 'N/A')})",
            f"- **Tiles Processed:** {inf.get('tiles_processed', 1)} (tile_size={inf.get('tile_size', 1024)}, overlap={inf.get('tile_overlap', 0.25)})",
            f"- **YOLO Detector Status:** {res['yolo_model']['status']} (Lunar Trained: {res.get('model_status', {}).get('lunar_trained', False)})",
            f"- **Gemini Vision Model:** {(res.get('ai_explanation') or {}).get('model')} (Status: {(res.get('ai_explanation') or {}).get('status')})",
            "",
            "## Overall Terrain Summary",
            g.get("terrain_summary") or (res.get("ai_explanation") or {}).get("explanation") or "Unavailable",
            "",
            "## Detected Hazards (Original Image Coordinates & Sources)",
        ]
        if res.get("detections"):
            for d in res["detections"]:
                did = d.get("detection_id") or d.get("id")
                conf_txt = f" | conf={d['confidence']:.2f}" if d.get("confidence") is not None else " | conf=N/A"
                md_lines.append(
                    f"- `{did}` **{d.get('label', d.get('class_name'))}** | bbox={d.get('bbox_px')} px{conf_txt} | "
                    f"source={d.get('source')} | verified={d.get('verification_status', 'unverified')} | {d.get('observation', '')}"
                )
        else:
            md_lines.append("- No localized terrain hazards detected.")

        md_lines.extend(["", "## Candidate Landing Sites (Preliminary)"])
        if res.get("initial_candidates"):
            for c in res["initial_candidates"]:
                md_lines.append(
                    f"- **{c['name']}** | bbox={c['bbox_px']} px | nearby={c['nearby_hazard_count']} | "
                    f"nearest_edge={c['nearest_hazard_px']} px | Status={c.get('suitability_classification')}"
                )
        else:
            md_lines.append("- No suitable candidate regions identified. Further analysis required.")

        md_lines.extend(["", "## Limitations"])
        for lim in res.get("limitations", []):
            md_lines.append(f"- {lim}")

        return "\n".join(md_lines) + "\n", "text/markdown; charset=utf-8", f"lunar_echo_a1_{analysis_id}.md"

    return json.dumps(res, indent=2), "application/json", f"lunar_echo_a1_{analysis_id}.json"


def build_a1_health() -> dict[str, Any]:
    yolo = inspect_lunar_yolo_model()
    yolo_clean = {
        k: v
        for k, v in yolo.items()
        if k not in {"_resolved_path", "_model_obj", "_seg_model_obj"}
    }
    vision = inspect_ollama_vision_status()
    gemini = inspect_gemini_status()
    training = get_training_pipeline_status()

    gemini_state = "Online" if gemini.get("configured") else "Offline"
    yolo_lifecycle = str(yolo_clean.get("lifecycle_status") or "MODEL_MISSING")
    yolo_state = (
        "Ready"
        if yolo_clean.get("model_available")
        else ("Error" if yolo_lifecycle == "MODEL_ERROR" else ("Not Lunar Trained" if yolo_lifecycle == "MODEL_NOT_LUNAR_TRAINED" else "Model Missing"))
    )
    if gemini_state == "Online" and yolo_clean.get("model_available"):
        combined_state = "COMPLETE"
    elif gemini_state == "Online" or yolo_clean.get("model_available"):
        combined_state = "PARTIAL"
    else:
        combined_state = "FAILED"

    return {
        "status": "ok",
        "service_statuses": {
            "gemini_vision": gemini_state,
            "yolo_detector": yolo_state,
            "combined_analysis": combined_state,
        },
        "yolo_model": yolo_clean,
        "gemini_api": gemini,
        "ollama_vision": vision,
        "training_pipeline": training,
        "taxonomy": CANONICAL_CLASSES,
        "thresholds": {
            "standard": DEFAULT_CLASS_CONF_THRESHOLDS,
            "high_recall": HIGH_RECALL_CLASS_CONF_THRESHOLDS,
        },
        "max_upload_mb": MAX_IMAGE_BYTES // (1024 * 1024),
        "supported_formats": ["JPG", "JPEG", "PNG", "TIFF"],
    }
