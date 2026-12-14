from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from .config import DEFAULT_MISSION_ID
from .database import get_connection, utc_now_iso


def generate_run_id(prefix: str = "RUN") -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    short = uuid.uuid4().hex[:6].upper()
    return f"{prefix}-{stamp}-{short}"


def generate_artifact_id(prefix: str = "ART") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10].upper()}"


def ensure_analysis_run(
    run_id: Optional[str],
    site_id: str,
    mission_id: str = DEFAULT_MISSION_ID,
    title: Optional[str] = None,
    status: str = "IN_PROGRESS",
) -> str:
    """Create or update an analysis_runs record and return the resolved run_id."""
    resolved_id = (run_id or "").strip() or generate_run_id()
    now = utc_now_iso()
    resolved_title = title or f"Site {site_id.upper()} Analysis"

    with get_connection() as conn:
        existing = conn.execute(
            "SELECT run_id FROM analysis_runs WHERE run_id = ?",
            (resolved_id,),
        ).fetchone()
        if existing is None:
            conn.execute(
                """
                INSERT INTO analysis_runs (run_id, mission_id, site_id, title, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (resolved_id, mission_id, site_id.lower(), resolved_title, status, now, now),
            )
        else:
            conn.execute(
                """
                UPDATE analysis_runs SET status = ?, updated_at = ? WHERE run_id = ?
                """,
                (status, now, resolved_id),
            )
    return resolved_id


def save_uploaded_artifact(
    artifact_id: str,
    run_id: Optional[str],
    site_id: str,
    kind: str,
    filename: str,
    stored_path: str,
    mime_type: str,
    size_bytes: int,
    width: Optional[int],
    height: Optional[int],
    metadata: dict[str, Any],
    mission_id: str = DEFAULT_MISSION_ID,
) -> dict[str, Any]:
    now = utc_now_iso()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO uploaded_artifacts (
                artifact_id, run_id, mission_id, site_id, kind, filename, stored_path,
                mime_type, size_bytes, width, height, metadata_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                artifact_id,
                run_id,
                mission_id,
                site_id.lower(),
                kind,
                filename,
                stored_path,
                mime_type,
                size_bytes,
                width,
                height,
                json.dumps(metadata),
                now,
            ),
        )
    return {
        "artifact_id": artifact_id,
        "run_id": run_id,
        "mission_id": mission_id,
        "site_id": site_id.lower(),
        "kind": kind,
        "filename": filename,
        "stored_path": stored_path,
        "mime_type": mime_type,
        "size_bytes": size_bytes,
        "width": width,
        "height": height,
        "metadata": metadata,
        "created_at": now,
    }


def get_artifact(artifact_id: str) -> Optional[dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM uploaded_artifacts WHERE artifact_id = ?",
            (artifact_id,),
        ).fetchone()
    if row is None:
        return None
    d = dict(row)
    d["metadata"] = json.loads(d.pop("metadata_json") or "{}")
    return d


def list_artifacts(kind: Optional[str] = None, site_id: Optional[str] = None, limit: int = 40) -> list[dict[str, Any]]:
    clauses = ["mission_id = ?"]
    params: list[Any] = [DEFAULT_MISSION_ID]
    if kind:
        clauses.append("kind = ?")
        params.append(kind)
    if site_id:
        clauses.append("site_id = ?")
        params.append(site_id.lower())
    params.append(max(1, min(limit, 100)))

    sql = f"SELECT * FROM uploaded_artifacts WHERE {' AND '.join(clauses)} ORDER BY created_at DESC LIMIT ?"
    with get_connection() as conn:
        rows = conn.execute(sql, tuple(params)).fetchall()

    results = []
    for r in rows:
        d = dict(r)
        d["metadata"] = json.loads(d.pop("metadata_json") or "{}")
        results.append(d)
    return results


def save_agent_output(
    run_id: str,
    site_id: str,
    agent_code: str,
    status: str,
    model_info: str,
    confidence: float,
    assumptions: list[str],
    inputs: dict[str, Any],
    output: dict[str, Any],
    mission_id: str = DEFAULT_MISSION_ID,
    evidence_finding: Optional[str] = None,
    evidence_source: Optional[str] = None,
    evidence_confidence_label: Optional[str] = None,
) -> dict[str, Any]:
    now = utc_now_iso()
    resolved_run = ensure_analysis_run(run_id, site_id, mission_id=mission_id)

    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO agent_outputs (
                run_id, mission_id, site_id, agent_code, status, model_info,
                confidence, assumptions_json, inputs_json, output_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                resolved_run,
                mission_id,
                site_id.lower(),
                agent_code.upper(),
                status,
                model_info,
                float(confidence),
                json.dumps(assumptions),
                json.dumps(inputs),
                json.dumps(output),
                now,
            ),
        )
        output_id = cursor.lastrowid
        conn.execute(
            "UPDATE analysis_runs SET updated_at = ? WHERE run_id = ?",
            (now, resolved_run),
        )

        if evidence_finding:
            conn.execute(
                """
                INSERT INTO evidence_entries (
                    mission_id, site_id, agent_code, source, finding, confidence, assumption, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    mission_id,
                    site_id.lower(),
                    agent_code.upper(),
                    evidence_source or f"{agent_code.upper()} ({resolved_run})",
                    evidence_finding[:990],
                    evidence_confidence_label or f"CONFIDENCE {confidence:.2f}",
                    "; ".join(assumptions[:2])[:490] or "Local pipeline execution",
                    now,
                ),
            )

    return {
        "id": output_id,
        "run_id": resolved_run,
        "mission_id": mission_id,
        "site_id": site_id.lower(),
        "agent_code": agent_code.upper(),
        "status": status,
        "model_info": model_info,
        "confidence": float(confidence),
        "assumptions": assumptions,
        "inputs": inputs,
        "output": output,
        "created_at": now,
    }


def _row_to_agent_record(row: Any) -> dict[str, Any]:
    d = dict(row)
    return {
        "id": d["id"],
        "run_id": d["run_id"],
        "mission_id": d["mission_id"],
        "site_id": d["site_id"],
        "agent_code": d["agent_code"],
        "status": d["status"],
        "model_info": d["model_info"],
        "confidence": d["confidence"],
        "assumptions": json.loads(d["assumptions_json"] or "[]"),
        "inputs": json.loads(d["inputs_json"] or "{}"),
        "output": json.loads(d["output_json"] or "{}"),
        "created_at": d["created_at"],
    }


def get_latest_agent_output(
    agent_code: str,
    site_id: Optional[str] = None,
    run_id: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    clauses = ["mission_id = ?", "agent_code = ?"]
    params: list[Any] = [DEFAULT_MISSION_ID, agent_code.upper()]
    if run_id:
        clauses.append("run_id = ?")
        params.append(run_id)
    if site_id:
        clauses.append("site_id = ?")
        params.append(site_id.lower())

    sql = f"SELECT * FROM agent_outputs WHERE {' AND '.join(clauses)} ORDER BY id DESC LIMIT 1"
    with get_connection() as conn:
        row = conn.execute(sql, tuple(params)).fetchone()
    return _row_to_agent_record(row) if row is not None else None


def list_agent_outputs(
    agent_code: Optional[str] = None,
    site_id: Optional[str] = None,
    run_id: Optional[str] = None,
    limit: int = 30,
) -> list[dict[str, Any]]:
    clauses = ["mission_id = ?"]
    params: list[Any] = [DEFAULT_MISSION_ID]
    if agent_code:
        clauses.append("agent_code = ?")
        params.append(agent_code.upper())
    if site_id:
        clauses.append("site_id = ?")
        params.append(site_id.lower())
    if run_id:
        clauses.append("run_id = ?")
        params.append(run_id)
    params.append(max(1, min(limit, 100)))

    sql = f"SELECT * FROM agent_outputs WHERE {' AND '.join(clauses)} ORDER BY id DESC LIMIT ?"
    with get_connection() as conn:
        rows = conn.execute(sql, tuple(params)).fetchall()
    return [_row_to_agent_record(r) for r in rows]


def list_analysis_runs(limit: int = 25) -> list[dict[str, Any]]:
    clamped = max(1, min(limit, 100))
    with get_connection() as conn:
        runs = conn.execute(
            "SELECT * FROM analysis_runs WHERE mission_id = ? ORDER BY updated_at DESC LIMIT ?",
            (DEFAULT_MISSION_ID, clamped),
        ).fetchall()
        result = []
        for r in runs:
            d = dict(r)
            agents = conn.execute(
                """
                SELECT agent_code, status, confidence, created_at
                FROM agent_outputs
                WHERE run_id = ?
                ORDER BY id ASC
                """,
                (d["run_id"],),
            ).fetchall()
            latest_by_agent: dict[str, dict[str, Any]] = {}
            for a in agents:
                latest_by_agent[a["agent_code"]] = dict(a)
            d["agents"] = latest_by_agent
            d["agent_count"] = len(latest_by_agent)
            result.append(d)
    return result


def get_run_bundle(run_id: str) -> Optional[dict[str, Any]]:
    with get_connection() as conn:
        run_row = conn.execute(
            "SELECT * FROM analysis_runs WHERE run_id = ?",
            (run_id,),
        ).fetchone()
        if run_row is None:
            return None
        outputs = conn.execute(
            "SELECT * FROM agent_outputs WHERE run_id = ? ORDER BY id ASC",
            (run_id,),
        ).fetchall()
        artifacts = conn.execute(
            "SELECT * FROM uploaded_artifacts WHERE run_id = ? ORDER BY created_at DESC",
            (run_id,),
        ).fetchall()
        reviews = conn.execute(
            "SELECT * FROM human_reviews WHERE run_id = ? ORDER BY id DESC",
            (run_id,),
        ).fetchall()

    latest_outputs: dict[str, dict[str, Any]] = {}
    all_outputs: list[dict[str, Any]] = []
    for o in outputs:
        rec = _row_to_agent_record(o)
        all_outputs.append(rec)
        latest_outputs[rec["agent_code"]] = rec

    artifact_list = []
    for a in artifacts:
        ad = dict(a)
        ad["metadata"] = json.loads(ad.pop("metadata_json") or "{}")
        artifact_list.append(ad)

    return {
        "run": dict(run_row),
        "latest_by_agent": latest_outputs,
        "outputs": all_outputs,
        "artifacts": artifact_list,
        "human_reviews": [dict(rv) for rv in reviews],
    }


def save_human_review(
    run_id: str,
    recommended_site_id: Optional[str],
    decision: str,
    reviewer: str,
    notes: str,
    mission_id: str = DEFAULT_MISSION_ID,
) -> dict[str, Any]:
    now = utc_now_iso()
    ensure_analysis_run(run_id, recommended_site_id or "alpha", mission_id=mission_id, status="REVIEWED")
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO human_reviews (
                run_id, mission_id, recommended_site_id, decision, reviewer, notes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (run_id, mission_id, recommended_site_id, decision.upper(), reviewer, notes, now),
        )
        conn.execute(
            "UPDATE analysis_runs SET status = ?, updated_at = ? WHERE run_id = ?",
            (f"HUMAN_{decision.upper()}", now, run_id),
        )
        conn.execute(
            """
            INSERT INTO evidence_entries (
                mission_id, site_id, agent_code, source, finding, confidence, assumption, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                mission_id,
                recommended_site_id,
                "A7",
                f"Human Review ({reviewer})",
                f"Operator decision {decision.upper()} for run {run_id}: {notes[:600]}",
                "HUMAN REVIEW GATE",
                "Mandatory human sign-off recorded in SQLite.",
                now,
            ),
        )
        row = conn.execute("SELECT * FROM human_reviews WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return dict(row)


def update_artifact_metadata(artifact_id: str, metadata_patch: dict[str, Any]) -> Optional[dict[str, Any]]:
    art = get_artifact(artifact_id)
    if art is None:
        return None
    merged = {**(art.get("metadata") or {}), **metadata_patch}
    with get_connection() as conn:
        conn.execute(
            "UPDATE uploaded_artifacts SET metadata_json = ? WHERE artifact_id = ?",
            (json.dumps(merged), artifact_id),
        )
    return get_artifact(artifact_id)


def save_a2_registration(
    a1_analysis_id: str,
    dem_artifact_id: str,
    registration_status: str,
    method: str,
    affine_matrix: list[list[float]],
    inverse_matrix: list[list[float]],
    image_id: Optional[str] = None,
    rms_error_px: Optional[float] = None,
    overlap_pct: Optional[float] = None,
    control_points: Optional[list[dict[str, Any]]] = None,
    notes: str = "",
    mission_id: str = DEFAULT_MISSION_ID,
) -> dict[str, Any]:
    now = utc_now_iso()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO a2_registrations (
                mission_id, a1_analysis_id, image_id, dem_artifact_id, registration_status,
                method, rms_error_px, overlap_pct, control_points_json,
                affine_matrix_json, inverse_matrix_json, notes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(a1_analysis_id, dem_artifact_id) DO UPDATE SET
                image_id = excluded.image_id,
                registration_status = excluded.registration_status,
                method = excluded.method,
                rms_error_px = excluded.rms_error_px,
                overlap_pct = excluded.overlap_pct,
                control_points_json = excluded.control_points_json,
                affine_matrix_json = excluded.affine_matrix_json,
                inverse_matrix_json = excluded.inverse_matrix_json,
                notes = excluded.notes,
                created_at = excluded.created_at
            """,
            (
                mission_id,
                a1_analysis_id,
                image_id,
                dem_artifact_id,
                registration_status,
                method,
                rms_error_px,
                overlap_pct,
                json.dumps(control_points or []),
                json.dumps(affine_matrix),
                json.dumps(inverse_matrix),
                notes,
                now,
            ),
        )
    return get_a2_registration(a1_analysis_id, dem_artifact_id) or {}


def get_a2_registration(a1_analysis_id: str, dem_artifact_id: str) -> Optional[dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM a2_registrations WHERE a1_analysis_id = ? AND dem_artifact_id = ?",
            (a1_analysis_id, dem_artifact_id),
        ).fetchone()
    if row is None:
        return None
    d = dict(row)
    d["control_points"] = json.loads(d.pop("control_points_json") or "[]")
    d["affine_matrix"] = json.loads(d.pop("affine_matrix_json") or "[]")
    d["inverse_matrix"] = json.loads(d.pop("inverse_matrix_json") or "[]")
    return d
