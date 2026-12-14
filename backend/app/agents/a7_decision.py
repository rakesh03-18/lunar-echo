from __future__ import annotations

from typing import Any, Optional

from ..store import (
    ensure_analysis_run,
    get_latest_agent_output,
    save_agent_output,
    save_human_review,
)


def _evaluate_site_candidate(site_id: str) -> dict[str, Any]:
    a1 = get_latest_agent_output("A1", site_id=site_id)
    a2 = get_latest_agent_output("A2", site_id=site_id)
    a3 = get_latest_agent_output("A3", site_id=site_id)
    a4 = get_latest_agent_output("A4", site_id=site_id)
    a5 = get_latest_agent_output("A5", site_id=site_id)

    missing_stages = [
        code
        for code, rec in (("A1", a1), ("A2", a2), ("A3", a3), ("A4", a4), ("A5", a5))
        if rec is None
    ]

    advantages: list[str] = []
    disadvantages: list[str] = []
    rule_flags: list[str] = []

    if missing_stages:
        rule_flags.append(f"INSUFFICIENT_EVIDENCE: Missing {', '.join(missing_stages)} results.")

    a5_out = a5["output"] if a5 else None
    a3_out = a3["output"] if a3 else None
    a2_out = a2["output"] if a2 else None
    a1_out = a1["output"] if a1 else None
    a4_out = a4["output"] if a4 else None

    risk_score = float(a5_out["composite_risk_score"]) if a5_out else None
    confidence = float(a5_out["confidence"]) if a5_out else 0.0
    hazard_category = str(a5_out["hazard_category"]) if a5_out else "NOT_ASSESSED"

    a2_stats = (a2_out.get("stats") or a2_out.get("metrics") or {}) if a2_out else {}
    p95_slope = float(a2_stats["p95_slope_deg"]) if a2_stats.get("p95_slope_deg") is not None else None
    mean_slope = float(a2_stats["mean_slope_deg"]) if a2_stats.get("mean_slope_deg") is not None else None
    a3_outcome = str(a3_out["outcome"]) if a3_out else None

    if a1_out:
        a1_sum = a1_out.get("summary") or {}
        craters = int(a1_out.get("crater_count", a1_sum.get("crater_count", 0)))
        boulders = int(a1_out.get("boulder_count", a1_sum.get("boulder_count", 0)))
        shadow = float(a1_out.get("segmentation_stats", {}).get("deep_shadow_pct", 0.0))
        if craters + boulders <= 10:
            advantages.append(f"Lower A1 hazard count ({craters} craters, {boulders} boulders).")
        else:
            disadvantages.append(f"Elevated A1 surface feature count ({craters} craters, {boulders} boulders).")
        if shadow >= 12.0:
            disadvantages.append(f"High optical shadow occlusion ({shadow:.1f}%) hides sub-surface relief.")

    if a2_out:
        if p95_slope is not None and mean_slope is not None and p95_slope <= 8.5:
            advantages.append(f"Gentle terrain slope profile (mean {mean_slope:.1f} deg, p95 {p95_slope:.1f} deg).")
        elif p95_slope is not None and mean_slope is not None:
            disadvantages.append(f"Steep terrain gradient (mean {mean_slope:.1f} deg, p95 {p95_slope:.1f} deg).")
        elif a2_out and mean_slope is None:
            disadvantages.append("A2 DEM slope unavailable (horizontal pixel scale unknown).")

    if a3_out:
        ov = int(a3_out.get("footprint_analysis", {}).get("overlapping_hazard_count", 0))
        if a3_outcome == "SUCCESS":
            advantages.append(f"A3 descent prototype succeeded with {ov} hazard(s) in landing footprint.")
        else:
            disadvantages.append(f"A3 descent prototype outcome is {a3_outcome} ({ov} hazards in footprint).")

    if a4_out:
        tier = str(a4_out.get("overall_plume_tier", "MODERATE"))
        if tier == "LOW":
            advantages.append("Low estimated A4 plume/dust asset exposure.")
        else:
            disadvantages.append(f"A4 plume exposure tier is {tier} (outer dust {a4_out.get('zones_m', {}).get('outer_dispersion_radius_m')}m).")

    # Deterministic eligibility rules
    disqualified = False
    if a3_outcome == "FAILURE":
        disqualified = True
        rule_flags.append("HARD_RULE_TRIGGERED: A3 descent simulation ended in FAILURE.")
    if p95_slope is not None and p95_slope > 15.0:
        disqualified = True
        rule_flags.append(f"HARD_RULE_TRIGGERED: A2 p95 slope ({p95_slope:.1f} deg) exceeds 15.0 deg limit.")
    if risk_score is not None and risk_score >= 72.0:
        disqualified = True
        rule_flags.append(f"HARD_RULE_TRIGGERED: A5 composite risk ({risk_score:.1f}) >= 72.0 threshold.")

    if len(missing_stages) >= 2 or a5 is None:
        eligibility = "INSUFFICIENT_EVIDENCE"
    elif disqualified:
        eligibility = "NOT_RECOMMENDED"
    elif hazard_category == "MODERATE_RISK" or missing_stages:
        eligibility = "CONDITIONAL_REVIEW"
    else:
        eligibility = "RECOMMENDED_CANDIDATE"

    return {
        "site_id": site_id,
        "eligibility": eligibility,
        "disqualified": disqualified,
        "missing_stages": missing_stages,
        "composite_risk_score": risk_score,
        "hazard_category": hazard_category,
        "confidence": confidence,
        "mean_slope_deg": mean_slope,
        "p95_slope_deg": p95_slope,
        "a3_outcome": a3_outcome,
        "advantages": advantages or ["No positive analytical evidence recorded yet."],
        "disadvantages": disadvantages or ["No major analytical penalties recorded within current model assumptions."],
        "rule_flags": rule_flags,
        "latest_run_ids": {
            code: rec["run_id"]
            for code, rec in (("A1", a1), ("A2", a2), ("A3", a3), ("A4", a4), ("A5", a5))
            if rec is not None
        },
    }


def run_a7_decision(
    run_id: Optional[str] = None,
    save_to_evidence: bool = True,
) -> dict[str, Any]:
    candidates = [_evaluate_site_candidate(s) for s in ("alpha", "beta", "gamma")]

    # Deterministic ranking tuple:
    # 1) Has A5 & sufficient evidence (0 vs 1)
    # 2) Not disqualified by hard rules (0 vs 1)
    # 3) Lowest composite risk score
    # 4) Highest confidence
    def sort_key(c: dict[str, Any]) -> tuple[int, int, float, float]:
        insufficient = 1 if c["eligibility"] == "INSUFFICIENT_EVIDENCE" else 0
        disq = 1 if c["disqualified"] else 0
        risk = c["composite_risk_score"] if c["composite_risk_score"] is not None else 999.0
        return (insufficient, disq, risk, -c["confidence"])

    ranked = sorted(candidates, key=sort_key)
    for idx, item in enumerate(ranked):
        item["rank"] = idx + 1

    top = ranked[0]
    if top["eligibility"] == "INSUFFICIENT_EVIDENCE":
        rec_site = None
        rec_status = "INSUFFICIENT_EVIDENCE"
        rationale = (
            "Insufficient A1-A5 evidence across candidate sites to issue a deterministic landing recommendation. "
            "Run the connected workflow across candidate sites first."
        )
    elif top["disqualified"]:
        rec_site = None
        rec_status = "NO_SAFE_SITE_IDENTIFIED"
        rationale = (
            "All evaluated candidate sites triggered hard safety disqualification rules "
            f"(top site {top['site_id'].upper()} flagged: {'; '.join(top['rule_flags'])})."
        )
    else:
        rec_site = top["site_id"]
        rec_status = "PENDING_HUMAN_REVIEW"
        rationale = (
            f"Site {rec_site.upper()} ranks #1 deterministically with A5 composite risk "
            f"{top['composite_risk_score']:.1f}/100 ({top['hazard_category']}, confidence {top['confidence']:.2f}) "
            f"and eligibility '{top['eligibility']}'. Mandatory human operator review is required before acceptance."
        )

    resolved_run = ensure_analysis_run(
        run_id,
        rec_site or "alpha",
        title="A7 Multi-Site Landing Decision & Human Review",
        status=rec_status,
    )

    review_checklist = [
        "Verify A1 terrain hazard detections (note whether lunar YOLO weights or CV heuristics were used).",
        "Confirm A2 DEM source fidelity (uploaded orbital DTM vs synthetic sample DEM).",
        "Inspect A3 descent footprint overlap and A4 plume asset exposure margins.",
        "Acknowledge prototype limitations before approving or placing site on hold.",
    ]

    assumptions = [
        "Ranking uses deterministic safety rules and A5 weighted scores; LLMs do NOT make landing decisions.",
        "Sites missing >=2 upstream agent runs are marked INSUFFICIENT_EVIDENCE and cannot win recommendation.",
        "Human operator sign-off is mandatory prior to accepting any recommendation.",
    ]

    output_payload: dict[str, Any] = {
        "run_id": resolved_run,
        "recommended_site_id": rec_site,
        "recommendation_status": rec_status,
        "requires_human_review": True,
        "rationale": rationale,
        "ranked_sites": ranked,
        "review_checklist": review_checklist,
        "decision_rules": [
            "Rule 1 (Evidence Gate): Require >=4 of A1-A5 stages including A5 to avoid INSUFFICIENT_EVIDENCE.",
            "Rule 2 (Safety Disqualification): Disqualify sites with A3 FAILURE, A2 p95 slope > 15 deg, or A5 risk >= 72.",
            "Rule 3 (Deterministic Ordering): Rank eligible sites by lowest A5 composite risk score, then highest confidence.",
            "Rule 4 (Human-in-the-Loop): All recommendations remain advisory until human operator submits sign-off.",
        ],
    }

    finding = f"A7 Decision ({rec_status}): {rationale}"
    saved = save_agent_output(
        run_id=resolved_run,
        site_id=rec_site or "alpha",
        agent_code="A7",
        status="COMPLETED" if rec_site else "INSUFFICIENT_EVIDENCE",
        model_info="Deterministic Rule-Based Site Ranking + Sufficiency Gate",
        confidence=top["confidence"] if rec_site else 0.25,
        assumptions=assumptions,
        inputs={"evaluated_sites": ["alpha", "beta", "gamma"]},
        output=output_payload,
        evidence_finding=finding if save_to_evidence else None,
        evidence_source="A7 Decision & Recommendation Gate",
        evidence_confidence_label=rec_status,
    )
    output_payload["output_id"] = saved["id"]
    output_payload["created_at"] = saved["created_at"]
    return output_payload


def record_a7_human_review(
    run_id: str,
    decision: str,
    reviewer: str,
    notes: str,
    recommended_site_id: Optional[str] = None,
) -> dict[str, Any]:
    clean_decision = decision.strip().upper()
    if clean_decision not in {"APPROVED", "HOLD", "REJECTED"}:
        raise ValueError("Decision must be APPROVED, HOLD, or REJECTED.")
    return save_human_review(
        run_id=run_id,
        recommended_site_id=recommended_site_id,
        decision=clean_decision,
        reviewer=reviewer.strip() or "OPERATOR",
        notes=notes.strip() or "Operator review recorded.",
    )
