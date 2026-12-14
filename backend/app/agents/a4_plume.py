from __future__ import annotations

import math
from typing import Any, Optional

from ..store import (
    ensure_analysis_run,
    get_latest_agent_output,
    list_agent_outputs,
    save_agent_output,
)
from .a2_reconstruction import sample_grid_elevation_and_slope

DEFAULT_ASSETS = [
    {"name": "Optical Relay Beacon", "x_m": 16.0, "z_m": -8.0, "sensitivity": "HIGH"},
    {"name": "Surface Mobility Rover", "x_m": -24.0, "z_m": 14.0, "sensitivity": "MODERATE"},
    {"name": "Solar Power Array", "x_m": 34.0, "z_m": 22.0, "sensitivity": "HIGH"},
]

REGOLITH_FACTORS: dict[str, dict[str, Any]] = {
    "loose_south_pole_regolith": {
        "label": "Loose South Pole Regolith (High Fine Fraction)",
        "erosion_multiplier": 1.25,
        "cone_half_angle_deg": 18.0,
    },
    "compact_highland": {
        "label": "Compact Highland Regolith",
        "erosion_multiplier": 0.85,
        "cone_half_angle_deg": 14.0,
    },
    "crater_rim_fine": {
        "label": "Crater Rim Fine Ejecta Mantle",
        "erosion_multiplier": 1.4,
        "cone_half_angle_deg": 21.0,
    },
}


def run_a4_plume_analysis(
    site_id: str = "alpha",
    run_id: Optional[str] = None,
    scenario_name: str = "Nominal Terminal Hover",
    thrust_n: float = 3000.0,
    hover_altitude_m: float = 3.5,
    nozzle_diameter_m: float = 0.45,
    touchdown_x_m: Optional[float] = None,
    touchdown_z_m: Optional[float] = None,
    regolith_type: str = "loose_south_pole_regolith",
    assets: Optional[list[dict[str, Any]]] = None,
    save_to_evidence: bool = True,
) -> dict[str, Any]:
    site = site_id.lower()
    resolved_run = ensure_analysis_run(run_id, site)

    a3_rec = get_latest_agent_output("A3", site_id=site, run_id=resolved_run) or get_latest_agent_output("A3", site_id=site)
    a2_rec = get_latest_agent_output("A2", site_id=site, run_id=resolved_run) or get_latest_agent_output("A2", site_id=site)

    if touchdown_x_m is None or touchdown_z_m is None:
        if a3_rec and a3_rec["output"].get("touchdown"):
            td = a3_rec["output"]["touchdown"]
            td_x = float(td["x_m"])
            td_z = float(td["z_m"])
        else:
            td_x = 0.0
            td_z = 0.0
    else:
        td_x = float(touchdown_x_m)
        td_z = float(touchdown_z_m)

    if a2_rec:
        _, local_slope_deg = sample_grid_elevation_and_slope(a2_rec["output"], td_x, td_z)
    else:
        local_slope_deg = 0.0

    reg_cfg = REGOLITH_FACTORS.get(regolith_type, REGOLITH_FACTORS["loose_south_pole_regolith"])
    erosion_mult = float(reg_cfg["erosion_multiplier"])
    half_angle_rad = math.radians(float(reg_cfg["cone_half_angle_deg"]))

    # Simplified analytical Roberts-inspired radial impingement scaling
    h_eff = max(0.8, float(hover_altitude_m))
    thrust = max(250.0, float(thrust_n))
    nozzle_d = max(0.15, float(nozzle_diameter_m))

    # Core impingement Gaussian scale r0 (m)
    r0 = max(nozzle_d * 1.2, h_eff * math.tan(half_angle_rad) + nozzle_d * 0.6)
    peak_impingement_pa = thrust / (math.pi * (r0 ** 2))

    # Analytical radii scaled by thrust-to-altitude ratio & regolith erodibility + slope amplification
    slope_amp = 1.0 + min(0.65, local_slope_deg * 0.028)
    thrust_scale = math.sqrt(thrust / 2500.0) * (3.5 / max(1.2, h_eff)) ** 0.35

    scour_radius_m = round(r0 * 1.9 * thrust_scale * erosion_mult, 2)
    high_ejecta_radius_m = round(max(scour_radius_m + 3.0, 12.0 * thrust_scale * erosion_mult * slope_amp), 2)
    moderate_dust_radius_m = round(high_ejecta_radius_m * 2.15, 2)
    outer_dispersion_radius_m = round(high_ejecta_radius_m * 3.4, 2)

    supplied_assets = assets if assets is not None else DEFAULT_ASSETS
    asset_exposures: list[dict[str, Any]] = []
    high_exposed = 0
    moderate_exposed = 0

    for idx, asset in enumerate(supplied_assets):
        ax = float(asset.get("x_m", 0.0))
        az = float(asset.get("z_m", 0.0))
        name = str(asset.get("name") or f"Asset {idx + 1}")
        sensitivity = str(asset.get("sensitivity") or "MODERATE").upper()

        dist = math.hypot(ax - td_x, az - td_z)
        azimuth_deg = round(math.degrees(math.atan2(az - td_z, ax - td_x)) % 360.0, 1)

        # Normalized radial flux index [0..1]
        flux_index = round(
            float(min(1.0, math.exp(-((dist / max(4.0, high_ejecta_radius_m)) ** 1.45)) * slope_amp)),
            3,
        )

        if dist <= scour_radius_m:
            zone = "CRITICAL_SCOUR"
            tier = "HIGH"
            high_exposed += 1
        elif dist <= high_ejecta_radius_m:
            zone = "HIGH_EJECTA_CORRIDOR"
            tier = "HIGH"
            high_exposed += 1
        elif dist <= moderate_dust_radius_m:
            zone = "MODERATE_DUST_DEPOSITION"
            tier = "MODERATE"
            moderate_exposed += 1
        elif dist <= outer_dispersion_radius_m:
            zone = "LOW_FINE_DUST_TRACE"
            tier = "LOW"
        else:
            zone = "OUTSIDE_DISPERSION_ZONE"
            tier = "NEGLIGIBLE"

        asset_exposures.append({
            "name": name,
            "x_m": round(ax, 2),
            "z_m": round(az, 2),
            "sensitivity": sensitivity,
            "distance_m": round(dist, 2),
            "azimuth_deg": azimuth_deg,
            "relative_flux_index": flux_index,
            "exposure_zone": zone,
            "exposure_tier": tier,
        })

    # Radial profile curve for charting
    radial_profile = []
    for r in range(0, int(math.ceil(outer_dispersion_radius_m)) + 4, max(2, int(outer_dispersion_radius_m / 14))):
        p_pa = peak_impingement_pa * math.exp(-((r / max(0.8, r0)) ** 2))
        flux = math.exp(-((r / max(4.0, high_ejecta_radius_m)) ** 1.45)) * slope_amp
        radial_profile.append({
            "radius_m": r,
            "surface_pressure_pa": round(p_pa, 2),
            "relative_ejecta_flux": round(min(1.0, flux), 3),
        })

    if high_exposed > 0:
        overall_plume_tier = "HIGH"
    elif moderate_exposed > 0 or local_slope_deg > 10.0:
        overall_plume_tier = "MODERATE"
    else:
        overall_plume_tier = "LOW"

    confidence = 0.62 if a2_rec else 0.45
    assumptions = [
        "SIMPLIFIED ANALYTICAL MODEL: Uses Gaussian radial impingement decay + empirical ejecta scaling; NOT rarefied-gas DSMC / CFD.",
        f"Regolith assumption: {reg_cfg['label']} (erosion multiplier={erosion_mult}, plume cone half-angle={reg_cfg['cone_half_angle_deg']} deg).",
        f"Local slope at touchdown ({local_slope_deg:.1f} deg) applies a simplified {slope_amp:.2f}x asymmetric ejecta deflection factor.",
    ]
    limitations = [
        "Does not model multi-engine plume-plume shock interactions or transient cratering depth evolution.",
        "Real lunar regolith cohesion varies significantly with depth and illumination/thermal state.",
    ]

    output_payload: dict[str, Any] = {
        "run_id": resolved_run,
        "site_id": site,
        "scenario_name": scenario_name,
        "model_disclaimer": "SIMPLIFIED ANALYTICAL PLUME-SOIL ESTIMATOR — NOT VALIDATED CFD / DSMC",
        "linked_a2_run_id": a2_rec["run_id"] if a2_rec else None,
        "linked_a3_run_id": a3_rec["run_id"] if a3_rec else None,
        "config": {
            "thrust_n": thrust,
            "hover_altitude_m": h_eff,
            "nozzle_diameter_m": nozzle_d,
            "touchdown_x_m": round(td_x, 2),
            "touchdown_z_m": round(td_z, 2),
            "regolith_type": regolith_type,
        },
        "local_slope_deg": round(local_slope_deg, 2),
        "peak_impingement_pa": round(peak_impingement_pa, 2),
        "zones_m": {
            "scour_radius_m": scour_radius_m,
            "high_ejecta_radius_m": high_ejecta_radius_m,
            "moderate_dust_radius_m": moderate_dust_radius_m,
            "outer_dispersion_radius_m": outer_dispersion_radius_m,
        },
        "overall_plume_tier": overall_plume_tier,
        "asset_exposures": asset_exposures,
        "radial_profile": radial_profile,
        "limitations": limitations,
    }

    finding = (
        f"A4 Plume '{scenario_name}' at ({td_x:.1f}m, {td_z:.1f}m): {overall_plume_tier} exposure — "
        f"scour {scour_radius_m}m, high-ejecta {high_ejecta_radius_m}m, outer dust {outer_dispersion_radius_m}m; "
        f"{high_exposed} high / {moderate_exposed} moderate asset exposures."
    )

    saved = save_agent_output(
        run_id=resolved_run,
        site_id=site,
        agent_code="A4",
        status="COMPLETED",
        model_info="Simplified Analytical Plume-Regolith Estimator (Non-CFD)",
        confidence=confidence,
        assumptions=assumptions,
        inputs=output_payload["config"],
        output=output_payload,
        evidence_finding=finding if save_to_evidence else None,
        evidence_source=f"A4 Plume Intelligence ({scenario_name})",
        evidence_confidence_label=f"{overall_plume_tier} EXPOSURE (conf={confidence:.2f})",
    )
    output_payload["output_id"] = saved["id"]
    output_payload["status"] = "COMPLETED"
    output_payload["confidence"] = confidence
    output_payload["model_info"] = saved["model_info"]
    output_payload["assumptions"] = assumptions
    output_payload["created_at"] = saved["created_at"]
    return output_payload


def list_a4_scenarios(site_id: Optional[str] = None, run_id: Optional[str] = None, limit: int = 12) -> list[dict[str, Any]]:
    records = list_agent_outputs("A4", site_id=site_id, run_id=run_id, limit=limit)
    return [r["output"] for r in records]
