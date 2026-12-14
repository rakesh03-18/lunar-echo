from __future__ import annotations

import math
from typing import Any, Optional

import cv2
import numpy as np

from ..store import (
    ensure_analysis_run,
    get_latest_agent_output,
    save_agent_output,
)

DEFAULT_RISK_WEIGHTS: dict[str, float] = {
    "crater_hazard": 0.22,
    "boulder_hazard": 0.20,
    "terrain_slope": 0.22,
    "descent_footprint": 0.18,
    "plume_exposure": 0.10,
    "uncertainty_missing_data": 0.08,
}


def _normalize_weights(custom: Optional[dict[str, float]]) -> dict[str, float]:
    w = dict(DEFAULT_RISK_WEIGHTS)
    if custom:
        for k in w:
            if k in custom and custom[k] is not None:
                w[k] = max(0.0, float(custom[k]))
    total = sum(w.values())
    if total <= 1e-6:
        return dict(DEFAULT_RISK_WEIGHTS)
    return {k: round(v / total, 4) for k, v in w.items()}


def _build_risk_heatmap(
    a1_out: Optional[dict[str, Any]],
    a2_out: Optional[dict[str, Any]],
    a3_out: Optional[dict[str, Any]],
    a4_out: Optional[dict[str, Any]],
    dim: int = 24,
) -> dict[str, Any]:
    grid = np.zeros((dim, dim), dtype=np.float32)
    a2_met = (a2_out or {}).get("metrics") or {}
    span_x = float((a2_out or {}).get("span_x_m") or a2_met.get("span_x_m") or 160.0)
    span_z = float((a2_out or {}).get("span_z_m") or a2_met.get("span_y_m") or span_x)

    if a2_out and "slope_grid_deg" not in a2_out and "analysis_id" in a2_out:
        import json
        from pathlib import Path
        from ..config import REPORTS_DIR

        mesh_file = REPORTS_DIR / f"a2_mesh_{Path(str(a2_out['analysis_id'])).name}.json"
        if mesh_file.exists():
            a2_out = {**a2_out, **json.loads(mesh_file.read_text(encoding="utf-8"))}

    # 1. Terrain slope layer from A2
    if a2_out and a2_out.get("slope_grid_deg") is not None:
        raw_slope = a2_out["slope_grid_deg"]
        mean_s = float(a2_met.get("mean_slope_deg") or (a2_out.get("stats") or {}).get("mean_slope_deg") or 0.0)
        slope = np.array([[mean_s if v is None else float(v) for v in row] for row in raw_slope], dtype=np.float32)
        slope_rs = cv2.resize(slope, (dim, dim), interpolation=cv2.INTER_AREA)
        grid += np.clip(slope_rs * 3.8, 0.0, 65.0)
    else:
        grid += 20.0  # baseline unknown slope offset

    xs = np.linspace(-span_x / 2.0, span_x / 2.0, dim)
    zs = np.linspace(-span_z / 2.0, span_z / 2.0, dim)
    gx, gz = np.meshgrid(xs, zs)

    # 2. A1 craters & boulders spatial kernel
    if a1_out:
        for c in a1_out.get("craters", []):
            nx, ny = c["normalized_center"]
            cx = (nx - 0.5) * span_x
            cz = (ny - 0.5) * span_z
            r_eff = max(4.0, float(c.get("diameter_m", 6.0)) * 0.55)
            d2 = (gx - cx) ** 2 + (gz - cz) ** 2
            grid += 36.0 * np.exp(-d2 / (2.0 * (r_eff ** 2)))
        for b in a1_out.get("boulders", []):
            nx, ny = b["normalized_center"]
            bx = (nx - 0.5) * span_x
            bz = (ny - 0.5) * span_z
            d2 = (gx - bx) ** 2 + (gz - bz) ** 2
            grid += 24.0 * np.exp(-d2 / (2.0 * (3.5 ** 2)))

    # 3. A3 touchdown footprint ring highlight
    if a3_out and a3_out.get("touchdown"):
        td_x = float(a3_out["touchdown"]["x_m"])
        td_z = float(a3_out["touchdown"]["z_m"])
        fp_r = float(a3_out.get("footprint_analysis", {}).get("dispersion_radius_m", 18.0))
        dist_td = np.sqrt((gx - td_x) ** 2 + (gz - td_z) ** 2)
        if a3_out.get("outcome") == "FAILURE":
            grid += np.where(dist_td <= fp_r, 22.0, 0.0)
        elif a3_out.get("outcome") == "MARGINAL":
            grid += np.where(dist_td <= fp_r, 12.0, 0.0)

    # 4. A4 plume high-ejecta zone contribution
    if a4_out and a4_out.get("config"):
        px = float(a4_out["config"]["touchdown_x_m"])
        pz = float(a4_out["config"]["touchdown_z_m"])
        high_r = float(a4_out.get("zones_m", {}).get("high_ejecta_radius_m", 14.0))
        dist_p = np.sqrt((gx - px) ** 2 + (gz - pz) ** 2)
        grid += 16.0 * np.exp(-((dist_p / max(4.0, high_r)) ** 2))

    grid = np.clip(grid, 0.0, 100.0)
    return {
        "dim": dim,
        "span_x_m": round(span_x, 2),
        "span_z_m": round(span_z, 2),
        "values": np.round(grid, 1).tolist(),
        "max_cell_risk": round(float(np.max(grid)), 1),
        "mean_cell_risk": round(float(np.mean(grid)), 1),
    }


def run_a5_risk_assessment(
    site_id: str = "alpha",
    run_id: Optional[str] = None,
    weights: Optional[dict[str, float]] = None,
    save_to_evidence: bool = True,
) -> dict[str, Any]:
    site = site_id.lower()
    resolved_run = ensure_analysis_run(run_id, site)
    norm_weights = _normalize_weights(weights)

    a1_rec = get_latest_agent_output("A1", site_id=site, run_id=resolved_run) or get_latest_agent_output("A1", site_id=site)
    a2_rec = get_latest_agent_output("A2", site_id=site, run_id=resolved_run) or get_latest_agent_output("A2", site_id=site)
    a3_rec = get_latest_agent_output("A3", site_id=site, run_id=resolved_run) or get_latest_agent_output("A3", site_id=site)
    a4_rec = get_latest_agent_output("A4", site_id=site, run_id=resolved_run) or get_latest_agent_output("A4", site_id=site)

    a1_out = a1_rec["output"] if a1_rec else None
    a2_out = a2_rec["output"] if a2_rec else None
    a3_out = a3_rec["output"] if a3_rec else None
    a4_out = a4_rec["output"] if a4_rec else None

    missing_agents: list[str] = []
    uncertainty_flags: list[str] = []

    # 1. Crater hazards
    if a1_out:
        crater_cnt = int(a1_out.get("crater_count", 0))
        hazard_pct = float(a1_out.get("segmentation_stats", {}).get("hazard_footprint_pct", 0.0))
        crater_score = min(100.0, crater_cnt * 6.5 + hazard_pct * 1.4)
        crater_raw = f"{crater_cnt} detected craters ({hazard_pct:.1f}% hazard footprint)"
        crater_explain = f"Score derived from {crater_cnt} A1 crater detections and {hazard_pct:.1f}% segmented hazard area."
    else:
        missing_agents.append("A1")
        crater_score = 62.0
        crater_raw = "MISSING A1 DATA"
        crater_explain = "A1 Terrain Intelligence has not been run for this site; conservative 62/100 penalty applied."

    # 2. Boulder & roughness hazards
    if a1_out:
        boulder_cnt = int(a1_out.get("boulder_count", 0))
        rough_pct = float(a1_out.get("segmentation_stats", {}).get("high_roughness_pct", 0.0))
        boulder_score = min(100.0, boulder_cnt * 3.8 + rough_pct * 1.35)
        boulder_raw = f"{boulder_cnt} boulders, {rough_pct:.1f}% rough surface"
        boulder_explain = f"Score derived from {boulder_cnt} A1 boulder detections and {rough_pct:.1f}% high-roughness terrain."
        if not a1_out.get("yolo_pipeline", {}).get("model_available"):
            uncertainty_flags.append("A1 lunar YOLO weights pending (OpenCV heuristic detections used).")
    else:
        boulder_score = 62.0
        boulder_raw = "MISSING A1 DATA"
        boulder_explain = "A1 Terrain Intelligence missing; conservative 62/100 boulder penalty applied."

    # 3. Terrain slope & relief (A2)
    if a2_out:
        stats = a2_out.get("stats") or a2_out.get("metrics") or {}
        if stats.get("calculable", True) and stats.get("mean_slope_deg") is not None:
            p95_slope = float(stats.get("p95_slope_deg") or stats.get("mean_slope_deg") or 0.0)
            mean_slope = float(stats.get("mean_slope_deg") or 0.0)
            pct_gt10 = float(stats.get("pct_slope_gt_10deg") or 0.0)
            slope_score = min(100.0, p95_slope * 3.9 + pct_gt10 * 0.9)
            slope_raw = f"mean {mean_slope:.1f} deg / p95 {p95_slope:.1f} deg ({pct_gt10:.1f}% > 10 deg)"
            slope_explain = f"Score computed from A2 95th-percentile slope ({p95_slope:.1f} deg) and steep area ratio ({pct_gt10:.1f}% > 10 deg)."
        else:
            slope_score = 55.0
            slope_raw = "SLOPE UNAVAILABLE (SCALE UNKNOWN)"
            slope_explain = "A2 DEM lacks horizontal pixel scale in meters; conservative 55/100 slope uncertainty applied."
            uncertainty_flags.append("A2 DEM lacks horizontal resolution; slope angle unavailable.")
        if a2_out.get("is_sample_dem"):
            uncertainty_flags.append("A2 used synthetic Sample Site DEM rather than orbital LOLA/LROC DTM.")
    else:
        missing_agents.append("A2")
        slope_score = 65.0
        slope_raw = "MISSING A2 DEM"
        slope_explain = "A2 3D Reconstruction DEM missing; conservative 65/100 slope penalty applied."

    # 4. Descent & footprint overlap (A3)
    if a3_out:
        outcome = str(a3_out.get("outcome", "MARGINAL"))
        fp = a3_out.get("footprint_analysis", {})
        td = a3_out.get("touchdown", {})
        ov_cnt = int(fp.get("overlapping_hazard_count", 0))
        steep_fp = float(fp.get("steep_footprint_pct", 0.0))
        td_slope = float(td.get("local_slope_deg", 0.0))
        base_out = 10.0 if outcome == "SUCCESS" else (46.0 if outcome == "MARGINAL" else 84.0)
        descent_score = min(100.0, base_out + ov_cnt * 6.5 + steep_fp * 0.5 + max(0.0, td_slope - 8.0) * 2.0)
        descent_raw = f"{outcome}, {ov_cnt} hazards in footprint, TD slope {td_slope:.1f} deg"
        descent_explain = f"Score derived from A3 outcome ({outcome}), {ov_cnt} footprint-overlapping hazards, and {steep_fp:.1f}% steep footprint area."
        uncertainty_flags.append("A3 uses simplified prototype kinematic descent (not flight 6-DOF GNC).")
    else:
        missing_agents.append("A3")
        descent_score = 60.0
        descent_raw = "MISSING A3 SIMULATION"
        descent_explain = "A3 Descent Simulation missing; conservative 60/100 penalty applied."

    # 5. Plume & ejecta exposure (A4)
    if a4_out:
        tier = str(a4_out.get("overall_plume_tier", "MODERATE"))
        exposures = a4_out.get("asset_exposures", [])
        high_cnt = sum(1 for e in exposures if e.get("exposure_tier") == "HIGH")
        mod_cnt = sum(1 for e in exposures if e.get("exposure_tier") == "MODERATE")
        base_plume = 16.0 if tier == "LOW" else (48.0 if tier == "MODERATE" else 78.0)
        plume_score = min(100.0, base_plume + high_cnt * 10.0 + mod_cnt * 5.0)
        plume_raw = f"{tier} tier ({high_cnt} high / {mod_cnt} mod asset exposures)"
        plume_explain = f"Score derived from A4 exposure tier ({tier}) and {high_cnt} high / {mod_cnt} moderate exposed assets."
        uncertainty_flags.append("A4 uses analytical plume approximation (not rarefied-gas CFD).")
    else:
        missing_agents.append("A4")
        plume_score = 52.0
        plume_raw = "MISSING A4 PLUME"
        plume_explain = "A4 Plume Intelligence missing; conservative 52/100 penalty applied."

    # 6. Uncertainty & missing-data score
    shadow_pct = float(a1_out.get("segmentation_stats", {}).get("deep_shadow_pct", 0.0)) if a1_out else 25.0
    yolo_penalty = 14.0 if (not a1_out or not a1_out.get("yolo_pipeline", {}).get("model_available")) else 0.0
    dem_penalty = 10.0 if (not a2_out or a2_out.get("is_sample_dem")) else 0.0
    uncertainty_score = min(100.0, len(missing_agents) * 18.0 + shadow_pct * 0.85 + yolo_penalty + dem_penalty)
    uncertainty_raw = f"{len(missing_agents)} missing agent(s), {shadow_pct:.1f}% shadow"
    uncertainty_explain = (
        f"Score tracks {len(missing_agents)} missing upstream stage(s), {shadow_pct:.1f}% optical shadow occlusion, "
        f"YOLO validation status, and DEM fidelity."
    )
    if shadow_pct >= 12.0:
        uncertainty_flags.append(f"Deep optical shadow covers {shadow_pct:.1f}% of A1 imagery.")

    contributions = [
        {
            "factor": "crater_hazard",
            "label": "Crater Hazards (A1)",
            "source_agent": "A1",
            "raw_metric": crater_raw,
            "score_0_to_100": round(crater_score, 2),
            "weight": norm_weights["crater_hazard"],
            "weighted_contribution": round(crater_score * norm_weights["crater_hazard"], 2),
            "explanation": crater_explain,
        },
        {
            "factor": "boulder_hazard",
            "label": "Boulder & Roughness (A1)",
            "source_agent": "A1",
            "raw_metric": boulder_raw,
            "score_0_to_100": round(boulder_score, 2),
            "weight": norm_weights["boulder_hazard"],
            "weighted_contribution": round(boulder_score * norm_weights["boulder_hazard"], 2),
            "explanation": boulder_explain,
        },
        {
            "factor": "terrain_slope",
            "label": "Terrain Slope & Relief (A2)",
            "source_agent": "A2",
            "raw_metric": slope_raw,
            "score_0_to_100": round(slope_score, 2),
            "weight": norm_weights["terrain_slope"],
            "weighted_contribution": round(slope_score * norm_weights["terrain_slope"], 2),
            "explanation": slope_explain,
        },
        {
            "factor": "descent_footprint",
            "label": "Descent & Footprint Overlap (A3)",
            "source_agent": "A3",
            "raw_metric": descent_raw,
            "score_0_to_100": round(descent_score, 2),
            "weight": norm_weights["descent_footprint"],
            "weighted_contribution": round(descent_score * norm_weights["descent_footprint"], 2),
            "explanation": descent_explain,
        },
        {
            "factor": "plume_exposure",
            "label": "Plume & Dust Exposure (A4)",
            "source_agent": "A4",
            "raw_metric": plume_raw,
            "score_0_to_100": round(plume_score, 2),
            "weight": norm_weights["plume_exposure"],
            "weighted_contribution": round(plume_score * norm_weights["plume_exposure"], 2),
            "explanation": plume_explain,
        },
        {
            "factor": "uncertainty_missing_data",
            "label": "Uncertainty & Missing Data",
            "source_agent": "A1-A4",
            "raw_metric": uncertainty_raw,
            "score_0_to_100": round(uncertainty_score, 2),
            "weight": norm_weights["uncertainty_missing_data"],
            "weighted_contribution": round(uncertainty_score * norm_weights["uncertainty_missing_data"], 2),
            "explanation": uncertainty_explain,
        },
    ]

    composite_score = round(sum(c["weighted_contribution"] for c in contributions), 2)

    if len(missing_agents) >= 2:
        hazard_category = "INSUFFICIENT_DATA"
    elif (a3_out and a3_out.get("outcome") == "FAILURE") or composite_score >= 72.0:
        hazard_category = "HIGH_RISK"
    elif composite_score >= 42.0 or (a3_out and a3_out.get("outcome") == "MARGINAL"):
        hazard_category = "MODERATE_RISK"
    else:
        hazard_category = "LOW_RISK"

    # Confidence reflects upstream data completeness & upstream agent confidences
    upstream_confs = [
        float(rec["confidence"]) for rec in (a1_rec, a2_rec, a3_rec, a4_rec) if rec is not None
    ]
    completeness = (4 - len(missing_agents)) / 4.0
    mean_up_conf = sum(upstream_confs) / len(upstream_confs) if upstream_confs else 0.25
    confidence = round(max(0.15, min(0.95, completeness * 0.55 + mean_up_conf * 0.45)), 3)

    heatmap = _build_risk_heatmap(a1_out, a2_out, a3_out, a4_out, dim=24)

    assumptions = [
        "Every sub-score [0-100] is deterministically computed from upstream A1-A4 outputs (no random or hardcoded site scores).",
        "Missing upstream agent outputs receive explicit conservative penalty scores (52-65/100) rather than zero risk.",
        f"Composite weights: {norm_weights}.",
    ]

    output_payload: dict[str, Any] = {
        "run_id": resolved_run,
        "site_id": site,
        "composite_risk_score": composite_score,
        "hazard_category": hazard_category,
        "confidence": confidence,
        "missing_agents": missing_agents,
        "uncertainty_flags": uncertainty_flags,
        "weights": norm_weights,
        "contributions": contributions,
        "heatmap": heatmap,
        "upstream_links": {
            "A1": {"run_id": a1_rec["run_id"], "status": a1_rec["status"]} if a1_rec else None,
            "A2": {"run_id": a2_rec["run_id"], "status": a2_rec["status"]} if a2_rec else None,
            "A3": {"run_id": a3_rec["run_id"], "status": a3_rec["status"]} if a3_rec else None,
            "A4": {"run_id": a4_rec["run_id"], "status": a4_rec["status"]} if a4_rec else None,
        },
        "limitations": [
            "Risk scores are advisory decision-support indices bounded by A1-A4 model fidelity and data coverage.",
        ],
    }

    finding = (
        f"A5 Risk Fusion for Site {site.upper()}: composite={composite_score:.1f}/100 ({hazard_category}), "
        f"confidence={confidence:.2f}, missing_agents={missing_agents or 'None'}."
    )

    saved = save_agent_output(
        run_id=resolved_run,
        site_id=site,
        agent_code="A5",
        status="PARTIAL" if missing_agents else "COMPLETED",
        model_info="Deterministic Multi-Factor Weighted Risk Fusion",
        confidence=confidence,
        assumptions=assumptions,
        inputs={"weights": norm_weights, "missing_agents": missing_agents},
        output=output_payload,
        evidence_finding=finding if save_to_evidence else None,
        evidence_source="A5 Risk Assessment Fusion",
        evidence_confidence_label=f"{hazard_category} (conf={confidence:.2f})",
    )
    output_payload["output_id"] = saved["id"]
    output_payload["status"] = saved["status"]
    output_payload["model_info"] = saved["model_info"]
    output_payload["assumptions"] = assumptions
    output_payload["created_at"] = saved["created_at"]
    return output_payload


def get_site_comparison_summary() -> list[dict[str, Any]]:
    """Return latest stored A5 risk profile across alpha, beta, gamma (honestly flagging unanalyzed sites)."""
    summaries: list[dict[str, Any]] = []
    for site in ("alpha", "beta", "gamma"):
        a5_rec = get_latest_agent_output("A5", site_id=site)
        if a5_rec:
            out = a5_rec["output"]
            summaries.append({
                "site_id": site,
                "has_assessment": True,
                "run_id": a5_rec["run_id"],
                "composite_risk_score": out["composite_risk_score"],
                "hazard_category": out["hazard_category"],
                "confidence": out["confidence"],
                "missing_agents": out["missing_agents"],
                "contributions": out["contributions"],
                "updated_at": a5_rec["created_at"],
            })
        else:
            summaries.append({
                "site_id": site,
                "has_assessment": False,
                "run_id": None,
                "composite_risk_score": None,
                "hazard_category": "NOT_ASSESSED",
                "confidence": 0.0,
                "missing_agents": ["A1", "A2", "A3", "A4", "A5"],
                "contributions": [],
                "updated_at": None,
            })
    return summaries
