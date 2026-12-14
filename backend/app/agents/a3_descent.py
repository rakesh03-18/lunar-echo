from __future__ import annotations

import math
from typing import Any, Optional

import numpy as np

from ..store import (
    ensure_analysis_run,
    get_latest_agent_output,
    list_agent_outputs,
    save_agent_output,
)
from .a2_reconstruction import sample_grid_elevation_and_slope

LUNAR_GRAVITY_MPS2 = 1.62


def run_a3_descent_simulation(
    site_id: str = "alpha",
    run_id: Optional[str] = None,
    scenario_name: str = "Nominal Approach",
    initial_altitude_m: float = 180.0,
    initial_vz_mps: float = 12.0,
    horizontal_speed_mps: float = 5.0,
    max_thrust_accel_mps2: float = 3.8,
    target_x_m: float = 0.0,
    target_z_m: float = 0.0,
    drift_x_m: float = 0.0,
    drift_z_m: float = 0.0,
    dispersion_radius_m: float = 18.0,
    max_safe_slope_deg: float = 10.0,
    max_safe_vz_mps: float = 2.5,
    save_to_evidence: bool = True,
) -> dict[str, Any]:
    site = site_id.lower()
    resolved_run = ensure_analysis_run(run_id, site)

    a2_rec = get_latest_agent_output("A2", site_id=site, run_id=resolved_run) or get_latest_agent_output("A2", site_id=site)
    a1_rec = get_latest_agent_output("A1", site_id=site, run_id=resolved_run) or get_latest_agent_output("A1", site_id=site)

    a2_out = a2_rec["output"] if a2_rec else None
    if a2_out and "elevation_grid" not in a2_out and "analysis_id" in a2_out:
        import json
        from pathlib import Path
        from ..config import REPORTS_DIR

        mesh_file = REPORTS_DIR / f"a2_mesh_{Path(str(a2_out['analysis_id'])).name}.json"
        if mesh_file.exists():
            a2_out = {**a2_out, **json.loads(mesh_file.read_text(encoding="utf-8"))}

    a1_out = a1_rec["output"] if a1_rec else None

    td_x = float(target_x_m + drift_x_m)
    td_z = float(target_z_m + drift_z_m)

    if a2_out:
        td_ground_elev, td_slope = sample_grid_elevation_and_slope(a2_out, td_x, td_z)
        metrics_blk = a2_out.get("metrics") or {}
        span_x = float(a2_out.get("span_x_m") or metrics_blk.get("span_x_m") or 160.0)
        span_z = float(a2_out.get("span_z_m") or metrics_blk.get("span_y_m") or span_x)
    else:
        td_ground_elev, td_slope = 0.0, 0.0
        span_x, span_z = 160.0, 160.0

    # Check 4 lander footpads at radius 2.2 m around touchdown center
    footpad_slopes: list[float] = []
    if a2_out:
        for ang in (0.0, math.pi / 2, math.pi, 1.5 * math.pi):
            fx = td_x + 2.2 * math.cos(ang)
            fz = td_z + 2.2 * math.sin(ang)
            _, fs = sample_grid_elevation_and_slope(a2_out, fx, fz)
            footpad_slopes.append(fs)
    effective_td_slope = max([td_slope] + footpad_slopes) if footpad_slopes else td_slope

    # Simplified 2-phase powered kinematic descent (dt = 0.25s)
    dt = 0.25
    t = 0.0
    alt_agl = max(10.0, float(initial_altitude_m))
    vz = -abs(float(initial_vz_mps))  # downward negative
    vh = max(0.0, float(horizontal_speed_mps))
    max_up_accel = max(LUNAR_GRAVITY_MPS2 + 0.1, float(max_thrust_accel_mps2))

    # Estimate horizontal starting offset along -X/-Z approach vector
    est_flight_s = max(8.0, alt_agl / max(2.0, abs(vz) * 0.55))
    x = td_x - vh * est_flight_s * 0.65
    z = td_z - vh * est_flight_s * 0.35
    vx = (td_x - x) / est_flight_s
    vz_lat = (td_z - z) / est_flight_s

    trajectory: list[dict[str, float]] = []
    max_steps = 600
    touchdown_vz = abs(vz)
    touchdown_vh = vh

    for step in range(max_steps):
        if a2_out:
            ground_y, _ = sample_grid_elevation_and_slope(a2_out, x, z)
        else:
            ground_y = 0.0

        # Guidance law: brake vertical velocity toward -1.2 m/s near surface, null horizontal velocity above 8m AGL
        target_vz = -1.2 if alt_agl < 18.0 else -min(abs(initial_vz_mps), max(1.8, math.sqrt(2.0 * (max_up_accel - LUNAR_GRAVITY_MPS2) * 0.55 * alt_agl)))
        desired_accel_y = LUNAR_GRAVITY_MPS2 + (target_vz - vz) * 1.35
        cmd_thrust_y = max(0.0, min(max_up_accel, desired_accel_y))
        net_ay = cmd_thrust_y - LUNAR_GRAVITY_MPS2

        # Lateral guidance nulls drift before 10m AGL
        if alt_agl > 8.0 and (abs(td_x - x) > 0.1 or abs(td_z - z) > 0.1):
            rem_t = max(1.0, alt_agl / max(1.5, abs(vz)))
            vx = (td_x - x) / rem_t
            vz_lat = (td_z - z) / rem_t
        else:
            vx *= 0.85
            vz_lat *= 0.85

        trajectory.append({
            "t_s": round(t, 2),
            "x_m": round(x, 2),
            "y_world_m": round(td_ground_elev + alt_agl, 2),
            "z_m": round(z, 2),
            "altitude_agl_m": round(alt_agl, 2),
            "vz_mps": round(vz, 2),
            "vh_mps": round(math.hypot(vx, vz_lat), 2),
            "thrust_accel_mps2": round(cmd_thrust_y, 2),
        })

        vz_next = vz + net_ay * dt
        alt_next = alt_agl + 0.5 * (vz + vz_next) * dt
        x += vx * dt
        z += vz_lat * dt
        t += dt

        if alt_next <= 0.0 or step == max_steps - 1:
            touchdown_vz = abs(vz_next)
            touchdown_vh = math.hypot(vx, vz_lat)
            trajectory.append({
                "t_s": round(t, 2),
                "x_m": round(td_x, 2),
                "y_world_m": round(td_ground_elev, 2),
                "z_m": round(td_z, 2),
                "altitude_agl_m": 0.0,
                "vz_mps": round(-touchdown_vz, 2),
                "vh_mps": round(touchdown_vh, 2),
                "thrust_accel_mps2": round(cmd_thrust_y, 2),
            })
            break

        vz = vz_next
        alt_agl = alt_next

    # Evaluate footprint overlap with A1 hazards and A2 steep terrain
    overlapping_hazards: list[dict[str, Any]] = []
    hazards_source: list[dict[str, Any]] = []
    if a2_out and a2_out.get("projected_hazards"):
        hazards_source = a2_out["projected_hazards"]
    elif a2_out and (a2_out.get("a1_integration") or {}).get("a1_georeferenced"):
        for hz in (a2_out.get("a1_integration") or {}).get("projected_hazards", []):
            nx = float(hz.get("norm_x", 0.5))
            ny = float(hz.get("norm_y", 0.5))
            hazards_source.append({
                "id": hz["id"],
                "kind": hz.get("kind", "crater"),
                "x_m": round((nx - 0.5) * span_x, 2),
                "z_m": round((ny - 0.5) * span_z, 2),
                "diameter_m": hz.get("diameter_m", 4.0),
                "confidence": hz.get("confidence"),
            })
    elif a1_out:
        for item in a1_out.get("craters", []) + a1_out.get("boulders", []):
            nx, ny = item["normalized_center"]
            hazards_source.append({
                "id": item["id"],
                "kind": item["kind"],
                "x_m": round((nx - 0.5) * span_x, 2),
                "z_m": round((ny - 0.5) * span_z, 2),
                "diameter_m": item["diameter_m"],
                "confidence": item["confidence"],
            })

    for hz in hazards_source:
        dist = math.hypot(float(hz["x_m"]) - td_x, float(hz["z_m"]) - td_z)
        hz_r = float(hz.get("diameter_m", 1.0)) * 0.5
        if dist <= dispersion_radius_m + hz_r:
            overlapping_hazards.append({
                "id": hz["id"],
                "kind": hz["kind"],
                "distance_m": round(dist, 2),
                "diameter_m": hz.get("diameter_m", 1.0),
                "x_m": hz["x_m"],
                "z_m": hz["z_m"],
            })

    steep_footprint_pct = 0.0
    footprint_max_slope = effective_td_slope
    if a2_out and a2_out.get("slope_grid_deg") is not None:
        raw_slope = a2_out["slope_grid_deg"]
        slope_grid = np.array(
            [[0.0 if v is None else float(v) for v in row] for row in raw_slope],
            dtype=np.float32,
        )
        rows_s, cols_s = slope_grid.shape
        xs = np.linspace(-span_x / 2.0, span_x / 2.0, cols_s)
        zs = np.linspace(-span_z / 2.0, span_z / 2.0, rows_s)
        gx, gz = np.meshgrid(xs, zs)
        fp_mask = ((gx - td_x) ** 2 + (gz - td_z) ** 2) <= (dispersion_radius_m ** 2)
        if np.any(fp_mask):
            fp_slopes = slope_grid[fp_mask]
            steep_footprint_pct = round(float(np.mean(fp_slopes > max_safe_slope_deg) * 100.0), 2)
            footprint_max_slope = round(float(np.max(fp_slopes)), 2)

    # Evaluate deterministic success / marginal / failure flags
    failure_reasons: list[str] = []
    warning_reasons: list[str] = []

    if effective_td_slope > max_safe_slope_deg * 1.35:
        failure_reasons.append(
            f"Touchdown local slope ({effective_td_slope:.1f} deg) exceeds critical stability limit ({max_safe_slope_deg * 1.35:.1f} deg)."
        )
    elif effective_td_slope > max_safe_slope_deg:
        warning_reasons.append(
            f"Touchdown local slope ({effective_td_slope:.1f} deg) exceeds nominal target ({max_safe_slope_deg:.1f} deg)."
        )

    if touchdown_vz > max_safe_vz_mps * 1.5:
        failure_reasons.append(
            f"Hard touchdown vertical velocity ({touchdown_vz:.2f} m/s) exceeds structural limit ({max_safe_vz_mps * 1.5:.2f} m/s)."
        )
    elif touchdown_vz > max_safe_vz_mps:
        warning_reasons.append(
            f"Touchdown vertical velocity ({touchdown_vz:.2f} m/s) exceeds nominal envelope ({max_safe_vz_mps:.2f} m/s)."
        )

    major_overlaps = [h for h in overlapping_hazards if h["kind"] == "crater" or float(h.get("diameter_m", 0)) >= 5.0]
    if len(overlapping_hazards) >= 6 or len(major_overlaps) >= 2:
        failure_reasons.append(
            f"Dispersion footprint ({dispersion_radius_m:.0f}m) overlaps {len(overlapping_hazards)} surface hazards ({len(major_overlaps)} major)."
        )
    elif len(overlapping_hazards) > 0:
        warning_reasons.append(
            f"Dispersion footprint overlaps {len(overlapping_hazards)} minor hazard(s)."
        )

    if steep_footprint_pct >= 30.0:
        failure_reasons.append(
            f"Target ({td_x:.1f}m, {td_z:.1f}m) places {steep_footprint_pct:.1f}% of the {dispersion_radius_m:.0f}m footprint above {max_safe_slope_deg:.0f} deg slope (max {footprint_max_slope:.1f} deg). Aim at a flatter DEM zone."
        )
    elif steep_footprint_pct >= 10.0:
        warning_reasons.append(
            f"{steep_footprint_pct:.1f}% of dispersion footprint exceeds {max_safe_slope_deg:.0f} deg slope."
        )

    # Identify real flattest clear zone in the active A2 slope grid (never invents synthetic DEM values)
    suggested_flat_target: Optional[dict[str, Any]] = None
    if a2_out and a2_out.get("slope_grid_deg") is not None:
        raw_slope = a2_out["slope_grid_deg"]
        slope_grid = np.array(
            [[0.0 if v is None else float(v) for v in row] for row in raw_slope],
            dtype=np.float32,
        )
        rows_s, cols_s = slope_grid.shape
        xs = np.linspace(-span_x / 2.0, span_x / 2.0, cols_s)
        zs = np.linspace(-span_z / 2.0, span_z / 2.0, rows_s)
        gx, gz = np.meshgrid(xs, zs)
        best_cand: Optional[tuple[tuple[float, float, float], dict[str, Any]]] = None
        step_rc = max(2, rows_s // 24)
        margin_rc = max(2, rows_s // 10)
        for r_i in range(margin_rc, max(margin_rc + 1, rows_s - margin_rc), step_rc):
            for c_i in range(margin_rc, max(margin_rc + 1, cols_s - margin_rc), step_rc):
                cx_m = float(xs[c_i])
                cz_m = float(zs[r_i])
                fp_m = ((gx - cx_m) ** 2 + (gz - cz_m) ** 2) <= (dispersion_radius_m ** 2)
                if not np.any(fp_m):
                    continue
                fp_s = slope_grid[fp_m]
                pct_gt = float(np.mean(fp_s > max_safe_slope_deg) * 100.0)
                c_slope = float(slope_grid[r_i, c_i])
                fp_mean = float(np.mean(fp_s))
                fp_max = float(np.max(fp_s))
                score = (round(pct_gt, 2), round(c_slope, 2), round(fp_max, 2))
                if best_cand is None or score < best_cand[0]:
                    best_cand = (
                        score,
                        {
                            "x_m": round(cx_m, 2),
                            "z_m": round(cz_m, 2),
                            "local_slope_deg": round(c_slope, 2),
                            "footprint_mean_slope_deg": round(fp_mean, 2),
                            "footprint_max_slope_deg": round(fp_max, 2),
                            "steep_footprint_pct": round(pct_gt, 2),
                        },
                    )
        if best_cand is not None:
            suggested_flat_target = best_cand[1]

    if failure_reasons:
        outcome = "FAILURE"
    elif warning_reasons:
        outcome = "MARGINAL"
    else:
        outcome = "SUCCESS"

    # Downsample trajectory for light JSON payload while preserving first & last
    if len(trajectory) > 48:
        indices = sorted(set([0, len(trajectory) - 1] + list(range(0, len(trajectory), max(1, len(trajectory) // 44)))))
        trajectory_compact = [trajectory[i] for i in indices]
    else:
        trajectory_compact = trajectory

    confidence = 0.72 if (a2_out and a1_out) else (0.52 if (a2_out or a1_out) else 0.32)
    assumptions = [
        "PROTOTYPE KINEMATIC MODEL: 1-DOF vertical + simplified proportional lateral guidance under 1.62 m/s^2 lunar gravity; NOT flight-validated 6-DOF GNC.",
        f"Touchdown stability threshold set to {max_safe_slope_deg:.1f} deg slope and {max_safe_vz_mps:.1f} m/s vertical velocity.",
        f"Circular dispersion footprint radius assumed at +/-{dispersion_radius_m:.1f} m.",
    ]
    if not a2_out:
        assumptions.append("A2 DEM was not available; assumed flat 0 m reference ground plane (run A2 for real elevation checks).")
    if not a1_out:
        assumptions.append("A1 hazard detections were not available; crater/boulder overlap count is incomplete.")

    output_payload: dict[str, Any] = {
        "run_id": resolved_run,
        "site_id": site,
        "scenario_name": scenario_name,
        "prototype_notice": "SIMPLIFIED PROTOTYPE KINEMATIC SIMULATION — NOT FLIGHT-VALIDATED SPACECRAFT DYNAMICS",
        "linked_a1_run_id": a1_rec["run_id"] if a1_rec else None,
        "linked_a2_run_id": a2_rec["run_id"] if a2_rec else None,
        "config": {
            "initial_altitude_m": initial_altitude_m,
            "initial_vz_mps": initial_vz_mps,
            "horizontal_speed_mps": horizontal_speed_mps,
            "max_thrust_accel_mps2": max_thrust_accel_mps2,
            "target_x_m": target_x_m,
            "target_z_m": target_z_m,
            "drift_x_m": drift_x_m,
            "drift_z_m": drift_z_m,
            "dispersion_radius_m": dispersion_radius_m,
            "max_safe_slope_deg": max_safe_slope_deg,
            "max_safe_vz_mps": max_safe_vz_mps,
        },
        "outcome": outcome,
        "failure_reasons": failure_reasons,
        "warning_reasons": warning_reasons,
        "touchdown": {
            "x_m": round(td_x, 2),
            "z_m": round(td_z, 2),
            "elevation_m": round(td_ground_elev, 2),
            "local_slope_deg": round(effective_td_slope, 2),
            "vertical_speed_mps": round(touchdown_vz, 2),
            "horizontal_speed_mps": round(touchdown_vh, 2),
            "flight_duration_s": round(t, 2),
        },
        "footprint_analysis": {
            "dispersion_radius_m": dispersion_radius_m,
            "overlapping_hazard_count": len(overlapping_hazards),
            "overlapping_hazards": overlapping_hazards,
            "steep_footprint_pct": steep_footprint_pct,
            "footprint_max_slope_deg": round(footprint_max_slope, 2),
        },
        "suggested_flat_target": suggested_flat_target,
        "trajectory": trajectory_compact,
    }

    finding = (
        f"A3 Scenario '{scenario_name}' on Site {site.upper()}: {outcome} — touchdown at ({td_x:.1f}m, {td_z:.1f}m), "
        f"slope {effective_td_slope:.1f} deg, Vz={touchdown_vz:.2f} m/s, {len(overlapping_hazards)} hazard(s) in {dispersion_radius_m:.0f}m footprint."
    )

    saved = save_agent_output(
        run_id=resolved_run,
        site_id=site,
        agent_code="A3",
        status="COMPLETED",
        model_info="Simplified Lunar Kinematic Descent Prototype (g=1.62 m/s^2)",
        confidence=confidence,
        assumptions=assumptions,
        inputs=output_payload["config"],
        output=output_payload,
        evidence_finding=finding if save_to_evidence else None,
        evidence_source=f"A3 Descent Prototype ({scenario_name})",
        evidence_confidence_label=f"{outcome} (conf={confidence:.2f})",
    )
    output_payload["output_id"] = saved["id"]
    output_payload["status"] = "COMPLETED"
    output_payload["confidence"] = confidence
    output_payload["model_info"] = saved["model_info"]
    output_payload["assumptions"] = assumptions
    output_payload["created_at"] = saved["created_at"]
    return output_payload


def list_a3_scenarios(site_id: Optional[str] = None, run_id: Optional[str] = None, limit: int = 12) -> list[dict[str, Any]]:
    records = list_agent_outputs("A3", site_id=site_id, run_id=run_id, limit=limit)
    return [r["output"] for r in records]
