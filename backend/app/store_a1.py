"""SQLite persistence & human-review storage for A1 analyses, images, detections, candidates, and reviews."""
from __future__ import annotations

import json
import uuid
from typing import Any, Optional

from .agents.a1_taxonomy import resolve_lunar_class
from .agents.box_fusion import validate_and_clip_bbox
from .config import DEFAULT_MISSION_ID
from .database import get_connection, utc_now_iso


def save_a1_normalized_records(
    analysis_id: str,
    image_meta: dict[str, Any],
    original_path: str,
    annotated_path: Optional[str],
    model_version: Optional[str],
    inference_config: dict[str, Any],
    summary_payload: dict[str, Any],
    detections: list[dict[str, Any]],
    candidate_regions: list[dict[str, Any]],
    processing_time_ms: float,
    status: str,
    mission_id: str = DEFAULT_MISSION_ID,
) -> None:
    """Persist A1 analysis, image metadata, authoritative detections, and candidate regions into normalized tables."""
    now = utc_now_iso()
    image_id = image_meta["image_id"]

    with get_connection() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO a1_analyses (
                id, mission_id, image_id, status, model_version,
                inference_config_json, summary_json, processing_time_ms, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                analysis_id,
                mission_id,
                image_id,
                status,
                model_version,
                json.dumps(inference_config),
                json.dumps(summary_payload),
                float(processing_time_ms),
                now,
            ),
        )

        conn.execute(
            """
            INSERT OR REPLACE INTO a1_images (
                id, analysis_id, original_path, annotated_path, width, height,
                image_format, sha256, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                image_id,
                analysis_id,
                original_path,
                annotated_path,
                int(image_meta["width"]),
                int(image_meta["height"]),
                str(image_meta["format"]),
                str(image_meta["sha256"]),
                now,
            ),
        )

        conn.execute("DELETE FROM a1_detections WHERE analysis_id = ?", (analysis_id,))
        for det in detections:
            bbox = det["bbox"]
            norm_bbox = det["normalized_bbox"]
            conn.execute(
                """
                INSERT INTO a1_detections (
                    analysis_id, detection_id, class_id, class_name,
                    x_min, y_min, x_max, y_max, normalized_bbox_json,
                    confidence, confidence_available, source, model_version,
                    tile_id, scale, verification_status, review_required,
                    attributes_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    analysis_id,
                    det["detection_id"],
                    int(det["class_id"]),
                    str(det["class_name"]),
                    int(bbox["x_min"]),
                    int(bbox["y_min"]),
                    int(bbox["x_max"]),
                    int(bbox["y_max"]),
                    json.dumps(norm_bbox),
                    float(det["confidence"]) if det.get("confidence") is not None else None,
                    1 if det.get("confidence_available") else 0,
                    str(det["source"]),
                    det.get("model_version"),
                    det.get("tile_id"),
                    float(det.get("scale", 1.0)),
                    str(det.get("verification_status", "unverified")),
                    1 if det.get("review_required") else 0,
                    json.dumps(det.get("attributes") or {}),
                    now,
                ),
            )

        conn.execute("DELETE FROM a1_candidate_regions WHERE analysis_id = ?", (analysis_id,))
        for idx, cand in enumerate(candidate_regions, start=1):
            conn.execute(
                """
                INSERT INTO a1_candidate_regions (
                    analysis_id, candidate_id, bbox_json, source,
                    evidence_json, assessment_status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    analysis_id,
                    cand.get("candidate_id") or f"CAND-{idx:02d}",
                    json.dumps(cand.get("bbox") or cand.get("bbox_px")),
                    "deterministic_clearance",
                    json.dumps(
                        {
                            "nearby_hazard_count": cand.get("nearby_hazard_count", 0),
                            "nearest_hazard_px": cand.get("nearest_hazard_px"),
                            "nearby_large_craters": cand.get("nearby_large_craters", 0),
                            "nearby_boulder_clusters": cand.get("nearby_boulder_clusters", 0),
                            "selection_reasons": cand.get("selection_reasons", []),
                            "missing_terrain_info": cand.get("missing_terrain_info", []),
                        }
                    ),
                    str(cand.get("assessment_status") or cand.get("suitability_classification") or "Preliminary"),
                    now,
                ),
            )


def get_a1_detections_from_db(analysis_id: str) -> list[dict[str, Any]]:
    """Fetch stored detections plus latest human review records without altering original model predictions."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM a1_detections WHERE analysis_id = ? ORDER BY id ASC",
            (analysis_id,),
        ).fetchall()
        review_rows = conn.execute(
            "SELECT * FROM a1_detection_reviews WHERE analysis_id = ? ORDER BY id DESC",
            (analysis_id,),
        ).fetchall()

    latest_reviews: dict[str, dict[str, Any]] = {}
    for rr in review_rows:
        did = rr["detection_id"]
        if did not in latest_reviews:
            latest_reviews[did] = {
                "review_status": rr["review_status"],
                "reviewer_label": rr["reviewer_label"],
                "corrected_bbox": json.loads(rr["corrected_bbox_json"]) if rr["corrected_bbox_json"] else None,
                "notes": rr["notes"],
                "reviewer": rr["reviewer"],
                "reviewed_at": rr["created_at"],
            }

    out: list[dict[str, Any]] = []
    for r in rows:
        did = r["detection_id"]
        rev = latest_reviews.get(did)
        out.append(
            {
                "detection_id": did,
                "class_id": r["class_id"],
                "class_name": r["class_name"],
                "bbox": {
                    "x_min": r["x_min"],
                    "y_min": r["y_min"],
                    "x_max": r["x_max"],
                    "y_max": r["y_max"],
                },
                "normalized_bbox": json.loads(r["normalized_bbox_json"]),
                "confidence": r["confidence"],
                "confidence_available": bool(r["confidence_available"]),
                "source": r["source"],
                "model_version": r["model_version"],
                "tile_id": r["tile_id"],
                "scale": r["scale"],
                "verification_status": rev["review_status"] if rev else r["verification_status"],
                "original_verification_status": r["verification_status"],
                "review_required": bool(r["review_required"]),
                "attributes": json.loads(r["attributes_json"]),
                "human_review": rev,
            }
        )
    return out


def record_detection_review(
    analysis_id: str,
    detection_id: str,
    review_status: str,
    reviewer_label: Optional[str] = None,
    corrected_bbox: Optional[dict[str, int]] = None,
    notes: str = "",
    reviewer: str = "OPERATOR",
) -> dict[str, Any]:
    """
    Record an operator review or bounding-box correction in `a1_detection_reviews`.
    Original model bbox and predicted class in `a1_detections` are preserved untouched!
    """
    now = utc_now_iso()
    with get_connection() as conn:
        det = conn.execute(
            "SELECT detection_id, class_name, x_min, y_min, x_max, y_max FROM a1_detections WHERE analysis_id = ? AND detection_id = ?",
            (analysis_id, detection_id),
        ).fetchone()
        if det is None:
            raise FileNotFoundError(f"Detection '{detection_id}' not found for analysis '{analysis_id}'.")

        img = conn.execute(
            "SELECT width, height FROM a1_images WHERE analysis_id = ?",
            (analysis_id,),
        ).fetchone()
        if corrected_bbox is not None and img is not None:
            clipped = validate_and_clip_bbox(
                corrected_bbox["x_min"],
                corrected_bbox["y_min"],
                corrected_bbox["x_max"],
                corrected_bbox["y_max"],
                int(img["width"]),
                int(img["height"]),
            )
            if clipped is None:
                raise ValueError("Corrected bounding box is invalid or outside image bounds.")
            corrected_bbox = {
                "x_min": clipped[0],
                "y_min": clipped[1],
                "x_max": clipped[2],
                "y_max": clipped[3],
            }

        resolved_label = None
        if reviewer_label and reviewer_label.strip():
            resolved_label = resolve_lunar_class(reviewer_label.strip())["class_name"]

        conn.execute(
            """
            INSERT INTO a1_detection_reviews (
                analysis_id, detection_id, review_status, reviewer_label,
                corrected_bbox_json, notes, reviewer, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                analysis_id,
                detection_id,
                review_status,
                resolved_label,
                json.dumps(corrected_bbox) if corrected_bbox else None,
                notes,
                reviewer,
                now,
            ),
        )

    return {
        "analysis_id": analysis_id,
        "detection_id": detection_id,
        "review_status": review_status,
        "reviewer_label": resolved_label,
        "corrected_bbox": corrected_bbox,
        "notes": notes,
        "reviewer": reviewer,
        "created_at": now,
        "original_detection_preserved": True,
    }


def add_missed_hazard_detection(
    analysis_id: str,
    class_name: str,
    bbox: dict[str, int],
    reviewer: str = "OPERATOR",
    notes: str = "",
) -> dict[str, Any]:
    """Allow an operator to mark a missed hazard manually as source='human_review'."""
    now = utc_now_iso()
    with get_connection() as conn:
        img = conn.execute(
            "SELECT width, height FROM a1_images WHERE analysis_id = ?",
            (analysis_id,),
        ).fetchone()
        if img is None:
            raise FileNotFoundError(f"Analysis '{analysis_id}' not found.")

        iw, ih = int(img["width"]), int(img["height"])
        clipped = validate_and_clip_bbox(
            bbox["x_min"], bbox["y_min"], bbox["x_max"], bbox["y_max"], iw, ih
        )
        if clipped is None:
            raise ValueError("Missed hazard bounding box is outside image bounds or zero area.")
        x1, y1, x2, y2 = clipped
        tax = resolve_lunar_class(class_name, [x1, y1, x2, y2], (iw, ih))

        det_id = f"HUM-{uuid.uuid4().hex[:6].upper()}"
        norm_bbox = {
            "x_min": round(x1 / iw, 5),
            "y_min": round(y1 / ih, 5),
            "x_max": round(x2 / iw, 5),
            "y_max": round(y2 / ih, 5),
        }
        attrs = {"reviewer": reviewer, "notes": notes, "size_tier": tax["size_tier"]}

        conn.execute(
            """
            INSERT INTO a1_detections (
                analysis_id, detection_id, class_id, class_name,
                x_min, y_min, x_max, y_max, normalized_bbox_json,
                confidence, confidence_available, source, model_version,
                tile_id, scale, verification_status, review_required,
                attributes_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                analysis_id,
                det_id,
                int(tax["class_id"]),
                str(tax["class_name"]),
                x1,
                y1,
                x2,
                y2,
                json.dumps(norm_bbox),
                None,
                0,
                "human_review",
                reviewer,
                "manual-annotation",
                1.0,
                "human_confirmed",
                0,
                json.dumps(attrs),
                now,
            ),
        )
        conn.execute(
            """
            INSERT INTO a1_detection_reviews (
                analysis_id, detection_id, review_status, reviewer_label,
                corrected_bbox_json, notes, reviewer, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                analysis_id,
                det_id,
                "human_confirmed",
                str(tax["class_name"]),
                json.dumps({"x_min": x1, "y_min": y1, "x_max": x2, "y_max": y2}),
                notes or "Manually annotated missed hazard.",
                reviewer,
                now,
            ),
        )

    return {
        "detection_id": det_id,
        "id": det_id,
        "class_id": int(tax["class_id"]),
        "class_name": str(tax["class_name"]),
        "label": tax["display_name"],
        "bbox": {"x_min": x1, "y_min": y1, "x_max": x2, "y_max": y2},
        "bbox_px": [x1, y1, x2, y2],
        "normalized_bbox": norm_bbox,
        "confidence": None,
        "confidence_available": False,
        "source": "human_review",
        "detection_source": f"Human Review ({reviewer})",
        "model_version": reviewer,
        "tile_id": "manual-annotation",
        "scale": 1.0,
        "verification_status": "human_confirmed",
        "review_required": False,
        "attributes": attrs,
    }


def export_human_reviewed_yolo_bundle() -> dict[str, Any]:
    """
    Export all human-confirmed & manually-added detections across analyses into YOLO-ready
    normalized annotation lines without leaking unverified or rejected detections.
    """
    with get_connection() as conn:
        analyses = conn.execute(
            """
            SELECT a.id AS analysis_id, i.original_path, i.width, i.height
            FROM a1_analyses a
            JOIN a1_images i ON i.analysis_id = a.id
            ORDER BY a.created_at DESC
            """
        ).fetchall()

    exported_images: list[dict[str, Any]] = []
    for a in analyses:
        aid = a["analysis_id"]
        iw, ih = max(1, int(a["width"])), max(1, int(a["height"]))
        dets = get_a1_detections_from_db(aid)
        yolo_lines: list[str] = []
        confirmed_items: list[dict[str, Any]] = []
        for d in dets:
            rev = d.get("human_review")
            status = d.get("verification_status")
            if status != "human_confirmed" and not (rev and rev["review_status"] == "human_confirmed"):
                continue
            cls_name = (rev.get("reviewer_label") if rev else None) or d["class_name"]
            tax = resolve_lunar_class(cls_name)
            box = (rev.get("corrected_bbox") if rev else None) or d["bbox"]
            cx = ((box["x_min"] + box["x_max"]) / 2.0) / iw
            cy = ((box["y_min"] + box["y_max"]) / 2.0) / ih
            bw = (box["x_max"] - box["x_min"]) / iw
            bh = (box["y_max"] - box["y_min"]) / ih
            if bw <= 0 or bh <= 0:
                continue
            yolo_lines.append(f"{tax['class_id']} {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f}")
            confirmed_items.append({"detection_id": d["detection_id"], "class_name": tax["class_name"], "bbox": box})

        if yolo_lines:
            exported_images.append(
                {
                    "analysis_id": aid,
                    "image_path": a["original_path"],
                    "width": iw,
                    "height": ih,
                    "confirmed_count": len(yolo_lines),
                    "yolo_annotations": yolo_lines,
                    "items": confirmed_items,
                }
            )

    return {
        "total_reviewed_analyses": len(exported_images),
        "total_confirmed_annotations": sum(x["confirmed_count"] for x in exported_images),
        "records": exported_images,
    }
