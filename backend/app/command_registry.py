from __future__ import annotations

from typing import Literal, TypedDict


ApprovedCommandId = Literal[
    "none",
    "open_mission_control",
    "open_agent_a1",
    "open_agent_a2",
    "open_agent_a3",
    "open_agent_a4",
    "open_agent_a5",
    "open_agent_a6",
    "open_agent_a7",
    "open_evidence_centre",
    "open_settings",
    "open_public_landing",
    "select_landing_site",
    "run_available_analysis",
    "compare_landing_sites",
    "explain_current_page",
    "explain_current_agent",
    "retrieve_evidence",
    "repeat_last_explanation",
    "return_to_previous_page",
    "stop_speaking",
]


class CommandSpec(TypedDict):
    id: ApprovedCommandId
    label: str
    description: str
    target_section: str | None
    requires_confirmation: bool
    allowed_params: list[str]


COMMAND_REGISTRY: dict[str, CommandSpec] = {
    "open_mission_control": {
        "id": "open_mission_control",
        "label": "Open Mission Control",
        "description": "Navigate to the primary Mission Control dashboard view.",
        "target_section": "mission-control",
        "requires_confirmation": False,
        "allowed_params": [],
    },
    "open_agent_a1": {
        "id": "open_agent_a1",
        "label": "Open A1 Terrain Intelligence",
        "description": "Open Agent A1 (Terrain Intelligence Agent) module page.",
        "target_section": "a1",
        "requires_confirmation": False,
        "allowed_params": [],
    },
    "open_agent_a2": {
        "id": "open_agent_a2",
        "label": "Open A2 3D Reconstruction",
        "description": "Open Agent A2 (3D Reconstruction Agent) module page.",
        "target_section": "a2",
        "requires_confirmation": False,
        "allowed_params": [],
    },
    "open_agent_a3": {
        "id": "open_agent_a3",
        "label": "Open A3 Descent Simulation",
        "description": "Open Agent A3 (Descent Simulation Agent) module page.",
        "target_section": "a3",
        "requires_confirmation": False,
        "allowed_params": [],
    },
    "open_agent_a4": {
        "id": "open_agent_a4",
        "label": "Open A4 Plume Intelligence",
        "description": "Open Agent A4 (Plume Intelligence Agent) module page.",
        "target_section": "a4",
        "requires_confirmation": False,
        "allowed_params": [],
    },
    "open_agent_a5": {
        "id": "open_agent_a5",
        "label": "Open A5 Risk Assessment",
        "description": "Open Agent A5 (Risk Assessment Agent) module page.",
        "target_section": "a5",
        "requires_confirmation": False,
        "allowed_params": [],
    },
    "open_agent_a6": {
        "id": "open_agent_a6",
        "label": "Open A6 Explainability and Voice",
        "description": "Open Agent A6 (Explainability & Voice Agent / PARI) module page.",
        "target_section": "a6",
        "requires_confirmation": False,
        "allowed_params": [],
    },
    "open_agent_a7": {
        "id": "open_agent_a7",
        "label": "Open A7 Decision and Recommendation",
        "description": "Open Agent A7 (Decision & Recommendation Agent) module page.",
        "target_section": "a7",
        "requires_confirmation": False,
        "allowed_params": [],
    },
    "open_evidence_centre": {
        "id": "open_evidence_centre",
        "label": "Open Mission Evidence Centre",
        "description": "Open the persistent SQLite Mission Evidence Centre ledger.",
        "target_section": "evidence-centre",
        "requires_confirmation": False,
        "allowed_params": [],
    },
    "open_settings": {
        "id": "open_settings",
        "label": "Open Settings",
        "description": "Open Settings & Local System Health diagnostics.",
        "target_section": "settings",
        "requires_confirmation": False,
        "allowed_params": [],
    },
    "open_public_landing": {
        "id": "open_public_landing",
        "label": "Open Public Landing Page",
        "description": "Return to the public LUNAR ECHO 3D landing showcase.",
        "target_section": "landing",
        "requires_confirmation": False,
        "allowed_params": [],
    },
    "select_landing_site": {
        "id": "select_landing_site",
        "label": "Select landing site",
        "description": "Select candidate landing site alpha, beta, or gamma and persist selection.",
        "target_section": None,
        "requires_confirmation": False,
        "allowed_params": ["site_id"],
    },
    "run_available_analysis": {
        "id": "run_available_analysis",
        "label": "Run available analysis",
        "description": "Request running available Phase 1 diagnostics/checks (requires human confirmation; A1-A7 compute pending Phase 2).",
        "target_section": None,
        "requires_confirmation": True,
        "allowed_params": ["scope"],
    },
    "compare_landing_sites": {
        "id": "compare_landing_sites",
        "label": "Compare landing sites",
        "description": "Compare Site Alpha, Site Beta, and Site Gamma sample risk profiles.",
        "target_section": "mission-control",
        "requires_confirmation": False,
        "allowed_params": [],
    },
    "explain_current_page": {
        "id": "explain_current_page",
        "label": "Explain current page",
        "description": "Summarize the active Mission Console section and its purpose.",
        "target_section": None,
        "requires_confirmation": False,
        "allowed_params": [],
    },
    "explain_current_agent": {
        "id": "explain_current_agent",
        "label": "Explain current agent",
        "description": "Explain the active or referenced agent from the local knowledge base.",
        "target_section": None,
        "requires_confirmation": False,
        "allowed_params": ["agent_code"],
    },
    "retrieve_evidence": {
        "id": "retrieve_evidence",
        "label": "Retrieve evidence",
        "description": "Query and summarize records from the SQLite Mission Evidence Centre.",
        "target_section": "evidence-centre",
        "requires_confirmation": False,
        "allowed_params": ["site_id"],
    },
    "repeat_last_explanation": {
        "id": "repeat_last_explanation",
        "label": "Repeat last explanation",
        "description": "Repeat the previous PARI response text and audio.",
        "target_section": None,
        "requires_confirmation": False,
        "allowed_params": [],
    },
    "return_to_previous_page": {
        "id": "return_to_previous_page",
        "label": "Return to previous page",
        "description": "Return to the previously visited Mission Console page.",
        "target_section": None,
        "requires_confirmation": False,
        "allowed_params": [],
    },
    "stop_speaking": {
        "id": "stop_speaking",
        "label": "Stop speaking",
        "description": "Stop active PARI voice playback immediately.",
        "target_section": None,
        "requires_confirmation": False,
        "allowed_params": [],
    },
}

APPROVED_COMMAND_IDS = set(COMMAND_REGISTRY.keys()) | {"none"}
VALID_SITE_IDS = {"alpha", "beta", "gamma"}


def validate_command_payload(command_id: str, params: dict | None) -> tuple[str, dict]:
    """Enforce strict allowlist validation on commands returned by Ollama or heuristics."""
    clean_id = (command_id or "none").strip()
    if clean_id not in APPROVED_COMMAND_IDS:
        return "none", {}

    if clean_id == "none":
        return "none", {}

    spec = COMMAND_REGISTRY[clean_id]
    safe_params: dict[str, str] = {}
    raw_params = params or {}

    if clean_id == "select_landing_site":
        site = str(raw_params.get("site_id", "")).strip().lower()
        if site not in VALID_SITE_IDS:
            return "none", {}
        safe_params["site_id"] = site
    elif clean_id == "explain_current_agent":
        agent = str(raw_params.get("agent_code", "")).strip().upper()
        if agent in {"A1", "A2", "A3", "A4", "A5", "A6", "A7"}:
            safe_params["agent_code"] = agent
    elif clean_id == "retrieve_evidence":
        site = str(raw_params.get("site_id", "")).strip().lower()
        if site in VALID_SITE_IDS:
            safe_params["site_id"] = site
    elif clean_id == "run_available_analysis":
        safe_params["scope"] = "phase1_health_and_evidence_check"

    return clean_id, safe_params
