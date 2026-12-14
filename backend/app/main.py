from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from .agent_kb import AGENT_KNOWLEDGE_BASE
from .agents.a1_service import (
    build_a1_health,
    build_downloadable_a1_report,
    get_a1_image_path,
    get_a1_result,
    list_a1_results,
    run_yolo_only_detection,
    validate_and_run_a1_analysis,
)
from .agents.a1_terrain import (
    export_a1_report_csv,
    get_yolo_pipeline_status,
    run_a1_terrain_analysis,
    store_uploaded_lunar_image,
    store_uploaded_yolo_model,
)
from .agents.integrated_analysis import (
    build_html_mission_report,
    load_integrated_analysis,
    run_integrated_lunar_analysis,
)
from .agents.a2_reconstruction import run_a2_reconstruction, store_uploaded_dem
from .agents.a2_service import (
    build_a2_report,
    build_a2_status,
    export_a2_wavefront_obj,
    get_a2_candidates_data,
    get_a2_elevation_data,
    get_a2_hazards_data,
    get_a2_image_path,
    get_a2_mesh_data,
    get_a2_metrics_data,
    get_a2_model,
    get_a2_slope_data,
    list_a2_history,
    reconstruct_from_dem,
    register_image_and_dem,
    store_dem_upload,
)
from .agents.a3_descent import list_a3_scenarios, run_a3_descent_simulation
from .agents.a4_plume import list_a4_scenarios, run_a4_plume_analysis
from .agents.a5_risk import get_site_comparison_summary, run_a5_risk_assessment
from .agents.a6_explainability import run_a6_explanation
from .agents.a7_decision import record_a7_human_review, run_a7_decision
from .agents.pipeline import run_connected_pipeline_all_sites, run_connected_pipeline_for_site
from .command_registry import COMMAND_REGISTRY
from .config import ALLOWED_ORIGINS, APP_VERSION, DEFAULT_MISSION_ID, IS_VERCEL, REPORTS_DIR
from .database import get_connection, init_db, utc_now_iso
from .health import build_health_report
from .pari_controller import process_pari_command
from .pari_guide import (
    answer_pari_guide_question,
    build_pari_agent_guide,
    build_pari_results_explanation,
)
from .agents.yolo_detector import initialize_lunar_yolo_model, inspect_lunar_yolo_model
from .schemas_a1 import (
    A1DetectionCorrectRequest,
    A1DetectionReviewRequest,
    A1MissedHazardRequest,
)
from .store_a1 import (
    add_missed_hazard_detection,
    export_human_reviewed_yolo_bundle,
    get_a1_detections_from_db,
    record_detection_review,
)
from .schemas import (
    A1AnalyzeRequest,
    A2ReconstructRequest,
    A3SimulateRequest,
    A4PlumeRequest,
    A5RiskRequest,
    A6ExplainRequest,
    A7DecisionRequest,
    A7HumanReviewRequest,
    CandidateSiteRecord,
    EvidenceEntry,
    EvidenceEntryCreate,
    HealthResponse,
    IntegratedAnalysisRequest,
    MissionOverviewResponse,
    MissionRecord,
    PariCommandRequest,
    PariCommandResponse,
    PariExplainRequest,
    PariGuideAskRequest,
    PariLogCreate,
    PariLogEntry,
    PipelineRunRequest,
    SiteSelectionRequest,
    SpeakRequest,
    TranscribeResponse,
    WakewordCheckResponse,
)
from .store import (
    get_artifact,
    get_latest_agent_output,
    get_run_bundle,
    list_agent_outputs,
    list_analysis_runs,
    list_artifacts,
)
from .stt_service import transcribe_wav_bytes
from .tts_service import synthesize_speech_wav
from .wakeword_service import check_wakeword_wav


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    if not IS_VERCEL:
        try:
            initialize_lunar_yolo_model(run_warmup_test=True)
        except Exception:
            pass
    yield


app = FastAPI(
    title="LUNAR ECHO Local Mission & PARI API",
    description="Strict offline localhost FastAPI orchestration for SQLite, Ollama Qwen3 4B, STT, TTS, and Command Control.",
    version=APP_VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health", response_model=HealthResponse)
def get_health() -> HealthResponse:
    return build_health_report()


@app.get("/api/mission", response_model=MissionOverviewResponse)
def get_mission_overview() -> MissionOverviewResponse:
    with get_connection() as conn:
        m_row = conn.execute(
            "SELECT * FROM missions WHERE mission_id = ?",
            (DEFAULT_MISSION_ID,),
        ).fetchone()
        if m_row is None:
            raise HTTPException(status_code=404, detail="Default mission record not found.")

        site_rows = conn.execute(
            "SELECT * FROM candidate_sites WHERE mission_id = ? ORDER BY candidate_id ASC",
            (DEFAULT_MISSION_ID,),
        ).fetchall()
        ev_count = conn.execute(
            "SELECT COUNT(*) AS cnt FROM evidence_entries WHERE mission_id = ?",
            (DEFAULT_MISSION_ID,),
        ).fetchone()["cnt"]

    mission = MissionRecord(**dict(m_row))
    sites = [
        CandidateSiteRecord(**{**dict(r), "is_sample_data": bool(r["is_sample_data"])})
        for r in site_rows
    ]
    return MissionOverviewResponse(
        mission=mission,
        candidate_sites=sites,
        evidence_count=ev_count,
        storage_source="sqlite",
    )


@app.patch("/api/mission/selected-site", response_model=MissionRecord)
def update_selected_site(payload: SiteSelectionRequest) -> MissionRecord:
    now = utc_now_iso()
    with get_connection() as conn:
        site_exists = conn.execute(
            "SELECT id FROM candidate_sites WHERE id = ? AND mission_id = ?",
            (payload.site_id, DEFAULT_MISSION_ID),
        ).fetchone()
        if site_exists is None:
            raise HTTPException(status_code=404, detail="Unknown candidate site ID.")

        conn.execute(
            "UPDATE missions SET selected_site_id = ?, updated_at = ? WHERE mission_id = ?",
            (payload.site_id, now, DEFAULT_MISSION_ID),
        )
        m_row = conn.execute(
            "SELECT * FROM missions WHERE mission_id = ?",
            (DEFAULT_MISSION_ID,),
        ).fetchone()
    return MissionRecord(**dict(m_row))


@app.get("/api/evidence", response_model=list[EvidenceEntry])
def list_evidence(limit: int = 50, site_id: str | None = None) -> list[EvidenceEntry]:
    clamped = max(1, min(limit, 200))
    with get_connection() as conn:
        if site_id:
            rows = conn.execute(
                """
                SELECT * FROM evidence_entries
                WHERE mission_id = ? AND site_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (DEFAULT_MISSION_ID, site_id.lower(), clamped),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM evidence_entries
                WHERE mission_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (DEFAULT_MISSION_ID, clamped),
            ).fetchall()
    return [EvidenceEntry(**dict(r)) for r in rows]


@app.post("/api/evidence", response_model=EvidenceEntry, status_code=201)
def create_evidence(entry: EvidenceEntryCreate) -> EvidenceEntry:
    now = utc_now_iso()
    with get_connection() as conn:
        mission_exists = conn.execute(
            "SELECT mission_id FROM missions WHERE mission_id = ?",
            (entry.mission_id,),
        ).fetchone()
        if mission_exists is None:
            raise HTTPException(status_code=404, detail=f"Mission {entry.mission_id} not found.")

        cursor = conn.execute(
            """
            INSERT INTO evidence_entries (
                mission_id, site_id, agent_code, source, finding, confidence, assumption, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                entry.mission_id,
                entry.site_id,
                entry.agent_code,
                entry.source,
                entry.finding,
                entry.confidence,
                entry.assumption,
                now,
            ),
        )
        row = conn.execute(
            "SELECT * FROM evidence_entries WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone()
    return EvidenceEntry(**dict(row))


@app.delete("/api/evidence/{entry_id}", status_code=204)
def delete_evidence(entry_id: int) -> Response:
    with get_connection() as conn:
        cursor = conn.execute("DELETE FROM evidence_entries WHERE id = ?", (entry_id,))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Evidence entry not found.")
    return Response(status_code=204)


@app.get("/api/pari/log", response_model=list[PariLogEntry])
def list_pari_logs(limit: int = 25) -> list[PariLogEntry]:
    clamped = max(1, min(limit, 100))
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM pari_logs ORDER BY id DESC LIMIT ?",
            (clamped,),
        ).fetchall()
    return [PariLogEntry(**dict(r)) for r in rows]


@app.post("/api/pari/log", response_model=PariLogEntry, status_code=201)
def log_pari_command(payload: PariLogCreate) -> PariLogEntry:
    res = process_pari_command(PariCommandRequest(command_text=payload.command_text))
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM pari_logs ORDER BY id DESC LIMIT 1").fetchone()
    if row:
        return PariLogEntry(**dict(row))
    return PariLogEntry(
        id=0,
        command_text=payload.command_text,
        response_text=res.response_text,
        suggested_section=res.target_section,
        suggested_label=res.command_label,
        command_id=res.command_id,
        created_at=res.created_at,
    )


@app.post("/api/pari/command", response_model=PariCommandResponse)
def execute_pari_command(req: PariCommandRequest) -> PariCommandResponse:
    return process_pari_command(req)


@app.post("/api/pari/transcribe", response_model=TranscribeResponse)
async def transcribe_audio(file: UploadFile = File(...)) -> TranscribeResponse:
    audio_bytes = await file.read()
    result = transcribe_wav_bytes(audio_bytes)
    return TranscribeResponse(**result)


@app.post("/api/pari/speak")
def speak_text(req: SpeakRequest) -> Response:
    try:
        wav_bytes, engine, detail = synthesize_speech_wav(req.text)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return Response(
        content=wav_bytes,
        media_type="audio/wav",
        headers={
            "X-TTS-Engine": engine,
            "X-TTS-Detail": detail[:180],
            "Cache-Control": "no-store",
        },
    )


@app.post("/api/pari/wakeword/check", response_model=WakewordCheckResponse)
async def check_wakeword(file: UploadFile = File(...)) -> WakewordCheckResponse:
    audio_bytes = await file.read()
    result = check_wakeword_wav(audio_bytes)
    return WakewordCheckResponse(**result)


@app.get("/api/pari/registry")
def get_command_registry():
    return {
        "commands": list(COMMAND_REGISTRY.values()),
        "agents": list(AGENT_KNOWLEDGE_BASE.values()),
    }


@app.get("/api/pari/guide/{agent_id}")
def get_pari_guide(
    agent_id: str,
    site_id: str = "alpha",
    analysis_id: Optional[str] = None,
    client_status: Optional[str] = None,
):
    return build_pari_agent_guide(
        agent_id=agent_id,
        site_id=site_id,
        analysis_id=analysis_id,
        client_status=client_status,
    )


@app.post("/api/pari/guide/ask")
@app.post("/api/pari/ask")
def ask_pari_guide(req: PariGuideAskRequest):
    if not req.question or not req.question.strip():
        raise HTTPException(status_code=400, detail="Please enter a question for PARI.")
    return answer_pari_guide_question(
        agent_id=req.agent_id,
        question=req.question.strip(),
        site_id=req.site_id,
        analysis_id=req.analysis_id,
        client_status=req.client_status,
    )


@app.post("/api/pari/explain-agent")
def api_pari_explain_agent(req: PariExplainRequest):
    return build_pari_agent_guide(
        agent_id=req.agent_id,
        site_id=req.site_id,
        analysis_id=req.analysis_id,
        client_status=req.client_status,
    )


@app.post("/api/pari/explain-results")
def api_pari_explain_results(req: PariExplainRequest):
    return build_pari_results_explanation(
        agent_id=req.agent_id,
        analysis_id=req.analysis_id,
        site_id=req.site_id,
        client_status=req.client_status,
    )


@app.get("/api/agents")
def list_agent_registry():
    latest = {
        code: get_latest_agent_output(code)
        for code in ("A1", "A2", "A3", "A4", "A5", "A6", "A7")
    }
    return {
        "phase": "CONNECTED_OFFLINE_WORKFLOW",
        "execution_mode": "LOCAL_CONNECTED_AGENTS_A1_TO_A7",
        "voice_status": "PAUSED_TEXT_ONLY",
        "yolo_pipeline": get_yolo_pipeline_status(),
        "latest_runs": {
            code: (
                {
                    "run_id": rec["run_id"],
                    "site_id": rec["site_id"],
                    "status": rec["status"],
                    "confidence": rec["confidence"],
                    "created_at": rec["created_at"],
                }
                if rec
                else None
            )
            for code, rec in latest.items()
        },
        "agents": list(AGENT_KNOWLEDGE_BASE.values()),
    }


# ---------------------------------------------------------------------------
# Shared Artifacts & Analysis Run History (Mission Evidence Centre)
# ---------------------------------------------------------------------------


@app.get("/api/v1/artifacts")
def api_list_artifacts(kind: str | None = None, site_id: str | None = None, limit: int = 40):
    return {"artifacts": list_artifacts(kind=kind, site_id=site_id, limit=limit)}


@app.get("/api/v1/artifacts/report/{filename}")
def api_get_report_image(filename: str):
    safe_name = Path(filename).name
    target = (REPORTS_DIR / safe_name).resolve()
    if not target.exists() or target.parent != REPORTS_DIR.resolve():
        raise HTTPException(status_code=404, detail="Report artifact not found.")
    media = "image/png" if target.suffix.lower() == ".png" else "application/octet-stream"
    return FileResponse(path=str(target), media_type=media)


@app.get("/api/v1/artifacts/file/{artifact_id}")
def api_get_uploaded_artifact_file(artifact_id: str):
    art = get_artifact(artifact_id)
    if art is None:
        raise HTTPException(status_code=404, detail="Uploaded artifact not found.")
    target = Path(art["stored_path"])
    if not target.exists():
        raise HTTPException(status_code=404, detail="Stored artifact file missing on disk.")
    return FileResponse(path=str(target), media_type=art.get("mime_type") or "application/octet-stream")


@app.get("/api/v1/models/status")
def api_models_status():
    health = build_health_report()
    return {
        "yolo": get_yolo_pipeline_status(),
        "ollama": health.ai_runtime.model_dump(),
        "voice_status": "PAUSED_TEXT_ONLY",
    }


@app.post("/api/v1/models/upload-yolo")
async def api_upload_yolo_model(file: UploadFile = File(...)):
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty model file.")
    try:
        status = store_uploaded_yolo_model(raw, file.filename or "lunar_hazards_yolo.pt")
        return {"yolo": status}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/v1/analysis/run")
def api_run_integrated_analysis(req: IntegratedAnalysisRequest):
    try:
        return run_integrated_lunar_analysis(
            image_artifact_id=req.image_artifact_id,
            sample_image_name=req.sample_image_name,
            dem_artifact_id=req.dem_artifact_id,
            meters_per_pixel=req.meters_per_pixel,
            min_separation_px=req.min_separation_px,
            save_to_evidence=req.save_to_evidence,
        )
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/v1/analysis/latest")
def api_get_latest_integrated_analysis():
    if not REPORTS_DIR.exists():
        return {"analysis": None}
    files = sorted(REPORTS_DIR.glob("integrated_*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not files:
        return {"analysis": None}
    import json
    return {"analysis": json.loads(files[0].read_text(encoding="utf-8"))}


@app.get("/api/v1/analysis/{run_id}")
def api_get_integrated_analysis(run_id: str):
    res = load_integrated_analysis(run_id)
    if res is None:
        raise HTTPException(status_code=404, detail=f"Analysis '{run_id}' not found.")
    return res


@app.get("/api/v1/analysis/{run_id}/report")
def api_download_integrated_report(run_id: str, format: str = "html"):
    res = load_integrated_analysis(run_id)
    if res is None or "a1" not in res:
        raise HTTPException(status_code=404, detail=f"Integrated analysis '{run_id}' not found.")
    if format.lower() == "json":
        import json
        return Response(
            content=json.dumps(res, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="lunar_echo_report_{run_id}.json"'},
        )
    html_doc = build_html_mission_report(res)
    return Response(
        content=html_doc,
        media_type="text/html; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="lunar_echo_report_{run_id}.html"'},
    )


@app.get("/api/v1/runs")
def api_list_runs(limit: int = 25):
    return {"runs": list_analysis_runs(limit=limit)}


@app.get("/api/v1/runs/{run_id}")
def api_get_run_bundle(run_id: str):
    bundle = get_run_bundle(run_id)
    if bundle is None:
        raise HTTPException(status_code=404, detail=f"Analysis run '{run_id}' not found.")
    return bundle


@app.get("/api/v1/agents/outputs")
def api_list_agent_outputs(
    agent_code: str | None = None,
    site_id: str | None = None,
    run_id: str | None = None,
    limit: int = 20,
):
    return {
        "outputs": list_agent_outputs(
            agent_code=agent_code, site_id=site_id, run_id=run_id, limit=limit
        )
    }


# ---------------------------------------------------------------------------
# Unified Mission Control + A1 Terrain Intelligence Endpoints
# ---------------------------------------------------------------------------


@app.get("/api/a1/health")
@app.get("/api/a1/status")
def api_a1_health():
    return build_a1_health()


@app.post("/api/a1/yolo/detect")
async def api_a1_yolo_detect(
    request: Request,
    file: UploadFile | None = File(None),
    artifact_id: str | None = Form(None),
    conf_threshold: float = Form(0.25),
):
    content_type = request.headers.get("content-type", "")
    if "application/json" in content_type:
        body = await request.json()
        artifact_id = body.get("artifact_id")
        conf_threshold = float(body.get("conf_threshold", 0.25))
        raw = None
        filename = None
        mime = None
    else:
        raw = await file.read() if file is not None else None
        filename = file.filename if file is not None else None
        mime = file.content_type if file is not None else None

    try:
        return run_yolo_only_detection(
            file_bytes=raw,
            filename=filename,
            mime_type=mime,
            artifact_id=artifact_id,
            conf_threshold=max(0.05, min(0.95, float(conf_threshold))),
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


async def _handle_a1_analyze(
    request: Request,
    file: UploadFile | None,
    artifact_id: str | None,
    min_separation_px: int | None,
    ai_provider: str,
    allow_ollama_fallback: bool,
    mode: str,
):
    content_type = request.headers.get("content-type", "")
    if "application/json" in content_type:
        body = await request.json()
        artifact_id = body.get("artifact_id")
        min_separation_px = body.get("min_separation_px")
        ai_provider = str(body.get("ai_provider") or "gemini")
        allow_ollama_fallback = bool(body.get("allow_ollama_fallback", False))
        mode = str(body.get("mode") or mode or "standard")
        raw = None
        filename = None
        mime = None
    else:
        raw = await file.read() if file is not None else None
        filename = file.filename if file is not None else None
        mime = file.content_type if file is not None else None

    try:
        return validate_and_run_a1_analysis(
            file_bytes=raw,
            filename=filename,
            mime_type=mime,
            artifact_id=artifact_id,
            min_separation_px=min_separation_px,
            ai_provider=ai_provider,
            allow_ollama_fallback=allow_ollama_fallback,
            mode=mode,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/a1/analyze")
async def api_a1_unified_analyze(
    request: Request,
    file: UploadFile | None = File(None),
    artifact_id: str | None = Form(None),
    min_separation_px: int | None = Form(None),
    ai_provider: str = Form("gemini"),
    allow_ollama_fallback: bool = Form(False),
    mode: str = Form("standard"),
):
    return await _handle_a1_analyze(
        request, file, artifact_id, min_separation_px, ai_provider, allow_ollama_fallback, mode
    )


@app.post("/api/a1/analyze/high-recall")
async def api_a1_high_recall_analyze(
    request: Request,
    file: UploadFile | None = File(None),
    artifact_id: str | None = Form(None),
    min_separation_px: int | None = Form(None),
    ai_provider: str = Form("gemini"),
    allow_ollama_fallback: bool = Form(False),
):
    return await _handle_a1_analyze(
        request, file, artifact_id, min_separation_px, ai_provider, allow_ollama_fallback, "high_recall"
    )


@app.get("/api/a1/results")
@app.get("/api/a1/history")
def api_a1_list_results(limit: int = 15):
    return {"results": list_a1_results(limit=max(1, min(limit, 50)))}


@app.get("/api/a1/models")
def api_a1_models():
    yolo_info = inspect_lunar_yolo_model()
    yolo_clean = {k: v for k, v in yolo_info.items() if k not in {"_resolved_path", "_model_obj", "_seg_model_obj"}}
    return {
        "yolo": yolo_clean,
        "gemini": build_a1_health()["gemini_api"],
        "thresholds": build_a1_health()["thresholds"],
        "taxonomy": build_a1_health()["taxonomy"],
    }


@app.get("/api/a1/results/{analysis_id}")
def api_a1_get_result(analysis_id: str):
    res = get_a1_result(analysis_id)
    if res is None:
        raise HTTPException(status_code=404, detail=f"A1 analysis '{analysis_id}' not found.")
    return res


@app.get("/api/a1/results/{analysis_id}/summary")
def api_a1_get_result_summary(analysis_id: str):
    res = get_a1_result(analysis_id)
    if res is None:
        raise HTTPException(status_code=404, detail=f"A1 analysis '{analysis_id}' not found.")
    return {
        "analysis_id": res["analysis_id"],
        "status": res.get("schema_status") or res.get("status"),
        "image": res.get("image") or res.get("image_info"),
        "models": res.get("models") or res.get("model_status"),
        "summary": res.get("summary"),
        "terrain_summary": res.get("terrain_summary"),
        "processing": res.get("processing"),
        "warnings": res.get("warnings", []),
    }


@app.get("/api/a1/results/{analysis_id}/candidates")
def api_a1_get_result_candidates(analysis_id: str):
    res = get_a1_result(analysis_id)
    if res is None:
        raise HTTPException(status_code=404, detail=f"A1 analysis '{analysis_id}' not found.")
    sites = res.get("candidate_sites") or res.get("initial_candidates") or []
    return {
        "analysis_id": res["analysis_id"],
        "count": len(sites),
        "candidate_sites": sites,
        "zone_search_meta": res.get("zone_search_meta"),
    }


@app.get("/api/a1/detections/{analysis_id}")
def api_a1_get_detections(analysis_id: str):
    res = get_a1_result(analysis_id)
    db_dets = get_a1_detections_from_db(analysis_id)
    if res is None and not db_dets:
        raise HTTPException(status_code=404, detail=f"Detections for analysis '{analysis_id}' not found.")
    dets = res.get("detections", []) if res else db_dets
    return {
        "analysis_id": analysis_id,
        "total": len(dets),
        "detections": dets,
        "db_records_count": len(db_dets),
    }


@app.post("/api/a1/detections/{detection_id}/review")
def api_a1_review_detection(detection_id: str, req: A1DetectionReviewRequest):
    try:
        return record_detection_review(
            analysis_id=req.analysis_id,
            detection_id=detection_id,
            review_status=req.review_status,
            reviewer_label=req.reviewer_label,
            notes=req.notes,
            reviewer=req.reviewer,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/a1/detections/{detection_id}/correct")
def api_a1_correct_detection(detection_id: str, req: A1DetectionCorrectRequest):
    try:
        return record_detection_review(
            analysis_id=req.analysis_id,
            detection_id=detection_id,
            review_status="human_confirmed",
            reviewer_label=req.reviewer_label,
            corrected_bbox=req.bbox.model_dump(),
            notes=req.notes or "Operator corrected bounding box.",
            reviewer=req.reviewer,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/a1/analyses/{analysis_id}/missed-hazard")
def api_a1_mark_missed_hazard(analysis_id: str, req: A1MissedHazardRequest):
    try:
        return add_missed_hazard_detection(
            analysis_id=analysis_id,
            class_name=req.class_name,
            bbox=req.bbox.model_dump(),
            reviewer=req.reviewer,
            notes=req.notes,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/a1/reviews/export")
def api_a1_export_reviewed_annotations():
    return export_human_reviewed_yolo_bundle()


@app.get("/api/a1/results/{analysis_id}/report")
@app.get("/api/a1/report/{analysis_id}")
def api_a1_download_unified_report(analysis_id: str, format: str = "json"):
    report = build_downloadable_a1_report(analysis_id, fmt=format)
    if report is None:
        raise HTTPException(status_code=404, detail=f"A1 analysis '{analysis_id}' not found.")
    content, media_type, out_filename = report
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{out_filename}"'},
    )


@app.get("/api/a1/annotated/{analysis_id}")
def api_a1_get_annotated_direct(analysis_id: str):
    path = get_a1_image_path(analysis_id, "annotated")
    if path is None:
        raise HTTPException(status_code=404, detail="Annotated analysis image not found.")
    return FileResponse(path=str(path), media_type="image/png")


@app.get("/api/a1/image/{analysis_id}/{kind}")
def api_a1_get_image(analysis_id: str, kind: str):
    path = get_a1_image_path(analysis_id, kind)
    if path is None:
        raise HTTPException(status_code=404, detail="Analysis image not found.")
    ext = path.suffix.lower()
    media = "image/jpeg" if ext in {".jpg", ".jpeg"} else ("image/tiff" if ext in {".tif", ".tiff"} else "image/png")
    return FileResponse(path=str(path), media_type=media)


# ---------------------------------------------------------------------------
# A1: Terrain Intelligence Agent
# ---------------------------------------------------------------------------


@app.post("/api/v1/agents/a1/upload-image")
async def api_a1_upload_image(
    file: UploadFile = File(...),
    site_id: str = Form("alpha"),
    run_id: str | None = Form(None),
    meters_per_pixel: float | None = Form(None),
):
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty image upload.")
    try:
        artifact = store_uploaded_lunar_image(
            file_bytes=raw,
            filename=file.filename or "lunar_tile.png",
            mime_type=file.content_type or "image/png",
            site_id=site_id,
            run_id=run_id,
            meters_per_pixel=meters_per_pixel,
        )
        return {"artifact": artifact}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/v1/agents/a1/analyze")
def api_a1_analyze(req: A1AnalyzeRequest):
    try:
        return run_a1_terrain_analysis(
            site_id=req.site_id,
            run_id=req.run_id,
            artifact_id=req.artifact_id,
            sample_image_name=req.sample_image_name,
            meters_per_pixel=req.meters_per_pixel,
            save_to_evidence=req.save_to_evidence,
        )
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/v1/agents/a1/report/{site_id}")
def api_a1_download_report(site_id: str, format: str = "json", run_id: str | None = None):
    rec = get_latest_agent_output("A1", site_id=site_id, run_id=run_id)
    if rec is None:
        raise HTTPException(status_code=404, detail=f"No A1 analysis recorded for site '{site_id}'.")
    if format.lower() == "csv":
        csv_text = export_a1_report_csv(rec)
        return Response(
            content=csv_text,
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="a1_hazards_{site_id}.csv"'},
        )
    return rec


# ---------------------------------------------------------------------------
# A2: 3D Reconstruction Agent
# ---------------------------------------------------------------------------


@app.post("/api/v1/agents/a2/upload-dem")
async def api_a2_upload_dem(
    file: UploadFile = File(...),
    site_id: str = Form("alpha"),
    run_id: str | None = Form(None),
    cellsize_m: float = Form(2.0),
    elevation_min_m: float = Form(-8.0),
    elevation_max_m: float = Form(8.0),
):
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty DEM upload.")
    try:
        artifact = store_uploaded_dem(
            file_bytes=raw,
            filename=file.filename or "terrain_dem.csv",
            mime_type=file.content_type or "text/plain",
            site_id=site_id,
            run_id=run_id,
            cellsize_m=cellsize_m,
            elevation_min_m=elevation_min_m,
            elevation_max_m=elevation_max_m,
        )
        return {"artifact": artifact}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/v1/agents/a2/reconstruct")
def api_a2_reconstruct(req: A2ReconstructRequest):
    try:
        return run_a2_reconstruction(
            site_id=req.site_id,
            run_id=req.run_id,
            dem_artifact_id=req.dem_artifact_id,
            use_sample_dem=req.use_sample_dem,
            save_to_evidence=req.save_to_evidence,
        )
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# A2 Scientific DEM Reconstruction Endpoints (/api/a2/*)
# ---------------------------------------------------------------------------


@app.get("/api/a2/status")
def api_a2_scientific_status(a1_analysis_id: str | None = None, image_id: str | None = None):
    return build_a2_status(a1_analysis_id=a1_analysis_id, image_id=image_id)


@app.post("/api/a2/upload-dem")
async def api_a2_scientific_upload_dem(
    file: UploadFile = File(...),
    site_id: str = Form("alpha"),
    run_id: str | None = Form(None),
    a1_analysis_id: str | None = Form(None),
    image_id: str | None = Form(None),
    cellsize_m: float | None = Form(None),
    is_demo: bool = Form(False),
):
    raw = await file.read()
    try:
        artifact = store_dem_upload(
            file_bytes=raw,
            filename=file.filename or "dem.tif",
            mime_type=file.content_type or "application/octet-stream",
            site_id=site_id,
            run_id=run_id,
            user_cellsize_m=cellsize_m,
            a1_analysis_id=a1_analysis_id,
            image_id=image_id,
            is_demo=is_demo,
        )
        return {"artifact": artifact}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/a2/reconstruct")
async def api_a2_scientific_reconstruct(request: Request):
    body = await request.json()
    dem_artifact_id = body.get("dem_artifact_id")
    a1_analysis_id = body.get("a1_analysis_id")
    site_id = str(body.get("site_id") or "alpha")
    roughness_window = int(body.get("roughness_window") or 3)
    if not dem_artifact_id:
        raise HTTPException(
            status_code=400,
            detail="DEM data required for scientifically meaningful elevation-based 3D reconstruction.",
        )
    try:
        return reconstruct_from_dem(
            dem_artifact_id=str(dem_artifact_id),
            a1_analysis_id=str(a1_analysis_id) if a1_analysis_id else None,
            site_id=site_id,
            roughness_window=roughness_window,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/a2/register-image-dem")
async def api_a2_register_image_dem(request: Request):
    body = await request.json()
    a1_analysis_id = body.get("a1_analysis_id")
    dem_artifact_id = body.get("dem_artifact_id")
    mode = str(body.get("mode") or "control_points")
    control_points = body.get("control_points")
    sub_bounds_norm = body.get("sub_bounds_norm")
    notes = str(body.get("notes") or "")
    if not a1_analysis_id or not dem_artifact_id:
        raise HTTPException(status_code=400, detail="Both a1_analysis_id and dem_artifact_id are required.")
    try:
        reg = register_image_and_dem(
            a1_analysis_id=str(a1_analysis_id),
            dem_artifact_id=str(dem_artifact_id),
            control_points=control_points if isinstance(control_points, list) else None,
            mode=mode,
            sub_bounds_norm=sub_bounds_norm if isinstance(sub_bounds_norm, list) else None,
            notes=notes,
        )
        return {"registration": reg}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/a2/history")
def api_a2_scientific_history(limit: int = 15, a1_analysis_id: str | None = None):
    return {"history": list_a2_history(limit=max(1, min(limit, 50)), a1_analysis_id=a1_analysis_id)}


@app.get("/api/a2/reconstruction/{reconstruction_id}")
def api_a2_reconstruction_detail(reconstruction_id: str):
    data = get_a2_model(reconstruction_id)
    if data is None:
        raise HTTPException(status_code=404, detail=f"A2 reconstruction '{reconstruction_id}' not found.")
    return data


@app.get("/api/a2/reconstruction/{reconstruction_id}/metrics")
def api_a2_reconstruction_metrics(reconstruction_id: str):
    data = get_a2_metrics_data(reconstruction_id)
    if data is None:
        raise HTTPException(status_code=404, detail=f"A2 metrics '{reconstruction_id}' not found.")
    return data


@app.get("/api/a2/reconstruction/{reconstruction_id}/mesh")
def api_a2_reconstruction_mesh(reconstruction_id: str):
    data = get_a2_mesh_data(reconstruction_id)
    if data is None:
        raise HTTPException(status_code=404, detail=f"A2 mesh '{reconstruction_id}' not found.")
    return data


@app.get("/api/a2/reconstruction/{reconstruction_id}/elevation-map")
def api_a2_reconstruction_elevation(reconstruction_id: str):
    data = get_a2_elevation_data(reconstruction_id)
    if data is None:
        raise HTTPException(status_code=404, detail=f"A2 elevation map '{reconstruction_id}' not found.")
    return data


@app.get("/api/a2/reconstruction/{reconstruction_id}/slope-map")
def api_a2_reconstruction_slope(reconstruction_id: str):
    data = get_a2_slope_data(reconstruction_id)
    if data is None:
        raise HTTPException(status_code=404, detail=f"A2 slope map '{reconstruction_id}' not found.")
    return data


@app.get("/api/a2/reconstruction/{reconstruction_id}/hazards")
def api_a2_reconstruction_hazards(reconstruction_id: str):
    data = get_a2_hazards_data(reconstruction_id)
    if data is None:
        raise HTTPException(status_code=404, detail=f"A2 hazards '{reconstruction_id}' not found.")
    return data


@app.get("/api/a2/model/{analysis_id}")
def api_a2_scientific_model(analysis_id: str, format: str = "json"):
    if format.strip().lower() == "obj":
        obj_txt = export_a2_wavefront_obj(analysis_id)
        if obj_txt is None:
            raise HTTPException(status_code=404, detail=f"A2 model '{analysis_id}' not found.")
        return Response(
            content=obj_txt,
            media_type="text/plain; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="lunar_echo_{analysis_id}.obj"'},
        )
    data = get_a2_model(analysis_id)
    if data is None:
        raise HTTPException(status_code=404, detail=f"A2 model '{analysis_id}' not found.")
    return data


@app.get("/api/a2/elevation/{analysis_id}")
def api_a2_scientific_elevation(analysis_id: str):
    data = get_a2_elevation_data(analysis_id)
    if data is None:
        raise HTTPException(status_code=404, detail=f"A2 elevation data '{analysis_id}' not found.")
    return data


@app.get("/api/a2/slope/{analysis_id}")
def api_a2_scientific_slope(analysis_id: str):
    data = get_a2_slope_data(analysis_id)
    if data is None:
        raise HTTPException(status_code=404, detail=f"A2 slope data '{analysis_id}' not found.")
    return data


@app.get("/api/a2/metrics/{analysis_id}")
def api_a2_scientific_metrics(analysis_id: str):
    data = get_a2_metrics_data(analysis_id)
    if data is None:
        raise HTTPException(status_code=404, detail=f"A2 metrics '{analysis_id}' not found.")
    return data


@app.get("/api/a2/candidates/{analysis_id}")
def api_a2_scientific_candidates(analysis_id: str):
    data = get_a2_candidates_data(analysis_id)
    if data is None:
        raise HTTPException(status_code=404, detail=f"A2 candidate data '{analysis_id}' not found.")
    return data


@app.get("/api/a2/report/{analysis_id}")
def api_a2_scientific_report(analysis_id: str, format: str = "json"):
    rep = build_a2_report(analysis_id, fmt=format)
    if rep is None:
        raise HTTPException(status_code=404, detail=f"A2 report '{analysis_id}' not found.")
    content, media_type, fname = rep
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@app.get("/api/a2/image/{analysis_id}/{kind}")
def api_a2_scientific_image(analysis_id: str, kind: str):
    path = get_a2_image_path(analysis_id, kind)
    if path is None:
        raise HTTPException(status_code=404, detail=f"A2 image '{kind}' not found for '{analysis_id}'.")
    return FileResponse(path=str(path), media_type="image/png")


# ---------------------------------------------------------------------------
# A3: Descent Simulation Agent
# ---------------------------------------------------------------------------


@app.post("/api/v1/agents/a3/simulate")
def api_a3_simulate(req: A3SimulateRequest):
    return run_a3_descent_simulation(
        site_id=req.site_id,
        run_id=req.run_id,
        scenario_name=req.scenario_name,
        initial_altitude_m=req.initial_altitude_m,
        initial_vz_mps=req.initial_vz_mps,
        horizontal_speed_mps=req.horizontal_speed_mps,
        max_thrust_accel_mps2=req.max_thrust_accel_mps2,
        target_x_m=req.target_x_m,
        target_z_m=req.target_z_m,
        drift_x_m=req.drift_x_m,
        drift_z_m=req.drift_z_m,
        dispersion_radius_m=req.dispersion_radius_m,
        max_safe_slope_deg=req.max_safe_slope_deg,
        max_safe_vz_mps=req.max_safe_vz_mps,
        save_to_evidence=req.save_to_evidence,
    )


@app.get("/api/v1/agents/a3/scenarios")
def api_a3_scenarios(site_id: str | None = None, run_id: str | None = None, limit: int = 12):
    return {"scenarios": list_a3_scenarios(site_id=site_id, run_id=run_id, limit=limit)}


# ---------------------------------------------------------------------------
# A4: Plume Intelligence Agent
# ---------------------------------------------------------------------------


@app.post("/api/v1/agents/a4/plume")
def api_a4_plume(req: A4PlumeRequest):
    assets_list = [a.model_dump() for a in req.assets] if req.assets is not None else None
    return run_a4_plume_analysis(
        site_id=req.site_id,
        run_id=req.run_id,
        scenario_name=req.scenario_name,
        thrust_n=req.thrust_n,
        hover_altitude_m=req.hover_altitude_m,
        nozzle_diameter_m=req.nozzle_diameter_m,
        touchdown_x_m=req.touchdown_x_m,
        touchdown_z_m=req.touchdown_z_m,
        regolith_type=req.regolith_type,
        assets=assets_list,
        save_to_evidence=req.save_to_evidence,
    )


@app.get("/api/v1/agents/a4/scenarios")
def api_a4_scenarios(site_id: str | None = None, run_id: str | None = None, limit: int = 12):
    return {"scenarios": list_a4_scenarios(site_id=site_id, run_id=run_id, limit=limit)}


# ---------------------------------------------------------------------------
# A5: Risk Assessment Agent
# ---------------------------------------------------------------------------


@app.post("/api/v1/agents/a5/assess")
def api_a5_assess(req: A5RiskRequest):
    return run_a5_risk_assessment(
        site_id=req.site_id,
        run_id=req.run_id,
        weights=req.weights,
        save_to_evidence=req.save_to_evidence,
    )


@app.get("/api/v1/agents/a5/compare")
def api_a5_compare():
    return {"sites": get_site_comparison_summary()}


# ---------------------------------------------------------------------------
# A6: Text Explainability Agent (PARI Voice Paused)
# ---------------------------------------------------------------------------


@app.post("/api/v1/agents/a6/explain")
def api_a6_explain(req: A6ExplainRequest):
    return run_a6_explanation(
        site_id=req.site_id,
        run_id=req.run_id,
        focus_agent=req.focus_agent,
        question=req.question,
        save_to_evidence=req.save_to_evidence,
    )


# ---------------------------------------------------------------------------
# A7: Decision & Recommendation Agent
# ---------------------------------------------------------------------------


@app.post("/api/v1/agents/a7/recommend")
def api_a7_recommend(req: A7DecisionRequest):
    return run_a7_decision(run_id=req.run_id, save_to_evidence=req.save_to_evidence)


@app.post("/api/v1/agents/a7/review")
def api_a7_review(req: A7HumanReviewRequest):
    try:
        review = record_a7_human_review(
            run_id=req.run_id,
            decision=req.decision,
            reviewer=req.reviewer,
            notes=req.notes,
            recommended_site_id=req.recommended_site_id,
        )
        return {"review": review}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# Connected End-to-End Pipeline Orchestration
# ---------------------------------------------------------------------------


@app.post("/api/v1/pipeline/run")
def api_run_pipeline(req: PipelineRunRequest):
    if req.all_sites or not req.site_id:
        return run_connected_pipeline_all_sites(include_a6=req.include_a6)
    return run_connected_pipeline_for_site(
        site_id=req.site_id,
        run_id=req.run_id,
        image_artifact_id=req.image_artifact_id,
        dem_artifact_id=req.dem_artifact_id,
        include_a6=req.include_a6,
    )
