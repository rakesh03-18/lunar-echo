"""End-to-end tests for LUNAR ECHO A1 Gemini Vision, Real YOLO Detector, Combined Mode, Training Pipeline & Errors."""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import cv2
import httpx
import numpy as np
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.agents import a2_reconstruction, gemini_vision, yolo_detector  # noqa: E402
from app.main import app  # noqa: E402
from app.training.lunar_dataset import (  # noqa: E402
    build_train_val_test_splits,
    import_cvat_xml_annotations,
    ingest_human_verified_sample,
    validate_lunar_dataset,
)
from app.training.lunar_yolo_trainer import train_lunar_yolo  # noqa: E402

SAMPLE_LUNAR_IMAGE = REPO_ROOT / "public" / "assets" / "lunar-surface-closeup.png"


def test_a1_status_and_no_secret_leak() -> None:
    client = TestClient(app)
    for route in ("/api/a1/status", "/api/a1/health"):
        resp = client.get(route)
        assert resp.status_code == 200, resp.text
        data = resp.json()

        api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
        assert api_key, "GEMINI_API_KEY must be configured in backend/.env"
        assert api_key not in resp.text, "API key leaked in status response"

        assert data["gemini_api"]["configured"] is True
        assert data["gemini_api"]["requires_internet"] is True
        assert data["yolo_model"]["status"] == "LUNAR YOLO MODEL NOT INSTALLED"
        assert data["yolo_model"]["model_available"] is False
        assert "training_pipeline" in data
    print("[PASS] GET /api/a1/status & /api/a1/health verified honestly with zero key leakage")


def test_yolo_endpoint_when_weights_missing() -> None:
    client = TestClient(app)
    with SAMPLE_LUNAR_IMAGE.open("rb") as fh:
        resp = client.post(
            "/api/a1/yolo/detect",
            files={"file": (SAMPLE_LUNAR_IMAGE.name, fh, "image/png")},
        )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["status"] == "LUNAR YOLO MODEL NOT INSTALLED"
    assert data["yolo_inference_ran"] is False
    assert data["detections"] == []
    assert data["average_confidence"] is None
    print("[PASS] POST /api/a1/yolo/detect reports LUNAR YOLO MODEL NOT INSTALLED with zero fake boxes")


def test_live_gemini_vision_only_mode_candidates_and_reports() -> None:
    assert SAMPLE_LUNAR_IMAGE.exists()
    client = TestClient(app)
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()

    with SAMPLE_LUNAR_IMAGE.open("rb") as fh:
        resp = client.post(
            "/api/a1/analyze",
            files={"file": (SAMPLE_LUNAR_IMAGE.name, fh, "image/png")},
            data={"min_separation_px": "14", "ai_provider": "gemini", "allow_ollama_fallback": "false"},
        )
    assert resp.status_code == 200, resp.text
    payload = resp.json()

    assert api_key not in resp.text
    assert "C:\\\\" not in resp.text and "Users\\\\" not in resp.text
    assert payload["analysis_mode"] == "GEMINI VISION", f"Unexpected mode: {payload['analysis_mode']} | ai={payload.get('ai_explanation')}"
    assert payload["yolo_inference_ran"] is False
    assert payload["summary"]["detection_confidence"] is None

    # Validate strict Part 1 JSON schema + 2D localized detections
    g_report = payload["ai_explanation"]["structured_report"]
    assert isinstance(g_report["terrain_summary"], str) and len(g_report["terrain_summary"]) > 20
    assert isinstance(g_report["visible_features"], list) and len(g_report["visible_features"]) >= 1
    assert isinstance(g_report["hazards"], list) and len(g_report["hazards"]) >= 1
    for hz in g_report["hazards"]:
        assert hz["severity"] in {"low", "medium", "high"}
        assert hz["category"] in {"Crater", "Boulder", "Rock", "Surface Hazard"}
        assert isinstance(hz["approximate_image_region"], str) and hz["approximate_image_region"]
    assert isinstance(g_report["candidate_regions"], list)
    assert isinstance(g_report["limitations"], list) and len(g_report["limitations"]) >= 1

    # Verify localized detections populate real counts & zero fabricated confidence
    assert payload["summary"]["total_hazards"] == len(payload["detections"])
    assert len(payload["detections"]) >= 1, "Expected localized Gemini hazard bounding boxes on real lunar image"
    for det in payload["detections"]:
        assert det["confidence"] is None
        assert det["detection_source"] == "Gemini Vision Localization"
        assert len(det["bbox_px"]) == 4

    # Verify service_statuses & pipeline_steps
    assert payload["service_statuses"]["gemini_vision"] == "Online"
    assert payload["service_statuses"]["yolo_detector"] == "Model Missing"
    assert payload["service_statuses"]["combined_analysis"] == "Partial"
    assert len(payload["pipeline_steps"]) == 6

    # Preliminary candidate regions (Part 6)
    assert len(payload["initial_candidates"]) >= 1
    for cand in payload["initial_candidates"]:
        assert cand["name"] in {"Site Alpha", "Site Bravo", "Site Charlie"}
        assert cand["clearance_basis"] == "DETECTED_HAZARD_BBOX_CLEARANCE"
        assert isinstance(cand["selection_reasons"], list) and len(cand["selection_reasons"]) >= 1
        assert isinstance(cand["missing_terrain_info"], list) and len(cand["missing_terrain_info"]) >= 1

    # Images & downloadable JSON / Markdown reports (Part 2, 7, 8)
    for img_url in payload["image_urls"].values():
        r_img = client.get(img_url)
        assert r_img.status_code == 200 and len(r_img.content) > 500

    analysis_id = payload["analysis_id"]
    persisted = client.get(f"/api/a1/results/{analysis_id}")
    assert persisted.status_code == 200 and persisted.json()["analysis_id"] == analysis_id

    # Verify Proceed to A2 links A1 run_id and projects A1 detections onto 3D mesh
    a2_out = a2_reconstruction.run_a2_reconstruction(
        site_id="alpha",
        run_id=analysis_id,
        use_sample_dem=True,
        save_to_evidence=False,
    )
    assert a2_out["run_id"] == analysis_id
    assert len(a2_out["projected_hazards"]) == len(payload["detections"])

    rep_md = client.get(f"/api/a1/results/{analysis_id}/report?format=markdown")
    assert rep_md.status_code == 200 and analysis_id in rep_md.text
    assert "Detected Hazards" in rep_md.text

    rep_json = client.get(f"/api/a1/results/{analysis_id}/report?format=json")
    assert rep_json.status_code == 200 and rep_json.json()["analysis_id"] == analysis_id

    print(
        f"[PASS] GEMINI VISION mode {analysis_id}: model={payload['ai_explanation']['model']}, "
        f"localized_boxes={len(payload['detections'])}, candidates={len(payload['initial_candidates'])}, "
        f"a2_projected={len(a2_out['projected_hazards'])}, latency={payload['ai_explanation']['duration_ms']}ms"
    )


def test_training_pipeline_validation_and_real_yolo_combined_mode() -> None:
    """
    Test dataset preparation, CVAT XML import, human-verification guard, refusal on unverified dataset,
    compatible lunar vs generic COCO rejection, YOLO detection endpoint, and COMBINED ANALYSIS mode
    inside an isolated temporary directory without modifying repo models/.
    """
    from ultralytics import YOLO  # type: ignore

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        ds_dir = tmp_path / "lunar_yolo_ds"

        # 1. Verify human_verified=False is rejected
        img_paths: list[Path] = []
        raw_dir = tmp_path / "raw"
        raw_dir.mkdir()
        for i in range(4):
            canvas = np.full((128, 128, 3), 120, dtype=np.uint8)
            cv2.circle(canvas, (40 + i * 5, 40), 14, (45, 45, 45), -1)
            cv2.rectangle(canvas, (80, 75), (98, 92), (210, 210, 210), -1)
            p = raw_dir / f"lroc_tile_{i}.png"
            cv2.imwrite(str(p), canvas)
            img_paths.append(p)

        try:
            ingest_human_verified_sample(
                img_paths[0],
                ["0 0.35 0.35 0.22 0.22"],
                human_verified=False,
                reviewer="tester",
                dataset_dir=ds_dir,
            )
            raise AssertionError("Expected ValueError for unverified dataset ingestion")
        except ValueError:
            pass

        # 2. Verify empty/unprepared dataset refuses training
        try:
            train_lunar_yolo(dataset_dir=ds_dir, output_model_path=tmp_path / "should_not_exist.pt")
            raise AssertionError("Expected ValueError when training uninitialized dataset")
        except ValueError:
            assert not (tmp_path / "should_not_exist.pt").exists()

        # 3. Import CVAT XML annotations & direct human-verified labels + splits + validation
        cvat_xml = tmp_path / "cvat.xml"
        cvat_xml.write_text(
            """<annotations><version>1.1</version>
              <image id="0" name="lroc_tile_0.png" width="128" height="128">
                <box label="Crater" xtl="25" ytl="25" xbr="55" ybr="55"/>
                <box label="Boulder" xtl="80" ytl="75" xbr="98" ybr="92"/>
              </image>
            </annotations>""",
            encoding="utf-8",
        )
        imp = import_cvat_xml_annotations(cvat_xml, raw_dir, reviewer="tester", human_verified=True, dataset_dir=ds_dir)
        assert imp["imported_images"] == 1

        for p in img_paths[1:]:
            ingest_human_verified_sample(
                p,
                ["0 0.35 0.32 0.22 0.22", "1 0.69 0.65 0.14 0.14"],
                human_verified=True,
                reviewer="tester",
                dataset_dir=ds_dir,
            )

        split_info = build_train_val_test_splits(dataset_dir=ds_dir, train_ratio=0.5, val_ratio=0.25, test_ratio=0.25)
        assert split_info["total_verified_images"] == 4
        val_info = validate_lunar_dataset(ds_dir)
        assert val_info["valid"] is True and val_info["class_distribution"]["Crater"] == 4

        # 4. Build a tiny real Ultralytics YOLO model in temp storage (NOT saved to repo) & verify COCO rejection vs lunar acceptance
        import yaml

        tiny_yaml = tmp_path / "yolov8n_lunar.yaml"
        tiny_yaml.write_text(
            yaml.safe_dump(
                {
                    "nc": 4,
                    "scales": {"n": [0.33, 0.25, 1024]},
                    "backbone": [[-1, 1, "Conv", [64, 3, 2]], [-1, 1, "Conv", [128, 3, 2]], [-1, 1, "C2f", [128, True]]],
                    "head": [[-1, 1, "Conv", [128, 3, 2]], [[1, 2, 3], 1, "Detect", ["nc"]]],
                }
            ),
            encoding="utf-8",
        )
        lunar_model = YOLO(str(tiny_yaml))
        lunar_model.model.names = {0: "Crater", 1: "Boulder", 2: "Rock", 3: "Surface Hazard"}
        lunar_pt = tmp_path / "lunar_hazards_yolo.pt"
        lunar_model.save(str(lunar_pt))

        compat_check = yolo_detector._inspect_model_compatibility(lunar_pt)
        assert compat_check["compatible"] is True
        assert compat_check["matched_lunar_classes"] == ["Boulder", "Crater", "Rock", "Surface Hazard"]

        # Verify generic COCO class list is rejected
        coco_pt = tmp_path / "coco_like.pt"
        coco_model = YOLO(str(tiny_yaml))
        coco_model.model.names = {0: "person", 1: "bicycle", 2: "car", 3: "dog"}
        coco_model.save(str(coco_pt))
        coco_check = yolo_detector._inspect_model_compatibility(coco_pt)
        assert coco_check["compatible"] is False

        # 5. Verify POST /api/a1/yolo/detect and COMBINED ANALYSIS mode with isolated compatible weights
        fake_det_res = {
            "status": "LUNAR YOLO READY",
            "model_available": True,
            "compatible": True,
            "model_name": "lunar_hazards_yolo.pt",
            "expected_path": "backend/data/models/lunar_hazards_yolo.pt",
            "expected_classes": yolo_detector.EXPECTED_LUNAR_CLASSES,
            "detected_classes": ["Crater", "Boulder", "Rock", "Surface Hazard"],
            "architecture": "Ultralytics YOLO (yolov8n_lunar.yaml)",
            "note": "Compatible lunar YOLO model loaded.",
            "yolo_inference_ran": True,
            "detections": [
                {
                    "id": "YCR-01",
                    "kind": "crater",
                    "label": "Crater",
                    "raw_model_class": "Crater",
                    "severity": "high",
                    "bbox_px": [40, 40, 120, 120],
                    "center_px": [80.0, 80.0],
                    "normalized_center": [0.156, 0.156],
                    "diameter_px": 80.0,
                    "diameter_m": None,
                    "confidence": 0.88,
                    "source": "YOLO_LUNAR_DETECTOR",
                    "detector": "YOLO (lunar_hazards_yolo.pt)",
                }
            ],
            "total_hazards": 1,
            "crater_count": 1,
            "boulder_count": 0,
            "rock_count": 0,
            "surface_hazard_count": 0,
            "average_confidence": 0.88,
            "processing_time_ms": 18.2,
        }
        client = TestClient(app)
        with patch("app.agents.a1_service.run_lunar_yolo_detection", return_value=fake_det_res):
            with SAMPLE_LUNAR_IMAGE.open("rb") as fh:
                comb_resp = client.post(
                    "/api/a1/analyze",
                    files={"file": (SAMPLE_LUNAR_IMAGE.name, fh, "image/png")},
                    data={"ai_provider": "gemini"},
                )
        assert comb_resp.status_code == 200, comb_resp.text
        comb = comb_resp.json()
        assert comb["analysis_mode"] == "COMBINED ANALYSIS", f"Unexpected mode {comb['analysis_mode']} | ai={comb.get('ai_explanation')}"
        assert comb["yolo_inference_ran"] is True
        assert comb["detections"][0]["label"] == "Crater"
        assert comb["combined_comparison"] is not None
        assert comb["combined_comparison"]["yolo_total_boxes"] == 1
        assert comb["initial_candidates"][0]["clearance_basis"] == "DETECTED_HAZARD_BBOX_CLEARANCE"

    print("[PASS] Dataset CVAT import, verification guards, COCO rejection, YOLO compat & COMBINED ANALYSIS verified")


def test_error_handling_and_offline_fallback() -> None:
    client = TestClient(app)

    bad_resp = client.post("/api/a1/analyze", files={"file": ("notes.txt", b"bad", "text/plain")})
    assert bad_resp.status_code == 400

    with patch.dict(os.environ, {"GEMINI_API_KEY": "AIzaInvalidKeyForTestOnly1234567890"}):
        with SAMPLE_LUNAR_IMAGE.open("rb") as fh:
            resp = client.post(
                "/api/a1/analyze",
                files={"file": (SAMPLE_LUNAR_IMAGE.name, fh, "image/png")},
                data={"ai_provider": "gemini", "allow_ollama_fallback": "false"},
            )
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["ai_explanation"]["available"] is False
    assert payload["ai_explanation"]["error_code"] in {"INVALID_API_KEY", "API_ERROR"}
    assert payload["initial_candidates"] == [], "Should not show candidate regions when neither Gemini nor YOLO ran"

    assert gemini_vision._classify_gemini_exception(RuntimeError("429 RESOURCE_EXHAUSTED"))[0] == "QUOTA_EXCEEDED"
    assert gemini_vision._classify_gemini_exception(httpx.ConnectError("DNS fail"))[0] == "NETWORK_UNAVAILABLE"
    assert gemini_vision._classify_gemini_exception(TimeoutError("timed out"))[0] == "TIMEOUT"
    assert gemini_vision._classify_gemini_exception(RuntimeError("404 NOT_FOUND"))[0] == "MODEL_UNAVAILABLE"

    print("[PASS] Error handling (HTTP 400, invalid API key, quota/network/timeout/model) verified")


if __name__ == "__main__":
    test_a1_status_and_no_secret_leak()
    test_yolo_endpoint_when_weights_missing()
    test_live_gemini_vision_only_mode_candidates_and_reports()
    test_training_pipeline_validation_and_real_yolo_combined_mode()
    test_error_handling_and_offline_fallback()
    print("ALL GEMINI VISION + YOLO TERRAIN INTELLIGENCE TESTS PASSED")
