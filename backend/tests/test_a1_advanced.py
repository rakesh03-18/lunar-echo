"""Comprehensive tests for A1 multi-scale tiling, WBF, coordinate mapping, SQLite schema, human review, and real lunar image pipeline."""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.agents.a1_taxonomy import resolve_lunar_class  # noqa: E402
from app.agents.box_fusion import (  # noqa: E402
    compute_overlapping_tiles,
    fuse_and_deduplicate_detections,
    tile_box_to_original,
    validate_and_clip_bbox,
)
from app.agents.yolo_detector import inspect_lunar_yolo_model  # noqa: E402
from app.config import DB_PATH  # noqa: E402
from app.main import app  # noqa: E402
from app.training.evaluator import evaluate_dataset_split, evaluate_predictions_against_gt  # noqa: E402


def run_unit_checks() -> None:
    # 1. Audit honest YOLO model status
    yolo_info = inspect_lunar_yolo_model()
    assert yolo_info["model_available"] is False
    assert yolo_info["lunar_trained"] is False
    assert yolo_info["status"] == "LUNAR YOLO MODEL NOT INSTALLED"
    print(f"[PASS] Honest YOLO model audit -> {yolo_info['status']}")

    # 2. Overlapping tile coverage including right/bottom edges
    tiles = compute_overlapping_tiles(2400, 1600, tile_size=1024, overlap_ratio=0.25, max_tiles=16)
    max_x = max(t.x_offset + t.width for t in tiles if t.tile_id != "tile-full")
    max_y = max(t.y_offset + t.height for t in tiles if t.tile_id != "tile-full")
    assert max_x == 2400 and max_y == 1600, f"Incomplete tile coverage: {max_x}x{max_y}"
    print(f"[PASS] Overlapping tile coverage 2400x1600 -> {len(tiles)} tiles (full edge coverage)")

    # 3. Tile-relative -> original-image coordinate conversion with 1.5x multi-scale factor
    edge_tile = [t for t in tiles if t.x_offset > 0 and t.y_offset > 0][0]
    mapped = tile_box_to_original((150.0, 225.0, 300.0, 375.0), tile=edge_tile, orig_width=2400, orig_height=1600, rescale_factor=1.5)
    assert mapped == (edge_tile.x_offset + 100, edge_tile.y_offset + 150, edge_tile.x_offset + 200, edge_tile.y_offset + 250)
    assert validate_and_clip_bbox(10, 10, 10, 20, 100, 100) is None  # zero width rejected
    print("[PASS] Tile-to-original & invalid bbox checks")

    # 4. Weighted Box Fusion & Crater double-count removal + preservation of small adjacent hazards
    raw_cands = [
        # Two tile predictions for same crater A
        {"class_id": 0, "class_name": "crater", "class_group": "crater", "source": "yolo", "x_min": 100, "y_min": 100, "x_max": 300, "y_max": 300, "confidence": 0.85, "tile_id": "tile-full", "scale": 1.0},
        {"class_id": 0, "class_name": "crater", "class_group": "crater", "source": "yolo", "x_min": 108, "y_min": 104, "x_max": 296, "y_max": 298, "confidence": 0.75, "tile_id": "tile-001", "scale": 1.0},
        # Interior crater shadow box (>=82% inside, >=38% area) -> should be deduplicated
        {"class_id": 0, "class_name": "crater", "class_group": "crater", "source": "yolo", "x_min": 120, "y_min": 120, "x_max": 265, "y_max": 265, "confidence": 0.42, "tile_id": "tile-001", "scale": 1.5},
        # Distinct small boulder perched right on the crater rim -> MUST be preserved!
        {"class_id": 3, "class_name": "boulder", "class_group": "boulder", "source": "yolo", "x_min": 280, "y_min": 190, "x_max": 310, "y_max": 220, "confidence": 0.68, "tile_id": "tile-001", "scale": 1.5},
    ]
    fused, removed = fuse_and_deduplicate_detections(raw_cands, image_width=1000, image_height=1000)
    assert len(fused) == 2, f"Expected 1 crater + 1 boulder, got {len(fused)}"
    assert removed == 2
    assert {f["class_group"] for f in fused} == {"crater", "boulder"}
    print(f"[PASS] WBF deduplication removed {removed} overlapping crater boxes while preserving adjacent boulder")

    # 5. Taxonomy & Evaluator sanity check
    tax_u = resolve_lunar_class("mystery mound", [10, 10, 50, 50], (500, 500))
    assert tax_u["class_name"] == "unknown_terrain_feature"
    ds_eval = evaluate_dataset_split()
    assert ds_eval["benchmark_ran"] is False
    gt = [
        {"image_name": "sample.png", "group": "crater", "bbox": (100, 100, 300, 300), "is_small": False},
        {"image_name": "sample.png", "group": "boulder", "bbox": (280, 190, 310, 220), "is_small": True},
        {"image_name": "sample.png", "group": "rock", "bbox": (400, 400, 418, 418), "is_small": True},
    ]
    preds = [
        {"image_name": "sample.png", "class_name": "crater", "bbox": {"x_min": 102, "y_min": 102, "x_max": 298, "y_max": 298}, "confidence": 0.90},
        {"image_name": "sample.png", "class_name": "boulder", "bbox": {"x_min": 279, "y_min": 189, "x_max": 311, "y_max": 221}, "confidence": 0.80},
    ]
    metrics = evaluate_predictions_against_gt(preds, gt)
    assert metrics["tp"] == 2 and metrics["fp"] == 0 and metrics["fn"] == 1
    assert metrics["small_object_recall"] == 0.5
    print(f"[PASS] Evaluator metrics (P={metrics['precision']}, R={metrics['recall']}, small_R={metrics['small_object_recall']})")


def run_api_e2e_checks() -> None:
    with TestClient(app) as client:
        # Models & health endpoint
        h = client.get("/api/a1/status")
        assert h.status_code == 200
        m = client.get("/api/a1/models")
        assert m.status_code == 200 and m.json()["yolo"]["lunar_trained"] is False

        # Upload real lunar sample image through high-recall pipeline
        sample_img = PROJECT_DIR / "public" / "assets" / "lunar-surface-closeup.png"
        assert sample_img.exists(), f"Missing real lunar test image: {sample_img}"
        img_bytes = sample_img.read_bytes()

        resp = client.post(
            "/api/a1/analyze/high-recall",
            files={"file": (sample_img.name, img_bytes, "image/png")},
            data={"ai_provider": "gemini", "allow_ollama_fallback": "false"},
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        aid = data["analysis_id"]
        assert data["schema_version"] == "1.0"
        assert data["image"]["sha256"]
        assert data["image"]["width"] == data["image_info"]["original_width"]
        assert data["image"]["height"] == data["image_info"]["original_height"]
        assert data["inference"]["mode"] == "high_recall"
        assert data["model_status"]["lunar_trained"] is False
        print(
            f"[PASS] POST /api/a1/analyze/high-recall ({aid}) -> {data['image']['width']}x{data['image']['height']} px, "
            f"mode={data['analysis_mode']}, detections={len(data['detections'])}, tiles={data['inference']['tiles_processed']}"
        )

        # Verify all returned bboxes stay strictly inside original image bounds
        ow, oh = data["image"]["width"], data["image"]["height"]
        for det in data["detections"]:
            b = det["bbox"]
            assert 0 <= b["x_min"] < b["x_max"] <= ow
            assert 0 <= b["y_min"] < b["y_max"] <= oh
            if det["source"] == "gemini_vision":
                assert det["confidence"] is None and det["confidence_available"] is False

        # Verify normalized SQLite tables populated
        with sqlite3.connect(str(DB_PATH)) as conn:
            a_cnt = conn.execute("SELECT COUNT(*) FROM a1_analyses WHERE id = ?", (aid,)).fetchone()[0]
            i_cnt = conn.execute("SELECT COUNT(*) FROM a1_images WHERE analysis_id = ?", (aid,)).fetchone()[0]
            d_cnt = conn.execute("SELECT COUNT(*) FROM a1_detections WHERE analysis_id = ?", (aid,)).fetchone()[0]
            assert a_cnt == 1 and i_cnt == 1 and d_cnt == len(data["detections"])
        print(f"[PASS] SQLite tables populated cleanly (detections={d_cnt})")

        # Annotated image, detections endpoint, report endpoint, history
        assert client.get(f"/api/a1/annotated/{aid}").status_code == 200
        assert client.get(f"/api/a1/detections/{aid}").status_code == 200
        assert client.get(f"/api/a1/report/{aid}?format=markdown").status_code == 200
        assert client.get("/api/a1/history").status_code == 200

        # Human review workflow (confirm/correct if detection exists + mark missed hazard + export)
        if data["detections"]:
            first_id = data["detections"][0]["detection_id"]
            rev_r = client.post(
                f"/api/a1/detections/{first_id}/review",
                json={"analysis_id": aid, "review_status": "human_confirmed", "notes": "Verified crater rim"},
            )
            assert rev_r.status_code == 200, rev_r.text
            corr_r = client.post(
                f"/api/a1/detections/{first_id}/correct",
                json={
                    "analysis_id": aid,
                    "bbox": {"x_min": 20, "y_min": 20, "x_max": 120, "y_max": 120},
                    "reviewer_label": "crater",
                    "notes": "Tightened rim box",
                },
            )
            assert corr_r.status_code == 200, corr_r.text
            assert corr_r.json()["original_detection_preserved"] is True

        miss_r = client.post(
            f"/api/a1/analyses/{aid}/missed-hazard",
            json={
                "class_name": "small_boulder",
                "bbox": {"x_min": 40, "y_min": 40, "x_max": 75, "y_max": 75},
                "notes": "Operator marked small boulder missed during pass",
            },
        )
        assert miss_r.status_code == 200, miss_r.text
        exp_r = client.get("/api/a1/reviews/export")
        assert exp_r.status_code == 200 and exp_r.json()["total_confirmed_annotations"] >= 1
        print(f"[PASS] Human review & export verified (confirmed_exported={exp_r.json()['total_confirmed_annotations']})")


if __name__ == "__main__":
    run_unit_checks()
    run_api_e2e_checks()
