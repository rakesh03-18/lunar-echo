"""Real Multi-Scale Tiled Lunar YOLO & Optional Segmentation Service."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import time
from typing import Any, Optional

import cv2
import numpy as np

from ..config import DATA_DIR, MODELS_DIR, PROJECT_ROOT, resolve_model_file
from .a1_taxonomy import (
    GROUP_COLORS_BGR,
    HIGH_CONFIDENCE_FLOOR,
    get_bgr_color_for_class,
    get_class_threshold,
    get_inference_config,
    resolve_lunar_class,
)
from .box_fusion import (
    compute_overlapping_tiles,
    fuse_and_deduplicate_detections,
    tile_box_to_original,
    validate_and_clip_bbox,
)

# Keep Ultralytics settings inside writable data folder
os.environ.setdefault("YOLO_CONFIG_DIR", str((DATA_DIR / ".ultralytics").resolve()))

CANONICAL_YOLO_MODEL_PATH = resolve_model_file("lunar_hazards_yolo.pt")
MODEL_METADATA_JSON_PATH = resolve_model_file("lunar_hazards_yolo.metadata.json")
CANONICAL_SEG_MODEL_PATH = resolve_model_file("lunar_hazards_seg.pt")
TRAINING_REPORT_JSON_PATH = resolve_model_file("lunar_yolo_training_report.json")

_RUNTIME_LIFECYCLE: dict[str, Any] = {
    "lifecycle_status": "MODEL_MISSING",
    "warmup_inference_ran": False,
    "last_error": None,
}

EXPECTED_LUNAR_CLASSES = ["Crater", "Boulder", "Rock", "Surface Hazard"]
_EXPECTED_NORMALIZED = {
    "crater": "Crater",
    "large crater": "Crater",
    "large_crater": "Crater",
    "small crater": "Crater",
    "small_crater": "Crater",
    "craters": "Crater",
    "boulder": "Boulder",
    "large boulder": "Boulder",
    "large_boulder": "Boulder",
    "small boulder": "Boulder",
    "small_boulder": "Boulder",
    "boulders": "Boulder",
    "rock": "Rock",
    "rock cluster": "Rock",
    "rock_cluster": "Rock",
    "rocks": "Rock",
    "surface depression": "Surface Hazard",
    "surface_depression": "Surface Hazard",
    "irregular terrain feature": "Surface Hazard",
    "irregular_terrain_feature": "Surface Hazard",
    "unknown terrain feature": "Surface Hazard",
    "unknown_terrain_feature": "Surface Hazard",
    "surface hazard": "Surface Hazard",
    "surface_hazard": "Surface Hazard",
    "hazard": "Surface Hazard",
}
_GENERIC_COCO_MARKERS = {"person", "bicycle", "car", "motorcycle", "airplane", "bus", "dog", "cat"}

CATEGORY_COLORS_BGR: dict[str, tuple[int, int, int]] = {
    "crater": GROUP_COLORS_BGR["crater"],
    "medium_crater": GROUP_COLORS_BGR["crater"],
    "complex_crater": GROUP_COLORS_BGR["crater"],
    "large_crater": GROUP_COLORS_BGR["crater"],
    "small_crater": GROUP_COLORS_BGR["crater"],
    "boulder": GROUP_COLORS_BGR["boulder"],
    "large_boulder": GROUP_COLORS_BGR["boulder"],
    "small_boulder": GROUP_COLORS_BGR["boulder"],
    "rock": GROUP_COLORS_BGR["rock"],
    "rock_cluster": GROUP_COLORS_BGR["rock"],
    "surface depression": GROUP_COLORS_BGR["unknown"],
    "surface_depression": GROUP_COLORS_BGR["unknown"],
    "irregular terrain feature": GROUP_COLORS_BGR["unknown"],
    "irregular_terrain_feature": GROUP_COLORS_BGR["unknown"],
    "unknown terrain feature": GROUP_COLORS_BGR["unknown"],
    "unknown_terrain_feature": GROUP_COLORS_BGR["unknown"],
    "surface hazard": GROUP_COLORS_BGR["unknown"],
    "surface_hazard": GROUP_COLORS_BGR["unknown"],
}

SEVERITY_COLORS_BGR: dict[str, tuple[int, int, int]] = {
    "high": (68, 68, 239),
    "medium": (22, 115, 249),
    "low": (8, 179, 234),
}

# In-process model cache keyed by (resolved_path_str, mtime_ns) so weights load once across all tiles/runs
_LOADED_YOLO_CACHE: dict[tuple[str, int], dict[str, Any]] = {}


def _select_device() -> str:
    try:
        import torch  # type: ignore

        return "cuda:0" if torch.cuda.is_available() else "cpu"
    except Exception:
        return "cpu"


def assess_image_quality_and_views(image_bgr: np.ndarray) -> dict[str, Any]:
    """Compute non-destructive image quality metrics and selectively build contrast-enhanced view."""
    if image_bgr.ndim == 2:
        gray = image_bgr
    elif image_bgr.ndim == 3 and image_bgr.shape[2] == 1:
        gray = image_bgr[:, :, 0]
    else:
        gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    mean_luma = float(np.mean(gray))
    rms_contrast = float(np.std(gray))
    lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    p5, p95 = np.percentile(gray, [5, 95])
    dynamic_range = float(p95 - p5)
    low_contrast = rms_contrast < 36.0 or dynamic_range < 95.0

    return {
        "mean_brightness": round(mean_luma, 2),
        "rms_contrast": round(rms_contrast, 2),
        "dynamic_range_p5_p95": round(dynamic_range, 2),
        "sharpness_laplacian": round(lap_var, 2),
        "low_contrast_detected": bool(low_contrast),
    }


def build_contrast_enhanced_view(image_bgr: np.ndarray) -> np.ndarray:
    """Gentle CLAHE enhancement on luminance channel only so small boulders/crater rims remain intact."""
    if image_bgr.ndim == 2 or (image_bgr.ndim == 3 and image_bgr.shape[2] == 1):
        gray = image_bgr[:, :, 0] if image_bgr.ndim == 3 else image_bgr
        clahe = cv2.createCLAHE(clipLimit=1.8, tileGridSize=(8, 8))
        return cv2.cvtColor(clahe.apply(gray), cv2.COLOR_GRAY2BGR)
    lab = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=1.8, tileGridSize=(8, 8))
    l_enh = clahe.apply(l_ch)
    merged = cv2.merge((l_enh, a_ch, b_ch))
    return cv2.cvtColor(merged, cv2.COLOR_LAB2BGR)


def compute_sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def discover_project_yolo_weights() -> list[Path]:
    """Scan backend/data/models and project workspace for any .pt/.onnx weights files."""
    found: list[Path] = []
    if CANONICAL_YOLO_MODEL_PATH.exists():
        found.append(CANONICAL_YOLO_MODEL_PATH)

    excluded_parts = {"node_modules", ".git", ".vercel", "dist", ".ultralytics", "speech", "wakeword", "__pycache__"}
    for pattern in ("*.pt", "*.onnx"):
        for path in PROJECT_ROOT.rglob(pattern):
            if any(part in excluded_parts for part in path.parts):
                continue
            resolved = path.resolve()
            if resolved not in [f.resolve() for f in found]:
                found.append(resolved)
    return found


def _load_training_report() -> Optional[dict[str, Any]]:
    if TRAINING_REPORT_JSON_PATH.exists():
        try:
            return json.loads(TRAINING_REPORT_JSON_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    if MODEL_METADATA_JSON_PATH.exists():
        try:
            return json.loads(MODEL_METADATA_JSON_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return None


def _load_model_metadata() -> Optional[dict[str, Any]]:
    if not MODEL_METADATA_JSON_PATH.exists():
        return None
    try:
        return json.loads(MODEL_METADATA_JSON_PATH.read_text(encoding="utf-8"))
    except Exception:
        return None


def _normalize_class_name(raw_name: str) -> Optional[str]:
    key = raw_name.strip().lower().replace("-", " ")
    if key in _EXPECTED_NORMALIZED:
        return _EXPECTED_NORMALIZED[key]
    for k, canonical in _EXPECTED_NORMALIZED.items():
        if k in key:
            return canonical
    return None


def _get_cached_or_load_yolo(model_path: Path) -> dict[str, Any]:
    resolved = model_path.resolve()
    mtime_ns = resolved.stat().st_mtime_ns
    cache_key = (str(resolved), mtime_ns)
    if cache_key in _LOADED_YOLO_CACHE:
        return _LOADED_YOLO_CACHE[cache_key]

    from ultralytics import YOLO  # type: ignore

    model = YOLO(str(resolved))
    names_map = getattr(model, "names", None) or {}
    if isinstance(names_map, dict):
        class_list = [str(names_map[k]) for k in sorted(names_map.keys())]
    elif isinstance(names_map, (list, tuple)):
        class_list = [str(x) for x in names_map]
    else:
        class_list = []

    lower_classes = {c.strip().lower() for c in class_list}
    is_coco = len(_GENERIC_COCO_MARKERS & lower_classes) >= 3
    matched_canonical = {norm for c in class_list if (norm := _normalize_class_name(c)) is not None}
    compatible = bool(class_list) and not is_coco and len(matched_canonical) >= 1

    ckpt_meta = getattr(model, "ckpt", None) or {}
    train_args = ckpt_meta.get("train_args") if isinstance(ckpt_meta, dict) else {}
    base_arch = str(train_args.get("model") or "").strip() if isinstance(train_args, dict) else ""

    arch_info = f"YOLOv8 ({base_arch})" if base_arch else "Ultralytics YOLO"
    inner_yaml = getattr(getattr(model, "model", None), "yaml", None)
    if not base_arch and isinstance(inner_yaml, dict) and inner_yaml.get("yaml_file"):
        arch_info = f"Ultralytics YOLO ({inner_yaml['yaml_file']})"
    elif not base_arch and getattr(model, "task", None):
        arch_info = f"Ultralytics YOLO (task={model.task})"

    if not compatible:
        reason = (
            f"Model '{model_path.name}' appears to be a generic COCO/non-lunar model "
            f"(classes={class_list[:8]}) and is explicitly rejected as a lunar detector."
            if is_coco
            else f"Model '{model_path.name}' classes {class_list} do not match supported lunar classes."
        )
    else:
        reason = f"Compatible lunar YOLO model loaded with classes {class_list}."

    info = {
        "loadable": True,
        "compatible": compatible,
        "is_coco": is_coco,
        "architecture": arch_info,
        "task": str(getattr(model, "task", "detect")),
        "detected_classes": class_list,
        "matched_lunar_classes": sorted(matched_canonical),
        "reason": reason,
        "_model": model if compatible else None,
    }
    _LOADED_YOLO_CACHE[cache_key] = info
    return info


def initialize_lunar_yolo_model(run_warmup_test: bool = True) -> dict[str, Any]:
    """
    Initialize & validate lunar YOLO model once at backend startup or cache reset:
    checks file presence -> reads weights & classes -> runs test inference -> records lifecycle state.
    """
    _RUNTIME_LIFECYCLE["lifecycle_status"] = "MODEL_LOADING"
    _RUNTIME_LIFECYCLE["last_error"] = None
    _RUNTIME_LIFECYCLE["warmup_inference_ran"] = False

    discovered = discover_project_yolo_weights()
    if not discovered:
        _RUNTIME_LIFECYCLE["lifecycle_status"] = "MODEL_MISSING"
        return inspect_lunar_yolo_model()

    last_err: Optional[str] = None
    non_lunar = False
    for cand in discovered:
        if cand.name == CANONICAL_SEG_MODEL_PATH.name:
            continue
        check = _inspect_model_compatibility(cand)
        if not check.get("loadable"):
            last_err = check.get("reason")
            continue
        if not check.get("compatible"):
            non_lunar = True
            last_err = check.get("reason")
            continue

        model_obj = check.get("_model")
        if run_warmup_test and model_obj is not None:
            try:
                dummy = np.full((128, 128, 3), 110, dtype=np.uint8)
                _ = model_obj.predict(source=dummy, conf=0.5, device=_select_device(), verbose=False)
                _RUNTIME_LIFECYCLE["warmup_inference_ran"] = True
            except Exception as exc:
                _RUNTIME_LIFECYCLE["lifecycle_status"] = "MODEL_ERROR"
                _RUNTIME_LIFECYCLE["last_error"] = f"Warmup test inference failed: {exc}"
                return inspect_lunar_yolo_model()

        _RUNTIME_LIFECYCLE["lifecycle_status"] = "MODEL_READY"
        _RUNTIME_LIFECYCLE["last_error"] = None
        return inspect_lunar_yolo_model()

    _RUNTIME_LIFECYCLE["lifecycle_status"] = (
        "MODEL_NOT_LUNAR_TRAINED" if non_lunar else "MODEL_ERROR"
    )
    _RUNTIME_LIFECYCLE["last_error"] = last_err
    return inspect_lunar_yolo_model()


def _inspect_model_compatibility(model_path: Path) -> dict[str, Any]:
    try:
        return _get_cached_or_load_yolo(model_path)
    except Exception as exc:
        return {
            "loadable": False,
            "compatible": False,
            "architecture": None,
            "task": None,
            "detected_classes": [],
            "matched_lunar_classes": [],
            "reason": f"Failed to load YOLO weights '{model_path.name}': {exc}",
            "_model": None,
        }


def inspect_lunar_yolo_model() -> dict[str, Any]:
    """
    Report honest availability of lunar-trained YOLO & optional segmentation weights.
    Never claims generic COCO models are lunar-trained or fabricates missing weights.
    """
    discovered = discover_project_yolo_weights()
    training_report = _load_training_report()
    metadata = _load_model_metadata()
    discovered_rel: list[str] = []
    for p in discovered:
        try:
            discovered_rel.append(str(p.relative_to(PROJECT_ROOT)).replace("\\", "/"))
        except ValueError:
            discovered_rel.append(p.name)

    seg_available = CANONICAL_SEG_MODEL_PATH.exists()
    seg_info: Optional[dict[str, Any]] = None
    if seg_available:
        seg_check = _inspect_model_compatibility(CANONICAL_SEG_MODEL_PATH)
        if not (seg_check.get("compatible") and seg_check.get("task") == "segment"):
            seg_available = False
        else:
            seg_info = seg_check

    if not discovered:
        _RUNTIME_LIFECYCLE["lifecycle_status"] = "MODEL_MISSING"
        return {
            "status": "LUNAR YOLO MODEL NOT INSTALLED",
            "lifecycle_status": "MODEL_MISSING",
            "model_available": False,
            "compatible": False,
            "lunar_trained": False,
            "model_name": None,
            "model_version": None,
            "expected_path": "backend/data/models/lunar_hazards_yolo.pt",
            "expected_classes": EXPECTED_LUNAR_CLASSES,
            "detected_classes": [],
            "architecture": None,
            "device": _select_device(),
            "segmentation_available": seg_available,
            "discovered_weights": [],
            "training_report_available": training_report is not None,
            "training_report": training_report,
            "metadata": metadata,
            "warmup_inference_ran": False,
            "last_error": None,
            "note": (
                "No lunar-trained YOLO weights found at backend/data/models/lunar_hazards_yolo.pt. "
                "Untrained generic COCO weights are intentionally excluded."
            ),
        }

    chosen: Optional[Path] = None
    chosen_check: Optional[dict[str, Any]] = None
    rejection_notes: list[str] = []
    had_non_lunar = False

    for candidate in discovered:
        if candidate.name == CANONICAL_SEG_MODEL_PATH.name:
            continue
        check = _inspect_model_compatibility(candidate)
        if check["compatible"]:
            chosen = candidate
            chosen_check = check
            break
        if check.get("loadable"):
            had_non_lunar = True
        rejection_notes.append(check["reason"])

    if chosen is not None and chosen_check is not None:
        meta_ver = (metadata or {}).get("model_version")
        meta_arch = (metadata or {}).get("architecture")
        if _RUNTIME_LIFECYCLE.get("lifecycle_status") != "MODEL_ERROR":
            _RUNTIME_LIFECYCLE["lifecycle_status"] = "MODEL_READY"
        return {
            "status": "LUNAR YOLO READY",
            "lifecycle_status": _RUNTIME_LIFECYCLE["lifecycle_status"],
            "model_available": True,
            "compatible": True,
            "lunar_trained": bool((metadata or {}).get("lunar_trained", True)),
            "model_name": chosen.name,
            "model_version": meta_ver or f"{chosen.stem}:{chosen_check.get('architecture')}",
            "expected_path": "backend/data/models/lunar_hazards_yolo.pt",
            "expected_classes": EXPECTED_LUNAR_CLASSES,
            "detected_classes": chosen_check["detected_classes"],
            "matched_lunar_classes": chosen_check["matched_lunar_classes"],
            "architecture": meta_arch or chosen_check["architecture"],
            "device": _select_device(),
            "segmentation_available": seg_available,
            "segmentation_model": CANONICAL_SEG_MODEL_PATH.name if seg_available else None,
            "discovered_weights": discovered_rel,
            "training_report_available": training_report is not None,
            "training_report": training_report,
            "metadata": metadata,
            "warmup_inference_ran": bool(_RUNTIME_LIFECYCLE.get("warmup_inference_ran")),
            "last_error": _RUNTIME_LIFECYCLE.get("last_error"),
            "note": chosen_check["reason"],
            "_resolved_path": chosen,
            "_model_obj": chosen_check.get("_model"),
            "_seg_model_obj": seg_info.get("_model") if seg_info else None,
        }

    fail_state = "MODEL_NOT_LUNAR_TRAINED" if had_non_lunar else "MODEL_ERROR"
    _RUNTIME_LIFECYCLE["lifecycle_status"] = fail_state
    _RUNTIME_LIFECYCLE["last_error"] = " | ".join(rejection_notes)
    return {
        "status": "MODEL NOT LUNAR TRAINED" if had_non_lunar else "MODEL ERROR",
        "lifecycle_status": fail_state,
        "model_available": False,
        "compatible": False,
        "lunar_trained": False,
        "model_name": None,
        "model_version": None,
        "expected_path": "backend/data/models/lunar_hazards_yolo.pt",
        "expected_classes": EXPECTED_LUNAR_CLASSES,
        "detected_classes": [],
        "architecture": None,
        "device": _select_device(),
        "segmentation_available": seg_available,
        "discovered_weights": discovered_rel,
        "training_report_available": training_report is not None,
        "training_report": training_report,
        "metadata": metadata,
        "warmup_inference_ran": False,
        "last_error": _RUNTIME_LIFECYCLE["last_error"],
        "note": (
            "Found weights file(s) in project, but none passed lunar class/architecture verification: "
            + " | ".join(rejection_notes)
        ),
    }


def _classify_yolo_severity(group: str, diam_px: float, min_dim: int, conf: float) -> str:
    rel = diam_px / max(1.0, float(min_dim))
    if group == "crater" and (rel >= 0.08 or conf >= 0.72):
        return "high"
    if group == "boulder" and rel >= 0.045:
        return "high"
    if group == "unknown" and conf >= 0.65:
        return "high"
    if rel >= 0.03 or conf >= 0.45:
        return "medium"
    return "low"


def _predict_yolo_on_views_and_tiles(
    model: Any,
    model_version: str,
    image_bgr: np.ndarray,
    mode: str,
    device: str,
    calibrated_mpp: Optional[float] = None,
) -> dict[str, Any]:
    """
    Execute multi-scale overlapping-tile YOLO inference across selected views, convert boxes
    strictly back into original image coordinates, apply per-class thresholds, and run WBF + NMS.
    """
    cfg = get_inference_config(mode)
    if image_bgr.ndim == 2:
        image_bgr = cv2.cvtColor(image_bgr, cv2.COLOR_GRAY2BGR)
    elif image_bgr.ndim == 3 and image_bgr.shape[2] == 1:
        image_bgr = cv2.cvtColor(image_bgr[:, :, 0], cv2.COLOR_GRAY2BGR)
    orig_h, orig_w = image_bgr.shape[:2]
    min_dim = max(1, min(orig_h, orig_w))
    quality = assess_image_quality_and_views(image_bgr)

    views_to_run: list[tuple[str, np.ndarray]] = [("original", image_bgr)]
    if cfg.mode == "high_recall" or quality["low_contrast_detected"]:
        views_to_run.append(("contrast_enhanced", build_contrast_enhanced_view(image_bgr)))

    tiles = compute_overlapping_tiles(
        image_width=orig_w,
        image_height=orig_h,
        tile_size=cfg.tile_size,
        overlap_ratio=cfg.tile_overlap,
        max_tiles=cfg.max_tiles,
    )

    # Lowest threshold across all classes for raw YOLO pass, followed by exact per-class filtering
    min_floor = min(
        get_class_threshold(c, mode=cfg.mode)
        for c in ("crater", "boulder", "rock", "unknown_terrain_feature")
    )

    raw_candidates: list[dict[str, Any]] = []
    tiles_processed = 0

    for view_name, view_bgr in views_to_run:
        # 1) Full-image multi-scale context passes (1.0x + downsampled 0.5x/0.35x) to catch large/medium craters
        if view_name == "original":
            from .box_fusion import ImageTile
            for fscale in cfg.full_image_scales:
                full_tile = ImageTile(
                    tile_id=f"full-{fscale:.2f}x",
                    x_offset=0,
                    y_offset=0,
                    width=orig_w,
                    height=orig_h,
                    scale=fscale,
                    view=view_name,
                )
                scaled_full = (
                    cv2.resize(
                        view_bgr,
                        (max(128, int(round(orig_w * fscale))), max(128, int(round(orig_h * fscale)))),
                        interpolation=cv2.INTER_AREA,
                    )
                    if fscale != 1.0
                    else view_bgr
                )
                preds_full = model.predict(
                    source=scaled_full,
                    conf=min_floor,
                    iou=cfg.nms_iou_threshold,
                    imgsz=640,
                    device=device,
                    verbose=False,
                )
                tiles_processed += 1
                if preds_full and preds_full[0].boxes is not None:
                    res = preds_full[0]
                    names_map = res.names or {}
                    for box in res.boxes:
                        cls_id = int(box.cls[0])
                        raw_label = str(names_map.get(cls_id, f"class_{cls_id}")).strip()
                        conf = float(box.conf[0])
                        bx1, by1, bx2, by2 = [float(v) for v in box.xyxy[0].tolist()]
                        orig_box = tile_box_to_original(
                            (bx1, by1, bx2, by2),
                            tile=full_tile,
                            orig_width=orig_w,
                            orig_height=orig_h,
                            rescale_factor=fscale,
                        )
                        if orig_box is None:
                            continue
                        tax = resolve_lunar_class(raw_label, list(orig_box), (orig_w, orig_h))
                        cls_thresh = get_class_threshold(tax["class_name"], mode=cfg.mode)
                        if conf < cls_thresh:
                            continue
                        x1, y1, x2, y2 = orig_box
                        uncertain = conf < HIGH_CONFIDENCE_FLOOR
                        raw_candidates.append(
                            {
                                "class_id": tax["class_id"],
                                "class_name": tax["class_name"],
                                "display_name": tax["display_name"],
                                "class_group": tax["group"],
                                "x_min": x1,
                                "y_min": y1,
                                "x_max": x2,
                                "y_max": y2,
                                "confidence": round(conf, 4),
                                "confidence_available": True,
                                "source": "yolo",
                                "model_version": model_version,
                                "raw_model_class": raw_label,
                                "tile_id": full_tile.tile_id,
                                "scale": fscale,
                                "uncertain": uncertain,
                                "review_required": uncertain,
                                "attributes": {
                                    "size_tier": tax["size_tier"],
                                    "view": view_name,
                                    "threshold_applied": cls_thresh,
                                },
                            }
                        )

        # 2) Overlapping tile passes (to boost small craters and boulders)
        scales_for_view = cfg.scales if view_name == "original" else (1.0,)
        batch_images: list[np.ndarray] = []
        batch_meta: list[tuple[Any, float]] = []

        for sc in scales_for_view:
            for tile in tiles:
                if tile.tile_id == "tile-full":
                    continue
                crop = view_bgr[
                    tile.y_offset : tile.y_offset + tile.height,
                    tile.x_offset : tile.x_offset + tile.width,
                ]
                if sc != 1.0:
                    crop_in = cv2.resize(
                        crop,
                        (max(64, int(round(tile.width * sc))), max(64, int(round(tile.height * sc)))),
                        interpolation=cv2.INTER_LINEAR,
                    )
                else:
                    crop_in = crop
                batch_images.append(crop_in)
                batch_meta.append((tile, sc))

        if not batch_images:
            continue

        # Predict in manageable CPU/GPU chunks
        chunk_size = 4
        for start in range(0, len(batch_images), chunk_size):
            sub_imgs = batch_images[start : start + chunk_size]
            sub_meta = batch_meta[start : start + chunk_size]
            preds = model.predict(
                source=sub_imgs,
                conf=min_floor,
                iou=cfg.nms_iou_threshold,
                device=device,
                verbose=False,
            )
            tiles_processed += len(sub_imgs)

            for res, (tile, sc) in zip(preds, sub_meta):
                names_map = res.names or {}
                if res.boxes is None:
                    continue
                for box in res.boxes:
                    cls_id = int(box.cls[0])
                    raw_label = str(names_map.get(cls_id, f"class_{cls_id}")).strip()
                    conf = float(box.conf[0])
                    bx1, by1, bx2, by2 = [float(v) for v in box.xyxy[0].tolist()]
                    orig_box = tile_box_to_original(
                        (bx1, by1, bx2, by2),
                        tile=tile,
                        orig_width=orig_w,
                        orig_height=orig_h,
                        rescale_factor=sc,
                    )
                    if orig_box is None:
                        continue
                    tax = resolve_lunar_class(raw_label, list(orig_box), (orig_w, orig_h))
                    cls_thresh = get_class_threshold(tax["class_name"], mode=cfg.mode)
                    if conf < cls_thresh:
                        continue

                    x1, y1, x2, y2 = orig_box
                    uncertain = conf < HIGH_CONFIDENCE_FLOOR
                    raw_candidates.append(
                        {
                            "class_id": tax["class_id"],
                            "class_name": tax["class_name"],
                            "display_name": tax["display_name"],
                            "class_group": tax["group"],
                            "x_min": x1,
                            "y_min": y1,
                            "x_max": x2,
                            "y_max": y2,
                            "confidence": round(conf, 4),
                            "confidence_available": True,
                            "source": "yolo",
                            "model_version": model_version,
                            "raw_model_class": raw_label,
                            "tile_id": f"{tile.tile_id}:{view_name}",
                            "scale": sc,
                            "uncertain": uncertain,
                            "review_required": uncertain,
                            "attributes": {
                                "size_tier": tax["size_tier"],
                                "view": view_name,
                                "threshold_applied": cls_thresh,
                            },
                        }
                    )

    fused, duplicates_removed = fuse_and_deduplicate_detections(
        raw_candidates=raw_candidates,
        image_width=orig_w,
        image_height=orig_h,
        wbf_iou_threshold=cfg.wbf_iou_threshold,
        nms_iou_threshold=cfg.nms_iou_threshold,
    )

    # Prioritize retaining all large/medium major hazards first so tiny high-conf dots never crowd out large craters!
    large_threshold_px = min_dim * 0.08
    fused.sort(
        key=lambda d: (
            1 if max(d["x_max"] - d["x_min"], d["y_max"] - d["y_min"]) >= large_threshold_px else 0,
            float(d.get("confidence") or 0.0),
        ),
        reverse=True,
    )
    max_keep = 95 if cfg.mode == "high_recall" else 65
    if len(fused) > max_keep:
        fused = fused[:max_keep]

    final_detections: list[dict[str, Any]] = []
    for idx, det in enumerate(fused, start=1):
        x1, y1, x2, y2 = det["x_min"], det["y_min"], det["x_max"], det["y_max"]
        bw, bh = max(1, x2 - x1), max(1, y2 - y1)
        cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
        diam_px = float(max(bw, bh))
        conf = float(det["confidence"])
        tax = resolve_lunar_class(det.get("raw_model_class") or det["class_name"], [x1, y1, x2, y2], (orig_w, orig_h))
        unc_reasons: list[str] = []
        if conf < HIGH_CONFIDENCE_FLOOR:
            unc_reasons.append(f"Low detector confidence ({conf:.2f} < {HIGH_CONFIDENCE_FLOOR:.2f})")
        if tax["size_tier"] == "large":
            unc_reasons.append("Verify full outer crater rim vs shadowed interior against multi-scale context")

        final_detections.append(
            {
                "detection_id": f"DET-{idx:04d}",
                "id": f"DET-{idx:04d}",
                "class_id": tax["class_id"],
                "class_name": tax["class_name"],
                "kind": tax["class_name"],
                "label": tax["display_name"],
                "raw_model_class": det.get("raw_model_class"),
                "severity": _classify_yolo_severity(det["class_group"], diam_px, min_dim, conf),
                "bbox": {"x_min": x1, "y_min": y1, "x_max": x2, "y_max": y2},
                "bbox_px": [x1, y1, x2, y2],
                "image_width": orig_w,
                "image_height": orig_h,
                "scale_type": tax["size_tier"],
                "normalized_bbox": {
                    "x_min": round(x1 / orig_w, 5),
                    "y_min": round(y1 / orig_h, 5),
                    "x_max": round(x2 / orig_w, 5),
                    "y_max": round(y2 / orig_h, 5),
                },
                "center_px": [round(cx, 1), round(cy, 1)],
                "normalized_center": [round(cx / orig_w, 5), round(cy / orig_h, 5)],
                "diameter_px": round(diam_px, 1),
                "diameter_m": round(diam_px * calibrated_mpp, 2) if calibrated_mpp else None,
                "confidence": conf,
                "confidence_available": True,
                "source": "yolo",
                "detection_source": f"YOLO ({model_version})",
                "detector": f"YOLO ({model_version})",
                "model_version": model_version,
                "tile_id": det["tile_id"],
                "scale": det["scale"],
                "segmentation_available": False,
                "segmentation_mask_ref": None,
                "verification_status": "unverified",
                "uncertain": det.get("uncertain", False),
                "uncertainty_reasons": unc_reasons,
                "review_required": bool(det.get("review_required", False) or tax["size_tier"] == "large"),
                "segmentation_mask": None,
                "attributes": det.get("attributes", {}),
                "observation": f"Multi-scale YOLO detection ({tax['display_name']}, conf {conf:.2f}, tile {det['tile_id']}).",
            }
        )

    return {
        "detections": final_detections,
        "raw_detection_count": len(raw_candidates),
        "duplicate_count_removed": duplicates_removed,
        "tiles_processed": tiles_processed,
        "preprocessing_views": [v[0] for v in views_to_run],
        "quality_metrics": quality,
        "inference_config": {
            "mode": cfg.mode,
            "tiling_enabled": cfg.tiling_enabled,
            "tile_size": cfg.tile_size,
            "tile_overlap": cfg.tile_overlap,
            "multi_scale_enabled": cfg.multi_scale_enabled,
            "scales": list(cfg.scales),
            "nms_iou_threshold": cfg.nms_iou_threshold,
            "wbf_iou_threshold": cfg.wbf_iou_threshold,
        },
    }


def _attach_optional_segmentation_masks(
    seg_model: Any,
    image_bgr: np.ndarray,
    detections: list[dict[str, Any]],
    device: str,
) -> bool:
    """Attach real polygon segmentation masks ONLY when a lunar segmentation model is installed."""
    if seg_model is None or not detections:
        return False
    orig_h, orig_w = image_bgr.shape[:2]
    results = seg_model.predict(source=image_bgr, conf=0.20, device=device, verbose=False)
    if not results or getattr(results[0], "masks", None) is None:
        return False

    masks_xy = results[0].masks.xy
    boxes_xyxy = results[0].boxes.xyxy.tolist() if results[0].boxes is not None else []
    attached = False
    for poly, mbox in zip(masks_xy, boxes_xyxy):
        clipped = validate_and_clip_bbox(mbox[0], mbox[1], mbox[2], mbox[3], orig_w, orig_h)
        if clipped is None or len(poly) < 3:
            continue
        # Match to highest-IoU detection
        best_det = None
        best_iou = 0.0
        for d in detections:
            db = d["bbox"]
            ax1, ay1, ax2, ay2 = clipped
            ix1, iy1 = max(ax1, db["x_min"]), max(ay1, db["y_min"])
            ix2, iy2 = min(ax2, db["x_max"]), min(ay2, db["y_max"])
            if ix2 > ix1 and iy2 > iy1:
                inter = (ix2 - ix1) * (iy2 - iy1)
                union = ((ax2 - ax1) * (ay2 - ay1)) + ((db["x_max"] - db["x_min"]) * (db["y_max"] - db["y_min"])) - inter
                iou = inter / max(1.0, union)
                if iou > best_iou:
                    best_iou = iou
                    best_det = d
        if best_det is not None and best_iou >= 0.35:
            best_det["segmentation_mask"] = [[round(float(pt[0]), 1), round(float(pt[1]), 1)] for pt in poly[:48]]
            attached = True
    return attached


def run_lunar_yolo_detection(
    image_path: Path,
    conf_threshold: float = 0.20,
    calibrated_mpp: Optional[float] = None,
    mode: str = "standard",
) -> dict[str, Any]:
    """
    Execute real multi-scale tiled Ultralytics YOLO inference when compatible lunar weights exist.
    Returns explicit MODEL_NOT_INSTALLED state with zero fabricated detections when weights are missing.
    """
    _ = conf_threshold  # Kept in signature; class-specific thresholds govern multi-scale pipeline
    status_info = inspect_lunar_yolo_model()
    resolved_path: Optional[Path] = status_info.pop("_resolved_path", None)
    cached_model = status_info.pop("_model_obj", None)
    seg_model = status_info.pop("_seg_model_obj", None)

    image_bgr = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if image_bgr is None:
        raise ValueError(f"Unable to decode image for YOLO detection: {image_path.name}")
    ih, iw = image_bgr.shape[:2]
    quality = assess_image_quality_and_views(image_bgr)
    cfg = get_inference_config(mode)

    if not status_info["model_available"] or resolved_path is None:
        return {
            **status_info,
            "yolo_inference_ran": False,
            "detections": [],
            "raw_detection_count": 0,
            "duplicate_count_removed": 0,
            "tiles_processed": 0,
            "preprocessing_views": ["original"],
            "quality_metrics": quality,
            "inference_config": {
                "mode": cfg.mode,
                "tiling_enabled": cfg.tiling_enabled,
                "tile_size": cfg.tile_size,
                "tile_overlap": cfg.tile_overlap,
                "multi_scale_enabled": cfg.multi_scale_enabled,
                "scales": list(cfg.scales),
                "nms_iou_threshold": cfg.nms_iou_threshold,
                "wbf_iou_threshold": cfg.wbf_iou_threshold,
            },
            "total_hazards": 0,
            "crater_count": 0,
            "boulder_count": 0,
            "rock_count": 0,
            "surface_hazard_count": 0,
            "average_confidence": None,
            "processing_time_ms": 0.0,
            "image_dimensions_px": {"width": iw, "height": ih},
        }

    t0 = time.perf_counter()
    model_obj = cached_model or _get_cached_or_load_yolo(resolved_path)["_model"]
    device = status_info.get("device") or _select_device()
    model_version = str(status_info.get("model_version") or resolved_path.name)

    tiled_out = _predict_yolo_on_views_and_tiles(
        model=model_obj,
        model_version=model_version,
        image_bgr=image_bgr,
        mode=cfg.mode,
        device=device,
        calibrated_mpp=calibrated_mpp,
    )
    detections = tiled_out["detections"]
    if seg_model is not None and detections:
        _attach_optional_segmentation_masks(seg_model, image_bgr, detections, device=device)

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)

    crater_cnt = sum(1 for d in detections if "crater" in d["class_name"])
    boulder_cnt = sum(1 for d in detections if "boulder" in d["class_name"])
    rock_cnt = sum(1 for d in detections if "rock" in d["class_name"])
    other_cnt = len(detections) - crater_cnt - boulder_cnt - rock_cnt

    confs = [float(d["confidence"]) for d in detections if d.get("confidence") is not None]
    avg_conf = round(sum(confs) / len(confs), 4) if confs else None

    return {
        **status_info,
        "yolo_inference_ran": True,
        "detections": detections,
        "raw_detection_count": tiled_out["raw_detection_count"],
        "duplicate_count_removed": tiled_out["duplicate_count_removed"],
        "tiles_processed": tiled_out["tiles_processed"],
        "preprocessing_views": tiled_out["preprocessing_views"],
        "quality_metrics": tiled_out["quality_metrics"],
        "inference_config": tiled_out["inference_config"],
        "total_hazards": len(detections),
        "crater_count": crater_cnt,
        "boulder_count": boulder_cnt,
        "rock_count": rock_cnt,
        "surface_hazard_count": other_cnt,
        "average_confidence": avg_conf,
        "processing_time_ms": elapsed_ms,
        "image_dimensions_px": {"width": iw, "height": ih},
    }


def draw_yolo_detections_on_image(
    image_bgr: np.ndarray,
    detections: list[dict[str, Any]],
) -> np.ndarray:
    """
    Draw bounding boxes strictly at original image coordinates with non-overlapping compact labels.
    Colors: Red=Crater, Orange=Boulder, Yellow=Rock, Purple=Unknown/Irregular Terrain Feature.
    """
    canvas = image_bgr.copy()
    h, w = canvas.shape[:2]
    occupied_label_rects: list[tuple[int, int, int, int]] = []

    for det in detections:
        bbox = det.get("bbox")
        if isinstance(bbox, dict):
            x1, y1, x2, y2 = int(bbox["x_min"]), int(bbox["y_min"]), int(bbox["x_max"]), int(bbox["y_max"])
        else:
            x1, y1, x2, y2 = [int(v) for v in det["bbox_px"]]

        cls_name = str(det.get("class_name") or det.get("label") or "unknown_terrain_feature")
        color = get_bgr_color_for_class(cls_name)
        cv2.rectangle(canvas, (x1, y1), (x2, y2), color, max(2, min(4, w // 450)))

        # Optional segmentation polygon if present
        seg_poly = det.get("segmentation_mask")
        if isinstance(seg_poly, list) and len(seg_poly) >= 3:
            pts = np.array(seg_poly, dtype=np.int32).reshape((-1, 1, 2))
            cv2.polylines(canvas, [pts], True, color, 1, cv2.LINE_AA)

        det_id = det.get("detection_id") or det.get("id") or ""
        display_lbl = det.get("label") or cls_name.replace("_", " ").title()
        conf_val = det.get("confidence")
        conf_str = f" {conf_val:.2f}" if conf_val is not None else ""
        label_txt = f"{det_id} {display_lbl}{conf_str}".strip()

        (tw, th), _ = cv2.getTextSize(label_txt, cv2.FONT_HERSHEY_SIMPLEX, 0.42, 1)
        box_w = tw + 8
        box_h = th + 7

        # Try top-left above box, else inside top-left, else below box to minimize label collisions
        candidates_pos = [
            (min(max(0, x1), max(0, w - box_w - 1)), max(box_h, y1 - 2)),
            (min(max(0, x1), max(0, w - box_w - 1)), min(h - 2, y2 + box_h + 2)),
            (min(max(0, x1 + 2), max(0, w - box_w - 1)), min(h - 2, y1 + box_h + 2)),
        ]
        chosen_pos = candidates_pos[0]
        for lx, ly in candidates_pos:
            rect = (lx, ly - box_h, lx + box_w, ly)
            if not any(
                max(rect[0], o[0]) < min(rect[2], o[2]) and max(rect[1], o[1]) < min(rect[3], o[3])
                for o in occupied_label_rects
            ):
                chosen_pos = (lx, ly)
                break

        lx, ly = chosen_pos
        occupied_label_rects.append((lx, ly - box_h, lx + box_w, ly))
        cv2.rectangle(canvas, (lx, ly - box_h), (min(w - 1, lx + box_w), ly), color, -1)
        txt_color = (15, 20, 30) if color == GROUP_COLORS_BGR["rock"] else (255, 255, 255)
        cv2.putText(canvas, label_txt, (lx + 4, ly - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.42, txt_color, 1, cv2.LINE_AA)

    return canvas
