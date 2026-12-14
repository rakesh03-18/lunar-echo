from __future__ import annotations

import html
import json
import math
import time
from pathlib import Path
from typing import Any, Optional

import cv2
import httpx
import numpy as np

from ..config import FRONTEND_ASSETS_DIR, OLLAMA_BASE_URL, OLLAMA_MODEL, REPORTS_DIR
from ..store import (
    ensure_analysis_run,
    generate_run_id,
    get_artifact,
    get_run_bundle,
    save_agent_output,
)
from .a1_terrain import _ensure_sample_site_tile, run_a1_terrain_analysis
from .a2_reconstruction import _parse_dem_bytes, _resample_and_analyze_dem, sample_grid_elevation_and_slope
from .a3_descent import run_a3_descent_simulation
from .a4_plume import run_a4_plume_analysis

SITE_LABELS = ["SITE ALPHA", "SITE BRAVO", "SITE CHARLIE"]
SITE_IDS = ["alpha", "beta", "gamma"]


def risk_band_from_score(score: float) -> str:
    rounded = round(score)
    if rounded <= 30:
        return "LOW RISK"
    if rounded <= 60:
        return "MODERATE RISK"
    return "HIGH RISK"


def _compute_image_masks_for_zones(image_path: Path, proc_w: int, proc_h: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    bgr = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if bgr is None:
        raise ValueError(f"Cannot decode image at {image_path}")
    if bgr.ndim == 2:
        bgr = cv2.cvtColor(bgr, cv2.COLOR_GRAY2BGR)
    elif bgr.ndim == 3 and bgr.shape[2] == 1:
        bgr = cv2.cvtColor(bgr[:, :, 0], cv2.COLOR_GRAY2BGR)
    if bgr.shape[1] != proc_w or bgr.shape[0] != proc_h:
        bgr = cv2.resize(bgr, (proc_w, proc_h), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    grad = np.sqrt(gx * gx + gy * gy)
    rough_thresh = float(np.percentile(grad, 82))
    rough_mask = grad >= max(32.0, rough_thresh)
    shadow_mask = gray < 30
    return bgr, gray, (shadow_mask.astype(np.uint8) * 1 + rough_mask.astype(np.uint8) * 2)


def _find_candidate_zones(
    proc_w: int,
    proc_h: int,
    gray: np.ndarray,
    mask_flags: np.ndarray,
    detections: list[dict[str, Any]],
    min_separation_px: Optional[int] = None,
    zone_radius_px: Optional[int] = None,
) -> dict[str, Any]:
    min_dim = min(proc_w, proc_h)
    r_zone = int(zone_radius_px) if zone_radius_px else max(24, min(68, int(min_dim * 0.085)))
    min_sep = int(min_separation_px) if min_separation_px is not None else max(10, int(min_dim * 0.03))
    min_site_spacing = max(int(r_zone * 2.2), int(min_dim * 0.20))

    margin = r_zone + 8
    if proc_w <= margin * 2 or proc_h <= margin * 2:
        return {
            "zones": [],
            "zone_radius_px": r_zone,
            "min_separation_px": min_sep,
            "insufficiency_reason": "Uploaded image dimensions are too small to place non-overlapping candidate landing zones.",
        }

    step = max(10, int(min_dim / 26))
    xs = list(range(margin, proc_w - margin + 1, step))
    ys = list(range(margin, proc_h - margin + 1, step))

    # Pre-extract detection centers & radii
    haz_points: list[tuple[float, float, float, str]] = []
    for d in detections:
        cx, cy = d["center_px"]
        hr = max(3.0, float(d.get("diameter_px", 8.0)) * 0.5)
        haz_points.append((float(cx), float(cy), hr, str(d.get("kind", "hazard"))))

    yy, xx = np.ogrid[:proc_h, :proc_w]
    candidates: list[dict[str, Any]] = []

    for cy in ys:
        for cx in xs:
            circle_mask = ((xx - cx) ** 2 + (yy - cy) ** 2) <= (r_zone ** 2)
            area_px = max(1, int(np.sum(circle_mask)))
            flags_here = mask_flags[circle_mask]
            shadow_pct = float(np.sum((flags_here & 1) > 0)) / area_px * 100.0
            rough_pct = float(np.sum((flags_here & 2) > 0)) / area_px * 100.0

            inside_cnt = 0
            nearby_cnt = 0
            nearest_edge = float(min_dim)

            for hx, hy, hr, _kind in haz_points:
                dist_center = math.hypot(cx - hx, cy - hy)
                edge_dist = dist_center - (r_zone + hr)
                if edge_dist < nearest_edge:
                    nearest_edge = edge_dist
                if dist_center <= (r_zone + hr + min_sep):
                    inside_cnt += 1
                if dist_center <= (r_zone * 2.3 + hr):
                    nearby_cnt += 1

            # Strict suitability filter: zero hazards inside zone+separation and <35% optical shadow
            if inside_cnt > 0 or shadow_pct >= 35.0:
                continue

            # Higher score = safer/cleaner region
            suitability = (
                min(60.0, max(0.0, nearest_edge) * 0.9)
                - nearby_cnt * 7.5
                - rough_pct * 0.85
                - shadow_pct * 1.15
            )
            candidates.append(
                {
                    "center_px": [int(cx), int(cy)],
                    "normalized_center": [round(cx / proc_w, 4), round(cy / proc_h, 4)],
                    "radius_px": r_zone,
                    "bbox_px": [
                        max(0, int(cx - r_zone)),
                        max(0, int(cy - r_zone)),
                        min(proc_w - 1, int(cx + r_zone)),
                        min(proc_h - 1, int(cy + r_zone)),
                    ],
                    "nearest_hazard_edge_px": round(max(0.0, nearest_edge), 1),
                    "inside_hazard_count": inside_cnt,
                    "nearby_hazard_count": nearby_cnt,
                    "shadow_pct": round(shadow_pct, 2),
                    "roughness_pct": round(rough_pct, 2),
                    "suitability_score": round(suitability, 2),
                }
            )

    candidates.sort(key=lambda c: c["suitability_score"], reverse=True)

    selected: list[dict[str, Any]] = []
    for cand in candidates:
        cx, cy = cand["center_px"]
        if any(math.hypot(cx - s["center_px"][0], cy - s["center_px"][1]) < min_site_spacing for s in selected):
            continue
        selected.append(cand)
        if len(selected) >= 3:
            break

    insufficiency_reason: Optional[str] = None
    if len(selected) < 3:
        insufficiency_reason = (
            f"Only {len(selected)} non-overlapping candidate zone(s) satisfied the minimum {min_sep}px hazard separation "
            f"and <35% shadow occlusion criteria in this {proc_w}x{proc_h}px image. "
            "No synthetic fallback candidates were created."
        )

    return {
        "zones": selected,
        "zone_radius_px": r_zone,
        "min_separation_px": min_sep,
        "min_site_spacing_px": min_site_spacing,
        "evaluated_grid_points": len(xs) * len(ys),
        "suitable_grid_points": len(candidates),
        "insufficiency_reason": insufficiency_reason,
    }


def _build_estimated_2d_a2(
    run_id: str,
    gray: np.ndarray,
    a1_out: dict[str, Any],
    dem_artifact_id: Optional[str],
) -> dict[str, Any]:
    """Build A2 3D representation from real DEM if uploaded, or explicitly labeled 2D shading visualization."""
    proc_h, proc_w = gray.shape
    if dem_artifact_id:
        art = get_artifact(dem_artifact_id)
        if art is None or art["kind"] != "dem_grid":
            raise FileNotFoundError(f"Uploaded DEM artifact '{dem_artifact_id}' not found.")
        raw_bytes = Path(art["stored_path"]).read_bytes()
        meta = art.get("metadata", {})
        raw_grid, cellsize_m, fmt = _parse_dem_bytes(
            raw_bytes,
            art["filename"],
            cellsize_m=float(meta.get("cellsize_m", 2.0)),
            elevation_min_m=float(meta.get("configured_min_m", -8.0)),
            elevation_max_m=float(meta.get("configured_max_m", 8.0)),
        )
        mesh = _resample_and_analyze_dem(raw_grid, cellsize_m, target_dim=64)
        dem_source = f"Uploaded DEM: {art['filename']} ({fmt})"
        is_estimated = False
        terrain_slope_available = True
        model_info = f"NumPy/SciPy DEM Mesh & Central-Diff Slope ({fmt})"
    else:
        # Estimated relative visualization from 2D shading ONLY (NOT measured elevation/slope!)
        dim = 64
        small = cv2.resize(gray.astype(np.float32), (dim, dim), interpolation=cv2.INTER_AREA)
        smooth = cv2.GaussianBlur(small, (5, 5), 1.2)
        # Normalize luminance purely as relative visual shading relief [-3, +3] display units
        s_min, s_max = float(np.min(smooth)), float(np.max(smooth))
        rel = ((smooth - s_min) / max(1e-5, s_max - s_min) - 0.5) * 6.0
        # Zero out slope metrics in stats since 2D image cannot measure real slope
        mesh = {
            "grid_dim": dim,
            "span_x_m": float(proc_w),
            "span_z_m": float(proc_h),
            "dx_m": round(proc_w / (dim - 1), 3),
            "dz_m": round(proc_h / (dim - 1), 3),
            "elevation_grid": np.round(rel, 3).tolist(),
            "slope_grid_deg": np.zeros((dim, dim), dtype=np.float32).tolist(),
            "stats": {
                "min_elevation_m": round(float(np.min(rel)), 2),
                "max_elevation_m": round(float(np.max(rel)), 2),
                "mean_elevation_m": 0.0,
                "relief_range_m": round(float(np.max(rel) - np.min(rel)), 2),
                "mean_slope_deg": 0.0,
                "max_slope_deg": 0.0,
                "p95_slope_deg": 0.0,
                "pct_slope_gt_10deg": 0.0,
                "pct_slope_gt_15deg": 0.0,
                "mean_tri_m": 0.0,
            },
            "topographic_depressions": [],
        }
        dem_source = "ESTIMATED VISUALIZATION FROM 2D IMAGE SHADING (NO DEM PROVIDED)"
        is_estimated = True
        terrain_slope_available = False
        model_info = "2D Shading Relief Estimator (Visual Only — Elevation & Slope Unavailable)"

    # Project A1 detections onto mesh frame
    projected: list[dict[str, Any]] = []
    span_x = mesh["span_x_m"]
    span_z = mesh["span_z_m"]
    temp_a2 = {
        "elevation_grid": mesh["elevation_grid"],
        "slope_grid_deg": mesh["slope_grid_deg"],
        "span_x_m": span_x,
        "span_z_m": span_z,
    }
    for det in a1_out.get("all_detections", []):
        nx, ny = det["normalized_center"]
        xm = (nx - 0.5) * span_x
        zm = (ny - 0.5) * span_z
        elev_val, slope_val = sample_grid_elevation_and_slope(temp_a2, xm, zm)
        projected.append(
            {
                "id": det["id"],
                "kind": det["kind"] if det["kind"] in {"crater", "boulder"} else "boulder",
                "x_m": round(xm, 2),
                "y_elevation_m": round(elev_val, 2),
                "z_m": round(zm, 2),
                "local_slope_deg": round(slope_val, 2) if terrain_slope_available else 0.0,
                "diameter_m": det.get("diameter_m") or max(1.5, float(det["diameter_px"]) * 0.15),
                "confidence": det["confidence"],
            }
        )

    payload = {
        "run_id": run_id,
        "site_id": "alpha",
        "dem_source": dem_source,
        "dem_artifact_id": dem_artifact_id,
        "is_sample_dem": is_estimated,
        "is_estimated_from_2d_image": is_estimated,
        "terrain_slope_available": terrain_slope_available,
        "linked_a1_run_id": run_id,
        "projected_hazards": projected,
        "limitations": [
            "2D optical shading does NOT represent measured elevation or slope; upload a DEM for real slope/height measurements."
            if is_estimated
            else "DEM accuracy is bounded by uploaded DTM spatial & vertical resolution."
        ],
        **mesh,
    }

    assumptions = [
        "Visualization only: 2D brightness values are mapped to relative shading height because no DEM was uploaded."
        if is_estimated
        else f"Measured terrain slope & elevation computed via central finite differences from {dem_source}."
    ]

    save_agent_output(
        run_id=run_id,
        site_id="alpha",
        agent_code="A2",
        status="ESTIMATED_2D_ONLY" if is_estimated else "COMPLETED",
        model_info=model_info,
        confidence=0.38 if is_estimated else 0.88,
        assumptions=assumptions,
        inputs={"dem_artifact_id": dem_artifact_id, "image_dims": [proc_w, proc_h]},
        output=payload,
    )
    return payload


def _render_final_landing_map(
    run_id: str,
    annotated_bgr: np.ndarray,
    ranked_sites: list[dict[str, Any]],
) -> str:
    """Overlay ranked Green candidate landing zones (SITE ALPHA/BRAVO/CHARLIE) on the Red/Orange/Cyan hazard map."""
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    canvas = annotated_bgr.copy()
    overlay = canvas.copy()

    green = (94, 197, 34)  # BGR #22c55e
    for site in ranked_sites:
        cx, cy = site["center_px"]
        r = site["radius_px"]
        cv2.circle(overlay, (cx, cy), r, green, -1)

    canvas = cv2.addWeighted(canvas, 0.80, overlay, 0.20, 0)

    for site in ranked_sites:
        cx, cy = site["center_px"]
        r = site["radius_px"]
        label = f"{site['site_label']} (RANK {site['rank']} · {int(round(site['risk_score']))})"
        cv2.circle(canvas, (cx, cy), r, green, 2)
        cv2.drawMarker(canvas, (cx, cy), green, markerType=cv2.MARKER_CROSS, markerSize=14, thickness=2)
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1)
        lx = max(6, min(canvas.shape[1] - tw - 12, cx - tw // 2))
        ly = max(th + 10, cy - r - 8)
        cv2.rectangle(canvas, (lx - 4, ly - th - 5), (lx + tw + 6, ly + 4), (10, 22, 16), -1)
        cv2.rectangle(canvas, (lx - 4, ly - th - 5), (lx + tw + 6, ly + 4), green, 1)
        cv2.putText(canvas, label, (lx, ly), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (200, 255, 210), 1, cv2.LINE_AA)

    filename = f"landing_map_{run_id}.png"
    cv2.imwrite(str(REPORTS_DIR / filename), canvas)
    return filename


def _explain_sites_with_a6(
    run_id: str,
    a1_out: dict[str, Any],
    a2_out: dict[str, Any],
    ranked_sites: list[dict[str, Any]],
    insufficiency_reason: Optional[str],
) -> dict[str, Any]:
    compact_sites = [
        {
            "label": s["site_label"],
            "rank": s["rank"],
            "pixel_center": s["center_px"],
            "risk_score": s["risk_score"],
            "risk_category": s["risk_category"],
            "nearby_hazards": s["nearby_hazard_count"],
            "nearest_hazard_px": s["nearest_hazard_edge_px"],
            "terrain_slope": s["terrain_slope_label"],
            "descent_suitability": s["descent_suitability"],
            "plume_exposure": s["plume_exposure"],
            "roughness_pct": s["roughness_pct"],
            "shadow_pct": s["shadow_pct"],
        }
        for s in ranked_sites
    ]

    det_lines = [
        f"A1 scanned {a1_out['image_dimensions_px']['width']}x{a1_out['image_dimensions_px']['height']}px image "
        f"({a1_out['yolo_pipeline']['status']}): {a1_out['total_hazards']} hazards "
        f"({a1_out['crater_count']} craters, {a1_out['boulder_count']} boulders, {a1_out['other_hazard_count']} other)."
    ]
    for s in ranked_sites:
        det_lines.append(
            f"{s['site_label']} (Rank {s['rank']}): Risk {s['risk_score']}/100 ({s['risk_category']}), "
            f"{s['nearby_hazard_count']} nearby hazards, nearest hazard edge {s['nearest_hazard_edge_px']}px, "
            f"slope={s['terrain_slope_label']}, descent={s['descent_suitability']}, plume={s['plume_exposure']}."
        )
    if insufficiency_reason:
        det_lines.append(f"Candidate limitation: {insufficiency_reason}")
    deterministic_text = "\n".join(det_lines)

    system_prompt = (
        "You are A6, the text-only Explainability Agent for LUNAR ECHO (PARI voice paused). "
        "Explain clearly in 3-5 concise sentences why each ranked landing site received its risk score, "
        "comparing safety advantages, concerns, and data limitations (such as missing DEM or YOLO model status). "
        "STRICT RULE: Use ONLY the numbers provided; never invent coordinates, elevations, or probabilities."
    )
    user_prompt = (
        f"YOLO Status: {a1_out['yolo_pipeline']['status']} | "
        f"Slope Available: {a2_out['terrain_slope_available']}\n"
        f"Ranked Candidates: {json.dumps(compact_sites)}"
    )

    explanation_text = deterministic_text
    engine = "deterministic_fallback"
    model_name: Optional[str] = None
    eval_count = 0
    duration_ms = 0
    ollama_error: Optional[str] = None

    try:
        with httpx.Client(timeout=75.0, trust_env=False) as client:
            resp = client.post(
                f"{OLLAMA_BASE_URL.rstrip('/')}/api/chat",
                json={
                    "model": OLLAMA_MODEL,
                    "stream": False,
                    "think": False,
                    "keep_alive": "30m",
                    "options": {"num_predict": 200, "num_ctx": 1536, "temperature": 0.15},
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
            )
            resp.raise_for_status()
            data = resp.json()
            raw = data.get("message", {}).get("content", "").strip()
            if raw:
                explanation_text = raw
                engine = "ollama_qwen3_4b"
                model_name = str(data.get("model") or OLLAMA_MODEL)
                eval_count = int(data.get("eval_count") or 0)
                duration_ms = int((data.get("total_duration") or 0) / 1_000_000)
    except Exception as exc:
        ollama_error = str(exc)

    a6_payload = {
        "run_id": run_id,
        "voice_status": "PAUSED_TEXT_ONLY",
        "engine": engine,
        "model_name": model_name,
        "ollama_eval_count": eval_count,
        "ollama_duration_ms": duration_ms,
        "ollama_error": ollama_error,
        "explanation_text": explanation_text,
        "deterministic_summary": deterministic_text,
    }
    save_agent_output(
        run_id=run_id,
        site_id="alpha",
        agent_code="A6",
        status="COMPLETED",
        model_info=f"{engine} ({model_name or 'deterministic formatter'})",
        confidence=0.82 if ranked_sites else 0.35,
        assumptions=[
            "PARI voice is paused; A6 provides grounded text explainability only.",
            "Explanations cannot modify deterministic A5 risk scores or A7 rankings.",
        ],
        inputs={"candidate_count": len(ranked_sites)},
        output=a6_payload,
    )
    return a6_payload


def run_integrated_lunar_analysis(
    image_artifact_id: Optional[str] = None,
    sample_image_name: Optional[str] = None,
    dem_artifact_id: Optional[str] = None,
    meters_per_pixel: Optional[float] = None,
    min_separation_px: Optional[int] = None,
    save_to_evidence: bool = True,
) -> dict[str, Any]:
    t_total_0 = time.perf_counter()
    run_id = generate_run_id("LLA")
    ensure_analysis_run(run_id, "alpha", title="Integrated Lunar Landing Analysis", status="IN_PROGRESS")

    # 1. Run A1 Terrain Intelligence on the uploaded/selected image
    a1_out = run_a1_terrain_analysis(
        site_id="alpha",
        run_id=run_id,
        artifact_id=image_artifact_id,
        sample_image_name=sample_image_name,
        meters_per_pixel=meters_per_pixel,
        save_to_evidence=save_to_evidence,
    )

    proc_w = int(a1_out["image_dimensions_px"]["width"])
    proc_h = int(a1_out["image_dimensions_px"]["height"])

    if image_artifact_id:
        art = get_artifact(image_artifact_id)
        assert art is not None
        image_path = Path(art["stored_path"])
        original_image_url = f"/api/v1/artifacts/file/{image_artifact_id}"
    elif sample_image_name:
        image_path = (FRONTEND_ASSETS_DIR / sample_image_name).resolve()
        original_image_url = f"/assets/{sample_image_name}"
    else:
        image_path = _ensure_sample_site_tile("alpha")
        original_image_url = None

    _, gray, mask_flags = _compute_image_masks_for_zones(image_path, proc_w, proc_h)
    ann_filename = Path(a1_out["annotated_image_url"]).name
    annotated_bgr = cv2.imread(str(REPORTS_DIR / ann_filename), cv2.IMREAD_COLOR)
    if annotated_bgr is None:
        raise ValueError("Annotated hazard image missing after A1 execution.")

    # 2. Identify suitable candidate landing zones avoiding A1 hazards
    zone_search = _find_candidate_zones(
        proc_w=proc_w,
        proc_h=proc_h,
        gray=gray,
        mask_flags=mask_flags,
        detections=a1_out["all_detections"],
        min_separation_px=min_separation_px,
    )

    # 3. Run A2 (3D Representation: real DEM if uploaded, else clearly labeled 2D shading relief)
    a2_out = _build_estimated_2d_a2(run_id, gray, a1_out, dem_artifact_id)

    # 4. Evaluate each candidate zone with A3, A4, A5
    evaluated_candidates: list[dict[str, Any]] = []
    for idx, zone in enumerate(zone_search["zones"]):
        temp_site_key = SITE_IDS[idx]
        nx, ny = zone["normalized_center"]
        # Map into A2 coordinate frame
        xm = round((nx - 0.5) * float(a2_out["span_x_m"]), 2)
        zm = round((ny - 0.5) * float(a2_out["span_z_m"]), 2)

        # If real DEM, sample measured slope at zone center
        measured_slope_deg: Optional[float] = None
        if a2_out["terrain_slope_available"]:
            _, s_deg = sample_grid_elevation_and_slope(a2_out, xm, zm)
            measured_slope_deg = round(s_deg, 2)

        # A3 Descent Simulation
        a3_out = run_a3_descent_simulation(
            site_id=temp_site_key,
            run_id=run_id,
            scenario_name=f"Candidate {idx + 1} Approach",
            target_x_m=xm,
            target_z_m=zm,
            dispersion_radius_m=max(10.0, float(zone["radius_px"]) * 0.35),
            save_to_evidence=False,
        )
        # Override A3 outcome cleanly if inside_hazard_count == 0 and no DEM slope failure
        if a2_out["terrain_slope_available"] and measured_slope_deg is not None:
            descent_suitability = "SUITABLE" if measured_slope_deg <= 8.0 and a3_out["outcome"] == "SUCCESS" else (
                "MARGINAL" if measured_slope_deg <= 12.0 else "UNSUITABLE"
            )
        else:
            descent_suitability = (
                "SUITABLE (KINEMATIC)"
                if zone["nearby_hazard_count"] <= 2 and zone["shadow_pct"] < 15.0
                else "MARGINAL (KINEMATIC)"
            )

        # A4 Plume Intelligence
        a4_out = run_a4_plume_analysis(
            site_id=temp_site_key,
            run_id=run_id,
            scenario_name=f"Candidate {idx + 1} Plume",
            touchdown_x_m=xm,
            touchdown_z_m=zm,
            save_to_evidence=False,
        )
        # Factor local roughness into plume backscatter tier
        if zone["roughness_pct"] >= 22.0 or a4_out["overall_plume_tier"] == "HIGH":
            plume_tier = "HIGH"
        elif zone["roughness_pct"] >= 10.0 or a4_out["overall_plume_tier"] == "MODERATE":
            plume_tier = "MODERATE"
        else:
            plume_tier = "LOW"

        # A5 Documented Weighted Risk Calculation [0..100]
        # 1) Hazard proximity & nearby count (weight 0.34)
        sep_ratio = min(1.0, zone["nearest_hazard_edge_px"] / max(12.0, float(zone_search["min_separation_px"]) * 3.0))
        hazard_sub = min(100.0, zone["nearby_hazard_count"] * 12.0 + (1.0 - sep_ratio) * 38.0)

        # 2) Surface roughness & shadow occlusion (weight 0.22)
        surface_sub = min(100.0, zone["roughness_pct"] * 1.9 + zone["shadow_pct"] * 2.2)

        # 3) Terrain slope / missing DEM uncertainty (weight 0.16)
        if measured_slope_deg is not None:
            slope_sub = min(100.0, measured_slope_deg * 5.2)
            slope_note = f"Measured DEM slope {measured_slope_deg:.1f} deg"
        else:
            slope_sub = 50.0  # Documented missing-DEM uncertainty penalty
            slope_note = "Slope unavailable (2D image only; +8.0 uncertainty pts)"

        # 4) Descent suitability (weight 0.16)
        descent_sub = 14.0 if descent_suitability.startswith("SUITABLE") else (46.0 if descent_suitability.startswith("MARGINAL") else 82.0)

        # 5) Plume exposure (weight 0.12)
        plume_sub = 16.0 if plume_tier == "LOW" else (46.0 if plume_tier == "MODERATE" else 76.0)

        components = [
            {"factor": "Hazard Proximity & Density", "weight": 0.34, "raw_score": round(hazard_sub, 1), "weighted_pts": round(hazard_sub * 0.34, 2), "detail": f"{zone['nearby_hazard_count']} nearby hazards; nearest edge {zone['nearest_hazard_edge_px']} px"},
            {"factor": "Surface Roughness & Shadow", "weight": 0.22, "raw_score": round(surface_sub, 1), "weighted_pts": round(surface_sub * 0.22, 2), "detail": f"{zone['roughness_pct']}% rough, {zone['shadow_pct']}% shadow"},
            {"factor": "Terrain Slope / DEM Uncertainty", "weight": 0.16, "raw_score": round(slope_sub, 1), "weighted_pts": round(slope_sub * 0.16, 2), "detail": slope_note},
            {"factor": "Descent Suitability (A3)", "weight": 0.16, "raw_score": round(descent_sub, 1), "weighted_pts": round(descent_sub * 0.16, 2), "detail": f"{descent_suitability} (prototype g=1.62 m/s²)"},
            {"factor": "Plume & Dust Exposure (A4)", "weight": 0.12, "raw_score": round(plume_sub, 1), "weighted_pts": round(plume_sub * 0.12, 2), "detail": f"{plume_tier} (outer dust {a4_out['zones_m']['outer_dispersion_radius_m']}m)"},
        ]
        risk_score = round(sum(c["weighted_pts"] for c in components), 1)
        risk_category = risk_band_from_score(risk_score)

        # Confidence reflects YOLO availability + DEM availability + low shadow
        conf = 0.88 if (a1_out["yolo_pipeline"]["model_available"] and a2_out["terrain_slope_available"]) else (
            0.68 if (a1_out["yolo_pipeline"]["model_available"] or a2_out["terrain_slope_available"]) else 0.48
        )
        conf = round(max(0.25, conf - zone["shadow_pct"] * 0.005), 2)

        advantages = [
            f"Zero detected hazards inside {zone['radius_px']}px landing circle (nearest hazard edge {zone['nearest_hazard_edge_px']}px away).",
        ]
        if zone["shadow_pct"] < 10.0:
            advantages.append(f"Low optical shadow occlusion ({zone['shadow_pct']}%).")
        if measured_slope_deg is not None and measured_slope_deg <= 8.0:
            advantages.append(f"Measured DEM terrain slope is gentle ({measured_slope_deg:.1f}°).")
        if plume_tier == "LOW":
            advantages.append("Low estimated regolith dust/backscatter roughness.")

        concerns: list[str] = []
        if zone["nearby_hazard_count"] > 0:
            concerns.append(f"{zone['nearby_hazard_count']} hazard(s) detected in surrounding perimeter (within 2.3× zone radius).")
        if zone["roughness_pct"] >= 12.0:
            concerns.append(f"Elevated surface texture/roughness ({zone['roughness_pct']}%) inside landing zone.")
        if not a2_out["terrain_slope_available"]:
            concerns.append("True terrain slope & elevation unavailable (2D image only; no DEM uploaded).")
        if not a1_out["yolo_pipeline"]["model_available"]:
            concerns.append("Lunar YOLO weights not installed; hazard detection relied on OpenCV fallback.")

        limitations = [
            "Prototype risk index (0–100), not a validated landing probability.",
            "Image pixel coordinates only; geographic lat/lon and physical meter scales require calibrated metadata/DEM."
            if a1_out["meters_per_pixel"] is None and not a2_out["terrain_slope_available"]
            else "Calibrated scale applied from user metadata/DEM.",
        ]

        evaluated_candidates.append(
            {
                "center_px": zone["center_px"],
                "normalized_center": zone["normalized_center"],
                "radius_px": zone["radius_px"],
                "bbox_px": zone["bbox_px"],
                "mesh_coords_m": [xm, zm],
                "nearest_hazard_edge_px": zone["nearest_hazard_edge_px"],
                "inside_hazard_count": zone["inside_hazard_count"],
                "nearby_hazard_count": zone["nearby_hazard_count"],
                "shadow_pct": zone["shadow_pct"],
                "roughness_pct": zone["roughness_pct"],
                "terrain_slope_deg": measured_slope_deg,
                "terrain_slope_label": f"{measured_slope_deg:.1f}° (Measured DEM)" if measured_slope_deg is not None else "Unavailable (No DEM)",
                "descent_suitability": descent_suitability,
                "plume_exposure": plume_tier,
                "plume_zones_m": a4_out["zones_m"],
                "risk_score": risk_score,
                "risk_category": risk_category,
                "confidence": conf,
                "score_components": components,
                "advantages": advantages,
                "concerns": concerns or ["No major concerns identified under current assumptions."],
                "limitations": limitations,
            }
        )

    # 5. A7 Deterministic Ranking (safest = lowest risk score first)
    evaluated_candidates.sort(key=lambda c: (c["risk_score"], -c["nearest_hazard_edge_px"]))
    ranked_sites: list[dict[str, Any]] = []
    for idx, cand in enumerate(evaluated_candidates[:3]):
        cand["rank"] = idx + 1
        cand["site_label"] = SITE_LABELS[idx]
        cand["site_id"] = SITE_IDS[idx]
        ranked_sites.append(cand)

    # Render final landing-site map with ranked SITE ALPHA / BRAVO / CHARLIE markers
    landing_map_file = _render_final_landing_map(run_id, annotated_bgr, ranked_sites)
    landing_map_url = f"/api/v1/artifacts/report/{landing_map_file}"

    # Save A5 & A7 summary outputs to SQLite
    save_agent_output(
        run_id=run_id,
        site_id="alpha",
        agent_code="A5",
        status="COMPLETED" if ranked_sites else "INSUFFICIENT_DATA",
        model_info="Deterministic Weighted Risk Scoring (Hazard + Roughness + Slope/Uncertainty + Descent + Plume)",
        confidence=ranked_sites[0]["confidence"] if ranked_sites else 0.3,
        assumptions=[
            "Risk bands: 0-30 LOW RISK, 31-60 MODERATE RISK, 61-100 HIGH RISK (prototype index, not flight probability).",
            "Missing DEM contributes a fixed 50/100 uncertainty sub-score on the 16% slope weight (+8.0 pts).",
        ],
        inputs={"candidate_count": len(ranked_sites)},
        output={"ranked_sites": ranked_sites, "insufficiency_reason": zone_search["insufficiency_reason"]},
    )

    a7_summary = {
        "run_id": run_id,
        "recommended_site_label": ranked_sites[0]["site_label"] if ranked_sites else None,
        "recommended_site_id": ranked_sites[0]["site_id"] if ranked_sites else None,
        "candidate_count": len(ranked_sites),
        "insufficiency_reason": zone_search["insufficiency_reason"],
        "requires_human_review": True,
        "ranked_sites": ranked_sites,
    }
    save_agent_output(
        run_id=run_id,
        site_id=ranked_sites[0]["site_id"] if ranked_sites else "alpha",
        agent_code="A7",
        status="PENDING_HUMAN_REVIEW" if ranked_sites else "INSUFFICIENT_EVIDENCE",
        model_info="Deterministic Ranking Rules (Lowest Weighted Risk Index)",
        confidence=ranked_sites[0]["confidence"] if ranked_sites else 0.25,
        assumptions=[
            "Ranks only verified non-overlapping candidate zones meeting minimum hazard separation.",
            "Never fabricates placeholder candidates if fewer than 3 valid zones exist.",
        ],
        inputs={"min_separation_px": zone_search["min_separation_px"]},
        output=a7_summary,
        evidence_finding=(
            f"Integrated Analysis {run_id}: Top site {ranked_sites[0]['site_label']} "
            f"(Risk {ranked_sites[0]['risk_score']}/100 {ranked_sites[0]['risk_category']}); "
            f"{len(ranked_sites)} candidate(s) ranked from {a1_out['total_hazards']} A1 hazards."
            if ranked_sites
            else f"Integrated Analysis {run_id}: No suitable landing zones met separation criteria."
        )
        if save_to_evidence
        else None,
        evidence_source="LUNAR ECHO Automated Analysis",
        evidence_confidence_label=ranked_sites[0]["risk_category"] if ranked_sites else "INSUFFICIENT_EVIDENCE",
    )

    # 6. A6 Text-Only Explainability (Ollama Qwen3 4B grounded in A1-A7)
    a6_out = _explain_sites_with_a6(
        run_id=run_id,
        a1_out=a1_out,
        a2_out=a2_out,
        ranked_sites=ranked_sites,
        insufficiency_reason=zone_search["insufficiency_reason"],
    )

    total_time_ms = round((time.perf_counter() - t_total_0) * 1000.0, 1)
    ensure_analysis_run(run_id, ranked_sites[0]["site_id"] if ranked_sites else "alpha", status="COMPLETED")

    result = {
        "run_id": run_id,
        "total_processing_time_ms": total_time_ms,
        "original_image_url": original_image_url,
        "hazard_overlay_url": a1_out["annotated_image_url"],
        "segmentation_image_url": a1_out["segmentation_image_url"],
        "landing_map_url": landing_map_url,
        "a1": a1_out,
        "a2": a2_out,
        "zone_search": {
            "zone_radius_px": zone_search["zone_radius_px"],
            "min_separation_px": zone_search["min_separation_px"],
            "evaluated_grid_points": zone_search["evaluated_grid_points"],
            "suitable_grid_points": zone_search["suitable_grid_points"],
            "insufficiency_reason": zone_search["insufficiency_reason"],
        },
        "ranked_sites": ranked_sites,
        "a6": a6_out,
        "a7": a7_summary,
        "voice_status": "PAUSED_TEXT_ONLY",
    }

    # Persist full integrated report JSON on disk for instant retrieval & report generation
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    (REPORTS_DIR / f"integrated_{run_id}.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )
    return result


def load_integrated_analysis(run_id: str) -> Optional[dict[str, Any]]:
    report_path = REPORTS_DIR / f"integrated_{run_id}.json"
    if report_path.exists():
        return json.loads(report_path.read_text(encoding="utf-8"))
    bundle = get_run_bundle(run_id)
    if bundle is None:
        return None
    return {"run_bundle": bundle}


def build_html_mission_report(analysis: dict[str, Any]) -> str:
    run_id = html.escape(str(analysis.get("run_id", "UNKNOWN")))
    a1 = analysis.get("a1", {})
    a2 = analysis.get("a2", {})
    a6 = analysis.get("a6", {})
    sites = analysis.get("ranked_sites", [])
    yolo = a1.get("yolo_pipeline", {})

    site_rows = "".join(
        f"""
        <tr>
          <td><strong>{html.escape(s['site_label'])} (Rank {s['rank']})</strong></td>
          <td>({s['center_px'][0]}, {s['center_px'][1]}) px</td>
          <td>{s['nearby_hazard_count']}</td>
          <td>{html.escape(s['terrain_slope_label'])}</td>
          <td>{html.escape(s['descent_suitability'])}</td>
          <td>{html.escape(s['plume_exposure'])}</td>
          <td><strong>{s['risk_score']} / 100 ({html.escape(s['risk_category'])})</strong></td>
        </tr>
        """
        for s in sites
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>LUNAR ECHO Mission Report — {run_id}</title>
<style>
  body {{ font-family: Arial, sans-serif; background: #060d1b; color: #e2e8f0; margin: 28px; line-height: 1.5; }}
  h1, h2 {{ color: #22d3ee; }}
  .card {{ border: 1px solid #1e293b; background: #0b1528; padding: 16px; margin-bottom: 18px; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 10px; }}
  th, td {{ border: 1px solid #1e293b; padding: 8px 10px; text-align: left; font-size: 13px; }}
  th {{ background: #040914; color: #94a3b8; }}
  .warn {{ color: #fbbf24; }}
</style>
</head>
<body>
  <h1>LUNAR ECHO — Mission Landing Analysis Report</h1>
  <p>Run ID: <strong>{run_id}</strong> | Generated from local offline SQLite &amp; Python pipeline</p>
  <div class="card">
    <h2>A1 — Terrain Intelligence Summary</h2>
    <p>Source: {html.escape(str(a1.get('source')))} | Dimensions: {a1.get('image_dimensions_px', {}).get('width')}×{a1.get('image_dimensions_px', {}).get('height')} px</p>
    <p>YOLO Model Status: <strong class="warn">{html.escape(str(yolo.get('status')))}</strong> | Mode: {html.escape(str(a1.get('detection_mode')))}</p>
    <p>Total Hazards: <strong>{a1.get('total_hazards')}</strong> (Craters: {a1.get('crater_count')}, Boulders: {a1.get('boulder_count')}, Other: {a1.get('other_hazard_count')}) | Processing: {a1.get('processing_time_ms')} ms</p>
  </div>
  <div class="card">
    <h2>Top Ranked Landing Site Recommendations</h2>
    <table>
      <thead>
        <tr>
          <th>Site &amp; Rank</th><th>Pixel Location</th><th>Nearby Hazards</th>
          <th>Terrain Slope</th><th>Descent Suitability</th><th>Plume Exposure</th><th>Risk Score</th>
        </tr>
      </thead>
      <tbody>{site_rows}</tbody>
    </table>
  </div>
  <div class="card">
    <h2>A2–A6 Model Information, Assumptions &amp; Limitations</h2>
    <p><strong>A2 3D Source:</strong> {html.escape(str(a2.get('dem_source')))}</p>
    <p><strong>A6 Explanation ({html.escape(str(a6.get('engine')))}):</strong></p>
    <pre style="white-space:pre-wrap;font-family:inherit;">{html.escape(str(a6.get('explanation_text')))}</pre>
    <p class="warn"><strong>Prototype Disclaimer:</strong> Risk scores (0–30 LOW, 31–60 MODERATE, 61–100 HIGH) are weighted prototype indices, not validated flight probabilities. Descent and plume outputs are simplified models.</p>
  </div>
</body>
</html>"""
