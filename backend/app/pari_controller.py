from __future__ import annotations

import json
import re
from typing import Any

import httpx

from .agent_kb import AGENT_KNOWLEDGE_BASE
from .command_registry import COMMAND_REGISTRY, validate_command_payload
from .config import DEFAULT_MISSION_ID, OLLAMA_BASE_URL, OLLAMA_MODEL
from .database import get_connection, utc_now_iso
from .health import build_health_report
from .schemas import PariCommandRequest, PariCommandResponse
from .store import get_latest_agent_output

WAKE_PREFIX_RE = re.compile(r"^\s*(?:hey[\s,]+)?pari[\s,:;-]*", re.IGNORECASE)
THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


def _strip_wake_prefix(text: str) -> tuple[str, bool]:
    stripped = text.strip()
    if WAKE_PREFIX_RE.match(stripped):
        cleaned = WAKE_PREFIX_RE.sub("", stripped, count=1).strip()
        return (cleaned or stripped), True
    return stripped, False


def _load_context_from_sqlite() -> dict[str, Any]:
    with get_connection() as conn:
        mission = conn.execute(
            "SELECT * FROM missions WHERE mission_id = ?",
            (DEFAULT_MISSION_ID,),
        ).fetchone()
        sites = conn.execute(
            "SELECT id, candidate_id, name, risk_classification, mean_slope, detected_hazards "
            "FROM candidate_sites WHERE mission_id = ? ORDER BY candidate_id ASC",
            (DEFAULT_MISSION_ID,),
        ).fetchall()
        evidence = conn.execute(
            "SELECT id, site_id, agent_code, finding, confidence "
            "FROM evidence_entries WHERE mission_id = ? ORDER BY id DESC LIMIT 6",
            (DEFAULT_MISSION_ID,),
        ).fetchall()
        history = conn.execute(
            "SELECT command_text, response_text, command_id "
            "FROM pari_logs ORDER BY id DESC LIMIT 4"
        ).fetchall()

    return {
        "mission": dict(mission) if mission else {},
        "sites": [dict(s) for s in sites],
        "evidence": [dict(e) for e in evidence],
        "history": list(reversed([dict(h) for h in history])),
    }


def _save_pari_turn(
    command_text: str,
    response_text: str,
    suggested_section: str | None,
    suggested_label: str | None,
    command_id: str,
) -> str:
    now = utc_now_iso()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO pari_logs (
                command_text, response_text, suggested_section, suggested_label, command_id, created_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (command_text, response_text, suggested_section, suggested_label, command_id, now),
        )
    return now


def _persist_site_selection(site_id: str) -> bool:
    now = utc_now_iso()
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id FROM candidate_sites WHERE id = ? AND mission_id = ?",
            (site_id, DEFAULT_MISSION_ID),
        ).fetchone()
        if not row:
            return False
        conn.execute(
            "UPDATE missions SET selected_site_id = ?, updated_at = ? WHERE mission_id = ?",
            (site_id, now, DEFAULT_MISSION_ID),
        )
    return True


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    cleaned = THINK_BLOCK_RE.sub("", raw_text).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        cleaned = cleaned[start : end + 1]
    return json.loads(cleaned)


def _detect_mentioned_agents(text: str, current_page: str, history: list[dict[str, Any]]) -> list[str]:
    found: list[str] = []
    lower = text.lower()
    mapping = [
        ("A1", ("a1", "agent one", "agent 1", "terrain")),
        ("A2", ("a2", "agent two", "agent 2", "reconstruction", "3d")),
        ("A3", ("a3", "agent three", "agent 3", "descent")),
        ("A4", ("a4", "agent four", "agent 4", "plume")),
        ("A5", ("a5", "agent five", "agent 5", "risk")),
        ("A6", ("a6", "agent six", "agent 6", "explainability", "voice", "pari")),
        ("A7", ("a7", "agent seven", "agent 7", "decision", "recommendation")),
    ]
    for code, terms in mapping:
        if any(t in lower for t in terms):
            found.append(code)

    if not found and current_page.lower() in {"a1", "a2", "a3", "a4", "a5", "a6", "a7"}:
        found.append(current_page.upper())

    if not found:
        for item in reversed(history):
            combined = (item.get("command_text", "") + " " + item.get("response_text", "")).lower()
            for code, terms in mapping:
                if any(t in combined for t in terms):
                    found.append(code)
                    break
            if found:
                break

    return found


PAGE_LABELS = {
    "landing": "Public Landing Page (/)",
    "mission-control": "Mission Control (/mission-control)",
    "a1": "A1 Terrain Intelligence Agent (/mission-console/a1)",
    "a2": "A2 3D Reconstruction Agent (/mission-console/a2)",
    "a3": "A3 Descent Simulation Agent (/mission-console/a3)",
    "a4": "A4 Plume Intelligence Agent (/mission-console/a4)",
    "a5": "A5 Risk Assessment Agent (/mission-console/a5)",
    "a6": "A6 Explainability & Voice Agent (/mission-console/a6)",
    "a7": "A7 Decision & Recommendation Agent (/mission-console/a7)",
    "evidence-centre": "Mission Evidence Centre (/mission-console/evidence-centre)",
    "settings": "Settings & Health Diagnostics (/mission-console/settings)",
}

_NAV_VERBS_RE = re.compile(r"\b(open|go\s+to|go\s+back|return\s+to|show|switch\s+to|launch|navigate\s+to)\b", re.IGNORECASE)
_QUESTION_WORDS_RE = re.compile(r"\b(explain|what|why|how|which|who|where|compare|purpose|describe|tell\s+me)\b|\?", re.IGNORECASE)


def _resolve_navigation_command(lowered: str) -> tuple[str, str] | None:
    """Resolve unambiguous navigation commands deterministically for instant JARVIS-style routing."""
    if not _NAV_VERBS_RE.search(lowered) or _QUESTION_WORDS_RE.search(lowered):
        return None

    route_patterns: list[tuple[str, str, str]] = [
        (r"\bmission\s+control\b", "open_mission_control", "Opening Mission Control, boss."),
        (r"\b(previous\s+page|last\s+page)\b|^go\s+back(?:\s+one\s+page)?\.?$", "return_to_previous_page", "Returning to the previous page, boss."),
        (r"\b(landing\s+page|public\s+site|home\s+page|home)\b", "open_public_landing", "Opening the public landing page, boss."),
        (r"\b(evidence\s+centre|evidence\s+center|mission\s+evidence)\b", "open_evidence_centre", "Opening the Mission Evidence Centre, boss."),
        (r"\bsettings\b", "open_settings", "Opening Settings, boss."),
        (r"\b(agent\s+one|agent\s+1|a\s*1|terrain\s+intelligence)\b", "open_agent_a1", "Opening Terrain Intelligence Agent, boss."),
        (r"\b(agent\s+two|agent\s+2|a\s*2|3d\s+reconstruction)\b", "open_agent_a2", "Opening 3D Reconstruction Agent, boss."),
        (r"\b(agent\s+three|agent\s+3|a\s*3|descent\s+simulation)\b", "open_agent_a3", "Opening Descent Simulation Agent, boss."),
        (r"\b(agent\s+four|agent\s+4|a\s*4|plume\s+intelligence)\b", "open_agent_a4", "Opening Plume Intelligence Agent, boss."),
        (r"\b(agent\s+five|agent\s+5|a\s*5|risk\s+assessment)\b", "open_agent_a5", "Opening Risk Assessment Agent, boss."),
        (r"\b(agent\s+six|agent\s+6|a\s*6|explainability(?:\s+and\s+voice)?)\b", "open_agent_a6", "Opening Explainability and Voice Agent, boss."),
        (r"\b(agent\s+seven|agent\s+7|a\s*7|decision(?:\s+and\s+recommendation)?)\b", "open_agent_a7", "Opening Decision and Recommendation Agent, boss."),
    ]
    for pattern, cmd_id, reply in route_patterns:
        if re.search(pattern, lowered):
            return cmd_id, reply
    return None


def _normalize_llm_command_id(raw_cmd: str) -> str:
    """Map common small-LLM command_id aliases back to canonical COMMAND_REGISTRY IDs."""
    c = (raw_cmd or "none").strip().lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "mission_control": "open_mission_control",
        "a1": "open_agent_a1",
        "open_a1": "open_agent_a1",
        "agent_a1": "open_agent_a1",
        "agent_1": "open_agent_a1",
        "a2": "open_agent_a2",
        "open_a2": "open_agent_a2",
        "agent_a2": "open_agent_a2",
        "agent_2": "open_agent_a2",
        "a3": "open_agent_a3",
        "open_a3": "open_agent_a3",
        "agent_a3": "open_agent_a3",
        "agent_3": "open_agent_a3",
        "a4": "open_agent_a4",
        "open_a4": "open_agent_a4",
        "agent_a4": "open_agent_a4",
        "agent_4": "open_agent_a4",
        "a5": "open_agent_a5",
        "open_a5": "open_agent_a5",
        "agent_a5": "open_agent_a5",
        "agent_5": "open_agent_a5",
        "a6": "open_agent_a6",
        "open_a6": "open_agent_a6",
        "agent_a6": "open_agent_a6",
        "agent_6": "open_agent_a6",
        "a7": "open_agent_a7",
        "open_a7": "open_agent_a7",
        "agent_a7": "open_agent_a7",
        "agent_7": "open_agent_a7",
        "evidence_centre": "open_evidence_centre",
        "settings": "open_settings",
        "landing": "open_public_landing",
        "previous_page": "return_to_previous_page",
    }
    return aliases.get(c, c)


def _build_compact_prompt(
    req: PariCommandRequest,
    cleaned_command: str,
    ctx: dict[str, Any],
    health_summary: dict[str, Any],
) -> str:
    lower = cleaned_command.lower()
    needs_site_ctx = any(
        k in lower for k in ("site", "alpha", "beta", "gamma", "compare", "risk", "evidence", "status")
    )

    relevant_agents = _detect_mentioned_agents(cleaned_command, req.current_page, ctx["history"])
    kb_lines: list[str] = []
    for code, entry in AGENT_KNOWLEDGE_BASE.items():
        if code in relevant_agents:
            kb_lines.append(
                f"{code} ({entry['name']}): {entry['purpose']} "
                f"Inputs: {'; '.join(entry['inputs'])}. "
                f"Outputs: {'; '.join(entry['outputs'])}. "
                f"Deps: {'; '.join(entry['dependencies'])}. "
                f"Status: {entry['implementation_status']}"
            )
        else:
            kb_lines.append(f"{code}: {entry['name']}")

    cmd_list = ", ".join(COMMAND_REGISTRY.keys())
    active_page_desc = PAGE_LABELS.get(req.current_page.lower(), req.current_page)

    extra_ctx = ""
    if needs_site_ctx:
        site_key = (req.selected_site_id or "alpha").lower()
        live_agent_summary: dict[str, Any] = {}
        for code in ("A1", "A2", "A3", "A4", "A5", "A7"):
            rec = get_latest_agent_output(code, site_id=site_key if code != "A7" else None)
            if rec:
                out = rec["output"]
                if code == "A1":
                    live_agent_summary["A1"] = f"craters={out.get('crater_count')}, boulders={out.get('boulder_count')}, status={rec['status']}"
                elif code == "A2":
                    live_agent_summary["A2"] = f"p95_slope={out.get('stats', {}).get('p95_slope_deg')}deg, sample_dem={out.get('is_sample_dem')}"
                elif code == "A3":
                    live_agent_summary["A3"] = f"outcome={out.get('outcome')}, td_slope={out.get('touchdown', {}).get('local_slope_deg')}deg"
                elif code == "A4":
                    live_agent_summary["A4"] = f"tier={out.get('overall_plume_tier')}, outer={out.get('zones_m', {}).get('outer_dispersion_radius_m')}m"
                elif code == "A5":
                    live_agent_summary["A5"] = f"risk={out.get('composite_risk_score')}/100 ({out.get('hazard_category')})"
                elif code == "A7":
                    live_agent_summary["A7"] = f"rec={out.get('recommended_site_id')} ({out.get('recommendation_status')})"
        extra_ctx = (
            f"\nSites(sample)={json.dumps(ctx['sites'])}"
            f"\nLiveAgentOutputs({site_key})={json.dumps(live_agent_summary)}"
            f"\nEvidence={json.dumps(ctx['evidence'][:3])}"
            f"\nHealth={json.dumps(health_summary)}"
        )

    return (
        "You are PARI, text-only explainability operator for LUNAR ECHO (voice temporarily paused). Reply JSON only:\n"
        '{"command_id":"<id|none>","params":{},"referenced_agent":"<A1..A7|null>","response_text":"<1-2 concise sentences>"}\n'
        f"IDs: none, {cmd_list}\n"
        "Map: Mission Control->open_mission_control; prev page/go back->return_to_previous_page; home/landing->open_public_landing; "
        "A1/Terrain->open_agent_a1; A2/3D->open_agent_a2; A3/Descent->open_agent_a3; A4/Plume->open_agent_a4; "
        "A5/Risk->open_agent_a5; A6/Explainability->open_agent_a6; A7/Decision->open_agent_a7; "
        "Evidence->open_evidence_centre; Settings->open_settings; select site->{site_id:alpha|beta|gamma}.\n"
        "Answer questions from Active page, Agent KB, and LiveAgentOutputs. Never invent numbers not in LiveAgentOutputs or Evidence.\n"
        "For navigation commands, set the exact open_agent_a1..a7 / open_mission_control / return_to_previous_page command_id and reply concisely ending with ', boss.' (e.g. 'Opening Terrain Intelligence Agent, boss.').\n"
        f"Active page={active_page_desc}, selected_site={req.selected_site_id}.{extra_ctx}\n"
        "Agents:\n" + "\n".join(kb_lines)
    )


def process_pari_command(req: PariCommandRequest) -> PariCommandResponse:
    raw_text = req.command_text.strip()
    cleaned_command, wake_word_detected = _strip_wake_prefix(raw_text)
    lowered = cleaned_command.lower()

    ctx = _load_context_from_sqlite()
    health = build_health_report()
    health_summary = {
        "overall": health.overall_status,
        "pari_full": health.pari_fully_operational,
        "db": f"{health.database.status}({health.database.evidence_count})",
        "ollama": f"{health.ai_runtime.status}:{OLLAMA_MODEL}={health.ai_runtime.required_model_available}",
        "stt": f"{health.speech_runtime.whisper_state}/{health.speech_runtime.stt_active_engine}",
        "tts": f"{health.speech_runtime.piper_state}/{health.speech_runtime.tts_active_engine}",
        "wakeword_model": health.speech_runtime.wakeword_model_state,
    }

    if re.search(r"^(?:stop speaking|stop talking|be quiet|silence|quiet|mute audio|stop audio)\.?$", lowered):
        now = _save_pari_turn(raw_text, "Standing by.", None, None, "stop_speaking")
        return PariCommandResponse(
            recognized_text=raw_text,
            cleaned_command=cleaned_command,
            wake_word_detected=wake_word_detected,
            command_id="stop_speaking",
            command_label=COMMAND_REGISTRY["stop_speaking"]["label"],
            target_section=None,
            params={},
            requires_confirmation=False,
            executed_backend_action=True,
            response_text="Standing by.",
            ai_engine="deterministic_safety",
            referenced_agent=None,
            evidence_count_cited=len(ctx["evidence"]),
            created_at=now,
        )

    if re.search(r"\b(repeat|say that again|last response|last explanation)\b", lowered):
        prev_entries = [
            h for h in ctx["history"] if h.get("command_id") != "repeat_last_explanation"
        ]
        last_reply = (
            prev_entries[-1]["response_text"]
            if prev_entries
            else "No previous PARI explanation is recorded yet in this session."
        )
        now = _save_pari_turn(raw_text, last_reply, None, None, "repeat_last_explanation")
        return PariCommandResponse(
            recognized_text=raw_text,
            cleaned_command=cleaned_command,
            wake_word_detected=wake_word_detected,
            command_id="repeat_last_explanation",
            command_label=COMMAND_REGISTRY["repeat_last_explanation"]["label"],
            target_section=None,
            params={},
            requires_confirmation=False,
            executed_backend_action=True,
            response_text=last_reply,
            ai_engine="deterministic_safety",
            referenced_agent=None,
            evidence_count_cited=len(ctx["evidence"]),
            created_at=now,
        )

    if req.confirmed and re.search(r"\b(run|analysis|check|health|verify)\b", lowered):
        reply = (
            f"Confirmed local verification complete: SQLite database is {health.database.status} "
            f"with {health.database.evidence_count} evidence records, and local Ollama {OLLAMA_MODEL} is "
            f"{'ready' if health.ai_runtime.required_model_available else 'unavailable'}. "
            "Full A1 through A7 scientific pipelines await Phase 2."
        )
        now = _save_pari_turn(raw_text, reply, "settings", "Open Settings", "run_available_analysis")
        return PariCommandResponse(
            recognized_text=raw_text,
            cleaned_command=cleaned_command,
            wake_word_detected=wake_word_detected,
            command_id="run_available_analysis",
            command_label=COMMAND_REGISTRY["run_available_analysis"]["label"],
            target_section=None,
            params={"scope": "phase1_health_and_evidence_check"},
            requires_confirmation=False,
            executed_backend_action=True,
            response_text=reply,
            ai_engine="deterministic_safety",
            referenced_agent=None,
            evidence_count_cited=len(ctx["evidence"]),
            created_at=now,
        )

    active_page_desc = PAGE_LABELS.get(req.current_page.lower(), req.current_page)
    is_page_context_query = any(
        k in lowered for k in ("which agent", "what agent", "this agent", "this page", "where am i", "currently viewing")
    )

    messages: list[dict[str, str]] = [
        {"role": "system", "content": _build_compact_prompt(req, cleaned_command, ctx, health_summary)}
    ]
    if not is_page_context_query:
        for turn in ctx["history"][-2:]:
            messages.append({"role": "user", "content": turn["command_text"]})
            messages.append({"role": "assistant", "content": turn["response_text"][:180]})
    messages.append({"role": "user", "content": f"[Active page: {active_page_desc}] {cleaned_command}"})

    try:
        with httpx.Client(timeout=90.0, trust_env=False) as client:
            resp = client.post(
                f"{OLLAMA_BASE_URL.rstrip('/')}/api/chat",
                json={
                    "model": OLLAMA_MODEL,
                    "format": "json",
                    "stream": False,
                    "think": False,
                    "keep_alive": "60m",
                    "options": {"num_predict": 140, "num_ctx": 2048, "temperature": 0.1},
                    "messages": messages,
                },
            )
            resp.raise_for_status()
            payload = resp.json()
    except Exception as exc:
        err_reply = (
            f"Local AI runtime Ollama ({OLLAMA_MODEL}) is unreachable at {OLLAMA_BASE_URL}: {exc}."
        )
        now = _save_pari_turn(raw_text, err_reply, None, None, "none")
        return PariCommandResponse(
            recognized_text=raw_text,
            cleaned_command=cleaned_command,
            wake_word_detected=wake_word_detected,
            command_id="none",
            command_label=None,
            target_section=None,
            params={},
            requires_confirmation=False,
            executed_backend_action=False,
            response_text=err_reply,
            ai_engine="unavailable",
            referenced_agent=None,
            evidence_count_cited=0,
            created_at=now,
        )

    raw_model_content = payload.get("message", {}).get("content", "")
    eval_count = int(payload.get("eval_count") or 0)
    duration_ms = int((payload.get("total_duration") or 0) / 1_000_000)

    try:
        parsed = _extract_json_object(raw_model_content)
    except Exception:
        parsed = {
            "command_id": "none",
            "params": {},
            "referenced_agent": None,
            "response_text": THINK_BLOCK_RE.sub("", raw_model_content).strip()
            or "Could not structure that response. Please repeat your command.",
        }

    normalized_cmd = _normalize_llm_command_id(str(parsed.get("command_id", "none")))
    command_id, safe_params = validate_command_payload(
        normalized_cmd,
        parsed.get("params") if isinstance(parsed.get("params"), dict) else {},
    )

    if command_id == "return_to_previous_page" and "mission control" in lowered:
        command_id = "open_mission_control"
        safe_params = {}

    # Reconcile if Qwen3 phrased a navigation answer in text while outputting command_id='none'
    if command_id == "none":
        nav_fallback = _resolve_navigation_command(lowered)
        if nav_fallback is not None:
            command_id = nav_fallback[0]
            safe_params = {}

    spec = COMMAND_REGISTRY.get(command_id)
    target_section = spec["target_section"] if spec else None
    command_label = spec["label"] if spec else None
    requires_confirmation = bool(spec["requires_confirmation"]) if spec else False
    response_text = str(parsed.get("response_text", "")).strip()

    if not response_text:
        response_text = (
            f"Executing {command_label}." if command_label else "Request processed locally."
        )

    referenced_agent = parsed.get("referenced_agent")
    if referenced_agent not in AGENT_KNOWLEDGE_BASE:
        hints = _detect_mentioned_agents(cleaned_command, req.current_page, ctx["history"])
        referenced_agent = hints[0] if hints else None

    executed_backend_action = False
    if command_id == "select_landing_site" and "site_id" in safe_params:
        executed_backend_action = _persist_site_selection(safe_params["site_id"])
    elif command_id == "run_available_analysis" and not req.confirmed:
        response_text = (
            "Please confirm if you want to run the local system health and SQLite evidence "
            "verification check. Automated A1 through A7 scientific compute awaits Phase 2."
        )

    now = _save_pari_turn(raw_text, response_text, target_section, command_label, command_id)

    return PariCommandResponse(
        recognized_text=raw_text,
        cleaned_command=cleaned_command,
        wake_word_detected=wake_word_detected,
        command_id=command_id,
        command_label=command_label,
        target_section=target_section,
        params=safe_params,
        requires_confirmation=requires_confirmation and not req.confirmed,
        executed_backend_action=executed_backend_action,
        response_text=response_text,
        ai_engine="ollama_qwen3_4b",
        model_name=str(payload.get("model") or OLLAMA_MODEL),
        ollama_eval_count=eval_count,
        ollama_duration_ms=duration_ms,
        referenced_agent=referenced_agent,
        evidence_count_cited=len(ctx["evidence"]),
        created_at=now,
    )
