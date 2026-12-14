from __future__ import annotations

from typing import TypedDict


class AgentKnowledgeEntry(TypedDict):
    code: str
    section_id: str
    name: str
    purpose: str
    responsibilities: list[str]
    inputs: list[str]
    outputs: list[str]
    dependencies: list[str]
    limitations: list[str]
    implementation_status: str
    evidence_classification: dict[str, str]


AGENT_KNOWLEDGE_BASE: dict[str, AgentKnowledgeEntry] = {
    "A1": {
        "code": "A1",
        "section_id": "a1",
        "name": "Terrain Intelligence Agent",
        "purpose": "Identify and analyze potential lunar landing hazards from surface imagery and elevation data.",
        "responsibilities": [
            "Detect boulders, craters, and hazardous slopes across candidate landing regions.",
            "Estimate feature coordinates and rough dimensions where source resolution permits.",
            "Generate structured hazard overlays and detection confidence annotations.",
        ],
        "inputs": [
            "Lunar orbital surface imagery (e.g., LROC NAC tiles or local sample images)",
            "Digital Elevation Model (DEM) / slope grid data (e.g., LOLA DTM)",
            "Candidate landing site bounding coordinates",
        ],
        "outputs": [
            "Detected boulder and crater hazard coordinates",
            "Slope and roughness hazard mask layers",
            "Confidence annotations and data-gap/shadow flags for A2, A5, and Evidence Centre",
        ],
        "dependencies": ["Local terrain dataset files", "OpenCV / CV detection pipeline (Phase 2)"],
        "limitations": [
            "Cannot see inside deep optical shadows when imagery lacks illumination.",
            "Sub-pixel boulders below imagery resolution cannot be reliably measured.",
            "Scientific CV inference is not yet active in this build; current site values are illustrative samples.",
        ],
        "implementation_status": "UI placeholder and API contract staged; automated CV terrain processing pending Phase 2.",
        "evidence_classification": {
            "measured": "Orbital imagery pixel intensity and DEM elevation samples when real LROC/LOLA tiles are loaded.",
            "inferred": "Boulder/crater classifications and confidence scores from CV models.",
            "simulated": "Current Site Alpha/Beta/Gamma hazard counts in the demonstration dataset.",
            "assumed": "Default boulder size thresholds when sub-pixel resolution is limited.",
        },
    },
    "A2": {
        "code": "A2",
        "section_id": "a2",
        "name": "3D Reconstruction Agent",
        "purpose": "Transform 2D lunar imagery, DEM heightfields, and A1 hazard outputs into an interactive 3D digital twin.",
        "responsibilities": [
            "Co-register optical lunar imagery with DEM elevation arrays.",
            "Build 3D terrain geometry showing craters, ridges, slopes, and A1 hazard overlays.",
            "Support visual terrain inspection across candidate landing footprints.",
        ],
        "inputs": [
            "Calibrated lunar surface imagery",
            "Elevation / slope grids",
            "A1 Terrain Intelligence hazard masks and feature coordinates",
        ],
        "outputs": [
            "3D elevation mesh and surface texture layers",
            "Aligned A1 hazard and slope visual overlays for Mission Control and A3",
        ],
        "dependencies": ["A1 hazard overlays (for semantic hazard pinning)", "Local DEM/imagery tiles", "Three.js renderer"],
        "limitations": [
            "3D reconstruction fidelity is bounded by source DEM resolution.",
            "Procedural demo terrain on the presentation site does not represent flight-certified telemetry.",
            "Automated Phase 2 DEM-to-mesh pipeline is currently staged as a contract.",
        ],
        "implementation_status": "UI placeholder and API contract staged; procedural 3D preview exists on public site, live A2 ingestion pending Phase 2.",
        "evidence_classification": {
            "measured": "DEM elevation postings when orbital DTM is supplied.",
            "inferred": "Interpolated slope normals between sparse elevation postings.",
            "simulated": "Procedural 3D craters and surface roughness shown in demonstration scenes.",
            "assumed": "Vertical exaggeration or default albedo when photometric calibration is absent.",
        },
    },
    "A3": {
        "code": "A3",
        "section_id": "a3",
        "name": "Descent Simulation Agent",
        "purpose": "Simulate simplified lander approach trajectories and evaluate landing-footprint overlap against terrain hazards.",
        "responsibilities": [
            "Model simplified approach geometry and target touchdown coordinates.",
            "Evaluate shifted touchdown dispersion ellipses around nominal aimpoints.",
            "Identify overlap between the landing footprint and A1 hazard zones.",
        ],
        "inputs": [
            "Target touchdown coordinates and dispersion radius",
            "A1 hazard masks and A2 terrain elevation profile",
            "Simplified descent trajectory parameters",
        ],
        "outputs": [
            "Simplified trajectory waypoints and touchdown dispersion footprints",
            "Footprint-to-hazard overlap flags passed to A5 Risk Assessment",
        ],
        "dependencies": ["A1 hazard coordinates", "A2 slope/elevation geometry"],
        "limitations": [
            "Does not perform flight-certified 6-DOF GNC or real-time spacecraft dynamics.",
            "Outputs represent simplified geometric scenario comparisons only.",
        ],
        "implementation_status": "UI placeholder and API contract staged; trajectory physics integration pending Phase 2.",
        "evidence_classification": {
            "measured": "None in Phase 1.",
            "inferred": "Footprint hazard intersections derived against A1/A2 layers.",
            "simulated": "Nominal vs. shifted touchdown dispersion scenarios.",
            "assumed": "Simplified dispersion ellipse radii and descent corridor angles.",
        },
    },
    "A4": {
        "code": "A4",
        "section_id": "a4",
        "name": "Plume Intelligence Agent",
        "purpose": "Explore simplified engine exhaust plume interactions with lunar regolith, dust dispersion, and nearby equipment exposure.",
        "responsibilities": [
            "Model simplified plume impingement cones during terminal descent.",
            "Visualize illustrative dust and ejecta dispersion zones.",
            "Estimate relative exposure zones for nearby rovers or instruments.",
        ],
        "inputs": [
            "Hover altitude and simplified thrust regime",
            "Surface regolith assumption and local slope from A2",
            "Nearby asset coordinates",
        ],
        "outputs": [
            "Illustrative ejecta dispersion radii and exposure tiers for A5 Risk Assessment",
        ],
        "dependencies": ["A2 terrain slope", "A3 terminal approach parameters"],
        "limitations": [
            "Simplified visual/analytical approximation; not a rarefied gas CFD / DSMC flight simulation.",
            "Regolith cohesion and particle size distributions vary widely on the Moon.",
        ],
        "implementation_status": "UI placeholder and API contract staged; Phase 2 parameter solver pending.",
        "evidence_classification": {
            "measured": "None.",
            "inferred": "Relative equipment exposure bands under simplified assumptions.",
            "simulated": "Plume dispersion cones and dust backscatter comparisons.",
            "assumed": "Uniform regolith grain properties and simplified thrust profiles.",
        },
    },
    "A5": {
        "code": "A5",
        "section_id": "a5",
        "name": "Risk Assessment Agent",
        "purpose": "Fuse terrain, descent, plume, and uncertainty signals into a transparent multi-factor risk breakdown.",
        "responsibilities": [
            "Combine A1 terrain hazards, A3 touchdown overlap, and A4 plume exposure.",
            "Track missing evidence, optical shadow gaps, and parameter uncertainty.",
            "Produce transparent per-factor risk comparisons for A7.",
        ],
        "inputs": [
            "A1 terrain hazard & slope summary",
            "A3 footprint overlap results",
            "A4 plume exposure estimates",
        ],
        "outputs": [
            "Transparent factor-by-factor risk matrix and uncertainty flags",
            "Structured risk evidence entries stored in Mission Evidence Centre",
        ],
        "dependencies": ["A1", "A2", "A3", "A4", "Mission Evidence Centre"],
        "limitations": [
            "Qualitative/illustrative risk tiers depend directly on upstream data completeness.",
            "Not a probabilistic flight-safety certification score.",
        ],
        "implementation_status": "UI placeholder and sample risk matrix staged; Phase 2 multi-agent fusion pending.",
        "evidence_classification": {
            "measured": "Upstream imagery/DEM coverage ratios when real data is present.",
            "inferred": "Composite risk levels fused from deterministic rules.",
            "simulated": "Cross-site risk matrix in current sample dataset.",
            "assumed": "Relative factor weights and uncertainty margins.",
        },
    },
    "A6": {
        "code": "A6",
        "section_id": "a6",
        "name": "Explainability & Voice Agent (PARI)",
        "purpose": "Provide offline voice control, natural-language explanation, and evidence-grounded mission guidance via PARI.",
        "responsibilities": [
            "Operate offline microphone wake/STT, local Qwen3 4B reasoning, and local speech output.",
            "Navigate approved Mission Console views and cite Evidence Centre data.",
            "Explain agent capabilities, assumptions, limitations, and live system health honestly.",
        ],
        "inputs": [
            "Operator voice or text commands",
            "Agent Knowledge Base (A1–A7), live SQLite Evidence Centre, and System Health telemetry",
        ],
        "outputs": [
            "Validated UI navigation commands from an allowlisted registry",
            "Spoken and written explanations distinguishing measured, inferred, simulated, and assumed data",
        ],
        "dependencies": ["Ollama (qwen3:4b)", "Whisper.cpp / STT", "Piper TTS / Speaker", "openWakeWord", "FastAPI + SQLite"],
        "limitations": [
            "Cannot execute arbitrary shell commands, unapproved DOM actions, or autonomous spacecraft control.",
            "Never fabricates scientific results when upstream agents are in Phase 1 stub state.",
        ],
        "implementation_status": "Active local FastAPI + Ollama qwen3:4b controller; audio engine availability reported dynamically in /api/health.",
        "evidence_classification": {
            "measured": "Live localhost service probes (/api/health) and SQLite record counts.",
            "inferred": "Natural-language intent parsed by local Qwen3 4B.",
            "simulated": "Demo site telemetry and Phase 1 placeholder statuses.",
            "assumed": "Default conversational context when operator omits a target site.",
        },
    },
    "A7": {
        "code": "A7",
        "section_id": "a7",
        "name": "Decision & Recommendation Agent",
        "purpose": "Compare candidate landing sites using transparent rules and flag mandatory human review gates.",
        "responsibilities": [
            "Rank candidate sites from A5 multi-factor risk profiles and evidence sufficiency.",
            "Flag insufficient evidence or high-uncertainty candidates for further analysis.",
            "Require explicit human operator sign-off on mission recommendations.",
        ],
        "inputs": [
            "A5 risk breakdowns across Site Alpha, Beta, and Gamma",
            "Mission Evidence Centre confidence and coverage records",
        ],
        "outputs": [
            "Transparent candidate ranking and human-review checklist",
        ],
        "dependencies": ["A5 Risk Assessment", "Mission Evidence Centre", "Human operator confirmation"],
        "limitations": [
            "Advisory decision-support only; does not autonomously command a spacecraft or bypass human review.",
        ],
        "implementation_status": "UI placeholder and illustrative ranking staged; Phase 2 rule-engine integration pending.",
        "evidence_classification": {
            "measured": "None in Phase 1.",
            "inferred": "Candidate ordering from A5 risk rules.",
            "simulated": "Sample recommendation placing Site Alpha ahead of Beta and Gamma.",
            "assumed": "Equal mission priority assumptions across candidate criteria.",
        },
    },
}


def format_knowledge_summary_for_prompt() -> str:
    lines: list[str] = []
    for code, entry in AGENT_KNOWLEDGE_BASE.items():
        lines.append(
            f"- {code} ({entry['name']}): Purpose={entry['purpose']} | "
            f"Inputs={'; '.join(entry['inputs'])} | Outputs={'; '.join(entry['outputs'])} | "
            f"Dependencies={'; '.join(entry['dependencies'])} | "
            f"Status={entry['implementation_status']}"
        )
    return "\n".join(lines)
