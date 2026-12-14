from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np

# Use an isolated temporary database & data directory for automated testing
_TMP_DIR = Path(tempfile.mkdtemp(prefix="lunar_echo_test_"))
os.environ["LUNAR_ECHO_DATA_DIR"] = str(_TMP_DIR / "data")
os.environ["LUNAR_ECHO_DB_PATH"] = str(_TMP_DIR / "data" / "test_lunar_echo.db")

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient  # noqa: E402
from app.database import init_db  # noqa: E402
from app.main import app  # noqa: E402


def _make_synthetic_lunar_png() -> bytes:
    """Create a 320x320 synthetic grayscale lunar patch with craters and bright boulders."""
    img = np.full((320, 320), 115, dtype=np.uint8)
    # Add two clear crater bowls with bright rims & dark interiors
    cv2.circle(img, (90, 95), 34, 185, 4)
    cv2.circle(img, (90, 95), 30, 32, -1)
    cv2.circle(img, (220, 210), 26, 178, 3)
    cv2.circle(img, (220, 210), 22, 38, -1)
    # Add bright boulder dots
    cv2.circle(img, (150, 140), 5, 240, -1)
    cv2.circle(img, (165, 155), 4, 235, -1)
    ok, buf = cv2.imencode(".png", img)
    assert ok
    return buf.tobytes()


def _make_synthetic_dem_csv() -> bytes:
    """Create a 40x40 CSV elevation matrix (meters) with a crater depression & gentle landing flat."""
    n = 40
    lines: list[str] = []
    for r in range(n):
        row_vals: list[str] = []
        for c in range(n):
            x = (c - n / 2) * 2.0
            z = (r - n / 2) * 2.0
            dist = ((x - 24.0) ** 2 + (z + 18.0) ** 2) ** 0.5
            elev = 0.05 * x - (3.5 * max(0.0, 1.0 - (dist / 14.0) ** 2))
            row_vals.append(f"{elev:.3f}")
        lines.append(",".join(row_vals))
    return "\n".join(lines).encode("utf-8")


def run_all_tests() -> None:
    init_db()
    with TestClient(app) as client:
        # 1. Health & agent registry check
        r = client.get("/api/health")
        assert r.status_code == 200, r.text
        health = r.json()
        print("[PASS] /api/health:", health["overall_status"], "ollama:", health["ai_runtime"]["status"], health["ai_runtime"]["required_model_state"])

        r = client.get("/api/agents")
        assert r.status_code == 200
        assert r.json()["voice_status"] == "PAUSED_TEXT_ONLY"
        print("[PASS] /api/agents voice_status=PAUSED_TEXT_ONLY")

        # 2. A1 Image Upload + Analysis + CSV Report
        png_bytes = _make_synthetic_lunar_png()
        up_img = client.post(
            "/api/v1/agents/a1/upload-image",
            files={"file": ("test_lunar_tile.png", png_bytes, "image/png")},
            data={"site_id": "alpha", "meters_per_pixel": "0.5"},
        )
        assert up_img.status_code == 200, up_img.text
        img_art_id = up_img.json()["artifact"]["artifact_id"]

        a1_res = client.post(
            "/api/v1/agents/a1/analyze",
            json={"site_id": "alpha", "artifact_id": img_art_id, "meters_per_pixel": 0.5},
        )
        assert a1_res.status_code == 200, a1_res.text
        a1 = a1_res.json()
        run_id = a1["run_id"]
        assert a1["yolo_pipeline"]["status"] == "TRAINING_OR_WEIGHTS_PENDING"
        assert (a1["crater_count"] + a1["boulder_count"]) >= 1
        assert Path(_TMP_DIR / "data" / "reports" / Path(a1["annotated_image_url"]).name).exists()

        rep_csv = client.get(f"/api/v1/agents/a1/report/alpha?format=csv&run_id={run_id}")
        assert rep_csv.status_code == 200
        assert "feature_id" in rep_csv.text
        print(f"[PASS] A1 upload+analyze+report: craters={a1['crater_count']}, boulders={a1['boulder_count']}, yolo={a1['yolo_pipeline']['status']}")

        # 3. A2 Error Guardrail (no DEM & use_sample_dem=false must reject) + Real CSV DEM Upload + 3D Mesh
        a2_bad = client.post(
            "/api/v1/agents/a2/reconstruct",
            json={"site_id": "alpha", "run_id": run_id, "use_sample_dem": False},
        )
        assert a2_bad.status_code == 400
        print("[PASS] A2 scientific guardrail rejected photo-only reconstruction without DEM")

        dem_bytes = _make_synthetic_dem_csv()
        up_dem = client.post(
            "/api/v1/agents/a2/upload-dem",
            files={"file": ("test_site.csv", dem_bytes, "text/csv")},
            data={"site_id": "alpha", "run_id": run_id, "cellsize_m": "2.0"},
        )
        assert up_dem.status_code == 200, up_dem.text
        dem_art_id = up_dem.json()["artifact"]["artifact_id"]

        a2_res = client.post(
            "/api/v1/agents/a2/reconstruct",
            json={"site_id": "alpha", "run_id": run_id, "dem_artifact_id": dem_art_id, "use_sample_dem": False},
        )
        assert a2_res.status_code == 200, a2_res.text
        a2 = a2_res.json()
        assert a2["is_sample_dem"] is False
        assert a2["grid_dim"] == 72
        assert len(a2["projected_hazards"]) == (a1["crater_count"] + a1["boulder_count"])
        print(f"[PASS] A2 CSV DEM 3D mesh: mean_slope={a2['stats']['mean_slope_deg']}deg, projected_hazards={len(a2['projected_hazards'])}")

        # 4. A3 Descent Simulation (Nominal vs Shifted scenarios)
        a3_nom = client.post(
            "/api/v1/agents/a3/simulate",
            json={"site_id": "alpha", "run_id": run_id, "scenario_name": "Nominal Center"},
        )
        assert a3_nom.status_code == 200, a3_nom.text
        a3_n = a3_nom.json()
        assert len(a3_n["trajectory"]) >= 5

        a3_shift = client.post(
            "/api/v1/agents/a3/simulate",
            json={
                "site_id": "alpha",
                "run_id": run_id,
                "scenario_name": "Shifted Into Crater",
                "drift_x_m": 24.0,
                "drift_z_m": -18.0,
                "max_safe_slope_deg": 4.0,
            },
        )
        assert a3_shift.status_code == 200
        a3_s = a3_shift.json()
        assert a3_s["outcome"] in {"MARGINAL", "FAILURE"}
        print(f"[PASS] A3 Descent scenarios: Nominal={a3_n['outcome']}, Shifted={a3_s['outcome']}")

        # 5. A4 Plume Intelligence
        a4_res = client.post(
            "/api/v1/agents/a4/plume",
            json={"site_id": "alpha", "run_id": run_id, "thrust_n": 3200.0, "hover_altitude_m": 3.0},
        )
        assert a4_res.status_code == 200, a4_res.text
        a4 = a4_res.json()
        assert a4["zones_m"]["outer_dispersion_radius_m"] > a4["zones_m"]["scour_radius_m"] > 0
        assert len(a4["asset_exposures"]) == 3
        print(f"[PASS] A4 Plume: tier={a4['overall_plume_tier']}, scour={a4['zones_m']['scour_radius_m']}m, outer={a4['zones_m']['outer_dispersion_radius_m']}m")

        # 6. A5 Risk Assessment on Alpha, then check A7 insufficient evidence before Beta/Gamma
        a5_res = client.post("/api/v1/agents/a5/assess", json={"site_id": "alpha", "run_id": run_id})
        assert a5_res.status_code == 200, a5_res.text
        a5 = a5_res.json()
        assert 0.0 <= a5["composite_risk_score"] <= 100.0
        assert len(a5["contributions"]) == 6
        print(f"[PASS] A5 Risk (Alpha): score={a5['composite_risk_score']}, cat={a5['hazard_category']}")

        # 7. Run connected multi-site pipeline across Alpha, Beta, Gamma -> A7 Decision -> Human Review -> A6 Explainability
        pipe = client.post("/api/v1/pipeline/run", json={"all_sites": True, "include_a6": True})
        assert pipe.status_code == 200, pipe.text
        pipe_data = pipe.json()
        a7 = pipe_data["a7"]
        a6 = pipe_data["a6"]
        assert a7["requires_human_review"] is True
        assert len(a7["ranked_sites"]) == 3
        print(f"[PASS] Connected A1-A7 Pipeline: top_site={a7['recommended_site_id']}, status={a7['recommendation_status']}, A6_engine={a6['engine']}")

        # 8. Mandatory Human Review Gate
        rev = client.post(
            "/api/v1/agents/a7/review",
            json={
                "run_id": a7["run_id"],
                "recommended_site_id": a7["recommended_site_id"],
                "decision": "APPROVED",
                "reviewer": "Test Engineer",
                "notes": "Verified A1-A7 end-to-end persistence.",
            },
        )
        assert rev.status_code == 200, rev.text
        print("[PASS] A7 Human Review saved:", rev.json()["review"]["decision"])

        # 9. Evidence Centre Run Bundle & Evidence Ledger
        runs_res = client.get("/api/v1/runs")
        assert runs_res.status_code == 200
        runs = runs_res.json()["runs"]
        assert len(runs) >= 2

        bundle_res = client.get(f"/api/v1/runs/{run_id}")
        assert bundle_res.status_code == 200
        bundle = bundle_res.json()
        assert set(["A1", "A2", "A3", "A4", "A5"]).issubset(bundle["latest_by_agent"].keys())

        ev_res = client.get("/api/evidence")
        assert ev_res.status_code == 200
        assert len(ev_res.json()) >= 5
        print(f"[PASS] Evidence Centre: {len(runs)} runs stored, {len(ev_res.json())} evidence ledger entries persisted.")


if __name__ == "__main__":
    run_all_tests()
