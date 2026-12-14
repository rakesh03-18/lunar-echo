from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np

_TMP_DIR = Path(tempfile.mkdtemp(prefix="lunar_echo_int_"))
os.environ["LUNAR_ECHO_DATA_DIR"] = str(_TMP_DIR / "data")
os.environ["LUNAR_ECHO_DB_PATH"] = str(_TMP_DIR / "data" / "test_lunar_echo.db")

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient  # noqa: E402
from app.database import init_db  # noqa: E402
from app.main import app  # noqa: E402


def _make_lunar_surface_image(dense: bool = False) -> bytes:
    """Create a 640x480 synthetic lunar surface image with distinct craters, boulders, and safe zones."""
    rng = np.random.default_rng(42 if not dense else 99)
    img = np.full((480, 640), 120.0, dtype=np.float32)
    img += cv2.GaussianBlur(rng.normal(0, 5.0, (480, 640)).astype(np.float32), (5, 5), 1.1)

    if not dense:
        # Place 3 craters and 3 boulders in specific quadrants leaving clean candidate landing corridors
        for cx, cy, r in [(140, 120, 38), (340, 260, 44), (520, 150, 32)]:
            cv2.circle(img, (cx - 2, cy - 2), r + 3, 185.0, 4)
            cv2.circle(img, (cx, cy), r, 42.0, -1)
        for bx, by, br in [(220, 380, 6), (440, 340, 5), (90, 300, 5)]:
            cv2.circle(img, (bx + 2, by + 2), br + 1, 22.0, -1)
            cv2.circle(img, (bx, by), br, 236.0, -1)
    else:
        # Dense crater field leaving minimal safe space
        for cy in range(60, 440, 85):
            for cx in range(60, 600, 85):
                cv2.circle(img, (cx - 2, cy - 2), 34, 185.0, 4)
                cv2.circle(img, (cx, cy), 30, 38.0, -1)

    ok, buf = cv2.imencode(".png", np.clip(img, 0, 255).astype(np.uint8))
    assert ok
    return buf.tobytes()


def _make_dem_csv() -> bytes:
    n = 32
    rows = []
    for r in range(n):
        vals = []
        for c in range(n):
            elev = 0.06 * (c - n / 2) * 2.0 + 0.4 * np.sin(r * 0.25)
            vals.append(f"{elev:.3f}")
        rows.append(",".join(vals))
    return "\n".join(rows).encode("utf-8")


def run_tests() -> None:
    init_db()
    with TestClient(app) as client:
        # 1. Model status check
        ms = client.get("/api/v1/models/status")
        assert ms.status_code == 200
        assert ms.json()["yolo"]["status"] == "MODEL NOT INSTALLED"
        assert ms.json()["voice_status"] == "PAUSED_TEXT_ONLY"
        print("[PASS] Model status: YOLO=MODEL NOT INSTALLED, voice=PAUSED_TEXT_ONLY")

        # 2. Upload lunar image & inspect preview file route
        up = client.post(
            "/api/v1/agents/a1/upload-image",
            files={"file": ("tycho_sample.png", _make_lunar_surface_image(False), "image/png")},
            data={"site_id": "alpha"},
        )
        assert up.status_code == 200, up.text
        art = up.json()["artifact"]
        assert art["width"] == 640 and art["height"] == 480

        prev = client.get(f"/api/v1/artifacts/file/{art['artifact_id']}")
        assert prev.status_code == 200 and len(prev.content) > 1000
        print(f"[PASS] Uploaded lunar image ({art['width']}x{art['height']}) and verified preview download")

        # 3. Run integrated analysis (2D image only, no DEM)
        run_res = client.post(
            "/api/v1/analysis/run",
            json={"image_artifact_id": art["artifact_id"], "min_separation_px": 14},
        )
        assert run_res.status_code == 200, run_res.text
        data = run_res.json()
        run_id = data["run_id"]

        assert data["a1"]["yolo_pipeline"]["status"] == "MODEL NOT INSTALLED"
        assert data["a1"]["total_hazards"] >= 3
        assert data["a2"]["is_estimated_from_2d_image"] is True
        assert data["a2"]["terrain_slope_available"] is False
        assert len(data["ranked_sites"]) == 3
        assert [s["site_label"] for s in data["ranked_sites"]] == ["SITE ALPHA", "SITE BRAVO", "SITE CHARLIE"]
        assert data["ranked_sites"][0]["risk_score"] <= data["ranked_sites"][1]["risk_score"] <= data["ranked_sites"][2]["risk_score"]
        assert data["ranked_sites"][0]["terrain_slope_label"].startswith("Unavailable")
        assert Path(_TMP_DIR / "data" / "reports" / Path(data["landing_map_url"]).name).exists()
        assert Path(_TMP_DIR / "data" / "reports" / Path(data["hazard_overlay_url"]).name).exists()
        print(
            f"[PASS] Integrated 2D analysis ({run_id}): hazards={data['a1']['total_hazards']}, "
            f"ranks={[round(s['risk_score'], 1) for s in data['ranked_sites']]}, "
            f"A6={data['a6']['engine']}"
        )

        # 4. Run integrated analysis WITH real DEM -> measured terrain slope must appear
        up_dem = client.post(
            "/api/v1/agents/a2/upload-dem",
            files={"file": ("calib_dem.csv", _make_dem_csv(), "text/csv")},
            data={"site_id": "alpha", "cellsize_m": "2.0"},
        )
        assert up_dem.status_code == 200
        dem_id = up_dem.json()["artifact"]["artifact_id"]

        run_dem = client.post(
            "/api/v1/analysis/run",
            json={"image_artifact_id": art["artifact_id"], "dem_artifact_id": dem_id, "min_separation_px": 14},
        )
        assert run_dem.status_code == 200
        d2 = run_dem.json()
        assert d2["a2"]["terrain_slope_available"] is True
        assert "Measured DEM" in d2["ranked_sites"][0]["terrain_slope_label"]
        print(f"[PASS] Integrated DEM analysis: slope={d2['ranked_sites'][0]['terrain_slope_label']}")

        # 5. Dense hazard image -> must NOT invent 3 fake candidate sites
        up_dense = client.post(
            "/api/v1/agents/a1/upload-image",
            files={"file": ("dense_craters.png", _make_lunar_surface_image(True), "image/png")},
            data={"site_id": "alpha"},
        )
        dense_art_id = up_dense.json()["artifact"]["artifact_id"]
        run_dense = client.post(
            "/api/v1/analysis/run",
            json={"image_artifact_id": dense_art_id, "min_separation_px": 18},
        )
        assert run_dense.status_code == 200
        dd = run_dense.json()
        assert len(dd["ranked_sites"]) < 3
        assert dd["zone_search"]["insufficiency_reason"] is not None
        print(f"[PASS] Dense crater guard: returned {len(dd['ranked_sites'])} site(s) with insufficiency notice")

        # 6. Mission Report & SQLite Persistence
        rep_html = client.get(f"/api/v1/analysis/{run_id}/report?format=html")
        assert rep_html.status_code == 200 and "LUNAR ECHO" in rep_html.text and "SITE ALPHA" in rep_html.text

        rep_json = client.get(f"/api/v1/analysis/{run_id}/report?format=json")
        assert rep_json.status_code == 200 and rep_json.json()["run_id"] == run_id

        runs = client.get("/api/v1/runs").json()["runs"]
        assert any(r["run_id"] == run_id for r in runs)
        print(f"[PASS] Reports (HTML+JSON) & SQLite persistence verified ({len(runs)} runs stored)")


if __name__ == "__main__":
    run_tests()
