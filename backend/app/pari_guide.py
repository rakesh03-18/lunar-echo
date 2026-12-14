"""PARI Personal Mission Guide: Automatic plain-English explanations & grounded Q&A across A1-A7."""
from __future__ import annotations

import json
import os
from typing import Any, Optional

import httpx

from .agent_kb import AGENT_KNOWLEDGE_BASE
from .agents.a1_service import build_a1_health, get_a1_result, list_a1_results
from .agents.a2_service import build_a2_status, get_a2_model, list_a2_history
from .config import DEFAULT_MISSION_ID, GEMINI_MODEL, OLLAMA_BASE_URL, OLLAMA_MODEL
from .database import get_connection
from .store import get_latest_agent_output

WELCOME_GREETING = (
    "Welcome to Lunar Echo! I'm PARI, your personal mission guide. "
    "I'll help you understand each agent, explain what it's doing, and guide you through the lunar landing analysis."
)

AGENT_GUIDE_PROFILES: dict[str, dict[str, str]] = {
    "mission-control": {
        "agent_id": "mission-control",
        "agent_name": "Mission Control",
        "short_summary": "Central lunar imagery upload and mission workflow hub.",
        "initial_explanation": (
            "Welcome to Mission Control.\n\n"
            "This is the starting point for LUNAR ECHO. You can upload a lunar surface image here "
            "or open any of the seven specialized agents (A1 through A7) from the left sidebar.\n\n"
            "Each agent handles one clear step—from detecting surface hazards to recommending "
            "candidate landing areas for human review."
        ),
        "what_it_does": "Provides the central upload workspace and live connectivity status across all mission agents.",
        "input_info": "Lunar surface images (JPG, JPEG, PNG, or TIFF).",
        "expected_output": "Saved image analysis IDs and quick links into A1–A7.",
        "next_step": "Upload a lunar surface image here or open Agent 1 — Terrain Intelligence.",
    },
    "A1": {
        "agent_id": "A1",
        "agent_name": "Agent 1 — Terrain Intelligence",
        "short_summary": "Detects surface hazards in lunar images and finds preliminary flat candidate areas.",
        "initial_explanation": (
            "Welcome to Agent 1 — Terrain Intelligence.\n\n"
            "This agent examines images of the Moon's surface. It looks for possible hazards such as craters, rocks, and large boulders.\n\n"
            "It uses image analysis to identify visible features and highlight their locations when reliable coordinates are available.\n\n"
            "After analysing the image, it identifies preliminary regions that may be worth considering for landing.\n\n"
            "The results are passed to Agent 2, where we can reconstruct the terrain in 3D if suitable elevation data is available."
        ),
        "what_it_does": "Scans uploaded lunar photos with Gemini Vision and YOLO (when installed) to mark craters, boulders, rocks, and calmer patches.",
        "input_info": "A lunar surface image (JPG, JPEG, PNG, or TIFF).",
        "expected_output": "An annotated hazard map, hazard summary counts, terrain explanation, and preliminary candidate regions.",
        "next_step": "Review the marked hazards, download or save the analysis, then click Proceed to A2.",
    },
    "A2": {
        "agent_id": "A2",
        "agent_name": "Agent 2 — 3D Reconstruction",
        "short_summary": "Builds an interactive 3D surface model and computes elevation and slope from DEM data.",
        "initial_explanation": (
            "Welcome to Agent 2 — 3D Reconstruction.\n\n"
            "This agent helps us understand the shape of the lunar surface.\n\n"
            "It uses elevation data, called a DEM, to build a three-dimensional terrain model.\n\n"
            "It also generates elevation maps, slope maps, and terrain measurements.\n\n"
            "We can use this information to understand how flat or steep different areas are.\n\n"
            "The results help Agent 3 prepare a simulated descent towards a selected landing region.\n\n"
            "Remember, a normal lunar photograph alone cannot provide accurate elevation measurements."
        ),
        "what_it_does": "Reads height measurements from a DEM file to build a 3D surface mesh and measure real slopes and roughness.",
        "input_info": "A real elevation raster (GeoTIFF .tif/.tiff, ASCII Grid .asc, or CSV/XYZ) plus linked A1 evidence.",
        "expected_output": "Interactive Three.js 3D terrain, top-down elevation and slope maps, terrain metrics, and exportable 3D mesh.",
        "next_step": "Inspect steep vs gentle areas, then click Proceed to A3 to test a landing approach.",
    },
    "A3": {
        "agent_id": "A3",
        "agent_name": "Agent 3 — Descent Simulation",
        "short_summary": "Simulates a simplified powered approach and touchdown footprint over the terrain.",
        "initial_explanation": (
            "Welcome to Agent 3 — Descent Simulation.\n\n"
            "This agent demonstrates how a lander could approach a selected landing region.\n\n"
            "It uses the available terrain information and mission parameters to simulate a simplified descent.\n\n"
            "We can inspect the trajectory, landing position, and landing footprint.\n\n"
            "We can also compare different simulated scenarios.\n\n"
            "These are prototype simulations, not certified spacecraft flight predictions."
        ),
        "what_it_does": "Runs a simplified lunar gravity descent path and checks touchdown speed, local slope, and landing footprint hazards.",
        "input_info": "Altitude, descent speed, target touchdown spot, dispersion radius, and Agent 2 terrain data.",
        "expected_output": "Animated descent path, touchdown outcome (Success / Marginal / Failure), and scenario comparison.",
        "next_step": "Compare approach settings, then move to Agent 4 — Plume Intelligence.",
    },
    "A4": {
        "agent_id": "A4",
        "agent_name": "Agent 4 — Plume Intelligence",
        "short_summary": "Estimates how engine exhaust disturbs lunar dust and nearby equipment.",
        "initial_explanation": (
            "Welcome to Agent 4 — Plume Intelligence.\n\n"
            "When a lunar lander uses its engines, the exhaust can disturb the loose dust and soil on the Moon.\n\n"
            "This agent studies a simplified model of that interaction.\n\n"
            "It helps us understand where dust and surface material might spread and which nearby equipment could potentially be affected.\n\n"
            "Its results are useful for evaluating possible environmental risks around a landing site."
        ),
        "what_it_does": "Uses a simplified mathematical model to estimate engine exhaust dust scour and blast dispersion zones.",
        "input_info": "Engine thrust, hover height, regolith type, touchdown spot, and optional nearby equipment positions.",
        "expected_output": "Estimated inner/outer dust dispersion radii, exposure tier, and affected asset alerts.",
        "next_step": "Continue to Agent 5 — Risk Assessment to combine all hazards and engineering estimates.",
    },
    "A5": {
        "agent_id": "A5",
        "agent_name": "Agent 5 — Risk Assessment",
        "short_summary": "Combines evidence from Agents 1–4 into a transparent prototype risk score.",
        "initial_explanation": (
            "Welcome to Agent 5 — Risk Assessment.\n\n"
            "This agent brings together information from the earlier agents.\n\n"
            "It examines terrain hazards, slope, landing footprint, descent results, and plume-related observations.\n\n"
            "It combines the available evidence to calculate a prototype risk assessment.\n\n"
            "It also explains which factors contribute the risk.\n\n"
            "This helps us compare landing options, but the score is not a real-world probability of mission failure."
        ),
        "what_it_does": "Applies transparent weighted scoring across terrain hazards, slopes, descent outcome, plume impact, and missing-data uncertainty.",
        "input_info": "Outputs collected from Agents A1, A2, A3, and A4 plus Evidence Centre records.",
        "expected_output": "Weighted risk score (0–100), factor breakdown, risk category, and side-by-side site comparison.",
        "next_step": "Open Agent 6 — Explainability or Agent 7 — Decision & Recommendation.",
    },
    "A6": {
        "agent_id": "A6",
        "agent_name": "Agent 6 — Explainability",
        "short_summary": "Translates technical findings, risks, and missing data into plain language.",
        "initial_explanation": (
            "Welcome to Agent 6 — Explainability.\n\n"
            "This agent makes the technical results easier to understand.\n\n"
            "It explains why a region may be considered risky, what the analysis discovered, and where information is missing.\n\n"
            "It can answer questions about the results using available mission evidence.\n\n"
            "Its main purpose is to make the system understandable to human operators."
        ),
        "what_it_does": "Synthesizes findings from A1–A5 without changing scores, clearly flagging assumptions and missing evidence.",
        "input_info": "Stored evidence from A1–A5 for the selected landing region.",
        "expected_output": "Plain-language reasoning report, evidence trail, and data-gap checklist.",
        "next_step": "Proceed to Agent 7 — Decision & Recommendation for final human-reviewed comparison.",
    },
    "A7": {
        "agent_id": "A7",
        "agent_name": "Agent 7 — Decision & Recommendation",
        "short_summary": "Compares candidate regions using clear rules for final human review.",
        "initial_explanation": (
            "Welcome to Agent 7 — Decision and Recommendation.\n\n"
            "This is the final decision-support stage.\n\n"
            "It compares the available candidate landing regions using evidence from the previous agents.\n\n"
            "It identifies the strongest candidates, explains their advantages and concerns, and highlights areas that need human review.\n\n"
            "It provides a recommendation based on the available evidence.\n\n"
            "The final mission decision always belongs to human operators."
        ),
        "what_it_does": "Ranks candidate sites deterministically, lists pros/cons, and requires operator sign-off before acceptance.",
        "input_info": "Combined risk and terrain evidence from A1–A6.",
        "expected_output": "Ranked landing recommendation, key pros/cons, insufficient-evidence flags, and human review record.",
        "next_step": "Review strengths and limitations carefully before recording human mission sign-off.",
    },
    "evidence-centre": {
        "agent_id": "evidence-centre",
        "agent_name": "Mission Evidence Centre",
        "short_summary": "Stores saved agent analyses, uploads, risk scores, and operator logs in SQLite.",
        "initial_explanation": (
            "Welcome to the Mission Evidence Centre.\n\n"
            "This workspace keeps a shared record of uploaded lunar images, DEM files, hazard detections, simulations, and risk reports.\n\n"
            "Every entry is linked to a mission ID so operators can review and trace what each agent found."
        ),
        "what_it_does": "Tracks persistent SQLite evidence records across A1–A7 and supports manual verification notes.",
        "input_info": "Saved outputs from all LUNAR ECHO agents.",
        "expected_output": "Auditable evidence ledger with confidence and assumption labels.",
        "next_step": "Review recorded findings or return to an agent workspace.",
    },
    "settings": {
        "agent_id": "settings",
        "agent_name": "System Settings & Diagnostics",
        "short_summary": "Displays local database, AI model, and speech service health.",
        "initial_explanation": (
            "Welcome to Settings and Diagnostics.\n\n"
            "Here you can inspect the health of the local FastAPI backend, SQLite database, Gemini Vision connection, Ollama models, and speech services."
        ),
        "what_it_does": "Reports live readiness of local models and hardware interfaces.",
        "input_info": "Live system probe checks.",
        "expected_output": "Diagnostic health summary.",
        "next_step": "Return to any agent once services look healthy.",
    },
}

PLAIN_ENGLISH_GLOSSARY: dict[str, str] = {
    "dem": (
        "A DEM (Digital Elevation Model) is a grid of real height numbers showing how high or low each spot on the Moon's surface is. "
        "Unlike a regular photo, a DEM lets us measure real surface height and calculate how steep the ground is."
    ),
    "slope": (
        "Slope tells us how steep or tilted the Moon's surface is in degrees. "
        "Gentle slopes near 0 to 10 degrees are much easier for a lander's legs to stand on safely than steep crater walls."
    ),
    "yolo": (
        "YOLO is a fast computer vision model that draws tight boxes around objects like craters, boulders, and rocks once trained on labelled lunar images. "
        "When lunar YOLO weights are not installed yet, we do not invent fake boxes from it."
    ),
    "plume": (
        "A plume is the stream of hot gas coming out of a lander's rocket engine during descent. "
        "On the Moon, that exhaust can blow loose dust and small pebbles outward at high speed."
    ),
    "roughness": (
        "Surface roughness measures how bumpy or uneven the ground height is within a small local patch around each point."
    ),
}


def normalize_agent_key(raw_id: str) -> str:
    clean = (raw_id or "mission-control").strip()
    up = clean.upper()
    if up in {"A1", "A2", "A3", "A4", "A5", "A6", "A7"}:
        return up
    low = clean.lower()
    if low in {"mission-control", "evidence-centre", "settings"}:
        return low
    return "mission-control"


def _gather_live_mission_snapshot(
    agent_key: str,
    site_id: str = "alpha",
    analysis_id: Optional[str] = None,
    client_status: Optional[str] = None,
) -> dict[str, Any]:
    site = (site_id or "alpha").lower()
    a1_health = build_a1_health()
    a1_runs = list_a1_results(limit=5)
    latest_a1 = (get_a1_result(analysis_id) if analysis_id and analysis_id.startswith("A1") else None) or (
        a1_runs[0] if a1_runs else None
    )
    a2_status = build_a2_status(
        a1_analysis_id=latest_a1["analysis_id"] if latest_a1 else None,
        image_id=latest_a1.get("artifact_id") if latest_a1 else None,
    )

    a2_hist_matched = (
        list_a2_history(limit=5, a1_analysis_id=latest_a1["analysis_id"])
        if latest_a1
        else list_a2_history(limit=5)
    )
    a2_hist = a2_hist_matched
    latest_a2 = (get_a2_model(analysis_id) if analysis_id and analysis_id.startswith("A2") else None) or (
        a2_hist[0] if a2_hist else None
    )

    a3_rec = get_latest_agent_output("A3", site_id=site)
    a4_rec = get_latest_agent_output("A4", site_id=site)
    a5_rec = get_latest_agent_output("A5", site_id=site)
    a6_rec = get_latest_agent_output("A6", site_id=site)
    a7_rec = get_latest_agent_output("A7")

    with get_connection() as conn:
        ev_rows = conn.execute(
            "SELECT agent_code, site_id, source, finding, confidence FROM evidence_entries WHERE mission_id = ? ORDER BY id DESC LIMIT 6",
            (DEFAULT_MISSION_ID,),
        ).fetchall()
    evidence = [dict(r) for r in ev_rows]

    missing_data: list[str] = []
    warnings: list[str] = []
    live_note = ""
    status_label = "Ready"
    active_run_id: Optional[str] = analysis_id

    if client_status and client_status.lower() in {"processing", "running"}:
        status_label = "Running"
        if agent_key == "A2":
            live_note = "Agent 2 is currently building the terrain model. Please wait while the elevation data is processed."
        else:
            live_note = f"{AGENT_GUIDE_PROFILES[agent_key]['agent_name']} is currently processing your data. Please wait while the analysis finishes."
    elif client_status and client_status.lower() == "failed":
        status_label = "Failed"
        if agent_key == "A2":
            live_note = "The terrain reconstruction could not be completed. Let's check the error and the input data before trying again."
        else:
            live_note = "The last step could not be completed. Let's check the error message and input file before trying again."

    if agent_key == "A1":
        if not a1_health["yolo_model"]["model_available"]:
            missing_data.append("Trained lunar YOLO weights (backend/data/models/lunar_hazards_yolo.pt)")
        if latest_a1 is None:
            status_label = status_label if status_label in {"Running", "Failed"} else "Awaiting Image"
            missing_data.append("No lunar surface image analysed yet")
            if not live_note:
                live_note = "I don't see an analysed lunar image yet. Upload a lunar photo so Agent 1 can look for craters, boulders, and potential landing spots."
        else:
            active_run_id = latest_a1.get("analysis_id")
            st = latest_a1.get("status", "UNKNOWN")
            if st == "FAILED" or status_label == "Failed":
                status_label = "Failed"
                live_note = "The latest image analysis failed. Check your Gemini connection or image file and try again."
            elif status_label != "Running":
                status_label = "Completed"
                s = latest_a1.get("summary", {})
                live_note = (
                    f"Latest analysis ({active_run_id}) examined {latest_a1.get('image_info', {}).get('filename')}: "
                    f"it found {s.get('total_hazards', 0)} hazard(s) and {len(latest_a1.get('initial_candidates', []))} preliminary candidate region(s)."
                )
                if not latest_a1.get("yolo_inference_ran"):
                    live_note += " The lunar YOLO detector is still missing, so detections are currently coming from Gemini Vision."

    elif agent_key == "A2":
        if not a1_runs:
            missing_data.append("Completed Agent 1 analysis")
        if not a2_status["dem_available"] and latest_a2 is None:
            status_label = status_label if status_label in {"Running", "Failed"} else "DEM Missing"
            missing_data.append("Matching Lunar DEM elevation file (.tif, .asc, .csv, or .xyz)")
            if not live_note:
                if latest_a1:
                    img_name = (latest_a1.get("image_info") or {}).get("filename") or "your lunar image"
                    live_note = (
                        f"I have your lunar image ({img_name}) from Mission Control, but I don't have matching elevation data yet. "
                        "I can show the original surface image, but I cannot create an accurate elevation-based 3D terrain model without a compatible DEM. "
                        "Please upload matching lunar elevation data to continue."
                    )
                else:
                    live_note = (
                        "I don't see a completed Agent 1 image or matching elevation data (DEM) yet. "
                        "Upload a lunar image in Mission Control and provide a compatible lunar DEM here to build a real 3D terrain model."
                    )
        elif latest_a2 is not None and status_label not in {"Running", "Failed"}:
            active_run_id = latest_a2.get("analysis_id")
            m = latest_a2.get("metrics", {})
            a1m = latest_a2.get("a1_integration", {})
            reg_stat = latest_a2.get("registration_status") or a1m.get("registration_status") or "UNREGISTERED"
            status_label = latest_a2.get("quality_status") or ("Complete" if m.get("calculable") else "Partial")
            slope_msg = (
                f"with an average slope of {m.get('mean_slope_deg')}° and max slope {m.get('max_slope_deg')}°"
                if m.get("calculable")
                else "though true slope cannot be measured yet because horizontal pixel scale is unknown"
            )
            parts = [
                f"I built 3D terrain model {active_run_id} from {latest_a2.get('dem', {}).get('filename')} "
                f"({m.get('raster_width')}×{m.get('raster_height')} px, {m.get('min_elevation_m')} to {m.get('max_elevation_m')} {m.get('units')}, {slope_msg})."
            ]
            if m.get("is_low_resolution"):
                parts.append(
                    "Note that this elevation data has limited resolution — the 3D view shows general terrain shape, "
                    "but small craters and rocks may not be represented accurately."
                )
            if not a1_runs:
                parts.append("No Agent 1 image analysis is linked yet.")
            elif reg_stat in {"VERIFIED", "PARTIALLY MATCHED"}:
                parts.append(
                    f"Image-to-DEM registration is {reg_stat}: I mapped {len(a1m.get('projected_hazards', []))} Agent 1 hazard(s) "
                    f"and {len(a1m.get('candidate_sites', []))} candidate site(s) onto the 3D terrain."
                )
            else:
                missing_data.append(f"Image-to-DEM spatial registration ({reg_stat})")
                parts.append(
                    f"Because the uploaded image and DEM are currently {reg_stat}, Agent 1 hazards and texture are kept separate rather than placed on the 3D surface."
                )
            live_note = " ".join(parts)

    elif agent_key == "A3":
        if a3_rec is None:
            status_label = "Not Run Yet" if status_label not in {"Running", "Failed"} else status_label
            if latest_a2 is None:
                missing_data.append("Agent 2 3D elevation model")
            if not live_note:
                live_note = (
                    "No descent simulation has been run yet for this site. "
                    + ("Let's complete Agent 2 terrain reconstruction first, or configure landing speed and altitude here to run a prototype simulation." if latest_a2 is None else "Set your altitude and descent speed and click run to test a landing trajectory.")
                )
        else:
            out = a3_rec["output"]
            active_run_id = out.get("run_id")
            status_label = str(out.get("outcome", "Completed"))
            live_note = (
                f"Latest prototype simulation finished with outcome {out.get('outcome')}, "
                f"touchdown speed {out.get('touchdown', {}).get('vertical_speed_mps')} m/s, and ground slope {out.get('touchdown', {}).get('local_slope_deg')}°."
            )

    elif agent_key == "A4":
        if a4_rec is None:
            status_label = "Not Run Yet" if status_label not in {"Running", "Failed"} else status_label
            missing_data.append("Agent 4 plume dispersion run")
            if not live_note:
                live_note = "Agent 4 is ready to estimate engine dust spread. Set thrust and hover height to run the simplified plume model."
        else:
            out = a4_rec["output"]
            active_run_id = out.get("run_id")
            status_label = str(out.get("overall_plume_tier", "Completed"))
            live_note = (
                f"Latest plume estimate shows exposure tier {out.get('overall_plume_tier')} "
                f"with an outer dust dispersion radius of {out.get('zones_m', {}).get('outer_dispersion_radius_m')} meters."
            )

    elif agent_key == "A5":
        if not latest_a1:
            missing_data.append("Agent 1 hazard analysis")
        if not latest_a2 and not a2_status["dem_available"]:
            missing_data.append("Agent 2 DEM terrain model")
        if a5_rec is None:
            status_label = "Awaiting Assessment" if status_label not in {"Running", "Failed"} else status_label
            if not live_note:
                live_note = "Agent 5 has not calculated a combined risk score for this site yet. Run or refresh assessment after completing earlier agents."
        else:
            out = a5_rec["output"]
            active_run_id = out.get("run_id")
            status_label = str(out.get("hazard_category", "Completed"))
            live_note = (
                f"Current prototype risk score for Site {site.title()} is {out.get('composite_risk_score')} out of 100 "
                f"({out.get('hazard_category')})."
            )

    elif agent_key == "A6":
        if a6_rec is None:
            status_label = "Awaiting Generation" if status_label not in {"Running", "Failed"} else status_label
            if not live_note:
                live_note = "Agent 6 hasn't generated a plain-language summary for this site yet. Click generate to review all findings and missing data."
        else:
            out = a6_rec["output"]
            active_run_id = out.get("run_id")
            status_label = "Ready"
            live_note = f"Agent 6 explanation is ready ({out.get('explanation_engine', 'local')}), summarizing evidence for Site {site.title()}."

    elif agent_key == "A7":
        if a7_rec is None:
            status_label = "Awaiting Comparison" if status_label not in {"Running", "Failed"} else status_label
            if not live_note:
                live_note = "Agent 7 has not compared the landing sites yet. Complete earlier risk checks and run recommendation comparison."
        else:
            out = a7_rec["output"]
            active_run_id = out.get("run_id")
            status_label = str(out.get("recommendation_status", "Ready"))
            rec_site = out.get("recommended_site_id")
            live_note = (
                f"Current leading candidate is Site {str(rec_site).title()} ({status_label}). Human operator review is still required."
                if rec_site
                else f"Recommendation status is {status_label}; more evidence is needed before choosing a site."
            )

    return {
        "agent_id": agent_key,
        "site_id": site,
        "analysis_id": active_run_id,
        "status": status_label,
        "live_status_note": live_note,
        "missing_data": missing_data,
        "warnings": warnings,
        "evidence_count": len(evidence),
        "raw_summary": {
            "a1": {
                "analysis_id": latest_a1.get("analysis_id"),
                "status": latest_a1.get("status"),
                "filename": latest_a1.get("image_info", {}).get("filename"),
                "summary": latest_a1.get("summary"),
                "yolo_available": latest_a1.get("yolo_inference_ran"),
                "candidates": [c.get("name") for c in latest_a1.get("initial_candidates", [])],
            }
            if latest_a1
            else None,
            "a2": {
                "analysis_id": latest_a2.get("analysis_id"),
                "dem": latest_a2.get("dem", {}).get("filename"),
                "metrics": latest_a2.get("metrics"),
                "a1_georeferenced": latest_a2.get("a1_integration", {}).get("a1_georeferenced"),
            }
            if latest_a2
            else None,
            "a3": a3_rec["output"] if a3_rec else None,
            "a4": a4_rec["output"] if a4_rec else None,
            "a5": a5_rec["output"] if a5_rec else None,
            "a6": a6_rec["output"] if a6_rec else None,
            "a7": a7_rec["output"] if a7_rec else None,
            "evidence": evidence[:4],
        },
    }


def build_pari_agent_guide(
    agent_id: str,
    site_id: str = "alpha",
    analysis_id: Optional[str] = None,
    client_status: Optional[str] = None,
) -> dict[str, Any]:
    key = normalize_agent_key(agent_id)
    profile = AGENT_GUIDE_PROFILES[key]
    snapshot = _gather_live_mission_snapshot(
        key,
        site_id=site_id,
        analysis_id=analysis_id,
        client_status=client_status,
    )

    # Combine initial plain-English mission-guide text with truthful live context awareness
    full_explanation = profile["initial_explanation"]
    if snapshot["live_status_note"]:
        full_explanation = f"{full_explanation}\n\nCurrent status: {snapshot['live_status_note']}"

    return {
        "welcome_greeting": WELCOME_GREETING,
        "agent_id": profile["agent_id"],
        "agent_name": profile["agent_name"],
        "short_summary": profile["short_summary"],
        "explanation": full_explanation,
        "initial_explanation": profile["initial_explanation"],
        "what_it_does": profile["what_it_does"],
        "input_info": profile["input_info"],
        "expected_output": profile["expected_output"],
        "next_step": profile["next_step"],
        "status": snapshot["status"],
        "analysis_id": snapshot["analysis_id"],
        "live_status_note": snapshot["live_status_note"],
        "missing_data": snapshot["missing_data"],
        "warnings": snapshot["warnings"],
        "evidence_count": snapshot["evidence_count"],
    }


def _build_a1_model_status_text(a1: Optional[dict[str, Any]], a1_health: dict[str, Any]) -> str:
    yolo_info = (a1 or {}).get("yolo_model") or a1_health.get("yolo_model") or {}
    yolo_ran = bool((a1 or {}).get("yolo_inference_ran"))
    lunar_trained = bool(yolo_info.get("lunar_trained", False))
    gemini_avail = bool(((a1 or {}).get("gemini_vision") or {}).get("available") or ((a1 or {}).get("ai_explanation") or {}).get("available"))

    if a1 is None:
        if yolo_info.get("model_available"):
            if lunar_trained:
                return (
                    f"YOLO ({yolo_info.get('model_name')}) is installed and ready on {yolo_info.get('device', 'cpu')}. "
                    "Upload a lunar image in Agent 1 to run combined YOLO and Gemini analysis."
                )
            return "The model is loaded, but it has not been validated for lunar terrain. Its results should not be treated as reliable lunar hazard detections."
        return "The YOLO detection model is currently missing. Gemini Vision can still inspect uploaded lunar images while YOLO weights are installed."

    if yolo_ran and lunar_trained:
        if gemini_avail:
            return (
                f"YOLO ({yolo_info.get('model_name')}, {yolo_info.get('architecture')}) is available and has processed the image. "
                "I have included its actual detections separately from Gemini's observations."
            )
        return (
            f"Gemini Vision is unavailable. I can still explain the available YOLO ({yolo_info.get('model_name')}) results."
        )
    if yolo_ran and not lunar_trained:
        return "The model is loaded, but it has not been validated for lunar terrain. Its results should not be treated as reliable lunar hazard detections."
    if gemini_avail:
        return (
            "Gemini has analysed the image, but the YOLO detection model is currently unavailable. "
            "This means we do not yet have trained YOLO-based hazard detections. "
            "The displayed observations come from Gemini, not YOLO. "
            "We need to install and validate a lunar-trained YOLO model to complete the combined detection pipeline."
        )
    return "The terrain analysis could not be completed because the required detection services are unavailable."


def _build_a1_site_explanations(a1: dict[str, Any]) -> list[dict[str, Any]]:
    candidates = a1.get("candidate_sites") or a1.get("initial_candidates") or []
    site_cards: list[dict[str, Any]] = []
    for c in candidates:
        name = c.get("display_name") or c.get("name") or c.get("candidate_id", "Candidate")
        nearby_cnt = int(c.get("nearby_hazard_count", 0))
        nearby_list = c.get("nearby_hazards") or []
        hazard_types = sorted({str(h.get("label") or h.get("class_name") or "hazard").lower() for h in nearby_list})
        advs = c.get("advantages") or c.get("selection_reasons") or []
        concerns = c.get("concerns") or []
        nearest_px = c.get("nearest_hazard_px")

        if not c.get("bbox_px") and not c.get("image_bbox"):
            spoken = f"{name}: I don't have enough terrain data to measure this site accurately yet."
        else:
            types_str = ", ".join(hazard_types) if hazard_types else "none inside search margin"
            parts = [
                f"{name} was selected as a preliminary image candidate because its patch had zero overlap with major detected hazards (nearest hazard edge is {nearest_px} pixels away).",
                f"It has {nearby_cnt} nearby detected hazard(s) ({types_str}).",
            ]
            if advs:
                parts.append(f"Advantage: {advs[0]}")
            if concerns:
                parts.append(f"Concern: {concerns[0]}")
            parts.append(
                "I don't have elevation or slope measurements from a 2D image alone yet, so Agent 2 DEM validation is still required."
            )
            spoken = " ".join(parts)

        site_cards.append(
            {
                "candidate_id": c.get("candidate_id") or name.upper().replace(" ", "-"),
                "display_name": name,
                "nearby_hazard_count": nearby_cnt,
                "nearby_hazard_types": hazard_types,
                "nearest_hazard_px": nearest_px,
                "advantages": advs,
                "concerns": concerns,
                "elevation_available": False,
                "slope_available": False,
                "validation_required": True,
                "spoken_summary": spoken,
            }
        )
    return site_cards


def build_pari_results_explanation(
    agent_id: str,
    analysis_id: Optional[str] = None,
    site_id: str = "alpha",
    client_status: Optional[str] = None,
) -> dict[str, Any]:
    """Build a conversational plain-English narration of actual live agent results (never trusting fabricated client counts)."""
    key = normalize_agent_key(agent_id)
    profile = AGENT_GUIDE_PROFILES[key]
    a1_health = build_a1_health()
    snapshot = _gather_live_mission_snapshot(
        key, site_id=site_id, analysis_id=analysis_id, client_status=client_status
    )

    if key in {"A1", "mission-control"}:
        a1_runs = list_a1_results(limit=5)
        latest_a1 = (get_a1_result(analysis_id) if analysis_id and analysis_id.startswith("A1") else None) or (
            a1_runs[0] if a1_runs else None
        )
        model_text = _build_a1_model_status_text(latest_a1, a1_health)
        if latest_a1 is None:
            return {
                "agent_id": key,
                "agent_name": profile["agent_name"],
                "has_results": False,
                "analysis_id": None,
                "status": "Awaiting Analysis",
                "model_status_text": model_text,
                "explanation": (
                    "No image has been analysed yet.\n\n"
                    f"{model_text}\n\n"
                    "Upload a lunar surface image in Agent 1 or Mission Control, and I will explain the exact detections and candidate regions."
                ),
                "site_explanations": [],
                "summary": {},
                "missing_data": snapshot["missing_data"],
                "warnings": [],
                "limitations": [],
                "next_step": profile["next_step"],
            }

        img_info = latest_a1.get("image") or latest_a1.get("image_info") or {}
        fname = img_info.get("original_filename") or img_info.get("filename") or "uploaded image"
        iw = img_info.get("width", "?")
        ih = img_info.get("height", "?")
        s = latest_a1.get("summary") or {}
        yolo_cnt = int(s.get("total_yolo_detections") if s.get("total_yolo_detections") is not None else (len(latest_a1.get("detections", [])) if latest_a1.get("yolo_inference_ran") else 0))
        gemini_cnt = int(s.get("total_gemini_observations") if s.get("total_gemini_observations") is not None else (len(latest_a1.get("gemini_observations") or []) or s.get("gemini_hazard_count", 0)))
        craters = int(s.get("craters") if s.get("craters") is not None else s.get("crater_count", 0))
        boulders = int(s.get("boulders") if s.get("boulders") is not None else s.get("boulder_count", 0))
        rocks = int(s.get("rocks") if s.get("rocks") is not None else s.get("rock_count", 0))
        unknown = int(s.get("unknown_features") if s.get("unknown_features") is not None else s.get("surface_hazard_count", 0))
        total_active = int(s.get("total_detections") if s.get("total_detections") is not None else s.get("total_hazards", 0))

        site_cards = _build_a1_site_explanations(latest_a1)
        site_names = [sc["display_name"] for sc in site_cards]
        status_word = str(latest_a1.get("service_statuses", {}).get("combined_analysis") or latest_a1.get("status") or "complete").lower()

        lines: list[str] = [
            f"Your lunar surface analysis ({latest_a1['analysis_id']}) on '{fname}' ({iw} by {ih} pixels) is {status_word}.",
            model_text,
            (
                f"In total, {total_active} active hazard detection(s) were recorded: YOLO produced {yolo_cnt} detection(s) "
                f"and Gemini Vision recorded {gemini_cnt} separate visual observation(s)."
                if total_active > 0 or gemini_cnt > 0 or yolo_cnt > 0
                else "No hazards could be detected in this run."
            ),
        ]

        if total_active > 0:
            major_cnt = int(s.get("total_major_hazards", 0))
            small_cnt = int(s.get("small_hazards", 0))
            lines.append(
                f"This includes {major_cnt} major hazard(s) and {small_cnt} smaller feature(s): "
                f"{craters} crater(s), {boulders} boulder(s), {rocks} rock(s), and {unknown} other or uncertain surface feature(s)."
            )

        rejected_sites = latest_a1.get("rejected_candidates") or []
        if rejected_sites:
            first_rej = rejected_sites[0]
            r_reason = (first_rej.get("validation") or {}).get("reasons", ["overlaps a major hazard exclusion zone"])[0]
            lines.append(
                f"For safety, {len(rejected_sites)} evaluated terrain patch(es) were rejected or marked {first_rej.get('status', 'high_concern').replace('_', ' ')} instead of green candidates — for example, {first_rej.get('display_name')}: {r_reason}"
            )

        if len(site_cards) == 0:
            lines.append(
                "No preliminary candidate region passed the major-hazard exclusion checks in this image. We should not treat any area here as a confirmed landing spot without DEM validation."
            )
        else:
            lines.append(
                f"Only {len(site_cards)} preliminary candidate region(s) cleared the hazard exclusion buffers: {', '.join(site_names)}."
            )
            ranked = sorted(
                site_cards,
                key=lambda sc: (sc["nearby_hazard_count"], -(sc["nearest_hazard_px"] or 0.0)),
            )
            safest_cand = ranked[0]
            lines.append(
                f"Among the cleared candidates, {safest_cand['display_name']} currently has the fewest nearby hazards ({safest_cand['nearby_hazard_count']}, nearest hazard edge {safest_cand['nearest_hazard_px']} pixels away)."
            )
            for other in ranked[1:]:
                c_txt = other["concerns"][0] if other["concerns"] else "requires closer inspection around nearby features."
                lines.append(
                    f"{other['display_name']} has {other['nearby_hazard_count']} nearby hazard(s) and should be inspected carefully: {c_txt}"
                )

        lines.append(
            "Remember, these are 2D image observations only. We are still missing real elevation and slope measurements, which cannot be calculated from a regular photo."
        )
        lines.append("The next step is to open Agent 2 and upload a lunar DEM so we can measure real slopes in 3D.")

        return {
            "agent_id": key,
            "agent_name": profile["agent_name"],
            "has_results": True,
            "analysis_id": latest_a1["analysis_id"],
            "status": latest_a1.get("service_statuses", {}).get("combined_analysis") or latest_a1.get("status"),
            "model_status_text": model_text,
            "explanation": "\n\n".join(lines),
            "site_explanations": site_cards,
            "summary": s,
            "models": latest_a1.get("models") or {},
            "missing_data": snapshot["missing_data"],
            "warnings": latest_a1.get("warnings") or [],
            "limitations": latest_a1.get("limitations") or [],
            "next_step": "Proceed to Agent 2 (3D Reconstruction) with DEM elevation data.",
        }

    # For A2..A7, narrate their live SQLite snapshot cleanly in simple natural English
    has_res = snapshot["status"] not in {"Awaiting Image", "DEM Missing", "Not Run Yet", "Awaiting Risk Run", "Awaiting Generation", "Awaiting Comparison", "Awaiting Data"}
    missing_clause = (
        f" Missing information: {', '.join(snapshot['missing_data'])}."
        if snapshot["missing_data"]
        else " No missing prerequisites detected for this stage."
    )
    return {
        "agent_id": key,
        "agent_name": profile["agent_name"],
        "has_results": has_res,
        "analysis_id": snapshot["analysis_id"],
        "status": snapshot["status"],
        "model_status_text": None,
        "explanation": (
            f"{snapshot['live_status_note']}{missing_clause}\n\nNext step: {profile['next_step']}"
            if snapshot["live_status_note"]
            else f"{profile['what_it_does']} Next step: {profile['next_step']}"
        ),
        "site_explanations": [],
        "summary": snapshot["raw_summary"],
        "missing_data": snapshot["missing_data"],
        "warnings": snapshot["warnings"],
        "limitations": AGENT_KNOWLEDGE_BASE.get(key, {}).get("limitations", []),
        "next_step": profile["next_step"],
    }


def answer_pari_guide_question(
    agent_id: str,
    question: str,
    site_id: str = "alpha",
    analysis_id: Optional[str] = None,
    client_status: Optional[str] = None,
) -> dict[str, Any]:
    """Answer user questions about the active agent or live results in simple, natural English."""
    clean_q = " ".join((question or "").strip().split())
    if not clean_q:
        raise ValueError("Please enter a question for PARI.")

    key = normalize_agent_key(agent_id)
    profile = AGENT_GUIDE_PROFILES[key]
    snapshot = _gather_live_mission_snapshot(key, site_id=site_id, analysis_id=analysis_id, client_status=client_status)
    res_narr = build_pari_results_explanation(key, analysis_id=analysis_id, site_id=site_id, client_status=client_status)
    low = clean_q.lower()

    # Grounded numerical & A1 live-result Q&A (never uses LLM guesswork for counts/sites!)
    if key in {"A1", "mission-control"}:
        a1_data = (get_a1_result(analysis_id) if analysis_id and analysis_id.startswith("A1") else None) or (
            list_a1_results(limit=1)[0] if list_a1_results(limit=1) else None
        )
        s = (a1_data or {}).get("summary") or {}
        sites = res_narr.get("site_explanations") or []

        if any(k in low for k in ("explain these results", "explain the results", "explain results", "what did agent 1 find", "summarize results")):
            return {
                "answer": res_narr["explanation"],
                "source_engine": "pari_live_results",
                "agent_id": key,
                "analysis_id": res_narr["analysis_id"],
                "missing_data": res_narr["missing_data"],
            }
        if any(k in low for k in ("reject", "high concern", "blocked", "exclusion", "why no candidate")):
            rej = (a1_data or {}).get("rejected_candidates") or []
            if rej:
                msg_parts = [
                    f"{r.get('display_name')} ({r.get('status', '').replace('_', ' ').upper()}): {(r.get('validation') or {}).get('reasons', ['Near hazard'])[0]}"
                    for r in rej[:3]
                ]
                ans = "Regions were blocked because they failed major-hazard or exclusion-buffer safety checks: " + " | ".join(msg_parts)
            else:
                ans = "All passing candidates cleared major hazard exclusion buffers, though DEM elevation and slope checks are still required."
            return {"answer": ans, "source_engine": "pari_live_results", "agent_id": key, "analysis_id": res_narr["analysis_id"], "missing_data": res_narr["missing_data"]}
        if any(k in low for k in ("is yolo", "yolo model installed", "did yolo detect", "yolo status", "yolo")):
            yolo_cnt = int(s.get("total_yolo_detections", 0)) if a1_data else 0
            a1_h = build_a1_health()["yolo_model"]
            if a1_data and a1_data.get("yolo_inference_ran"):
                ans = (
                    f"Yes, YOLO ({a1_h.get('model_name')}, architecture {a1_h.get('architecture')}, "
                    f"lunar trained={a1_h.get('lunar_trained')}) processed this image and detected {yolo_cnt} hazard(s). "
                    f"Gemini separately recorded {s.get('total_gemini_observations', 0)} observation(s)."
                )
            elif a1_h.get("model_available"):
                ans = f"YOLO ({a1_h.get('model_name')}) is installed and ready ({a1_h.get('lifecycle_status')}), awaiting an uploaded image analysis."
            else:
                ans = res_narr.get("model_status_text") or "YOLO model weights are not installed."
            return {
                "answer": ans,
                "source_engine": "pari_live_results",
                "agent_id": key,
                "analysis_id": res_narr["analysis_id"],
                "missing_data": res_narr["missing_data"],
            }
        if any(k in low for k in ("how many hazard", "total hazard", "how many detect")):
            if not a1_data:
                ans = "No lunar image has been analysed yet, so 0 hazards are recorded."
            else:
                ans = (
                    f"Analysis {a1_data['analysis_id']} recorded {s.get('total_detections', s.get('total_hazards', 0))} active detection(s): "
                    f"{s.get('craters', s.get('crater_count', 0))} crater(s), {s.get('boulders', s.get('boulder_count', 0))} boulder(s), "
                    f"{s.get('rocks', s.get('rock_count', 0))} rock(s), and {s.get('unknown_features', 0)} other/uncertain feature(s). "
                    f"(YOLO detections: {s.get('total_yolo_detections', 0)}, Gemini observations: {s.get('total_gemini_observations', 0)})."
                )
            return {
                "answer": ans,
                "source_engine": "pari_live_results",
                "agent_id": key,
                "analysis_id": res_narr["analysis_id"],
                "missing_data": res_narr["missing_data"],
            }
        if any(k in low for k in ("how many crater", "crater count", "craters identified")):
            ans = (
                f"Agent 1 identified {s.get('craters', s.get('crater_count', 0))} crater(s) in analysis {a1_data['analysis_id']}."
                if a1_data
                else "No analysis has been run yet, so crater count is 0."
            )
            return {"answer": ans, "source_engine": "pari_live_results", "agent_id": key, "analysis_id": res_narr["analysis_id"], "missing_data": res_narr["missing_data"]}
        if any(k in low for k in ("what did gemini", "gemini find", "gemini observation")):
            if not a1_data:
                ans = "No image analysis is loaded yet for Gemini observations."
            else:
                g_text = (a1_data.get("terrain_summary") or {}).get("overall_summary") or (a1_data.get("ai_explanation") or {}).get("explanation") or "Gemini was unavailable or skipped."
                ans = f"Gemini Vision recorded {s.get('total_gemini_observations', 0)} observation(s). Summary: {g_text}"
            return {"answer": ans, "source_engine": "pari_live_results", "agent_id": key, "analysis_id": res_narr["analysis_id"], "missing_data": res_narr["missing_data"]}
        if any(k in low for k in ("fewer nearby hazard", "compare", "safest site", "which site")):
            if not sites:
                ans = "No candidate landing sites were identified in the current analysis."
            else:
                ranked = sorted(sites, key=lambda sc: (sc["nearby_hazard_count"], -(sc["nearest_hazard_px"] or 0.0)))
                parts = [f"{sc['display_name']} ({sc['nearby_hazard_count']} nearby hazard(s), nearest {sc['nearest_hazard_px']} px)" for sc in ranked]
                ans = (
                    f"{ranked[0]['display_name']} has the fewest nearby detected hazards ({ranked[0]['nearby_hazard_count']}). "
                    f"Full comparison: {'; '.join(parts)}. All candidates still need DEM slope checks in Agent 2."
                )
            return {"answer": ans, "source_engine": "pari_live_results", "agent_id": key, "analysis_id": res_narr["analysis_id"], "missing_data": res_narr["missing_data"]}
        for target_site in ("alpha", "beta", "gamma"):
            if target_site in low:
                matched = [sc for sc in sites if target_site in sc["display_name"].lower()]
                ans = matched[0]["spoken_summary"] if matched else f"Site {target_site.title()} was not identified in the current analysis."
                return {"answer": ans, "source_engine": "pari_live_results", "agent_id": key, "analysis_id": res_narr["analysis_id"], "missing_data": res_narr["missing_data"]}
        if "partial" in low and a1_data:
            yolo_st = ((a1_data.get("models") or {}).get("yolo") or {}).get("status", "unknown")
            gem_st = ((a1_data.get("models") or {}).get("gemini") or {}).get("status", "unknown")
            ans = f"Combined analysis shows {a1_data.get('service_statuses', {}).get('combined_analysis')}: YOLO detector is '{yolo_st}' and Gemini Vision is '{gem_st}'."
            return {"answer": ans, "source_engine": "pari_live_results", "agent_id": key, "analysis_id": res_narr["analysis_id"], "missing_data": res_narr["missing_data"]}

    # Fast deterministic answers for clear glossary or workflow questions

    # Fast deterministic answers for clear glossary or workflow questions
    if any(k in low for k in ("what is a dem", "what does dem mean", "what is dem")):
        return {
            "answer": PLAIN_ENGLISH_GLOSSARY["dem"],
            "source_engine": "pari_glossary",
            "agent_id": key,
            "analysis_id": snapshot["analysis_id"],
            "missing_data": snapshot["missing_data"],
        }
    if "slope" in low and ("what" in low or "mean" in low) and "this" not in low and "site" not in low:
        return {
            "answer": PLAIN_ENGLISH_GLOSSARY["slope"],
            "source_engine": "pari_glossary",
            "agent_id": key,
            "analysis_id": snapshot["analysis_id"],
            "missing_data": snapshot["missing_data"],
        }
    if any(k in low for k in ("purpose of this agent", "what does this agent do", "what is this agent")):
        return {
            "answer": f"{profile['what_it_does']} {snapshot['live_status_note'] or ''}".strip(),
            "source_engine": "pari_agent_guide",
            "agent_id": key,
            "analysis_id": snapshot["analysis_id"],
            "missing_data": snapshot["missing_data"],
        }
    if any(k in low for k in ("what should i do next", "next step", "what happens next")):
        missing_txt = (
            f" Missing first: {', '.join(snapshot['missing_data'])}."
            if snapshot["missing_data"]
            else ""
        )
        return {
            "answer": f"{profile['next_step']}{missing_txt}",
            "source_engine": "pari_agent_guide",
            "agent_id": key,
            "analysis_id": snapshot["analysis_id"],
            "missing_data": snapshot["missing_data"],
        }
    if any(k in low for k in ("incomplete", "missing", "not installed", "why no")):
        if snapshot["missing_data"]:
            return {
                "answer": (
                    f"Right now, {profile['agent_name']} is missing: {', '.join(snapshot['missing_data'])}. "
                    f"{snapshot['live_status_note']}"
                ),
                "source_engine": "pari_live_context",
                "agent_id": key,
                "analysis_id": snapshot["analysis_id"],
                "missing_data": snapshot["missing_data"],
            }

    kb_entry = AGENT_KNOWLEDGE_BASE.get(key, {})
    context_payload = {
        "active_agent": key,
        "agent_name": profile["agent_name"],
        "purpose": profile["what_it_does"],
        "next_step": profile["next_step"],
        "status": snapshot["status"],
        "live_status_note": snapshot["live_status_note"],
        "missing_data": snapshot["missing_data"],
        "agent_kb_limitations": kb_entry.get("limitations", []),
        "actual_results": snapshot["raw_summary"],
    }

    system_prompt = (
        "You are PARI, the friendly personal mission guide inside LUNAR ECHO.\n"
        "Answer the user's question in simple, warm, natural English using short sentences.\n"
        "RULES:\n"
        "1. Avoid heavy technical jargon—explain concepts clearly for anyone to understand.\n"
        "2. Base every metric, site status, and observation strictly on Context JSON below.\n"
        "3. Never invent numbers, coordinates, slopes, or risk scores. If data is missing, say so plainly.\n"
        "4. Keep replies concise (2 to 5 short sentences)."
    )
    user_msg = f"Context JSON:\n{json.dumps(context_payload, default=str)[:3200]}\n\nUser Question: {clean_q}"

    # 1. Try local Ollama qwen3:4b first OR Gemini if configured cleanly (use Gemini if API key present for fast interactive guide, fallback to Ollama, then deterministic)
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if api_key:
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=20000))
            model_name = GEMINI_MODEL.removeprefix("models/").strip() or "gemini-2.5-flash"
            for cand_model in (model_name, "gemini-3.7-flash"):
                try:
                    resp = client.models.generate_content(
                        model=cand_model,
                        contents=f"{system_prompt}\n\n{user_msg}",
                        config=types.GenerateContentConfig(temperature=0.2, max_output_tokens=260),
                    )
                    txt = (resp.text or "").strip()
                    if txt:
                        return {
                            "answer": txt,
                            "source_engine": f"gemini:{cand_model}",
                            "agent_id": key,
                            "analysis_id": snapshot["analysis_id"],
                            "missing_data": snapshot["missing_data"],
                        }
                except Exception:
                    continue
        except Exception:
            pass

    # 2. Local offline Ollama fallback
    try:
        with httpx.Client(timeout=25.0, trust_env=False) as client:
            resp = client.post(
                f"{OLLAMA_BASE_URL.rstrip('/')}/api/chat",
                json={
                    "model": OLLAMA_MODEL,
                    "stream": False,
                    "think": False,
                    "keep_alive": "30m",
                    "options": {"num_predict": 180, "temperature": 0.2},
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_msg},
                    ],
                },
            )
            resp.raise_for_status()
            txt = (resp.json().get("message", {}).get("content") or "").strip()
            if txt:
                return {
                    "answer": txt,
                    "source_engine": f"ollama:{OLLAMA_MODEL}",
                    "agent_id": key,
                    "analysis_id": snapshot["analysis_id"],
                    "missing_data": snapshot["missing_data"],
                }
    except Exception:
        pass

    # 3. Deterministic offline fallback using actual SQLite context (never fails!)
    fallback = f"{profile['what_it_does']} {snapshot['live_status_note']}"
    if snapshot["missing_data"]:
        fallback += f" Right now, it still needs: {', '.join(snapshot['missing_data'])}."
    else:
        fallback += f" Next step: {profile['next_step']}"
    return {
        "answer": fallback.strip(),
        "source_engine": "deterministic_live_context",
        "agent_id": key,
        "analysis_id": snapshot["analysis_id"],
        "missing_data": snapshot["missing_data"],
    }
