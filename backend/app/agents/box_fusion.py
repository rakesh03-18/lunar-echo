"""Overlapping image tiling, coordinate conversion, Weighted Box Fusion, and class-aware NMS."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Optional


@dataclass(frozen=True)
class ImageTile:
    tile_id: str
    x_offset: int
    y_offset: int
    width: int
    height: int
    scale: float
    view: str = "original"


def compute_overlapping_tiles(
    image_width: int,
    image_height: int,
    tile_size: int = 1024,
    overlap_ratio: float = 0.25,
    max_tiles: int = 16,
) -> list[ImageTile]:
    """
    Generate overlapping tiles covering the full image with edge-tile flush handling.
    Every pixel in [0, image_width) x [0, image_height) is covered without distortion.
    """
    if image_width <= 0 or image_height <= 0:
        raise ValueError(f"Invalid image dimensions for tiling: {image_width}x{image_height}")

    eff_tile = max(256, min(int(tile_size), max(image_width, image_height)))
    # If image fits easily inside a single tile dimension (within 10%), produce a single full-frame tile + 2x2 quad split when >= 640px for small-object boost
    if image_width <= eff_tile and image_height <= eff_tile:
        tiles = [
            ImageTile(
                tile_id="tile-full",
                x_offset=0,
                y_offset=0,
                width=image_width,
                height=image_height,
                scale=1.0,
            )
        ]
        # When image is medium/large (>= 720px on longest side), add 2x2 overlapping local sub-tiles to improve small crater/boulder recall
        if max(image_width, image_height) >= 720:
            sub_w = max(320, int(math.ceil(image_width * 0.62)))
            sub_h = max(320, int(math.ceil(image_height * 0.62)))
            xs = [0, max(0, image_width - sub_w)]
            ys = [0, max(0, image_height - sub_h)]
            idx = 1
            for ty in sorted(set(ys)):
                for tx in sorted(set(xs)):
                    tiles.append(
                        ImageTile(
                            tile_id=f"tile-{idx:03d}",
                            x_offset=tx,
                            y_offset=ty,
                            width=min(sub_w, image_width - tx),
                            height=min(sub_h, image_height - ty),
                            scale=1.0,
                        )
                    )
                    idx += 1
        return tiles

    clamped_overlap = max(0.20, min(0.40, float(overlap_ratio)))
    tw = min(eff_tile, image_width)
    th = min(eff_tile, image_height)
    stride_x = max(128, int(round(tw * (1.0 - clamped_overlap))))
    stride_y = max(128, int(round(th * (1.0 - clamped_overlap))))

    xs: list[int] = list(range(0, max(1, image_width - tw + 1), stride_x))
    if not xs or xs[-1] + tw < image_width:
        xs.append(max(0, image_width - tw))

    ys: list[int] = list(range(0, max(1, image_height - th + 1), stride_y))
    if not ys or ys[-1] + th < image_height:
        ys.append(max(0, image_height - th))

    # Bound total tile count cleanly for CPU safety by widening stride while preserving edge coverage
    while len(xs) * len(ys) > max(4, max_tiles - 1) and (tw < image_width or th < image_height):
        stride_x = int(round(stride_x * 1.25))
        stride_y = int(round(stride_y * 1.25))
        xs = list(range(0, max(1, image_width - tw + 1), max(128, stride_x)))
        if xs[-1] + tw < image_width:
            xs.append(max(0, image_width - tw))
        ys = list(range(0, max(1, image_height - th + 1), max(128, stride_y)))
        if ys[-1] + th < image_height:
            ys.append(max(0, image_height - th))

    tiles = [
        ImageTile(
            tile_id="tile-full",
            x_offset=0,
            y_offset=0,
            width=image_width,
            height=image_height,
            scale=1.0,
        )
    ]
    idx = 1
    for y0 in ys:
        for x0 in xs:
            tiles.append(
                ImageTile(
                    tile_id=f"tile-{idx:03d}",
                    x_offset=x0,
                    y_offset=y0,
                    width=min(tw, image_width - x0),
                    height=min(th, image_height - y0),
                    scale=1.0,
                )
            )
            idx += 1
    return tiles


def validate_and_clip_bbox(
    x_min: float,
    y_min: float,
    x_max: float,
    y_max: float,
    image_width: int,
    image_height: int,
    min_side_px: int = 4,
) -> Optional[tuple[int, int, int, int]]:
    """
    Validate bounding box strictly in original image coordinate system:
    - x_min < x_max, y_min < y_max
    - positive width & height >= min_side_px
    - clamped strictly inside [0..image_width, 0..image_height]
    """
    if image_width <= 0 or image_height <= 0:
        return None
    if any(math.isnan(v) or math.isinf(v) for v in (x_min, y_min, x_max, y_max)):
        return None

    ax1 = int(round(min(x_min, x_max)))
    ay1 = int(round(min(y_min, y_max)))
    ax2 = int(round(max(x_min, x_max)))
    ay2 = int(round(max(y_min, y_max)))

    ax1 = max(0, min(image_width - min_side_px, ax1))
    ay1 = max(0, min(image_height - min_side_px, ay1))
    ax2 = max(0, min(image_width, ax2))
    ay2 = max(0, min(image_height, ay2))

    if ax2 <= ax1 or ay2 <= ay1:
        return None
    if (ax2 - ax1) < min_side_px or (ay2 - ay1) < min_side_px:
        return None
    return ax1, ay1, ax2, ay2


def tile_box_to_original(
    box_in_tile: tuple[float, float, float, float],
    tile: ImageTile,
    orig_width: int,
    orig_height: int,
    rescale_factor: float = 1.0,
) -> Optional[tuple[int, int, int, int]]:
    """
    Convert a box detected inside a possibly rescaled tile back into exact original-image coordinates.
    """
    inv_scale = 1.0 / max(1e-6, float(rescale_factor))
    tx1, ty1, tx2, ty2 = box_in_tile
    ox1 = tile.x_offset + tx1 * inv_scale
    oy1 = tile.y_offset + ty1 * inv_scale
    ox2 = tile.x_offset + tx2 * inv_scale
    oy2 = tile.y_offset + ty2 * inv_scale
    return validate_and_clip_bbox(ox1, oy1, ox2, oy2, orig_width, orig_height)


def compute_iou(box_a: tuple[float, float, float, float], box_b: tuple[float, float, float, float]) -> float:
    ax1, ay1, ax2, ay2 = box_a
    bx1, by1, bx2, by2 = box_b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    if ix2 <= ix1 or iy2 <= iy1:
        return 0.0
    inter = (ix2 - ix1) * (iy2 - iy1)
    area_a = max(1e-6, (ax2 - ax1) * (ay2 - ay1))
    area_b = max(1e-6, (bx2 - bx1) * (by2 - by1))
    return float(inter / (area_a + area_b - inter))


def containment_ratio(inner: tuple[float, float, float, float], outer: tuple[float, float, float, float]) -> float:
    """Fraction of `inner` box area covered by `outer` box."""
    ix1, iy1 = max(inner[0], outer[0]), max(inner[1], outer[1])
    ix2, iy2 = min(inner[2], outer[2]), min(inner[3], outer[3])
    if ix2 <= ix1 or iy2 <= iy1:
        return 0.0
    inter = (ix2 - ix1) * (iy2 - iy1)
    area_inner = max(1e-6, (inner[2] - inner[0]) * (inner[3] - inner[1]))
    return float(inter / area_inner)


def fuse_and_deduplicate_detections(
    raw_candidates: list[dict[str, Any]],
    image_width: int,
    image_height: int,
    wbf_iou_threshold: float = 0.55,
    nms_iou_threshold: float = 0.50,
) -> tuple[list[dict[str, Any]], int]:
    """
    Class-aware Weighted Box Fusion (WBF) + tile-overlap reconciliation.
    - Fuses overlapping boxes of the SAME class group across tiles/scales using confidence-weighted averaging.
    - Suppresses nested interior-shadow duplicates of large craters when they represent the same crater cavity.
    - Preserves distinct nearby boulders/rocks/craters and never suppresses small hazards simply because a large crater is nearby.
    Returns `(merged_detections, duplicate_count_removed)`.
    """
    if not raw_candidates:
        return [], 0

    def sort_key(item: dict[str, Any]) -> tuple[float, float]:
        conf = item.get("confidence")
        score = float(conf) if conf is not None else 0.50
        area = float((item["x_max"] - item["x_min"]) * (item["y_max"] - item["y_min"]))
        return (score, area)

    sorted_items = sorted(raw_candidates, key=sort_key, reverse=True)
    clusters: list[dict[str, Any]] = []

    for det in sorted_items:
        det_box = (det["x_min"], det["y_min"], det["x_max"], det["y_max"])
        det_group = det.get("class_group", det.get("class_name"))
        det_source = det.get("source")

        best_cluster_idx: Optional[int] = None
        best_iou = 0.0

        for idx, cl in enumerate(clusters):
            if cl["class_group"] != det_group or cl["source"] != det_source:
                continue
            cbox = cl["fused_box"]
            iou = compute_iou(det_box, cbox)

            # Handle tile-border partial fragment overlap: same class object cut near tile seam
            area_det = (det_box[2] - det_box[0]) * (det_box[3] - det_box[1])
            area_cl = (cbox[2] - cbox[0]) * (cbox[3] - cbox[1])
            smaller_area = min(area_det, area_cl)
            larger_area = max(area_det, area_cl)
            small_in_large = containment_ratio(
                det_box if area_det <= area_cl else cbox,
                cbox if area_det <= area_cl else det_box,
            )

            # Crater interior shadow / double-rim check: if smaller box is >= 82% inside a crater of comparable size (>= 38% area), treat as duplicate of same crater rim vs floor shadow; if genuinely tiny concentric craterlet (< 35% area), keep separate!
            is_crater_double_count = (
                det_group == "crater"
                and small_in_large >= 0.82
                and (smaller_area / max(1.0, larger_area)) >= 0.38
            )

            if iou >= wbf_iou_threshold or is_crater_double_count:
                score_match = max(iou, small_in_large if is_crater_double_count else 0.0)
                if score_match > best_iou:
                    best_iou = score_match
                    best_cluster_idx = idx

        if best_cluster_idx is None:
            w = float(det["confidence"]) if det.get("confidence") is not None else 0.50
            clusters.append(
                {
                    "class_group": det_group,
                    "source": det_source,
                    "fused_box": det_box,
                    "members": [det],
                    "weights": [max(0.05, w)],
                }
            )
        else:
            cl = clusters[best_cluster_idx]
            w = max(0.05, float(det["confidence"]) if det.get("confidence") is not None else 0.50)
            cl["members"].append(det)
            cl["weights"].append(w)

            # Recompute confidence-weighted fused coordinates
            tot_w = sum(cl["weights"])
            wx1 = sum(m["x_min"] * wt for m, wt in zip(cl["members"], cl["weights"])) / tot_w
            wy1 = sum(m["y_min"] * wt for m, wt in zip(cl["members"], cl["weights"])) / tot_w
            wx2 = sum(m["x_max"] * wt for m, wt in zip(cl["members"], cl["weights"])) / tot_w
            wy2 = sum(m["y_max"] * wt for m, wt in zip(cl["members"], cl["weights"])) / tot_w
            clipped = validate_and_clip_bbox(wx1, wy1, wx2, wy2, image_width, image_height)
            if clipped is not None:
                cl["fused_box"] = clipped

    # Final class-aware NMS pass across fused clusters to guarantee low overlap between fused boxes
    fused_records: list[dict[str, Any]] = []
    for cl in clusters:
        primary = cl["members"][0]
        x1, y1, x2, y2 = cl["fused_box"]
        clipped = validate_and_clip_bbox(x1, y1, x2, y2, image_width, image_height)
        if clipped is None:
            continue

        real_confs = [float(m["confidence"]) for m in cl["members"] if m.get("confidence") is not None]
        fused_conf: Optional[float] = (
            round(max(real_confs), 4) if real_confs else None
        )
        tile_ids = sorted({str(m.get("tile_id", "full")) for m in cl["members"] if m.get("tile_id")})
        scales = sorted({float(m.get("scale", 1.0)) for m in cl["members"]})

        merged = dict(primary)
        merged["x_min"], merged["y_min"], merged["x_max"], merged["y_max"] = clipped
        merged["confidence"] = fused_conf
        merged["confidence_available"] = fused_conf is not None
        merged["tile_id"] = tile_ids[0] if len(tile_ids) == 1 else f"{tile_ids[0]}+{len(tile_ids)-1}"
        merged["scale"] = scales[0]
        attrs = dict(merged.get("attributes") or {})
        attrs["merged_from_tiles"] = tile_ids
        attrs["scales_observed"] = scales
        attrs["fusion_member_count"] = len(cl["members"])
        merged["attributes"] = attrs
        fused_records.append(merged)

    # Secondary class-aware NMS
    fused_records.sort(
        key=lambda d: float(d["confidence"]) if d.get("confidence") is not None else 0.50,
        reverse=True,
    )
    final_kept: list[dict[str, Any]] = []
    for cand in fused_records:
        cbox = (cand["x_min"], cand["y_min"], cand["x_max"], cand["y_max"])
        if any(
            k.get("class_group") == cand.get("class_group")
            and k.get("source") == cand.get("source")
            and compute_iou(cbox, (k["x_min"], k["y_min"], k["x_max"], k["y_max"])) > nms_iou_threshold
            for k in final_kept
        ):
            continue
        final_kept.append(cand)

    duplicates_removed = max(0, len(raw_candidates) - len(final_kept))
    return final_kept, duplicates_removed
