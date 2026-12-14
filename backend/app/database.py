from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterator

from .config import (
    DATA_DIR,
    DB_PATH,
    DEFAULT_MISSION_ID,
    DEMS_UPLOAD_DIR,
    IMAGES_UPLOAD_DIR,
    MODELS_DIR,
    REPORTS_DIR,
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def ensure_data_directories() -> None:
    """Create local workspace data folders required for offline persistence."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    for sub in ("datasets", "missions", "evidence", "speech", "uploads", "models", "reports"):
        (DATA_DIR / sub).mkdir(parents=True, exist_ok=True)
    IMAGES_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    DEMS_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    ensure_data_directories()
    conn = sqlite3.connect(str(DB_PATH), timeout=10.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    """Create Phase 1 SQLite tables and idempotently seed sample demonstration records."""
    now = utc_now_iso()
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS missions (
                mission_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                mode TEXT NOT NULL,
                terrain_pack TEXT NOT NULL,
                selected_site_id TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS candidate_sites (
                id TEXT PRIMARY KEY,
                mission_id TEXT NOT NULL REFERENCES missions(mission_id) ON DELETE CASCADE,
                candidate_id TEXT NOT NULL,
                name TEXT NOT NULL,
                coordinates TEXT NOT NULL,
                preview_image TEXT NOT NULL,
                risk_classification TEXT NOT NULL,
                risk_tone TEXT NOT NULL,
                mean_slope TEXT NOT NULL,
                detected_hazards TEXT NOT NULL,
                plume_exposure TEXT NOT NULL,
                uncertainty_range TEXT NOT NULL,
                summary TEXT NOT NULL,
                is_sample_data INTEGER NOT NULL DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS evidence_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                mission_id TEXT NOT NULL REFERENCES missions(mission_id) ON DELETE CASCADE,
                site_id TEXT,
                agent_code TEXT NOT NULL,
                source TEXT NOT NULL,
                finding TEXT NOT NULL,
                confidence TEXT NOT NULL,
                assumption TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS pari_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                command_text TEXT NOT NULL,
                response_text TEXT NOT NULL,
                suggested_section TEXT,
                suggested_label TEXT,
                command_id TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS analysis_runs (
                run_id TEXT PRIMARY KEY,
                mission_id TEXT NOT NULL REFERENCES missions(mission_id) ON DELETE CASCADE,
                site_id TEXT NOT NULL,
                title TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS uploaded_artifacts (
                artifact_id TEXT PRIMARY KEY,
                run_id TEXT REFERENCES analysis_runs(run_id) ON DELETE SET NULL,
                mission_id TEXT NOT NULL REFERENCES missions(mission_id) ON DELETE CASCADE,
                site_id TEXT NOT NULL,
                kind TEXT NOT NULL,
                filename TEXT NOT NULL,
                stored_path TEXT NOT NULL,
                mime_type TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                width INTEGER,
                height INTEGER,
                metadata_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS agent_outputs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT NOT NULL REFERENCES analysis_runs(run_id) ON DELETE CASCADE,
                mission_id TEXT NOT NULL REFERENCES missions(mission_id) ON DELETE CASCADE,
                site_id TEXT NOT NULL,
                agent_code TEXT NOT NULL,
                status TEXT NOT NULL,
                model_info TEXT NOT NULL,
                confidence REAL NOT NULL,
                assumptions_json TEXT NOT NULL,
                inputs_json TEXT NOT NULL,
                output_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_agent_outputs_run ON agent_outputs(run_id, agent_code);
            CREATE INDEX IF NOT EXISTS idx_agent_outputs_site ON agent_outputs(site_id, agent_code);

            CREATE TABLE IF NOT EXISTS human_reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT NOT NULL REFERENCES analysis_runs(run_id) ON DELETE CASCADE,
                mission_id TEXT NOT NULL REFERENCES missions(mission_id) ON DELETE CASCADE,
                recommended_site_id TEXT,
                decision TEXT NOT NULL,
                reviewer TEXT NOT NULL,
                notes TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            -- Phase 3 A1 Normalized Detection, Image, Candidate & Human-Review Tables
            CREATE TABLE IF NOT EXISTS a1_analyses (
                id TEXT PRIMARY KEY,
                mission_id TEXT NOT NULL REFERENCES missions(mission_id) ON DELETE CASCADE,
                image_id TEXT NOT NULL,
                status TEXT NOT NULL,
                model_version TEXT,
                inference_config_json TEXT NOT NULL,
                summary_json TEXT NOT NULL,
                processing_time_ms REAL NOT NULL DEFAULT 0.0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS a1_images (
                id TEXT PRIMARY KEY,
                analysis_id TEXT NOT NULL REFERENCES a1_analyses(id) ON DELETE CASCADE,
                original_path TEXT NOT NULL,
                annotated_path TEXT,
                width INTEGER NOT NULL,
                height INTEGER NOT NULL,
                image_format TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS a1_detections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                analysis_id TEXT NOT NULL REFERENCES a1_analyses(id) ON DELETE CASCADE,
                detection_id TEXT NOT NULL,
                class_id INTEGER NOT NULL,
                class_name TEXT NOT NULL,
                x_min INTEGER NOT NULL,
                y_min INTEGER NOT NULL,
                x_max INTEGER NOT NULL,
                y_max INTEGER NOT NULL,
                normalized_bbox_json TEXT NOT NULL,
                confidence REAL,
                confidence_available INTEGER NOT NULL DEFAULT 0,
                source TEXT NOT NULL,
                model_version TEXT,
                tile_id TEXT,
                scale REAL NOT NULL DEFAULT 1.0,
                verification_status TEXT NOT NULL DEFAULT 'unverified',
                review_required INTEGER NOT NULL DEFAULT 0,
                attributes_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(analysis_id, detection_id)
            );

            CREATE INDEX IF NOT EXISTS idx_a1_detections_analysis ON a1_detections(analysis_id);
            CREATE INDEX IF NOT EXISTS idx_a1_detections_detid ON a1_detections(detection_id);
            CREATE INDEX IF NOT EXISTS idx_a1_detections_source ON a1_detections(source, class_name);

            CREATE TABLE IF NOT EXISTS a1_detection_reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                analysis_id TEXT NOT NULL REFERENCES a1_analyses(id) ON DELETE CASCADE,
                detection_id TEXT NOT NULL,
                review_status TEXT NOT NULL,
                reviewer_label TEXT,
                corrected_bbox_json TEXT,
                notes TEXT NOT NULL DEFAULT '',
                reviewer TEXT NOT NULL DEFAULT 'OPERATOR',
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_a1_reviews_detid ON a1_detection_reviews(analysis_id, detection_id);

            CREATE TABLE IF NOT EXISTS a1_candidate_regions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                analysis_id TEXT NOT NULL REFERENCES a1_analyses(id) ON DELETE CASCADE,
                candidate_id TEXT NOT NULL,
                bbox_json TEXT NOT NULL,
                source TEXT NOT NULL,
                evidence_json TEXT NOT NULL,
                assessment_status TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_a1_candidates_analysis ON a1_candidate_regions(analysis_id);

            CREATE TABLE IF NOT EXISTS a2_registrations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                mission_id TEXT NOT NULL REFERENCES missions(mission_id) ON DELETE CASCADE,
                a1_analysis_id TEXT NOT NULL,
                image_id TEXT,
                dem_artifact_id TEXT NOT NULL,
                registration_status TEXT NOT NULL,
                method TEXT NOT NULL,
                rms_error_px REAL,
                overlap_pct REAL,
                control_points_json TEXT NOT NULL DEFAULT '[]',
                affine_matrix_json TEXT NOT NULL,
                inverse_matrix_json TEXT NOT NULL,
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                UNIQUE(a1_analysis_id, dem_artifact_id)
            );

            CREATE INDEX IF NOT EXISTS idx_a2_reg_pair ON a2_registrations(a1_analysis_id, dem_artifact_id);
            """
        )

        # Ensure command_id exists on pre-existing Phase 1 databases
        cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(pari_logs)").fetchall()
        }
        if "command_id" not in cols:
            conn.execute("ALTER TABLE pari_logs ADD COLUMN command_id TEXT")

        existing_mission = conn.execute(
            "SELECT mission_id FROM missions WHERE mission_id = ?",
            (DEFAULT_MISSION_ID,),
        ).fetchone()

        if existing_mission is None:
            conn.execute(
                """
                INSERT INTO missions (mission_id, name, mode, terrain_pack, selected_site_id, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    DEFAULT_MISSION_ID,
                    "LUNAR ECHO South Pole Demonstration",
                    "OFFLINE PHASE 1",
                    "SAMPLE SOUTH POLE PACK",
                    "alpha",
                    now,
                ),
            )

        site_count = conn.execute("SELECT COUNT(*) AS cnt FROM candidate_sites").fetchone()["cnt"]
        if site_count == 0:
            sample_sites = [
                (
                    "alpha",
                    DEFAULT_MISSION_ID,
                    "SITE-ALPHA // 01",
                    "Site Alpha",
                    "84.62° S, 29.14° E (Illustrative)",
                    "/assets/lunar-crater-boulder-dem.png",
                    "LOW RISK (DEMO)",
                    "cyan",
                    "3.8° (sample)",
                    "02 minor ridges (sample)",
                    "Low lateral ejecta corridor",
                    "±18 m nominal ellipse",
                    "Lowest boulder density in the sample dataset with minor elevation rise near the north-west margin.",
                    1,
                ),
                (
                    "beta",
                    DEFAULT_MISSION_ID,
                    "SITE-BETA // 02",
                    "Site Beta",
                    "84.89° S, 31.05° E (Illustrative)",
                    "/assets/landing-uncertainty-descent.jpg",
                    "MODERATE / REVIEW (DEMO)",
                    "amber",
                    "7.4° (sample)",
                    "06 features + shadow pocket",
                    "Moderate instrument zone overlap",
                    "±28 m dispersion sensitivity",
                    "Crater rim undulation and partial optical shadow gap; flagged for additional DEM verification.",
                    1,
                ),
                (
                    "gamma",
                    DEFAULT_MISSION_ID,
                    "SITE-GAMMA // 03",
                    "Site Gamma",
                    "85.12° S, 27.90° E (Illustrative)",
                    "/assets/plume-hazards-scene.jpg",
                    "HIGH HAZARD (DEMO)",
                    "rose",
                    "12.1° (sample)",
                    "11 clustered boulders (sample)",
                    "High regolith backscatter zone",
                    "±35 m slope-edge overlap",
                    "Dense boulder clusters and steep crater wall intersect the nominal landing footprint in sample data.",
                    1,
                ),
            ]
            conn.executemany(
                """
                INSERT INTO candidate_sites (
                    id, mission_id, candidate_id, name, coordinates, preview_image,
                    risk_classification, risk_tone, mean_slope, detected_hazards,
                    plume_exposure, uncertainty_range, summary, is_sample_data
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                sample_sites,
            )

        ev_count = conn.execute("SELECT COUNT(*) AS cnt FROM evidence_entries").fetchone()["cnt"]
        if ev_count == 0:
            seed_evidence = [
                (
                    DEFAULT_MISSION_ID,
                    "alpha",
                    "A1",
                    "Sample Terrain Pack (Illustrative)",
                    "Seed record: Site Alpha contains 2 minor ridge features in Phase 1 demonstration dataset.",
                    "DEMO SAMPLE",
                    "Static Phase 1 baseline before Phase 2 CV pipeline integration.",
                    now,
                ),
                (
                    DEFAULT_MISSION_ID,
                    "beta",
                    "A5",
                    "Sample Risk Matrix (Illustrative)",
                    "Seed record: Site Beta flagged for human review due to simulated partial shadow gap.",
                    "DEMO SAMPLE",
                    "Illumination uncertainty awaits high-res DTM ingestion.",
                    now,
                ),
            ]
            conn.executemany(
                """
                INSERT INTO evidence_entries (
                    mission_id, site_id, agent_code, source, finding, confidence, assumption, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                seed_evidence,
            )
