from __future__ import annotations

from typing import Any, Optional

from ..store import ensure_analysis_run, generate_run_id
from .a1_terrain import run_a1_terrain_analysis
from .a2_reconstruction import run_a2_reconstruction
from .a3_descent import run_a3_descent_simulation
from .a4_plume import run_a4_plume_analysis
from .a5_risk import run_a5_risk_assessment
from .a6_explainability import run_a6_explanation
from .a7_decision import run_a7_decision


def run_connected_pipeline_for_site(
    site_id: str = "alpha",
    run_id: Optional[str] = None,
    image_artifact_id: Optional[str] = None,
    dem_artifact_id: Optional[str] = None,
    include_a6: bool = True,
    include_a7: bool = True,
) -> dict[str, Any]:
    site = site_id.lower()
    resolved_run = ensure_analysis_run(
        run_id or generate_run_id("PIPE"),
        site,
        title=f"Connected A1-A7 Pipeline ({site.upper()})",
        status="IN_PROGRESS",
    )

    a1 = run_a1_terrain_analysis(site_id=site, run_id=resolved_run, artifact_id=image_artifact_id, save_to_evidence=True)
    a2 = run_a2_reconstruction(
        site_id=site,
        run_id=resolved_run,
        dem_artifact_id=dem_artifact_id,
        use_sample_dem=dem_artifact_id is None,
        save_to_evidence=True,
    )

    # Site-specific realistic default shift/dispersion demonstration or neutral center
    a3 = run_a3_descent_simulation(
        site_id=site,
        run_id=resolved_run,
        scenario_name=f"Pipeline Nominal ({site.upper()})",
        save_to_evidence=True,
    )
    a4 = run_a4_plume_analysis(
        site_id=site,
        run_id=resolved_run,
        scenario_name=f"Pipeline Plume ({site.upper()})",
        save_to_evidence=True,
    )
    a5 = run_a5_risk_assessment(site_id=site, run_id=resolved_run, save_to_evidence=True)

    a7 = run_a7_decision(run_id=resolved_run, save_to_evidence=True) if include_a7 else None
    a6 = (
        run_a6_explanation(
            site_id=site,
            run_id=resolved_run,
            focus_agent="all",
            question=f"Summarize the connected A1-A5 and A7 pipeline findings for Site {site.upper()}.",
            save_to_evidence=False,
        )
        if include_a6
        else None
    )

    ensure_analysis_run(resolved_run, site, status="COMPLETED")
    return {
        "run_id": resolved_run,
        "site_id": site,
        "a1": a1,
        "a2": a2,
        "a3": a3,
        "a4": a4,
        "a5": a5,
        "a7": a7,
        "a6": a6,
    }


def run_connected_pipeline_all_sites(include_a6: bool = True) -> dict[str, Any]:
    """Execute the full connected workflow across Alpha, Beta, and Gamma and produce A7 ranking."""
    master_run = generate_run_id("MISSION")
    per_site: dict[str, Any] = {}
    for site in ("alpha", "beta", "gamma"):
        per_site[site] = run_connected_pipeline_for_site(
            site_id=site,
            run_id=f"{master_run}-{site.upper()}",
            include_a6=False,
            include_a7=False,
        )

    a7 = run_a7_decision(run_id=master_run, save_to_evidence=True)
    rec_site = a7.get("recommended_site_id") or "alpha"
    a6 = (
        run_a6_explanation(
            site_id=rec_site,
            run_id=None,
            focus_agent="all",
            question="Compare Site Alpha, Beta, and Gamma across A1-A5 and explain why the top site is recommended or others flagged.",
            save_to_evidence=True,
        )
        if include_a6
        else None
    )

    return {
        "master_run_id": master_run,
        "sites": per_site,
        "a7": a7,
        "a6": a6,
    }
