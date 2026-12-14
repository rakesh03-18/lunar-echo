from __future__ import annotations

import json
import re
from typing import Any, Optional

import httpx

from ..config import DEFAULT_MISSION_ID, OLLAMA_BASE_URL, OLLAMA_MODEL
from ..database import get_connection
from ..store import (
    ensure_analysis_run,
    get_latest_agent_output,
    save_agent_output,
)

THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


def _gather_grounded_context(site_id: str, run_id: Optional[str] = None) -> dict[str, Any]:
    site = site_id.lower()
    outputs: dict[str, Any] = {}
    missing: list[str] = []
    uncertainty_flags: list[str] = []

    for code in ("A1", "A2", "A3", "A4", "A5", "A7"):
        rec = (
            get_latest_agent_output(code, site_id=site if code != "A7" else None, run_id=run_id)
            or get_latest_agent_output(code, site_id=site if code != "A7" else None)
        )
        if rec is None:
            if code != "A7":
                missing.append(code)
            continue
        out = rec["output"]
        if code == "A1":
            outputs["A1"] = {
                "run_id": rec["run_id"],
                "status": rec["status"],
                "confidence": rec["confidence"],
                "source": out.get("source"),
                "crater_count": out.get("crater_count"),
                "boulder_count": out.get("boulder_count"),
                "hazard_density_per_100m2": out.get("hazard_density_per_100m2"),
                "segmentation_stats": out.get("segmentation_stats"),
                "yolo_status": out.get("yolo_pipeline", {}).get("status"),
            }
            if out.get("yolo_pipeline", {}).get("status") != "LUNAR_YOLO_READY":
                uncertainty_flags.append("A1 lunar YOLO weights pending; detections are OpenCV heuristics.")
        elif code == "A2":
            outputs["A2"] = {
                "run_id": rec["run_id"],
                "status": rec["status"],
                "confidence": rec["confidence"],
                "dem_source": out.get("dem_source"),
                "is_sample_dem": out.get("is_sample_dem"),
                "stats": out.get("stats"),
                "projected_hazard_count": len(out.get("projected_hazards", [])),
            }
            if out.get("is_sample_dem"):
                uncertainty_flags.append("A2 used synthetic sample DEM rather than orbital LOLA/LROC DTM.")
        elif code == "A3":
            outputs["A3"] = {
                "run_id": rec["run_id"],
                "status": rec["status"],
                "confidence": rec["confidence"],
                "scenario_name": out.get("scenario_name"),
                "outcome": out.get("outcome"),
                "touchdown": out.get("touchdown"),
                "overlapping_hazard_count": out.get("footprint_analysis", {}).get("overlapping_hazard_count"),
                "steep_footprint_pct": out.get("footprint_analysis", {}).get("steep_footprint_pct"),
                "failure_reasons": out.get("failure_reasons"),
                "warning_reasons": out.get("warning_reasons"),
            }
            uncertainty_flags.append("A3 is a simplified kinematic prototype, not flight-validated 6-DOF GNC.")
        elif code == "A4":
            outputs["A4"] = {
                "run_id": rec["run_id"],
                "status": rec["status"],
                "confidence": rec["confidence"],
                "scenario_name": out.get("scenario_name"),
                "overall_plume_tier": out.get("overall_plume_tier"),
                "zones_m": out.get("zones_m"),
                "asset_exposures": out.get("asset_exposures"),
            }
            uncertainty_flags.append("A4 uses an analytical plume approximation, not rarefied-gas CFD.")
        elif code == "A5":
            outputs["A5"] = {
                "run_id": rec["run_id"],
                "status": rec["status"],
                "confidence": rec["confidence"],
                "composite_risk_score": out.get("composite_risk_score"),
                "hazard_category": out.get("hazard_category"),
                "missing_agents": out.get("missing_agents"),
                "contributions": [
                    {
                        "label": c["label"],
                        "raw_metric": c["raw_metric"],
                        "score": c["score_0_to_100"],
                        "weight": c["weight"],
                        "weighted": c["weighted_contribution"],
                    }
                    for c in out.get("contributions", [])
                ],
            }
        elif code == "A7":
            outputs["A7"] = {
                "run_id": rec["run_id"],
                "recommended_site_id": out.get("recommended_site_id"),
                "recommendation_status": out.get("recommendation_status"),
                "requires_human_review": out.get("requires_human_review"),
                "ranked_sites": [
                    {
                        "site_id": r["site_id"],
                        "rank": r["rank"],
                        "eligibility": r["eligibility"],
                        "composite_risk_score": r.get("composite_risk_score"),
                        "summary": r.get("summary"),
                    }
                    for r in out.get("ranked_sites", [])
                ],
            }

    with get_connection() as conn:
        ev_rows = conn.execute(
            """
            SELECT agent_code, site_id, source, finding, confidence, created_at
            FROM evidence_entries
            WHERE mission_id = ? AND (site_id = ? OR site_id IS NULL)
            ORDER BY id DESC LIMIT 8
            """,
            (DEFAULT_MISSION_ID, site),
        ).fetchall()

    return {
        "site_id": site,
        "outputs": outputs,
        "missing_agents": missing,
        "uncertainty_flags": uncertainty_flags,
        "recent_evidence": [dict(r) for r in ev_rows],
    }


def _build_deterministic_explanation(
    ctx: dict[str, Any],
    focus_agent: str,
    question: str,
) -> str:
    site = ctx["site_id"].upper()
    out = ctx["outputs"]
    missing = ctx["missing_agents"]

    parts: list[str] = [f"Grounded Evidence Brief for Site {site} (Focus: {focus_agent.upper()}):"]
    if question.strip():
        parts.append(f"Query: \"{question.strip()}\"")

    if "A1" in out:
        a1 = out["A1"]
        seg = a1.get("segmentation_stats") or {}
        parts.append(
            f"- A1 Terrain Intelligence: Detected {a1['crater_count']} craters and {a1['boulder_count']} boulders "
            f"(density {a1['hazard_density_per_100m2']}/100m^2); shadow coverage {seg.get('deep_shadow_pct', 0)}%, "
            f"high roughness {seg.get('high_roughness_pct', 0)}%. Model state: {a1['yolo_status']}."
        )
    if "A2" in out:
        a2 = out["A2"]
        st = a2.get("stats") or {}
        parts.append(
            f"- A2 3D Reconstruction: DEM source '{a2['dem_source']}' -> mean slope {st.get('mean_slope_deg')} deg, "
            f"p95 slope {st.get('p95_slope_deg')} deg, max slope {st.get('max_slope_deg')} deg, "
            f"relief {st.get('relief_range_m')}m; {a2['projected_hazard_count']} A1 hazards projected onto 3D terrain."
        )
    if "A3" in out:
        a3 = out["A3"]
        td = a3.get("touchdown") or {}
        parts.append(
            f"- A3 Descent Prototype ({a3['scenario_name']}): Outcome {a3['outcome']} at ({td.get('x_m')}m, {td.get('z_m')}m), "
            f"touchdown slope {td.get('local_slope_deg')} deg, Vz {td.get('vertical_speed_mps')} m/s, "
            f"{a3.get('overlapping_hazard_count')} hazards inside footprint."
        )
    if "A4" in out:
        a4 = out["A4"]
        zm = a4.get("zones_m") or {}
        parts.append(
            f"- A4 Plume Intelligence ({a4['scenario_name']}): Exposure tier {a4['overall_plume_tier']} — "
            f"scour radius {zm.get('scour_radius_m')}m, high-ejecta {zm.get('high_ejecta_radius_m')}m, "
            f"outer dispersion {zm.get('outer_dispersion_radius_m')}m."
        )
    if "A5" in out:
        a5 = out["A5"]
        parts.append(
            f"- A5 Risk Assessment: Composite risk {a5['composite_risk_score']}/100 ({a5['hazard_category']}), "
            f"confidence {a5['confidence']}."
        )
    if "A7" in out:
        a7 = out["A7"]
        parts.append(
            f"- A7 Decision Gate: Recommended site '{str(a7.get('recommended_site_id')).upper()}' "
            f"({a7.get('recommendation_status')}); human review required={a7.get('requires_human_review')}."
        )

    if missing:
        parts.append(f"- Missing Upstream Agents: {', '.join(missing)} have not been executed yet for Site {site}.")
    if ctx["uncertainty_flags"]:
        parts.append("- Uncertainty & Limitations: " + " | ".join(ctx["uncertainty_flags"]))

    return "\n".join(parts)


def run_a6_explanation(
    site_id: str = "alpha",
    run_id: Optional[str] = None,
    focus_agent: str = "all",
    question: str = "Summarize the current findings, risk drivers, recommendation rationale, and missing evidence.",
    save_to_evidence: bool = False,
) -> dict[str, Any]:
    site = site_id.lower()
    resolved_run = ensure_analysis_run(run_id, site)
    ctx = _gather_grounded_context(site, run_id=run_id)

    deterministic_summary = _build_deterministic_explanation(ctx, focus_agent, question)

    system_prompt = (
        "You are A6, the text-only Explainability Agent for LUNAR ECHO (PARI voice is currently paused). "
        "Explain ONLY using the retrieved JSON agent outputs and evidence below. "
        "STRICT RULES: "
        "1) Never invent scientific numbers, coordinates, or measurements not present in the context. "
        "2) Never modify or override A5 risk scores or A7 deterministic recommendations. "
        "3) Clearly distinguish measured/uploaded inputs, heuristic/simulated outputs, and missing/unvalidated data. "
        "4) Keep explanation clear, structured, concise (3-6 bullet points or short paragraphs), and honest about limitations."
    )
    user_prompt = (
        f"Focus: {focus_agent.upper()} | Active Site: {site.upper()}\n"
        f"Operator Question: {question}\n"
        f"{deterministic_summary}"
    )

    narrative = deterministic_summary
    engine = "deterministic_fallback"
    model_used: Optional[str] = None
    eval_count = 0
    duration_ms = 0
    ollama_error: Optional[str] = None

    try:
        with httpx.Client(timeout=90.0, trust_env=False) as client:
            resp = client.post(
                f"{OLLAMA_BASE_URL.rstrip('/')}/api/chat",
                json={
                    "model": OLLAMA_MODEL,
                    "stream": False,
                    "think": False,
                    "keep_alive": "30m",
                    "options": {"num_predict": 180, "num_ctx": 1536, "temperature": 0.15},
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
            )
            resp.raise_for_status()
            payload = resp.json()
            raw = THINK_BLOCK_RE.sub("", payload.get("message", {}).get("content", "")).strip()
            if raw:
                narrative = raw
                engine = "ollama_qwen3_4b"
                model_used = str(payload.get("model") or OLLAMA_MODEL)
                eval_count = int(payload.get("eval_count") or 0)
                duration_ms = int((payload.get("total_duration") or 0) / 1_000_000)
    except Exception as exc:
        ollama_error = str(exc)

    assumptions = [
        "Text-only explainability mode active (PARI voice/STT/TTS/wakeword temporarily paused).",
        "Explanations are strictly grounded in SQLite agent outputs; LLM cannot alter risk scores or decisions.",
    ]
    if ollama_error:
        assumptions.append(f"Ollama fallback triggered ({ollama_error}); served deterministic evidence summary.")

    output_payload: dict[str, Any] = {
        "run_id": resolved_run,
        "site_id": site,
        "focus_agent": focus_agent.upper(),
        "question": question,
        "voice_status": "PAUSED_TEXT_ONLY",
        "engine": engine,
        "model_name": model_used,
        "ollama_eval_count": eval_count,
        "ollama_duration_ms": duration_ms,
        "ollama_error": ollama_error,
        "explanation_text": narrative,
        "deterministic_summary": deterministic_summary,
        "evidence_citations": list(ctx["outputs"].keys()),
        "missing_agents": ctx["missing_agents"],
        "uncertainty_flags": ctx["uncertainty_flags"],
        "grounded_context": ctx["outputs"],
    }

    saved = save_agent_output(
        run_id=resolved_run,
        site_id=site,
        agent_code="A6",
        status="COMPLETED",
        model_info=f"{engine} ({model_used or 'local rule formatter'})",
        confidence=0.85 if not ctx["missing_agents"] else 0.55,
        assumptions=assumptions,
        inputs={"focus_agent": focus_agent, "question": question},
        output=output_payload,
        evidence_finding=f"A6 Explanation ({engine}) for Site {site.upper()} [{focus_agent.upper()}]: {narrative[:240]}" if save_to_evidence else None,
        evidence_source=f"A6 Explainability ({engine})",
        evidence_confidence_label="GROUNDED TEXT EXPLANATION",
    )
    output_payload["output_id"] = saved["id"]
    output_payload["created_at"] = saved["created_at"]
    return output_payload
