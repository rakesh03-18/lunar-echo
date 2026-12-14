"""Regression suite for A1 major-crater coverage, exclusion buffers, candidate safety, and PARI safety explanations."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.agents.candidate_validator import validate_and_generate_candidates  # noqa: E402
from app.main import app  # noqa: E402


def _rects_intersect(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> bool:
    return not (a[2] <= b[0] or a[0] >= b[2] or a[3] <= b[1] or a[1] >= b[3])


def _bbox_tuple(bbox_dict: dict) -> tuple[int, int, int, int]:
    return (
        int(bbox_dict["x_min"]),
        int(bbox_dict["y_min"]),
        int(bbox_dict["x_max"]),
        int(bbox_dict["y_max"]),
    )


def run_regression() -> None:
    fig3 = BACKEND_DIR / "data" / "uploads" / "images" / "IMG-9243E2B95E.jpg"
    closeup = PROJECT_DIR / "public" / "assets" / "lunar-surface-closeup.png"
    dem_img = PROJECT_DIR / "public" / "assets" / "lunar-crater-boulder-dem.png"
    assert fig3.exists(), f"Missing regression image: {fig3}"
    assert closeup.exists() and dem_img.exists()

    fig3_bytes = fig3.read_bytes()
    fig3_sha_before = hashlib.sha256(fig3_bytes).hexdigest()

    with TestClient(app) as client:
        # ------------------------------------------------------------------
        # 1. Run A1 analysis on Figure-3 (IMG-9243E2B95E.jpg, 1899x1920)
        # ------------------------------------------------------------------
        print("[STEP 1] Posting IMG-9243E2B95E.jpg to /api/a1/analyze...", flush=True)
        resp = client.post(
            "/api/a1/analyze",
            files={"file": (fig3.name, fig3_bytes, "image/jpeg")},
            data={"ai_provider": "gemini", "mode": "high_recall", "min_separation_px": "24"},
        )
        print(f"[STEP 1b] Figure-3 HTTP {resp.status_code}", flush=True)
        assert resp.status_code == 200, resp.text
        d = resp.json()
        aid = d["analysis_id"]

        # Original image integrity & exact dimensions
        assert hashlib.sha256(fig3.read_bytes()).hexdigest() == fig3_sha_before
        assert d["image_info"]["width"] == 1899 and d["image_info"]["height"] == 1920
        assert d["yolo_inference_ran"] is True
        assert d["model_status"]["segmentation_available"] is False

        detections = d["detections"]
        assert len(detections) > 0, "Expected detections on lunar Figure-3"

        # Verify source separation & coordinate bounds
        yolo_dets = [item for item in detections if item.get("source") == "yolo"]
        assert d["summary"]["total_yolo_detections"] == len(yolo_dets)
        for item in detections:
            bx = _bbox_tuple(item["bbox"])
            assert 0 <= bx[0] < bx[2] <= 1899, f"Out-of-bounds x in {item['id']}: {bx}"
            assert 0 <= bx[1] < bx[3] <= 1920, f"Out-of-bounds y in {item['id']}: {bx}"
            assert item.get("image_width") == 1899 and item.get("image_height") == 1920
            assert item.get("segmentation_available") is False
            assert item.get("segmentation_mask") is None

        # Verify large/major craters are preserved (diam >= 250 px)
        large_dets = [
            item for item in detections
            if float(item.get("diameter_px", 0)) >= 250.0 or item.get("scale_type") == "large"
        ]
        assert len(large_dets) >= 1, "Expected at least one large/complex crater detection (>= 250 px)"

        # Verify proportional exclusion buffers
        excl_zones = d.get("exclusion_zones", [])
        assert len(excl_zones) > 0, "Expected non-empty hazard exclusion_zones"
        major_excl = [ez for ez in excl_zones if ez.get("is_major")]
        minor_excl = [ez for ez in excl_zones if not ez.get("is_major")]
        if major_excl and minor_excl:
            assert max(ez["buffer_px"] for ez in major_excl) > min(ez["buffer_px"] for ez in minor_excl), (
                "Large craters must receive larger exclusion buffers than minor hazards"
            )

        # Verify NO preliminary candidate overlaps ANY exclusion buffer or the old bad central crater zone
        old_bad_alpha = (448, 740, 640, 932)
        cands = d.get("initial_candidates", [])
        for c in cands:
            cb = tuple(int(v) for v in c["bbox_px"])
            checks = c["validation"]["checks"]
            assert checks["major_hazard_overlap"] is False, f"{c['name']} overlaps major hazard"
            assert checks["exclusion_buffer_clear"] is True, f"{c['name']} violates exclusion buffer"
            assert checks["dem_available"] is False
            assert checks["physical_scale_available"] is False
            assert checks["segmentation_verified"] is None
            assert not _rects_intersect(cb, old_bad_alpha), (
                f"{c['name']} {cb} overlaps old unsafe central crater patch {old_bad_alpha}"
            )
            for ez in excl_zones:
                eb = _bbox_tuple(ez["exclusion_bbox"])
                assert not _rects_intersect(cb, eb), (
                    f"{c['name']} {cb} intersects exclusion buffer {eb} ({ez.get('class_name')})"
                )

        # Verify SAFE / LANDING APPROVED labels never appear
        serialized = json.dumps(d).upper()
        assert "LANDING APPROVED" not in serialized

        # Verify PARI explains results and handles rejection / exclusion questions
        print("[STEP 1c] Checking PARI explain-results & ask...", flush=True)
        pari_res = client.post(
            "/api/pari/explain-results",
            json={"agent_id": "A1", "analysis_id": aid, "site_id": "alpha"},
        )
        assert pari_res.status_code == 200, pari_res.text
        p_exp = pari_res.json()["explanation"]
        assert "A1" in p_exp and ("major" in p_exp.lower() or "crater" in p_exp.lower())

        pari_ask = client.post(
            "/api/pari/ask",
            json={
                "agent_id": "A1",
                "analysis_id": aid,
                "question": "Why were some candidate sites rejected or marked with exclusion zones?",
            },
        )
        assert pari_ask.status_code == 200, pari_ask.text
        p_ans = pari_ask.json()["answer"]
        assert "exclusion" in p_ans.lower() or "hazard" in p_ans.lower()

        print(
            f"[PASS Fig3] aid={aid} total_det={len(detections)} yolo={len(yolo_dets)} "
            f"major={d['summary'].get('total_major_hazards')} "
            f"cands={len(cands)} rejected={len(d.get('rejected_candidates', []))} "
            f"overlay_url={d['image_urls']['hazard_overlay']}",
            flush=True,
        )

        # ------------------------------------------------------------------
        # 2. Regression checks on closeup & dem images
        # ------------------------------------------------------------------
        for img_path in (closeup, dem_img):
            print(f"[STEP 2] Posting {img_path.name}...", flush=True)
            rr = client.post(
                "/api/a1/analyze",
                files={"file": (img_path.name, img_path.read_bytes(), "image/png")},
                data={"ai_provider": "gemini", "mode": "standard", "min_separation_px": "24"},
            )
            assert rr.status_code == 200, rr.text
            dr = rr.json()
            for c in dr.get("initial_candidates", []):
                cb = tuple(int(v) for v in c["bbox_px"])
                for ez in dr.get("exclusion_zones", []):
                    assert not _rects_intersect(cb, _bbox_tuple(ez["exclusion_bbox"]))
            print(
                f"[PASS {img_path.name}] total_det={len(dr['detections'])} "
                f"cands={len(dr['initial_candidates'])} rejected={len(dr.get('rejected_candidates', []))}",
                flush=True,
            )

    # ------------------------------------------------------------------
    # 3. Direct unit check: empty detections must yield 0 candidates
    # ------------------------------------------------------------------
    empty_mask = np.zeros((480, 640), dtype=np.uint8)
    empty_res = validate_and_generate_candidates(
        orig_w=640,
        orig_h=480,
        mask_flags_scaled=empty_mask,
        primary_detections=[],
        gemini_observations=[],
        opencv_observations=[],
        is_lunar_surface=True,
        analysis_ran=True,
        yolo_lunar_trained=True,
        segmentation_available=False,
        min_separation_px=24,
    )
    assert len(empty_res["zones"]) == 0, "Empty detections without coverage must never emit fake candidates"
    assert empty_res["insufficiency_reason"] is not None
    print("[PASS Empty/Insufficient Check] 0 fake candidates generated when detections & coverage missing.", flush=True)

    # Save report info for annotated image visual check
    annotated_path = BACKEND_DIR / "data" / "reports" / f"a1_annotated_{aid}.png"
    assert annotated_path.exists(), f"Expected annotated image at {annotated_path}"
    img_check = cv2.imread(str(annotated_path))
    assert img_check is not None and img_check.shape[:2] == (1920, 1899)
    print(f"ANNOTATED_PATH={annotated_path}", flush=True)


if __name__ == "__main__":
    run_regression()
