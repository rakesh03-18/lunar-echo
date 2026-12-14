from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

_TMP_DIR = Path(tempfile.mkdtemp(prefix="lunar_echo_a1_test_"))
os.environ["LUNAR_ECHO_DATA_DIR"] = str(_TMP_DIR / "data")
os.environ["LUNAR_ECHO_DB_PATH"] = str(_TMP_DIR / "data" / "test_a1.db")
(_TMP_DIR / "data" / "models" / ".ultralytics" / "Ultralytics").mkdir(parents=True, exist_ok=True)
os.environ["YOLO_CONFIG_DIR"] = str(_TMP_DIR / "data" / "models" / ".ultralytics")

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient  # noqa: E402
from app.database import init_db  # noqa: E402
from app.main import app  # noqa: E402


def run_tests() -> None:
    init_db()
    lunar_img_path = PROJECT_ROOT / "public" / "assets" / "lunar-crater-boulder-dem.png"
    assert lunar_img_path.exists(), f"Missing test lunar asset: {lunar_img_path}"
    lunar_bytes = lunar_img_path.read_bytes()

    with TestClient(app) as client:
        # 1. /api/a1/health check
        h = client.get("/api/a1/health")
        assert h.status_code == 200, h.text
        hj = h.json()
        assert hj["yolo_model"]["status"] == "MODEL NOT INSTALLED"
        assert hj["ollama_vision"]["ollama_running"] is True
        assert hj["ollama_vision"]["text_model_available"] is True
        assert hj["ollama_vision"]["vision_available"] is True
        assert hj["ollama_vision"]["status"] == "VISION_READY"
        assert "qwen2.5vl:3b" in hj["ollama_vision"]["vision_models"]
        assert any(m.startswith("qwen3:4b") for m in hj["ollama_vision"]["installed_models"])
        print(
            "[PASS] /api/a1/health:",
            f"YOLO={hj['yolo_model']['status']},",
            f"OllamaVision={hj['ollama_vision']['status']},",
            f"Installed={hj['ollama_vision']['installed_models']},",
            f"DiskFreeGB={hj['ollama_vision']['disk_free_gb']}",
        )

        # 2. Invalid file validation
        bad = client.post(
            "/api/a1/analyze",
            files={"file": ("notes.txt", b"not an image", "text/plain")},
        )
        assert bad.status_code == 400
        print("[PASS] Invalid upload rejected with HTTP 400:", bad.json()["detail"])

        # 3. Actual lunar surface image upload + A1 analysis
        res = client.post(
            "/api/a1/analyze",
            files={"file": ("lunar-crater-boulder-dem.png", lunar_bytes, "image/png")},
            data={"min_separation_px": "14"},
        )
        assert res.status_code == 200, res.text
        data = res.json()
        analysis_id = data["analysis_id"]

        # Verify no local OS filesystem paths leak in JSON response
        raw_json = json.dumps(data)
        assert "C:\\" not in raw_json and "C:/" not in raw_json, "Local path leaked in API JSON!"

        assert data["image_info"]["filename"] == "lunar-crater-boulder-dem.png"
        assert data["image_info"]["width"] == 1024
        assert data["summary"]["total_hazards"] > 0
        assert data["yolo_model"]["status"] == "MODEL NOT INSTALLED"
        assert data["ollama_vision"]["status"] == "VISION_READY"
        assert data["ollama_vision"]["active_vision_model"] == "qwen2.5vl:3b"
        assert isinstance(data["ollama_vision"]["explanation"], str) and len(data["ollama_vision"]["explanation"]) > 40
        print(
            f"[PASS] /api/a1/analyze ({analysis_id}):",
            f"total={data['summary']['total_hazards']} (craters={data['summary']['crater_count']}, boulders={data['summary']['boulder_count']}, other={data['summary']['other_hazard_count']}),",
            f"time={data['summary']['processing_time_ms']}ms,",
            f"VLM={data['ollama_vision']['active_vision_model']} ({data['ollama_vision']['duration_ms']}ms)",
        )
        print("[PASS] Ollama Vision Explanation preview:", data["ollama_vision"]["explanation"][:260].replace("\n", " "))

        # 4. Verify all generated images serve cleanly via /api/a1/image/{id}/{kind}
        for kind in ("original", "overlay", "landing_map", "segmentation"):
            img_r = client.get(f"/api/a1/image/{analysis_id}/{kind}")
            assert img_r.status_code == 200 and len(img_r.content) > 1000, f"Image {kind} failed"
        print("[PASS] Served original, overlay, landing_map, and segmentation PNGs cleanly")

        # 5. Verify SQLite persistence via GET /api/a1/results/{id} and /api/a1/results
        fetched = client.get(f"/api/a1/results/{analysis_id}")
        assert fetched.status_code == 200 and fetched.json()["analysis_id"] == analysis_id

        listed = client.get("/api/a1/results")
        assert listed.status_code == 200
        assert any(r["analysis_id"] == analysis_id for r in listed.json()["results"])
        print("[PASS] SQLite persistence verified via /api/a1/results")

        # 6. Verify ultralytics.YOLO inference pipeline loads and executes cleanly on a real .pt model
        from ultralytics import YOLO  # noqa: E402
        import torch  # noqa: E402
        from ultralytics.nn.tasks import DetectionModel  # noqa: E402

        # Build a minimal offline YOLOv8n architecture file in temp (0 network calls) to test model loading + predict()
        cfg_yaml = Path(YOLO.__module__.replace(".", "/"))
        import ultralytics as ul  # noqa: E402
        yaml_path = Path(ul.__file__).parent / "cfg" / "models" / "v8" / "yolov8.yaml"
        det_model = DetectionModel(cfg=str(yaml_path), nc=2, verbose=False)
        det_model.names = {0: "crater", 1: "boulder"}
        temp_pt = _TMP_DIR / "data" / "models" / "lunar_hazards_yolo.pt"
        temp_pt.parent.mkdir(parents=True, exist_ok=True)
        torch.save({"model": det_model.half(), "train_args": {"task": "detect"}}, str(temp_pt))

        yolo_res = client.post(
            "/api/a1/analyze",
            files={"file": ("lunar-crater-boulder-dem.png", lunar_bytes, "image/png")},
        )
        assert yolo_res.status_code == 200, yolo_res.text
        yr = yolo_res.json()
        assert yr["yolo_model"]["status"] == "YOLO_LUNAR_READY"
        assert yr["detection_mode"] == "YOLO_LUNAR_INFERENCE"
        print(f"[PASS] Ultralytics YOLO pipeline loaded & executed offline ({yr['yolo_model']['model_name']}, mode={yr['detection_mode']})")


if __name__ == "__main__":
    run_tests()
