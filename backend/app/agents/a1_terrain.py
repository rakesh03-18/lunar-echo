from __future__ import annotations

import csv
import io
import math
import time
from pathlib import Path
from typing import Any, Optional

import cv2
import numpy as np

from ..config import DATA_DIR, FRONTEND_ASSETS_DIR, IMAGES_UPLOAD_DIR, MODELS_DIR, REPORTS_DIR, SHIPPED_MODELS_DIR
from ..store import (
    ensure_analysis_run,
    generate_artifact_id,
    get_artifact,
    save_agent_output,
    save_uploaded_artifact,
)

SAMPLE_SITE_IMAGES: dict[str, str] = {
    "alpha": "site_alpha_sample.png",
    "beta": "site_beta_sample.png",
    "gamma": "site_gamma_sample.png",
}


def find_lunar_yolo_model() -> Optional[Path]:
    """Check local and shipped models directories for a lunar-trained YOLO weights file."""
    for model_dir in (MODELS_DIR, SHIPPED_MODELS_DIR):
        if not model_dir.exists():
            continue
        for ext in ("*.pt", "*.onnx"):
            for candidate in sorted(model_dir.glob(ext)):
                name = candidate.name.lower()
                if "lunar" in name or "crater" in name or "yolo" in name or "hazard" in name:
                    return candidate
    return None


def get_yolo_pipeline_status() -> dict[str, Any]:
    model_path = find_lunar_yolo_model()
    if model_path is not None:
        return {
            "status": "YOLO_LUNAR_READY",
            "model_available": True,
            "model_name": model_path.name,
            "expected_path": "backend/data/models/lunar_hazards_yolo.pt",
            "note": f"Local lunar YOLO model loaded ({model_path.name}).",
        }
    return {
        "status": "MODEL NOT INSTALLED",
        "model_available": False,
        "model_name": None,
        "expected_path": "backend/data/models/lunar_hazards_yolo.pt",
        "dataset_requirement": (
            "YOLO-format labelled lunar crater, boulder, and rock dataset "
            "(e.g., LROC NAC, Chandrayaan-2 TMC-2 / OHRC, or LU5M812f)."
        ),
        "training_command": "yolo detect train data=lunar_hazards.yaml model=yolov8n.pt epochs=100 imgsz=640",
        "note": (
            "No lunar-trained YOLO weights found at backend/data/models/lunar_hazards_yolo.pt. "
            "Untrained/generic COCO weights are NOT used as a lunar detector. "
            "Running deterministic OpenCV image processing fallback (clearly labeled non-YOLO)."
        ),
    }


def store_uploaded_yolo_model(file_bytes: bytes, filename: str) -> dict[str, Any]:
    ext = Path(filename).suffix.lower()
    if ext not in {".pt", ".onnx"}:
        raise ValueError("Unsupported model format. Upload a trained YOLO .pt or .onnx weights file.")
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    target = MODELS_DIR / f"lunar_hazards_yolo{ext}"
    target.write_bytes(file_bytes)
    return get_yolo_pipeline_status()


def _ensure_sample_site_tile(site_id: str) -> Path:
    datasets_dir = DATA_DIR / "datasets"
    datasets_dir.mkdir(parents=True, exist_ok=True)
    site = site_id.lower()
    out_path = datasets_dir / SAMPLE_SITE_IMAGES.get(site, "site_alpha_sample.png")
    if out_path.exists():
        return out_path

    rng = np.random.default_rng({"alpha": 101, "beta": 202, "gamma": 303}.get(site, 101))
    size = 512
    base = np.full((size, size), 118.0, dtype=np.float32)
    noise = cv2.GaussianBlur(rng.normal(0, 6.0, (size, size)).astype(np.float32), (5, 5), 1.2)
    base += noise

    def draw_crater(img: np.ndarray, cx: int, cy: int, r: int) -> None:
        cv2.circle(img, (cx - 2, cy - 2), r + 3, 178.0, 4)
        cv2.circle(img, (cx, cy), r, 46.0, -1)
        cv2.ellipse(
            img,
            (cx + int(r * 0.18), cy + int(r * 0.18)),
            (max(2, int(r * 0.72)), max(2, int(r * 0.72))),
            0,
            0,
            360,
            88.0,
            -1,
        )

    def draw_boulder(img: np.ndarray, bx: int, by: int, br: int) -> None:
        cv2.circle(img, (bx + 2, by + 2), br + 1, 24.0, -1)
        cv2.circle(img, (bx, by), br, 232.0, -1)

    if site == "alpha":
        for cx, cy, r in [(74, 82, 28), (436, 412, 32)]:
            draw_crater(base, cx, cy, r)
        for bx, by, br in [(115, 390, 4), (402, 120, 4)]:
            draw_boulder(base, bx, by, br)
    elif site == "beta":
        for cx, cy, r in [(310, 190, 36), (110, 340, 26), (390, 395, 22), (160, 120, 20)]:
            draw_crater(base, cx, cy, r)
        for bx, by, br in [(220, 235, 5), (275, 285, 4), (195, 310, 5), (340, 150, 4), (140, 220, 4)]:
            draw_boulder(base, bx, by, br)
        cv2.ellipse(base, (410, 130), (62, 38), 22, 0, 360, 18.0, -1)
    else:
        for cx, cy, r in [
            (240, 235, 38), (155, 190, 28), (335, 290, 30),
            (180, 340, 26), (345, 145, 24), (95, 110, 22), (420, 390, 28),
        ]:
            draw_crater(base, cx, cy, r)
        for bx, by, br in [
            (265, 260, 6), (225, 275, 5), (290, 220, 5), (205, 215, 4),
            (315, 250, 6), (170, 290, 5), (250, 185, 5), (360, 325, 6),
        ]:
            draw_boulder(base, bx, by, br)

    cv2.imwrite(str(out_path), np.clip(base, 0, 255).astype(np.uint8))
    return out_path


def store_uploaded_lunar_image(
    file_bytes: bytes,
    filename: str,
    mime_type: str,
    site_id: str = "alpha",
    run_id: Optional[str] = None,
    meters_per_pixel: Optional[float] = None,
) -> dict[str, Any]:
    arr = np.frombuffer(file_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Uploaded file could not be decoded as a supported image (JPG, JPEG, PNG, TIFF).")

    height, width = img.shape[:2]
    IMAGES_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    artifact_id = generate_artifact_id("IMG")
    safe_ext = Path(filename).suffix.lower() if Path(filename).suffix else ".png"
    if safe_ext not in {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".bmp"}:
        safe_ext = ".png"
    target_path = IMAGES_UPLOAD_DIR / f"{artifact_id}{safe_ext}"
    target_path.write_bytes(file_bytes)

    resolved_run = ensure_analysis_run(run_id, site_id) if run_id else None

    return save_uploaded_artifact(
        artifact_id=artifact_id,
        run_id=resolved_run,
        site_id=site_id,
        kind="lunar_image",
        filename=filename,
        stored_path=str(target_path),
        mime_type=mime_type or "image/png",
        size_bytes=len(file_bytes),
        width=int(width),
        height=int(height),
        metadata={
            "calibrated_meters_per_pixel": float(meters_per_pixel) if meters_per_pixel else None,
            "channels": int(img.shape[2]) if img.ndim == 3 else 1,
        },
    )


def _iou(box_a: list[int], box_b: list[int]) -> float:
    ax1, ay1, ax2, ay2 = box_a
    bx1, by1, bx2, by2 = box_b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    if ix2 <= ix1 or iy2 <= iy1:
        return 0.0
    inter = (ix2 - ix1) * (iy2 - iy1)
    area_a = max(1, (ax2 - ax1) * (ay2 - ay1))
    area_b = max(1, (bx2 - bx1) * (by2 - by1))
    return inter / float(area_a + area_b - inter)


def _classify_severity(kind: str, diameter_px: float, min_dim: int, conf: float) -> str:
    rel = diameter_px / max(1.0, float(min_dim))
    if kind == "crater" and (rel >= 0.08 or conf >= 0.68):
        return "high"
    if kind == "boulder" and (rel >= 0.035 or conf >= 0.7):
        return "high"
    if kind in {"shadow_pocket", "crater", "boulder", "rock"}:
        return "medium"
    return "info"


def _run_yolo_lunar_inference(
    model_path: Path,
    image_bgr: np.ndarray,
    calibrated_mpp: Optional[float],
) -> dict[str, list[dict[str, Any]]]:
    from ultralytics import YOLO  # type: ignore

    model = YOLO(str(model_path))
    results = model.predict(source=image_bgr, conf=0.25, verbose=False)
    h, w = image_bgr.shape[:2]
    min_dim = min(h, w)

    craters: list[dict[str, Any]] = []
    boulders: list[dict[str, Any]] = []
    other_hazards: list[dict[str, Any]] = []

    if results:
        res = results[0]
        names = res.names or {}
        for box in res.boxes:
            cls_id = int(box.cls[0])
            raw_label = str(names.get(cls_id, f"hazard_{cls_id}")).strip()
            lower_label = raw_label.lower()
            conf = float(box.conf[0])
            x1, y1, x2, y2 = [int(round(v)) for v in box.xyxy[0].tolist()]
            x1, y1 = max(0, x1), max(0, y1)
            x2, y2 = min(w - 1, x2), min(h - 1, y2)
            bw, bh = max(1, x2 - x1), max(1, y2 - y1)
            cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
            diam_px = float(max(bw, bh))

            if "crater" in lower_label:
                kind = "crater"
                prefix = "CR"
            elif "boulder" in lower_label:
                kind = "boulder"
                prefix = "BD"
            else:
                kind = lower_label.replace(" ", "_")
                prefix = "HZ"

            det = {
                "id": f"{prefix}-{len(craters) + len(boulders) + len(other_hazards) + 1:02d}",
                "kind": kind,
                "label": raw_label,
                "severity": _classify_severity(kind, diam_px, min_dim, conf),
                "bbox_px": [x1, y1, x2, y2],
                "center_px": [round(cx, 1), round(cy, 1)],
                "normalized_center": [round(cx / w, 4), round(cy / h, 4)],
                "diameter_px": round(diam_px, 1),
                "diameter_m": round(diam_px * calibrated_mpp, 2) if calibrated_mpp else None,
                "confidence": round(conf, 3),
                "detector": f"YOLO ({model_path.name})",
            }
            if kind == "crater":
                craters.append(det)
            elif kind == "boulder":
                boulders.append(det)
            else:
                other_hazards.append(det)

    return {"craters": craters, "boulders": boulders, "other_hazards": other_hazards}


def _detect_craters_cv(
    gray: np.ndarray,
    calibrated_mpp: Optional[float],
    max_craters: int = 24,
) -> list[dict[str, Any]]:
    h, w = gray.shape
    min_dim = min(h, w)
    clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8)).apply(gray)
    blurred = cv2.GaussianBlur(clahe, (7, 7), 1.6)

    min_r = max(10, int(min_dim * 0.025))
    max_r = max(min_r + 12, int(min_dim * 0.22))

    circles = cv2.HoughCircles(
        blurred,
        cv2.HOUGH_GRADIENT,
        dp=1.2,
        minDist=max(24, int(min_dim * 0.08)),
        param1=110,
        param2=44,
        minRadius=min_r,
        maxRadius=max_r,
    )

    detections: list[dict[str, Any]] = []
    if circles is None:
        return detections

    candidates = np.round(circles[0, :]).astype(int)
    scored: list[tuple[float, int, int, int]] = []
    for cx, cy, r in candidates:
        if cx - r < 0 or cy - r < 0 or cx + r >= w or cy + r >= h:
            continue
        yy, xx = np.ogrid[:h, :w]
        dist = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
        inner_mask = dist <= max(2, int(r * 0.65))
        rim_mask = (dist >= max(3, int(r * 0.85))) & (dist <= int(r * 1.15))
        if not np.any(inner_mask) or not np.any(rim_mask):
            continue

        inner_vals = clahe[inner_mask].astype(np.float32)
        rim_vals = clahe[rim_mask].astype(np.float32)
        contrast = float(np.mean(rim_vals) - np.mean(inner_vals))
        inner_std = float(np.std(inner_vals))

        left_half = clahe[max(0, cy - r) : min(h, cy + r), max(0, cx - r) : cx]
        right_half = clahe[max(0, cy - r) : min(h, cy + r), cx : min(w, cx + r)]
        illum_asym = (
            abs(float(np.mean(left_half)) - float(np.mean(right_half)))
            if left_half.size and right_half.size
            else 0.0
        )

        if contrast < 10.0 and illum_asym < 16.0:
            continue

        score = max(0.0, contrast * 0.012) + min(0.35, illum_asym * 0.011) + min(0.2, inner_std * 0.004)
        conf = float(np.clip(0.36 + score * 0.48, 0.36, 0.84))
        scored.append((conf, int(cx), int(cy), int(r)))

    scored.sort(key=lambda item: item[0], reverse=True)
    kept_boxes: list[list[int]] = []
    for conf, cx, cy, r in scored:
        box = [max(0, cx - r), max(0, cy - r), min(w - 1, cx + r), min(h - 1, cy + r)]
        if any(_iou(box, kb) > 0.35 for kb in kept_boxes):
            continue
        kept_boxes.append(box)
        diam_px = float(r * 2.0)
        detections.append(
            {
                "id": f"CR-{len(detections) + 1:02d}",
                "kind": "crater",
                "label": "crater",
                "severity": _classify_severity("crater", diam_px, min_dim, conf),
                "bbox_px": box,
                "center_px": [cx, cy],
                "normalized_center": [round(cx / w, 4), round(cy / h, 4)],
                "diameter_px": round(diam_px, 1),
                "diameter_m": round(diam_px * calibrated_mpp, 2) if calibrated_mpp else None,
                "confidence": round(conf, 3),
                "detector": "OpenCV Hough+RimContrast (Fallback; Lunar YOLO Not Installed)",
            }
        )
        if len(detections) >= max_craters:
            break

    return detections


def _detect_boulders_cv(
    gray: np.ndarray,
    calibrated_mpp: Optional[float],
    max_boulders: int = 36,
) -> list[dict[str, Any]]:
    h, w = gray.shape
    min_dim = min(h, w)
    smooth = cv2.GaussianBlur(gray, (5, 5), 0.9)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
    tophat = cv2.morphologyEx(smooth, cv2.MORPH_TOPHAT, kernel)

    _, thresh = cv2.threshold(tophat, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    thresh = cv2.morphologyEx(thresh, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))

    contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    min_area = max(12.0, (h * w) * 0.00003)
    max_area = max(350.0, (h * w) * 0.0045)

    scored: list[tuple[float, list[int], float, float, float]] = []
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < min_area or area > max_area:
            continue
        x, y, bw, bh = cv2.boundingRect(cnt)
        if bw < 3 or bh < 3 or max(bw / bh, bh / bw) > 3.2:
            continue
        perim = cv2.arcLength(cnt, True)
        circularity = (4.0 * math.pi * area / (perim * perim)) if perim > 0 else 0.0
        if circularity < 0.32:
            continue

        patch = tophat[y : y + bh, x : x + bw]
        peak_contrast = float(np.max(patch)) if patch.size else 0.0
        pad = max(3, int(max(bw, bh) * 0.6))
        rx1, ry1 = max(0, x - pad), max(0, y - pad)
        rx2, ry2 = min(w, x + bw + pad), min(h, y + bh + pad)
        ring = gray[ry1:ry2, rx1:rx2]
        shadow_contrast = float(np.max(ring) - np.min(ring)) if ring.size else 0.0

        if peak_contrast < 55.0 or shadow_contrast < 65.0:
            continue

        conf = float(
            np.clip(
                0.32 + (peak_contrast / 255.0) * 0.35 + (shadow_contrast / 255.0) * 0.2 + circularity * 0.12,
                0.35,
                0.86,
            )
        )
        cx, cy = x + bw / 2.0, y + bh / 2.0
        box = [x, y, x + bw, y + bh]
        scored.append((conf, box, cx, cy, float(max(bw, bh))))

    scored.sort(key=lambda item: item[0], reverse=True)
    detections: list[dict[str, Any]] = []
    kept_boxes: list[list[int]] = []
    for conf, box, cx, cy, diam in scored:
        if any(_iou(box, kb) > 0.3 for kb in kept_boxes):
            continue
        kept_boxes.append(box)
        detections.append(
            {
                "id": f"BD-{len(detections) + 1:02d}",
                "kind": "boulder",
                "label": "boulder",
                "severity": _classify_severity("boulder", diam, min_dim, conf),
                "bbox_px": box,
                "center_px": [round(cx, 1), round(cy, 1)],
                "normalized_center": [round(cx / w, 4), round(cy / h, 4)],
                "diameter_px": round(diam, 1),
                "diameter_m": round(diam * calibrated_mpp, 2) if calibrated_mpp else None,
                "confidence": round(conf, 3),
                "detector": "OpenCV Morphological TopHat (Fallback; Lunar YOLO Not Installed)",
            }
        )
        if len(detections) >= max_boulders:
            break

    return detections


def _detect_other_terrain_hazards(
    gray: np.ndarray,
    seg: np.ndarray,
    calibrated_mpp: Optional[float],
    max_items: int = 10,
) -> list[dict[str, Any]]:
    """Identify deep shadow pockets and rough ridge clusters as 'other' terrain hazards."""
    h, w = gray.shape
    min_dim = min(h, w)
    shadow_mask = (seg == 1).astype(np.uint8) * 255
    shadow_mask = cv2.morphologyEx(shadow_mask, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    contours, _ = cv2.findContours(shadow_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    min_shadow_area = max(180.0, (h * w) * 0.0025)
    others: list[dict[str, Any]] = []
    for cnt in sorted(contours, key=cv2.contourArea, reverse=True):
        area = cv2.contourArea(cnt)
        if area < min_shadow_area:
            continue
        x, y, bw, bh = cv2.boundingRect(cnt)
        cx, cy = x + bw / 2.0, y + bh / 2.0
        diam = float(max(bw, bh))
        others.append(
            {
                "id": f"SH-{len(others) + 1:02d}",
                "kind": "shadow_pocket",
                "label": "deep_shadow",
                "severity": "medium",
                "bbox_px": [x, y, x + bw, y + bh],
                "center_px": [round(cx, 1), round(cy, 1)],
                "normalized_center": [round(cx / w, 4), round(cy / h, 4)],
                "diameter_px": round(diam, 1),
                "diameter_m": round(diam * calibrated_mpp, 2) if calibrated_mpp else None,
                "confidence": 0.72,
                "detector": "Optical Shadow Segmentation",
            }
        )
        if len(others) >= max_items:
            break
    return others


def _segment_terrain(
    gray: np.ndarray,
    craters: list[dict[str, Any]],
    boulders: list[dict[str, Any]],
) -> tuple[np.ndarray, dict[str, float]]:
    h, w = gray.shape
    seg = np.zeros((h, w), dtype=np.uint8)

    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    grad_mag = np.sqrt(gx * gx + gy * gy)
    rough_thresh = float(np.percentile(grad_mag, 84))
    seg[grad_mag >= max(35.0, rough_thresh)] = 2

    # Deep optical shadows
    seg[gray < 30] = 1

    for c in craters:
        cx, cy = [int(round(v)) for v in c["center_px"]]
        r = max(4, int(round(c["diameter_px"] / 2.0)))
        cv2.circle(seg, (cx, cy), r, 3, -1)
    for b in boulders:
        x1, y1, x2, y2 = b["bbox_px"]
        cv2.rectangle(seg, (x1, y1), (x2, y2), 3, -1)

    total = float(h * w)
    stats = {
        "nominal_pct": round(float(np.sum(seg == 0)) / total * 100.0, 2),
        "deep_shadow_pct": round(float(np.sum(seg == 1)) / total * 100.0, 2),
        "high_roughness_pct": round(float(np.sum(seg == 2)) / total * 100.0, 2),
        "hazard_footprint_pct": round(float(np.sum(seg == 3)) / total * 100.0, 2),
    }
    return seg, stats


def draw_hazard_overlay_on_image(
    image_bgr: np.ndarray,
    seg: np.ndarray,
    detections: list[dict[str, Any]],
) -> np.ndarray:
    """
    Draw category-colored hazard overlay:
      - Red: Craters
      - Orange: Boulders / Rocks
      - Cyan: Other hazards & terrain roughness info
    """
    annotated = image_bgr.copy()

    # Cyan subtle highlight for detected terrain roughness information
    info_layer = annotated.copy()
    info_layer[seg == 2] = (238, 211, 34)  # BGR Cyan
    annotated = cv2.addWeighted(annotated, 0.88, info_layer, 0.12, 0)

    for det in detections:
        kind = str(det.get("kind", "")).lower()
        if kind == "crater":
            color = (68, 68, 239)   # BGR Red
        elif kind in {"boulder", "rock"}:
            color = (22, 115, 249)  # BGR Orange
        else:
            color = (238, 211, 34)  # BGR Cyan

        x1, y1, x2, y2 = det["bbox_px"]
        cx, cy = [int(round(v)) for v in det["center_px"]]
        if kind == "crater":
            r = max(4, int(round(det["diameter_px"] / 2.0)))
            cv2.circle(annotated, (cx, cy), r, color, 2)
        cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
        text = f"{det['id']} {det['label']} {int(det['confidence'] * 100)}%"
        cv2.putText(
            annotated,
            text,
            (x1, max(14, y1 - 4)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.40,
            color,
            1,
            cv2.LINE_AA,
        )

    return annotated


def _render_overlays(
    analysis_tag: str,
    image_bgr: np.ndarray,
    seg: np.ndarray,
    detections: list[dict[str, Any]],
) -> tuple[str, str]:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    h, w = image_bgr.shape[:2]

    annotated = draw_hazard_overlay_on_image(image_bgr, seg, detections)
    ann_name = f"a1_{analysis_tag}_annotated.png"
    cv2.imwrite(str(REPORTS_DIR / ann_name), annotated)

    seg_bgr = np.zeros((h, w, 3), dtype=np.uint8)
    seg_bgr[seg == 0] = (38, 25, 14)      # Nominal dark slate
    seg_bgr[seg == 1] = (22, 115, 249)    # Shadow (Orange)
    seg_bgr[seg == 2] = (238, 211, 34)    # Terrain roughness info (Cyan)
    seg_bgr[seg == 3] = (68, 68, 239)     # High hazard (Red)
    seg_blend = cv2.addWeighted(image_bgr, 0.35, seg_bgr, 0.65, 0)

    seg_name = f"a1_{analysis_tag}_segmentation.png"
    cv2.imwrite(str(REPORTS_DIR / seg_name), seg_blend)

    return ann_name, seg_name


def run_a1_terrain_analysis(
    site_id: str = "alpha",
    run_id: Optional[str] = None,
    artifact_id: Optional[str] = None,
    sample_image_name: Optional[str] = None,
    meters_per_pixel: Optional[float] = None,
    save_to_evidence: bool = True,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    site = site_id.lower()
    resolved_run = ensure_analysis_run(run_id, site, title="Automated Lunar Landing Analysis")

    image_path: Optional[Path] = None
    source_label = ""
    is_sample_input = False
    calibrated_mpp = float(meters_per_pixel) if meters_per_pixel else None

    if artifact_id:
        art = get_artifact(artifact_id)
        if art is None or art["kind"] != "lunar_image":
            raise FileNotFoundError(f"Uploaded lunar image artifact '{artifact_id}' not found.")
        image_path = Path(art["stored_path"])
        source_label = f"Uploaded image: {art['filename']}"
        if calibrated_mpp is None and art.get("metadata", {}).get("calibrated_meters_per_pixel"):
            calibrated_mpp = float(art["metadata"]["calibrated_meters_per_pixel"])
    elif sample_image_name:
        chosen = sample_image_name
        candidate_path = (FRONTEND_ASSETS_DIR / chosen).resolve()
        if not candidate_path.exists():
            raise FileNotFoundError(f"Sample terrain asset '{chosen}' not found.")
        image_path = candidate_path
        source_label = f"Sample local asset: {chosen} (demonstration tile)"
        is_sample_input = True
    else:
        image_path = _ensure_sample_site_tile(site)
        source_label = f"Sample site dataset: {image_path.name} (demonstration tile)"
        is_sample_input = True

    image_bgr = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if image_bgr is None:
        raise ValueError(f"Failed to decode image at {image_path}")

    orig_h, orig_w = image_bgr.shape[:2]
    scale_factor = 1.0
    if max(orig_w, orig_h) > 1024:
        scale_factor = 1024.0 / float(max(orig_w, orig_h))
        image_bgr = cv2.resize(
            image_bgr,
            (int(round(orig_w * scale_factor)), int(round(orig_h * scale_factor))),
            interpolation=cv2.INTER_AREA,
        )
    effective_mpp = (calibrated_mpp / scale_factor) if calibrated_mpp else None
    proc_h, proc_w = image_bgr.shape[:2]
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)

    yolo_status = get_yolo_pipeline_status()
    model_path = find_lunar_yolo_model()
    if yolo_status["model_available"] and model_path is not None:
        det_res = _run_yolo_lunar_inference(model_path, image_bgr, effective_mpp)
        craters = det_res["craters"]
        boulders = det_res["boulders"]
        other_hazards = det_res["other_hazards"]
        seg, seg_stats = _segment_terrain(gray, craters, boulders)
        model_info = f"YOLO Lunar Model ({model_path.name})"
        detection_mode = "YOLO_LUNAR_INFERENCE"
        all_dets = craters + boulders + other_hazards
        confidence = round(float(np.mean([d["confidence"] for d in all_dets])) if all_dets else 0.72, 3)
        status = "COMPLETED"
    else:
        craters = _detect_craters_cv(gray, effective_mpp)
        boulders = _detect_boulders_cv(gray, effective_mpp)
        seg, seg_stats = _segment_terrain(gray, craters, boulders)
        other_hazards = _detect_other_terrain_hazards(gray, seg, effective_mpp)
        model_info = "YOLO Lunar Model: MODEL NOT INSTALLED (OpenCV CV fallback active)"
        detection_mode = "OPENCV_FALLBACK_YOLO_NOT_INSTALLED"
        all_dets = craters + boulders + other_hazards
        confidence = round(float(np.mean([d["confidence"] for d in all_dets])) * 0.75 if all_dets else 0.40, 3)
        status = "MODEL_NOT_INSTALLED_FALLBACK"

    tag = f"{resolved_run}_{site}_{generate_artifact_id('RPT')[-6:]}"
    ann_file, seg_file = _render_overlays(tag, image_bgr, seg, all_dets)
    processing_time_ms = round((time.perf_counter() - t0) * 1000.0, 1)

    total_hazards = len(craters) + len(boulders) + len(other_hazards)
    area_m2 = round((proc_w * effective_mpp) * (proc_h * effective_mpp), 2) if effective_mpp else None
    hazard_density_per_100m2 = round((total_hazards / area_m2) * 100.0, 4) if area_m2 else None

    assumptions = [
        f"Processed image dimensions: {proc_w}x{proc_h} px (original {orig_w}x{orig_h} px).",
        (
            f"Calibrated scale: {effective_mpp:.4f} m/pixel."
            if effective_mpp
            else "Uncalibrated 2D image: coordinates are reported in image pixels only; physical meter dimensions and lat/lon are NOT fabricated."
        ),
        "Deep optical shadow pockets (<30/255 luminance) occlude surface hazards and are marked as medium uncertainty hazards.",
    ]
    if not yolo_status["model_available"]:
        assumptions.append(
            "Lunar YOLO weights are NOT installed; detections come from deterministic OpenCV feature extraction, not a trained YOLO lunar detector."
        )

    limitations = [
        "Ordinary 2D optical imagery cannot measure true terrain elevation, slope angles, or geographic coordinates without a DEM or camera calibration.",
        "Sub-pixel boulders below ~3 px cannot be resolved reliably.",
    ]

    output_payload: dict[str, Any] = {
        "run_id": resolved_run,
        "site_id": site,
        "source": source_label,
        "artifact_id": artifact_id,
        "is_sample_input": is_sample_input,
        "image_dimensions_px": {"width": proc_w, "height": proc_h},
        "original_dimensions_px": {"width": orig_w, "height": orig_h},
        "meters_per_pixel": round(effective_mpp, 4) if effective_mpp else None,
        "area_m2": area_m2,
        "yolo_pipeline": yolo_status,
        "detection_mode": detection_mode,
        "processing_time_ms": processing_time_ms,
        "total_hazards": total_hazards,
        "crater_count": len(craters),
        "boulder_count": len(boulders),
        "other_hazard_count": len(other_hazards),
        "craters": craters,
        "boulders": boulders,
        "other_hazards": other_hazards,
        "all_detections": all_dets,
        "segmentation_stats": seg_stats,
        "hazard_density_per_100m2": hazard_density_per_100m2,
        "annotated_image_url": f"/api/v1/artifacts/report/{ann_file}",
        "segmentation_image_url": f"/api/v1/artifacts/report/{seg_file}",
        "limitations": limitations,
        "_internal_seg_file": seg_file,
    }

    finding = (
        f"A1 analyzed {source_label} ({proc_w}x{proc_h}px, {processing_time_ms}ms): "
        f"{total_hazards} total hazards ({len(craters)} craters, {len(boulders)} boulders, {len(other_hazards)} other); "
        f"YOLO={yolo_status['status']}."
    )

    saved = save_agent_output(
        run_id=resolved_run,
        site_id=site,
        agent_code="A1",
        status=status,
        model_info=model_info,
        confidence=confidence,
        assumptions=assumptions,
        inputs={
            "artifact_id": artifact_id,
            "sample_image_name": sample_image_name if not artifact_id else None,
            "meters_per_pixel": meters_per_pixel,
        },
        output={k: v for k, v in output_payload.items() if not k.startswith("_")},
        evidence_finding=finding if save_to_evidence else None,
        evidence_source=f"A1 Terrain Intelligence ({source_label})",
        evidence_confidence_label=f"{yolo_status['status']} (conf={confidence:.2f})",
    )
    output_payload["output_id"] = saved["id"]
    output_payload["status"] = status
    output_payload["confidence"] = confidence
    output_payload["model_info"] = model_info
    output_payload["assumptions"] = assumptions
    output_payload["created_at"] = saved["created_at"]
    return output_payload


def export_a1_report_csv(a1_record: dict[str, Any]) -> str:
    out = a1_record.get("output", {})
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "run_id", "feature_id", "kind", "label", "severity",
            "x1_px", "y1_px", "x2_px", "y2_px", "center_x_px", "center_y_px",
            "diameter_px", "diameter_m", "confidence", "detector",
        ]
    )
    for item in out.get("all_detections", out.get("craters", []) + out.get("boulders", [])):
        x1, y1, x2, y2 = item["bbox_px"]
        cx, cy = item["center_px"]
        writer.writerow([
            a1_record.get("run_id"),
            item["id"],
            item["kind"],
            item.get("label", item["kind"]),
            item.get("severity", "medium"),
            x1, y1, x2, y2, cx, cy,
            item["diameter_px"],
            item.get("diameter_m") if item.get("diameter_m") is not None else "uncalibrated",
            item["confidence"],
            item["detector"],
        ])
    return buf.getvalue()
