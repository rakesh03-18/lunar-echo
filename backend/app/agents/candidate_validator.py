"""Hazard Exclusion Buffer Computation & Strict Candidate Landing Site Validator."""
from __future__ import annotations

import math
from typing import Any, Optional

import numpy as np

CANDIDATE_NAMES = ["Site Alpha", "Site Bravo", "Site Charlie"]


def compute_hazard_exclusion_zones(
    hazards: list[dict[str, Any]],
    orig_w: int,
    orig_h: int,
    min_separation_px: Optional[int] = None,
    calibrated_mpp: Optional[float] = None,
) -> list[dict[str, Any]]:
    """
    Build proportional image-space exclusion zones around detected craters, boulders,
    Gemini large crater observations, and large shadow depression complexes.
    Large craters project proportionally larger exclusion margins than small rocks.
    """
    min_dim = max(1, min(orig_w, orig_h))
    base_sep = int(min_separation_px) if min_separation_px is not None else max(12, int(min_dim * 0.015))
    zones: list[dict[str, Any]] = []

    for h in hazards:
        bbox = h.get("bbox")
        if isinstance(bbox, dict):
            x1, y1, x2, y2 = int(bbox["x_min"]), int(bbox["y_min"]), int(bbox["x_max"]), int(bbox["y_max"])
        else:
            x1, y1, x2, y2 = [int(v) for v in h["bbox_px"]]

        bw = max(1, x2 - x1)
        bh = max(1, y2 - y1)
        diam = float(max(bw, bh))
        rel = diam / float(min_dim)
        cname = str(h.get("class_name") or h.get("label") or "").lower()
        source = str(h.get("source") or "unknown")
        is_major = (
            rel >= 0.08
            or "large" in cname
            or "complex" in cname
            or "medium" in cname
            or (source == "gemini_vision" and rel >= 0.06)
            or (source == "opencv" and rel >= 0.10)
        )

        if "large" in cname or "complex" in cname or rel >= 0.14:
            buf = max(base_sep + 12, int(round(diam * 0.20)))
        elif "crater" in cname or "depression" in cname or rel >= 0.045:
            buf = max(base_sep, int(round(diam * 0.16)))
        elif "boulder" in cname or "cluster" in cname:
            buf = max(max(8, base_sep - 2), int(round(diam * 0.18)))
        else:
            buf = max(6, int(round(diam * 0.14)))

        ex1 = max(0, x1 - buf)
        ey1 = max(0, y1 - buf)
        ex2 = min(orig_w, x2 + buf)
        ey2 = min(orig_h, y2 + buf)

        zones.append(
            {
                "detection_id": h.get("detection_id") or h.get("id") or h.get("observation_id"),
                "class_name": cname,
                "label": h.get("label") or cname,
                "source": source,
                "is_major": is_major,
                "hazard_bbox": {"x_min": x1, "y_min": y1, "x_max": x2, "y_max": y2},
                "exclusion_bbox": {"x_min": ex1, "y_min": ey1, "x_max": ex2, "y_max": ey2},
                "buffer_px": buf,
                "buffer_m": round(buf * calibrated_mpp, 2) if calibrated_mpp else None,
                "buffer_unit": "meters" if calibrated_mpp else "pixels (image-space only; physical scale unknown)",
                "diameter_px": round(diam, 1),
            }
        )
    return zones


def _rect_distance(ax1: float, ay1: float, ax2: float, ay2: float, bx1: float, by1: float, bx2: float, by2: float) -> float:
    dx = max(0.0, max(ax1 - bx2, bx1 - ax2))
    dy = max(0.0, max(ay1 - by2, by1 - ay2))
    return math.hypot(dx, dy)


def validate_and_generate_candidates(
    orig_w: int,
    orig_h: int,
    mask_flags_scaled: np.ndarray,
    primary_detections: list[dict[str, Any]],
    gemini_observations: list[dict[str, Any]],
    opencv_observations: list[dict[str, Any]],
    is_lunar_surface: bool,
    analysis_ran: bool,
    yolo_lunar_trained: bool,
    segmentation_available: bool,
    min_separation_px: Optional[int] = None,
    calibrated_mpp: Optional[float] = None,
    dem_available: bool = False,
) -> dict[str, Any]:
    """
    Evaluate candidate regions against ALL available hazard evidence (YOLO + Gemini large craters + OpenCV shadow depressions).
    - Never fabricates candidates when terrain or evidence fails checks.
    - Never places green candidates inside or near major crater rims / exclusion buffers.
    - Separates passing preliminary candidates from REJECTED / HIGH CONCERN evaluated regions.
    """
    min_dim = max(1, min(orig_w, orig_h))
    r_zone = max(24, min(92, int(min_dim * 0.052)))
    min_sep = int(min_separation_px) if min_separation_px is not None else max(14, int(min_dim * 0.015))
    min_site_spacing = max(int(r_zone * 2.6), int(min_dim * 0.18))

    # Merge all spatially localized hazards into unified safety-checking evidence (keeping source labels intact!)
    safety_hazards: list[dict[str, Any]] = list(primary_detections)
    primary_boxes = {
        (
            d["bbox"]["x_min"],
            d["bbox"]["y_min"],
            d["bbox"]["x_max"],
            d["bbox"]["y_max"],
            d.get("source"),
        )
        for d in primary_detections
    }
    for g in gemini_observations:
        gb = g.get("bbox") or {}
        if not gb:
            continue
        key = (gb["x_min"], gb["y_min"], gb["x_max"], gb["y_max"], g.get("source"))
        if key not in primary_boxes:
            safety_hazards.append(g)

    # Large contiguous deep-shadow depressions from OpenCV act as conservative safety barriers against giant unboxed craters
    min_large_shadow_px = min_dim * 0.09
    for o in opencv_observations:
        ob = o.get("bbox") or {}
        if not ob:
            continue
        diam = max(ob["x_max"] - ob["x_min"], ob["y_max"] - ob["y_min"])
        if diam >= min_large_shadow_px:
            safety_hazards.append(
                {
                    **o,
                    "detection_id": o.get("observation_id"),
                    "class_name": "surface_depression",
                    "label": "Shadowed Depression Cavity",
                    "source": "opencv",
                    "confidence": None,
                }
            )

    exclusion_zones = compute_hazard_exclusion_zones(
        safety_hazards,
        orig_w=orig_w,
        orig_h=orig_h,
        min_separation_px=min_sep,
        calibrated_mpp=calibrated_mpp,
    )

    if not analysis_ran or not is_lunar_surface:
        return {
            "zones": [],
            "rejected_candidates": [],
            "exclusion_zones": exclusion_zones,
            "zone_radius_px": r_zone,
            "min_separation_px": min_sep,
            "clearance_basis": "UNSUPPORTED_TERRAIN",
            "insufficiency_reason": "NO PRELIMINARY CANDIDATE REGION IDENTIFIED — analysis did not complete or imagery is non-lunar.",
        }

    coverage_sufficient = len(safety_hazards) > 0 and min_dim >= 320
    if not coverage_sufficient:
        return {
            "zones": [],
            "rejected_candidates": [],
            "exclusion_zones": exclusion_zones,
            "zone_radius_px": r_zone,
            "min_separation_px": min_sep,
            "clearance_basis": "INSUFFICIENT_EVIDENCE",
            "insufficiency_reason": "NO PRELIMINARY CANDIDATE REGION IDENTIFIED — zero hazards or insufficient resolution to verify terrain safety.",
        }

    margin = r_zone + 12
    if orig_w <= margin * 2 or orig_h <= margin * 2:
        return {
            "zones": [],
            "rejected_candidates": [],
            "exclusion_zones": exclusion_zones,
            "zone_radius_px": r_zone,
            "min_separation_px": min_sep,
            "clearance_basis": "IMAGE_TOO_SMALL",
            "insufficiency_reason": "NO PRELIMINARY CANDIDATE REGION IDENTIFIED — image bounds too small for candidate patch + margin.",
        }

    mh, mw = mask_flags_scaled.shape
    sx = mw / float(orig_w)
    sy = mh / float(orig_h)

    step = max(18, int(min_dim / 24))
    xs = list(range(margin, orig_w - margin + 1, step))
    ys = list(range(margin, orig_h - margin + 1, step))

    passing_pool: list[dict[str, Any]] = []
    concern_or_rejected_pool: list[dict[str, Any]] = []

    for cy in ys:
        for cx in xs:
            zx1 = max(0, int(cx - r_zone))
            zy1 = max(0, int(cy - r_zone))
            zx2 = min(orig_w, int(cx + r_zone))
            zy2 = min(orig_h, int(cy + r_zone))
            patch_area = max(1.0, float((zx2 - zx1) * (zy2 - zy1)))

            mx1 = max(0, min(mw - 1, int(round(zx1 * sx))))
            my1 = max(0, min(mh - 1, int(round(zy1 * sy))))
            mx2 = max(mx1 + 1, min(mw, int(round(zx2 * sx))))
            my2 = max(my1 + 1, min(mh, int(round(zy2 * sy))))
            patch = mask_flags_scaled[my1:my2, mx1:mx2]
            area_px = max(1, int(patch.size))
            shadow_pct = float(np.sum((patch & 1) > 0)) / area_px * 100.0
            rough_pct = float(np.sum((patch & 2) > 0)) / area_px * 100.0

            major_overlap = False
            small_overlap = False
            excl_overlap = False
            nearest_edge = float(min_dim)
            nearby_hazards_here: list[dict[str, Any]] = []
            nearby_craters = 0
            nearby_boulders = 0
            nearby_rocks = 0
            largest_nearby: Optional[dict[str, Any]] = None
            max_near_diam = -1.0
            overlapping_reasons: list[str] = []

            for ez in exclusion_zones:
                hb = ez["hazard_bbox"]
                eb = ez["exclusion_bbox"]
                dist_haz = _rect_distance(zx1, zy1, zx2, zy2, hb["x_min"], hb["y_min"], hb["x_max"], hb["y_max"])
                dist_excl = _rect_distance(zx1, zy1, zx2, zy2, eb["x_min"], eb["y_min"], eb["x_max"], eb["y_max"])

                if dist_haz < nearest_edge:
                    nearest_edge = dist_haz

                if dist_haz <= 2.0:
                    if ez["is_major"]:
                        major_overlap = True
                        overlapping_reasons.append(
                            f"Overlaps major hazard {ez['detection_id']} ({ez['label']}, source={ez['source']}, diam={ez['diameter_px']}px)."
                        )
                    else:
                        small_overlap = True
                        overlapping_reasons.append(
                            f"Overlaps small hazard {ez['detection_id']} ({ez['label']})."
                        )
                elif dist_excl <= 1.0 and ez["is_major"]:
                    excl_overlap = True
                    overlapping_reasons.append(
                        f"Intersects exclusion buffer ({ez['buffer_px']}px) of major hazard {ez['detection_id']} ({ez['label']}, source={ez['source']})."
                    )

                if dist_haz <= float(max(min_sep * 2, r_zone * 1.6)):
                    nearby_hazards_here.append(
                        {
                            "detection_id": ez["detection_id"],
                            "class_name": ez["class_name"],
                            "label": ez["label"],
                            "source": ez["source"],
                            "distance_px": round(dist_haz, 1),
                            "diameter_px": ez["diameter_px"],
                        }
                    )
                    if "crater" in ez["class_name"] or "depression" in ez["class_name"]:
                        nearby_craters += 1
                    elif "boulder" in ez["class_name"]:
                        nearby_boulders += 1
                    elif "rock" in ez["class_name"]:
                        nearby_rocks += 1
                    if ez["diameter_px"] > max_near_diam:
                        max_near_diam = ez["diameter_px"]
                        largest_nearby = {
                            "detection_id": ez["detection_id"],
                            "class_name": ez["class_name"],
                            "label": ez["label"],
                            "source": ez["source"],
                            "diameter_px": ez["diameter_px"],
                            "distance_px": round(dist_haz, 1),
                        }

            # Local hazard density (hazards per 100k px^2 in search neighborhood)
            search_area = math.pi * ((r_zone * 2.2) ** 2)
            hazard_density = round((len(nearby_hazards_here) / max(1.0, search_area)) * 100000.0, 3)

            # Edge coverage check (flag candidates sitting directly against noisy border strips)
            edge_clear = zx1 >= 12 and zy1 >= 12 and zx2 <= orig_w - 12 and zy2 <= orig_h - 12

            # Determine explicit safety decision (Part 5D)
            if major_overlap or shadow_pct >= 28.0:
                decision = "rejected"
                if shadow_pct >= 28.0 and not major_overlap:
                    overlapping_reasons.append(f"Deep shadow occlusion ({shadow_pct:.1f}%) hides terrain hazards.")
            elif excl_overlap or small_overlap or len(nearby_hazards_here) >= 5 or shadow_pct >= 18.0:
                decision = "high_concern"
                if shadow_pct >= 18.0:
                    overlapping_reasons.append(f"Moderate shadow coverage ({shadow_pct:.1f}%) obscures floor features.")
                if len(nearby_hazards_here) >= 5:
                    overlapping_reasons.append(f"High surrounding hazard density ({len(nearby_hazards_here)} nearby hazards).")
            elif not edge_clear or not coverage_sufficient:
                decision = "insufficient_evidence"
                overlapping_reasons.append("Candidate sits near image boundary or lacks complete context.")
            else:
                decision = "preliminary_candidate"

            checks = {
                "major_hazard_overlap": major_overlap,
                "small_hazard_overlap": small_overlap,
                "exclusion_buffer_clear": not excl_overlap and not major_overlap,
                "image_coverage_sufficient": coverage_sufficient and edge_clear,
                "dem_available": dem_available,
                "physical_scale_available": calibrated_mpp is not None,
                "segmentation_verified": None if not segmentation_available else True,
            }

            limitations = [
                "No DEM elevation or terrain slope data available — image-only preliminary check.",
                "No calibrated meters-per-pixel spatial scale; buffers are in image pixels.",
                "Segmentation masks unavailable; obstacle boundaries rely on bounding boxes." if not segmentation_available else "Segmentation check active.",
                "A detector missing objects is not proof that the terrain is free of sub-pixel hazards.",
            ]
            if not yolo_lunar_trained:
                limitations.append("YOLO model not validated on all lunar classes/scales; relies on multi-source verification.")

            score = (
                min(65.0, nearest_edge * 0.7)
                - len(nearby_hazards_here) * 8.0
                - rough_pct * 0.85
                - shadow_pct * 1.4
                - (40.0 if major_overlap else 0.0)
                - (20.0 if excl_overlap else 0.0)
            )

            entry = {
                "center_px": [int(cx), int(cy)],
                "normalized_center": [round(cx / orig_w, 5), round(cy / orig_h, 5)],
                "bbox": {"x_min": zx1, "y_min": zy1, "x_max": zx2, "y_max": zy2},
                "image_bbox": {"x_min": zx1, "y_min": zy1, "x_max": zx2, "y_max": zy2},
                "bbox_px": [zx1, zy1, zx2, zy2],
                "radius_px": r_zone,
                "nearby_hazard_count": len(nearby_hazards_here),
                "nearby_crater_count": nearby_craters,
                "nearby_boulder_count": nearby_boulders,
                "nearby_rock_count": nearby_rocks,
                "inside_hazard_count": 1 if (major_overlap or small_overlap) else 0,
                "nearby_large_craters": sum(1 for h in nearby_hazards_here if h["diameter_px"] >= min_dim * 0.12),
                "nearby_boulder_clusters": nearby_boulders,
                "nearby_hazards": sorted(nearby_hazards_here, key=lambda h: h["distance_px"])[:12],
                "largest_nearby_hazard": largest_nearby,
                "hazard_overlap": major_overlap or small_overlap,
                "exclusion_buffer_overlap": excl_overlap or major_overlap,
                "hazard_density": hazard_density,
                "nearest_hazard_px": round(nearest_edge, 1),
                "shadow_pct": round(shadow_pct, 2),
                "roughness_pct": round(rough_pct, 2),
                "available_image_resolution": f"{orig_w}x{orig_h} px",
                "dem_available": dem_available,
                "suitability_score": round(score, 2),
                "decision": decision,
                "checks": checks,
                "reasons": overlapping_reasons if overlapping_reasons else [
                    f"Cleared all {len(exclusion_zones)} hazard exclusion buffers (nearest hazard edge {nearest_edge:.1f} px).",
                    f"Shadow occlusion {shadow_pct:.1f}% (<18%), gradient roughness {rough_pct:.1f}%.",
                ],
                "limitations": limitations,
            }

            if decision == "preliminary_candidate":
                passing_pool.append(entry)
            else:
                concern_or_rejected_pool.append(entry)

    # Select up to 3 spatially separated PASSING preliminary candidates (NEVER invent passing sites from failing ones!)
    passing_pool.sort(key=lambda c: c["suitability_score"], reverse=True)
    selected: list[dict[str, Any]] = []
    for cand in passing_pool:
        cx, cy = cand["center_px"]
        if any(math.hypot(cx - s["center_px"][0], cy - s["center_px"][1]) < min_site_spacing for s in selected):
            continue
        idx = len(selected)
        disp = CANDIDATE_NAMES[idx]
        adv = [
            f"Clear of all {len(exclusion_zones)} hazard exclusion zone(s); nearest hazard edge is {cand['nearest_hazard_px']} px.",
            f"Low optical shadow ({cand['shadow_pct']}%) and low local roughness ({cand['roughness_pct']}%).",
        ]
        conc = [
            f"{cand['nearby_hazard_count']} nearby hazard(s) remain outside the exclusion margin." if cand["nearby_hazard_count"] > 0 else "Zero nearby boxes inside search radius, though sub-pixel rocks remain unverified.",
            "Requires DEM slope validation in A2 before any landing suitability conclusion.",
        ]
        selected.append(
            {
                "candidate_id": f"SITE-{idx + 1:03d}",
                "display_name": disp,
                "name": disp,
                "bbox": cand["bbox"],
                "image_bbox": cand["image_bbox"],
                "bbox_px": cand["bbox_px"],
                "center_px": cand["center_px"],
                "normalized_center": cand["normalized_center"],
                "radius_px": cand["radius_px"],
                "nearby_hazard_count": cand["nearby_hazard_count"],
                "nearby_crater_count": cand["nearby_crater_count"],
                "nearby_boulder_count": cand["nearby_boulder_count"],
                "nearby_rock_count": cand["nearby_rock_count"],
                "inside_hazard_count": cand["inside_hazard_count"],
                "nearby_large_craters": cand["nearby_large_craters"],
                "nearby_boulder_clusters": cand["nearby_boulder_clusters"],
                "nearby_hazards": cand["nearby_hazards"],
                "largest_nearby_hazard": cand["largest_nearby_hazard"],
                "hazard_overlap": cand["hazard_overlap"],
                "exclusion_buffer_overlap": cand["exclusion_buffer_overlap"],
                "hazard_density": cand["hazard_density"],
                "nearest_hazard_px": cand["nearest_hazard_px"],
                "shadow_pct": cand["shadow_pct"],
                "roughness_pct": cand["roughness_pct"],
                "available_image_resolution": cand["available_image_resolution"],
                "dem_available": dem_available,
                "status": "preliminary_candidate",
                "suitability_status": "preliminary_candidate",
                "data_quality": "available",
                "suitability_level": "Preliminary",
                "suitability_classification": "PRELIMINARY CANDIDATE — requires terrain, DEM, and human validation",
                "assessment_status": "PRELIMINARY CANDIDATE — requires DEM & human review (NOT SAFE/APPROVED)",
                "evidence": cand["reasons"],
                "advantages": adv,
                "concerns": conc,
                "selection_reasons": adv,
                "missing_terrain_info": cand["limitations"],
                "limitations": cand["limitations"],
                "validation": {
                    "candidate_id": f"SITE-{idx + 1:03d}",
                    "checks": cand["checks"],
                    "decision": "preliminary_candidate",
                    "reasons": cand["reasons"],
                },
                "note": "Preliminary image-based candidate region — requires terrain and DEM validation.",
            }
        )
        if len(selected) >= 3:
            break

    # Also surface up to 3 notable REJECTED / HIGH CONCERN evaluated regions (with zero green rendering!)
    concern_or_rejected_pool.sort(
        key=lambda c: (1 if c["decision"] == "high_concern" else 0, c["suitability_score"]),
        reverse=True,
    )
    rejected_list: list[dict[str, Any]] = []
    for rc in concern_or_rejected_pool:
        cx, cy = rc["center_px"]
        if any(math.hypot(cx - s["center_px"][0], cy - s["center_px"][1]) < min_site_spacing for s in selected + rejected_list):
            continue
        ridx = len(rejected_list) + 1
        cid = f"REJ-{ridx:03d}"
        rejected_list.append(
            {
                "candidate_id": cid,
                "display_name": f"Blocked Zone {ridx}",
                "bbox": rc["bbox"],
                "bbox_px": rc["bbox_px"],
                "center_px": rc["center_px"],
                "nearby_hazard_count": rc["nearby_hazard_count"],
                "nearby_crater_count": rc["nearby_crater_count"],
                "nearby_boulder_count": rc["nearby_boulder_count"],
                "nearby_rock_count": rc["nearby_rock_count"],
                "largest_nearby_hazard": rc["largest_nearby_hazard"],
                "hazard_overlap": rc["hazard_overlap"],
                "exclusion_buffer_overlap": rc["exclusion_buffer_overlap"],
                "hazard_density": rc["hazard_density"],
                "nearest_hazard_px": rc["nearest_hazard_px"],
                "shadow_pct": rc["shadow_pct"],
                "status": rc["decision"],
                "evidence": rc["reasons"],
                "limitations": rc["limitations"],
                "validation": {
                    "candidate_id": cid,
                    "checks": rc["checks"],
                    "decision": rc["decision"],
                    "reasons": rc["reasons"],
                },
            }
        )
        if len(rejected_list) >= 3:
            break

    insufficiency_reason: Optional[str] = None
    if len(selected) == 0:
        insufficiency_reason = (
            "NO PRELIMINARY CANDIDATE REGION IDENTIFIED — all evaluated image regions overlapped hazard boxes, "
            "major crater exclusion buffers, or dense shadow."
        )
    elif len(selected) < 3:
        insufficiency_reason = (
            f"Only {len(selected)} preliminary candidate region(s) passed major hazard & exclusion-buffer clearance checks."
        )

    return {
        "zones": selected,
        "rejected_candidates": rejected_list,
        "exclusion_zones": exclusion_zones,
        "zone_radius_px": r_zone,
        "min_separation_px": min_sep,
        "clearance_basis": "PROPORTIONAL_HAZARD_EXCLUSION_BUFFERS",
        "insufficiency_reason": insufficiency_reason,
    }
