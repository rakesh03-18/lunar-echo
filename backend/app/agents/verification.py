"""Second-stage cross-source verification layer for A1 lunar hazard detections."""
from __future__ import annotations

from typing import Any

import cv2
import numpy as np

from .a1_taxonomy import resolve_lunar_class
from .box_fusion import compute_iou, containment_ratio, validate_and_clip_bbox


def extract_opencv_visual_observations(
    image_bgr: np.ndarray,
    max_items: int = 18,
) -> list[dict[str, Any]]:
    """
    Generate honest OpenCV morphological / edge image-processing observations in original image space.
    Always labeled strictly source='opencv' with confidence=None (non-YOLO visual cues).
    """
    if image_bgr is None or image_bgr.size == 0:
        return []
    h, w = image_bgr.shape[:2]
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY) if image_bgr.ndim == 3 else image_bgr.copy()
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)

    # 1. Detect deep dark shadow/depression cavities (using raw intensity so large complex crater cavities are not washed out by CLAHE)
    dark_thresh = max(24, min(48, int(np.percentile(gray, 16))))
    dark_mask = (gray <= dark_thresh).astype(np.uint8) * 255
    dark_mask = cv2.morphologyEx(dark_mask, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    dark_mask = cv2.morphologyEx(dark_mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))

    obs: list[dict[str, Any]] = []
    contours, _ = cv2.findContours(dark_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    min_area = max(64.0, float(h * w) * 0.00025)
    max_area = float(h * w) * 0.42

    for cnt in sorted(contours, key=cv2.contourArea, reverse=True):
        area = cv2.contourArea(cnt)
        if area < min_area or area > max_area:
            continue
        x, y, bw, bh = cv2.boundingRect(cnt)
        clipped = validate_and_clip_bbox(x, y, x + bw, y + bh, w, h, min_side_px=6)
        if clipped is None:
            continue
        x1, y1, x2, y2 = clipped
        obs.append(
            {
                "observation_id": f"OCV-{len(obs) + 1:03d}",
                "source": "opencv",
                "feature_hint": "surface_depression",
                "bbox": {"x_min": x1, "y_min": y1, "x_max": x2, "y_max": y2},
                "bbox_px": [x1, y1, x2, y2],
                "area_px": round(float(area), 1),
                "confidence": None,
                "confidence_available": False,
                "note": "High-contrast shadow / surface depression pocket extracted via OpenCV morphology.",
            }
        )
        if len(obs) >= max_items // 2:
            break

    # 2. Detect bright high-gradient protrusions (potential boulders/rock blocks casting contrast)
    smooth = cv2.GaussianBlur(clahe, (5, 5), 0.9)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
    tophat = cv2.morphologyEx(smooth, cv2.MORPH_TOPHAT, kernel)
    _, bright_bin = cv2.threshold(tophat, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    bright_bin = cv2.morphologyEx(bright_bin, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))

    b_contours, _ = cv2.findContours(bright_bin, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    for cnt in sorted(b_contours, key=cv2.contourArea, reverse=True):
        area = cv2.contourArea(cnt)
        if area < max(16.0, float(h * w) * 0.00004) or area > float(h * w) * 0.01:
            continue
        x, y, bw, bh = cv2.boundingRect(cnt)
        if bw < 4 or bh < 4 or max(bw / bh, bh / bw) > 3.5:
            continue
        clipped = validate_and_clip_bbox(x, y, x + bw, y + bh, w, h, min_side_px=4)
        if clipped is None:
            continue
        x1, y1, x2, y2 = clipped
        obs.append(
            {
                "observation_id": f"OCV-{len(obs) + 1:03d}",
                "source": "opencv",
                "feature_hint": "boulder",
                "bbox": {"x_min": x1, "y_min": y1, "x_max": x2, "y_max": y2},
                "bbox_px": [x1, y1, x2, y2],
                "area_px": round(float(area), 1),
                "confidence": None,
                "confidence_available": False,
                "note": "Bright localized topographic protrusion extracted via OpenCV Top-Hat filter.",
            }
        )
        if len(obs) >= max_items:
            break

    return obs


def cross_verify_detections(
    primary_detections: list[dict[str, Any]],
    gemini_detections: list[dict[str, Any]],
    opencv_observations: list[dict[str, Any]],
    yolo_ran: bool,
) -> dict[str, Any]:
    """
    Compare primary detections against secondary visual cues (Gemini & OpenCV).
    - Never relabels sources.
    - Never upgrades anything automatically to 'human_confirmed'.
    - Records corroboration & explicit disagreements cleanly.
    """
    disagreements: list[dict[str, Any]] = []
    corroborated_count = 0

    for det in primary_detections:
        dbox = (
            det["bbox"]["x_min"],
            det["bbox"]["y_min"],
            det["bbox"]["x_max"],
            det["bbox"]["y_max"],
        )
        d_tax = resolve_lunar_class(det.get("class_name", det.get("label", "")))
        d_group = d_tax["group"]
        d_source = det.get("source")

        # Cross-check against Gemini when YOLO is primary
        gemini_match = None
        if yolo_ran and gemini_detections:
            for g in gemini_detections:
                gb = (g["bbox"]["x_min"], g["bbox"]["y_min"], g["bbox"]["x_max"], g["bbox"]["y_max"])
                if compute_iou(dbox, gb) >= 0.25 or containment_ratio(dbox, gb) >= 0.60:
                    gemini_match = g
                    break

        # Cross-check against OpenCV observations
        opencv_match = None
        for o in opencv_observations:
            ob = (o["bbox"]["x_min"], o["bbox"]["y_min"], o["bbox"]["x_max"], o["bbox"]["y_max"])
            if compute_iou(dbox, ob) >= 0.20 or containment_ratio(ob, dbox) >= 0.55 or containment_ratio(dbox, ob) >= 0.55:
                opencv_match = o
                break

        if d_source == "yolo" and gemini_match is not None:
            g_group = resolve_lunar_class(gemini_match.get("class_name", ""))["group"]
            if g_group == d_group:
                det["verification_status"] = "corroborated"
                corroborated_count += 1
            else:
                det["verification_status"] = "disputed"
                det["review_required"] = True
                disagreements.append(
                    {
                        "detection_id": det["detection_id"],
                        "primary_class": det["class_name"],
                        "secondary_source": "gemini_vision",
                        "secondary_class": gemini_match.get("class_name"),
                        "reason": f"YOLO classified '{det['class_name']}' while Gemini Vision observed '{gemini_match.get('class_name')}' at overlapping location.",
                    }
                )
        elif d_source == "gemini_vision" and opencv_match is not None:
            det["verification_status"] = "corroborated"
            corroborated_count += 1
        elif d_source == "yolo" and opencv_match is not None and float(det.get("confidence") or 0.0) >= 0.20:
            det["verification_status"] = "corroborated"
            corroborated_count += 1
        else:
            det["verification_status"] = det.get("verification_status") or "unverified"

        attrs = dict(det.get("attributes") or {})
        attrs["opencv_cue_matched"] = opencv_match is not None
        if gemini_match is not None:
            attrs["gemini_corroboration_id"] = gemini_match.get("detection_id")
        det["attributes"] = attrs

    # Also log Gemini-observed features not covered by any primary YOLO detection
    if yolo_ran and gemini_detections:
        for g in gemini_detections:
            gb = (g["bbox"]["x_min"], g["bbox"]["y_min"], g["bbox"]["x_max"], g["bbox"]["y_max"])
            matched = any(
                compute_iou(
                    gb,
                    (p["bbox"]["x_min"], p["bbox"]["y_min"], p["bbox"]["x_max"], p["bbox"]["y_max"]),
                ) >= 0.20
                for p in primary_detections
            )
            if not matched:
                disagreements.append(
                    {
                        "detection_id": g.get("detection_id"),
                        "primary_class": None,
                        "secondary_source": "gemini_vision",
                        "secondary_class": g.get("class_name"),
                        "reason": f"Gemini observed '{g.get('label')}' in {g.get('approximate_image_region', 'region')} without a matching YOLO detection.",
                    }
                )

    return {
        "corroborated_count": corroborated_count,
        "disputed_count": sum(1 for d in primary_detections if d.get("verification_status") == "disputed"),
        "disagreements": disagreements,
    }
