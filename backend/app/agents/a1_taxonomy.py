"""Configurable lunar hazard taxonomy, class thresholds, and color palette."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

CANONICAL_CLASSES: list[dict[str, Any]] = [
    {"class_id": 0, "class_name": "crater", "display_name": "Crater", "group": "crater", "color_hex": "#ef4444"},
    {"class_id": 1, "class_name": "large_crater", "display_name": "Large crater", "group": "crater", "color_hex": "#ef4444"},
    {"class_id": 2, "class_name": "small_crater", "display_name": "Small crater", "group": "crater", "color_hex": "#ef4444"},
    {"class_id": 3, "class_name": "boulder", "display_name": "Boulder", "group": "boulder", "color_hex": "#f97316"},
    {"class_id": 4, "class_name": "large_boulder", "display_name": "Large boulder", "group": "boulder", "color_hex": "#f97316"},
    {"class_id": 5, "class_name": "small_boulder", "display_name": "Small boulder", "group": "boulder", "color_hex": "#f97316"},
    {"class_id": 6, "class_name": "rock", "display_name": "Rock", "group": "rock", "color_hex": "#eab308"},
    {"class_id": 7, "class_name": "rock_cluster", "display_name": "Rock cluster", "group": "rock", "color_hex": "#eab308"},
    {"class_id": 8, "class_name": "surface_depression", "display_name": "Surface depression", "group": "unknown", "color_hex": "#a855f7"},
    {"class_id": 9, "class_name": "irregular_terrain_feature", "display_name": "Irregular terrain feature", "group": "unknown", "color_hex": "#a855f7"},
    {"class_id": 10, "class_name": "unknown_terrain_feature", "display_name": "Unknown Terrain Feature", "group": "unknown", "color_hex": "#a855f7"},
    {"class_id": 11, "class_name": "medium_crater", "display_name": "Medium crater", "group": "crater", "color_hex": "#ef4444"},
    {"class_id": 12, "class_name": "complex_crater", "display_name": "Complex crater", "group": "crater", "color_hex": "#ef4444"},
]

CLASS_BY_ID: dict[int, dict[str, Any]] = {c["class_id"]: c for c in CANONICAL_CLASSES}
CLASS_BY_NAME: dict[str, dict[str, Any]] = {c["class_name"]: c for c in CANONICAL_CLASSES}

# Aliases mapping 4-class or custom labels cleanly into the lunar hazard taxonomy
_CLASS_ALIASES: dict[str, str] = {
    "crater": "crater",
    "craters": "crater",
    "medium crater": "medium_crater",
    "medium_crater": "medium_crater",
    "complex crater": "complex_crater",
    "complex_crater": "complex_crater",
    "large crater": "large_crater",
    "large_crater": "large_crater",
    "small crater": "small_crater",
    "small_crater": "small_crater",
    "boulder": "boulder",
    "boulders": "boulder",
    "large boulder": "large_boulder",
    "large_boulder": "large_boulder",
    "small boulder": "small_boulder",
    "small_boulder": "small_boulder",
    "rock": "rock",
    "rocks": "rock",
    "rock cluster": "rock_cluster",
    "rock_cluster": "rock_cluster",
    "surface depression": "surface_depression",
    "surface_depression": "surface_depression",
    "depression": "surface_depression",
    "irregular terrain feature": "irregular_terrain_feature",
    "irregular_terrain_feature": "irregular_terrain_feature",
    "surface hazard": "irregular_terrain_feature",
    "surface_hazard": "irregular_terrain_feature",
    "hazard": "unknown_terrain_feature",
    "unknown": "unknown_terrain_feature",
    "unknown terrain feature": "unknown_terrain_feature",
    "unknown_terrain_feature": "unknown_terrain_feature",
    "steep_slope": "irregular_terrain_feature",
    "ridge": "irregular_terrain_feature",
    "scarps": "irregular_terrain_feature",
}

# BGR colors for OpenCV backend rendering matching Part 6 spec:
# RED: Crater, ORANGE: Boulder, YELLOW: Rock, PURPLE: Unknown terrain feature
GROUP_COLORS_BGR: dict[str, tuple[int, int, int]] = {
    "crater": (68, 68, 239),     # Red (#ef4444)
    "boulder": (22, 115, 249),   # Orange (#f97316)
    "rock": (8, 179, 234),       # Yellow (#eab308)
    "unknown": (247, 85, 168),   # Purple (#a855f7)
}

# Initial experimental per-class confidence thresholds calibrated for ISRO OHRC YOLOv8n + large-crater retention
DEFAULT_CLASS_CONF_THRESHOLDS: dict[str, float] = {
    "crater": 0.36,
    "medium_crater": 0.36,
    "large_crater": 0.32,
    "complex_crater": 0.30,
    "small_crater": 0.38,
    "boulder": 0.30,
    "large_boulder": 0.30,
    "small_boulder": 0.30,
    "rock": 0.25,
    "rock_cluster": 0.26,
    "surface_depression": 0.30,
    "irregular_terrain_feature": 0.30,
    "unknown_terrain_feature": 0.32,
}

# Exploratory high-recall thresholds retain lower-confidence candidates marked review_required=True
HIGH_RECALL_CLASS_CONF_THRESHOLDS: dict[str, float] = {
    "crater": 0.28,
    "medium_crater": 0.28,
    "large_crater": 0.25,
    "complex_crater": 0.25,
    "small_crater": 0.28,
    "boulder": 0.22,
    "large_boulder": 0.22,
    "small_boulder": 0.20,
    "rock": 0.16,
    "rock_cluster": 0.20,
    "surface_depression": 0.24,
    "irregular_terrain_feature": 0.24,
    "unknown_terrain_feature": 0.25,
}

# Below this threshold in high-recall mode, detections are explicitly flagged uncertain + review_required
HIGH_CONFIDENCE_FLOOR = 0.45

ALLOWED_DETECTION_SOURCES = {
    "yolo",
    "gemini_vision",
    "segmentation",
    "opencv",
    "human_review",
}

ALLOWED_VERIFICATION_STATUSES = {
    "unverified",
    "corroborated",
    "disputed",
    "rejected",
    "human_confirmed",
}


@dataclass(frozen=True)
class TiledInferenceConfig:
    mode: str = "standard"  # "standard" | "high_recall"
    tiling_enabled: bool = True
    tile_size: int = 1024
    tile_overlap: float = 0.25
    multi_scale_enabled: bool = True
    scales: tuple[float, ...] = (1.0, 1.5)
    full_image_scales: tuple[float, ...] = (1.0, 0.50, 0.35)
    preprocessing: tuple[str, ...] = ("original", "contrast_enhanced")
    nms_iou_threshold: float = 0.50
    wbf_iou_threshold: float = 0.55
    max_tiles: int = 16


def get_inference_config(mode: str = "standard") -> TiledInferenceConfig:
    norm = (mode or "standard").strip().lower()
    if norm == "high_recall":
        return TiledInferenceConfig(
            mode="high_recall",
            tiling_enabled=True,
            tile_size=1024,
            tile_overlap=0.25,
            multi_scale_enabled=True,
            scales=(1.0, 1.5),
            full_image_scales=(1.0, 0.50, 0.35, 0.25),
            preprocessing=("original", "contrast_enhanced"),
            nms_iou_threshold=0.52,
            wbf_iou_threshold=0.55,
            max_tiles=16,
        )
    return TiledInferenceConfig(
        mode="standard",
        tiling_enabled=True,
        tile_size=1024,
        tile_overlap=0.25,
        multi_scale_enabled=True,
        scales=(1.0,),
        full_image_scales=(1.0, 0.50, 0.35),
        preprocessing=("original",),
        nms_iou_threshold=0.50,
        wbf_iou_threshold=0.55,
        max_tiles=12,
    )


def resolve_lunar_class(
    raw_label: str,
    bbox_px: Optional[list[int]] = None,
    image_dims: Optional[tuple[int, int]] = None,
) -> dict[str, Any]:
    """
    Resolve raw detector/Gemini label into canonical lunar hazard taxonomy.
    Refines generic 'crater' into small_crater / medium_crater / large_crater using measured box size.
    """
    clean = (raw_label or "").strip().lower().replace("-", " ").replace("_", " ")
    clean_norm = " ".join(clean.split())

    canonical_name: Optional[str] = _CLASS_ALIASES.get(clean_norm)
    if canonical_name is None:
        if "complex crater" in clean_norm:
            canonical_name = "complex_crater"
        elif "large crater" in clean_norm:
            canonical_name = "large_crater"
        elif "medium crater" in clean_norm:
            canonical_name = "medium_crater"
        elif "small crater" in clean_norm:
            canonical_name = "small_crater"
        elif "crater" in clean_norm:
            canonical_name = "crater"
        elif "large boulder" in clean_norm:
            canonical_name = "large_boulder"
        elif "small boulder" in clean_norm:
            canonical_name = "small_boulder"
        elif "boulder" in clean_norm:
            canonical_name = "boulder"
        elif "cluster" in clean_norm and "rock" in clean_norm:
            canonical_name = "rock_cluster"
        elif "rock" in clean_norm:
            canonical_name = "rock"
        elif "depression" in clean_norm or "pit" in clean_norm or "trough" in clean_norm:
            canonical_name = "surface_depression"
        elif "irregular" in clean_norm or "ridge" in clean_norm or "rough" in clean_norm or "scarp" in clean_norm or "hazard" in clean_norm:
            canonical_name = "irregular_terrain_feature"
        else:
            canonical_name = "unknown_terrain_feature"

    size_tier: Optional[str] = None
    if bbox_px and image_dims and len(bbox_px) == 4:
        iw, ih = max(1, image_dims[0]), max(1, image_dims[1])
        bw = max(1, bbox_px[2] - bbox_px[0])
        bh = max(1, bbox_px[3] - bbox_px[1])
        rel = max(bw, bh) / float(min(iw, ih))
        if rel >= 0.14:
            size_tier = "large"
        elif rel <= 0.045:
            size_tier = "small"
        else:
            size_tier = "medium"

        # Dynamically specialize generic 'crater' predictions so large craters are never misclassified as generic small dots
        if canonical_name == "crater":
            if size_tier == "large":
                canonical_name = "large_crater"
            elif size_tier == "medium":
                canonical_name = "medium_crater"
            else:
                canonical_name = "small_crater"

    entry = CLASS_BY_NAME[canonical_name]
    return {
        **entry,
        "size_tier": size_tier or ("large" if "large" in canonical_name or "complex" in canonical_name else ("small" if "small" in canonical_name or canonical_name == "rock" else "medium")),
        "raw_label": raw_label,
    }


def get_class_threshold(class_name: str, mode: str = "standard") -> float:
    table = HIGH_RECALL_CLASS_CONF_THRESHOLDS if mode == "high_recall" else DEFAULT_CLASS_CONF_THRESHOLDS
    return float(table.get(class_name, table["unknown_terrain_feature"]))


def get_bgr_color_for_class(class_name: str) -> tuple[int, int, int]:
    entry = CLASS_BY_NAME.get(class_name) or resolve_lunar_class(class_name)
    return GROUP_COLORS_BGR.get(entry["group"], GROUP_COLORS_BGR["unknown"])
