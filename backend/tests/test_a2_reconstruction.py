"""Isolated verification & known-raster math tests for LUNAR ECHO A2 3D Terrain Reconstruction."""
from __future__ import annotations

import math
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import numpy as np
import tifffile
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _build_known_geotiff(path: Path, cellsize_m: float = 5.0) -> tuple[np.ndarray, float]:
    """
    Create a deterministic 32x32 float32 GeoTIFF with known planar ramp (dz/dx = 0.2 => slope ~11.3099 deg),
    explicit GeoTIFF tags (CRS EPSG:32618, ModelPixelScale, ModelTiepoint, GDAL_NODATA), and 4 NoData corner cells.
    """
    rows, cols = 32, 32
    xs = np.arange(cols, dtype=np.float32) * cellsize_m
    ys = np.arange(rows, dtype=np.float32) * cellsize_m
    xx, _yy = np.meshgrid(xs, ys)
    elev = (100.0 + 0.2 * xx).astype(np.float32)
    elev[0, 0] = -9999.0
    elev[0, -1] = -9999.0
    elev[-1, 0] = -9999.0
    elev[-1, -1] = -9999.0

    extratags = [
        (33550, "d", 3, (cellsize_m, cellsize_m, 0.0), True),
        (33922, "d", 6, (0.0, 0.0, 0.0, 500000.0, 4000000.0, 0.0), True),
        (34735, "H", 12, (1, 1, 0, 2, 1024, 0, 1, 1, 3072, 0, 1, 32618), True),
        (42113, "s", 6, "-9999", True),
    ]
    tifffile.imwrite(path, elev, extratags=extratags)
    expected_slope_deg = math.degrees(math.atan(0.2))
    return elev, expected_slope_deg


def test_a2_known_geotiff_ascii_csv_and_a1_a3_integration() -> None:
    import app.agents.a1_service as a1_srv
    import app.agents.a1_terrain as a1_ter
    import app.agents.a2_service as a2_srv
    import app.config as cfg
    import app.database as db
    import app.main as main_mod
    from app.database import init_db

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        tmp_db = tmp_path / "test_a2.db"
        tmp_dems = tmp_path / "dems"
        tmp_imgs = tmp_path / "images"
        tmp_rep = tmp_path / "reports"
        for d in (tmp_dems, tmp_imgs, tmp_rep):
            d.mkdir(parents=True, exist_ok=True)

        with patch.object(cfg, "DB_PATH", tmp_db), \
             patch.object(db, "DB_PATH", tmp_db), \
             patch.object(cfg, "DEMS_UPLOAD_DIR", tmp_dems), \
             patch.object(db, "DEMS_UPLOAD_DIR", tmp_dems), \
             patch.object(a2_srv, "DEMS_UPLOAD_DIR", tmp_dems), \
             patch.object(cfg, "IMAGES_UPLOAD_DIR", tmp_imgs), \
             patch.object(db, "IMAGES_UPLOAD_DIR", tmp_imgs), \
             patch.object(a1_ter, "IMAGES_UPLOAD_DIR", tmp_imgs), \
             patch.object(cfg, "REPORTS_DIR", tmp_rep), \
             patch.object(db, "REPORTS_DIR", tmp_rep), \
             patch.object(a2_srv, "REPORTS_DIR", tmp_rep), \
             patch.object(a1_srv, "REPORTS_DIR", tmp_rep), \
             patch.object(main_mod, "REPORTS_DIR", tmp_rep):
            init_db()
            client = TestClient(main_mod.app)

            # 1. Missing DEM status check
            st0 = client.get("/api/a2/status")
            assert st0.status_code == 200
            assert st0.json()["dem_available"] is False
            assert "GeoTIFF (.tif, .tiff)" in st0.json()["supported_formats"]

            # 2. Reconstruct without DEM refuses cleanly
            r_no_dem = client.post("/api/a2/reconstruct", json={})
            assert r_no_dem.status_code == 400
            assert "DEM data required" in r_no_dem.json()["detail"]

            # 3. Reject ordinary RGB photo as DEM
            bad_dem = client.post(
                "/api/a2/upload-dem",
                files={"file": ("photo.png", b"not-a-dem", "image/png")},
            )
            assert bad_dem.status_code == 400

            # 4. Known-math GeoTIFF test (exact slope atan(0.2)=11.31 deg, NoData handling, CRS, .obj, report)
            tif_path = tmp_path / "known_ramp_5m.tif"
            _elev, expected_slope = _build_known_geotiff(tif_path, cellsize_m=5.0)
            with tif_path.open("rb") as fh:
                up_resp = client.post(
                    "/api/a2/upload-dem",
                    files={"file": (tif_path.name, fh, "image/tiff")},
                    data={"site_id": "alpha", "is_demo": "true"},
                )
            assert up_resp.status_code == 200, up_resp.text
            art = up_resp.json()["artifact"]
            assert art["width"] == 32 and art["height"] == 32
            assert art["metadata"]["crs"] == "EPSG:32618"
            assert art["metadata"]["scale_known"] is True

            rec_resp = client.post(
                "/api/a2/reconstruct",
                json={"dem_artifact_id": art["artifact_id"], "site_id": "alpha", "roughness_window": 5},
            )
            assert rec_resp.status_code == 200, rec_resp.text
            rec = rec_resp.json()
            analysis_id = rec["analysis_id"]
            m = rec["metrics"]

            assert m["raster_width"] == 32 and m["raster_height"] == 32
            assert m["nodata_cells"] == 4
            assert m["valid_cells"] == 32 * 32 - 4
            assert m["is_low_resolution"] is True
            assert m["roughness_window"] == 5
            assert m["median_elevation_m"] is not None and m["median_slope_deg"] is not None
            assert abs(m["min_elevation_m"] - 100.0) < 0.05
            assert abs(m["max_elevation_m"] - (100.0 + 0.2 * 31 * 5.0)) < 0.05
            assert m["calculable"] is True
            assert abs(m["mean_slope_deg"] - expected_slope) < 0.15
            assert abs(m["area_covered_m2"] - (160.0 * 160.0)) < 0.1

            # Verify Part 11 & legacy endpoints
            for ep in (
                f"/api/a2/model/{analysis_id}",
                f"/api/a2/reconstruction/{analysis_id}",
                f"/api/a2/reconstruction/{analysis_id}/metrics",
                f"/api/a2/reconstruction/{analysis_id}/mesh",
                f"/api/a2/reconstruction/{analysis_id}/elevation-map",
                f"/api/a2/reconstruction/{analysis_id}/slope-map",
                f"/api/a2/reconstruction/{analysis_id}/hazards",
                f"/api/a2/elevation/{analysis_id}",
                f"/api/a2/slope/{analysis_id}",
                f"/api/a2/metrics/{analysis_id}",
                f"/api/a2/candidates/{analysis_id}",
                "/api/a2/history",
            ):
                r = client.get(ep)
                assert r.status_code == 200, f"{ep} failed: {r.text}"

            for img_ep in (rec["image_urls"]["elevation_map"], rec["image_urls"]["slope_map"]):
                ri = client.get(img_ep)
                assert ri.status_code == 200 and ri.content.startswith(b"\x89PNG")

            robj = client.get(f"/api/a2/model/{analysis_id}?format=obj")
            assert robj.status_code == 200 and "v " in robj.text and "f " in robj.text
            rmd = client.get(f"/api/a2/report/{analysis_id}?format=markdown")
            assert rmd.status_code == 200 and analysis_id in rmd.text

            # 5. Esri ASCII (.asc) test
            asc_path = tmp_path / "sample_crater.asc"
            asc_rows = ["ncols 8", "nrows 8", "xllcorner 0", "yllcorner 0", "cellsize 2.0", "nodata_value -9999"]
            for r in range(8):
                asc_rows.append(" ".join(str(round(10.0 + ((r - 3.5) ** 2 + (c - 3.5) ** 2) * 0.15, 3)) for c in range(8)))
            asc_path.write_text("\n".join(asc_rows), encoding="utf-8")
            with asc_path.open("rb") as fh:
                up_asc = client.post("/api/a2/upload-dem", files={"file": (asc_path.name, fh, "text/plain")}, data={"site_id": "alpha"})
            assert up_asc.status_code == 200
            rec_asc = client.post("/api/a2/reconstruct", json={"dem_artifact_id": up_asc.json()["artifact"]["artifact_id"]})
            assert rec_asc.status_code == 200 and rec_asc.json()["metrics"]["calculable"] is True

            # 6. Scale-unknown CSV test -> reports slope Unavailable
            csv_path = tmp_path / "unscaled.csv"
            csv_path.write_text("\n".join([",".join([str(r + c * 0.5) for c in range(6)]) for r in range(6)]), encoding="utf-8")
            with csv_path.open("rb") as fh:
                up_csv = client.post("/api/a2/upload-dem", files={"file": (csv_path.name, fh, "text/csv")}, data={"site_id": "alpha"})
            assert up_csv.status_code == 200
            rec_csv = client.post("/api/a2/reconstruct", json={"dem_artifact_id": up_csv.json()["artifact"]["artifact_id"]})
            assert rec_csv.status_code == 200
            cm = rec_csv.json()["metrics"]
            assert cm["scale_known"] is False and cm["calculable"] is False and cm["mean_slope_deg"] is None

            # 7. Georeferenced A1 + Candidate Mapping positive test
            fake_a1 = {
                "analysis_id": "A1-TEST-GEO-01",
                "artifact_id": "IMG-TEST-01",
                "image_info": {"filename": "geo.png", "width": 512, "height": 512},
                "image_urls": {"original": "/x", "hazard_overlay": "/y", "candidate_map": "/z"},
                "georeferencing": {"registered_to_dem": True},
                "detections": [
                    {"id": "GCR-01", "kind": "crater", "class_name": "crater", "label": "Crater", "center_px": [256, 256], "normalized_center": [0.5, 0.5], "confidence": None}
                ],
                "initial_candidates": [
                    {"candidate_id": "SITE-001", "display_name": "Site Alpha", "name": "Site Alpha", "center_px": [128, 128], "normalized_center": [0.25, 0.25], "nearby_hazard_count": 0, "missing_terrain_info": []}
                ],
            }
            with patch("app.agents.a2_service.get_a1_result", return_value=fake_a1):
                rec_geo = client.post(
                    "/api/a2/reconstruct",
                    json={"dem_artifact_id": art["artifact_id"], "a1_analysis_id": "A1-TEST-GEO-01"},
                )
            assert rec_geo.status_code == 200
            a1m = rec_geo.json()["a1_integration"]
            assert a1m["a1_georeferenced"] is True
            assert a1m["registration_status"] == "VERIFIED"
            assert len(a1m["projected_hazards"]) == 1
            assert a1m["projected_hazards"][0]["id"] == "GCR-01"
            assert len(a1m["candidate_sites"]) == 1
            assert a1m["candidate_sites"][0]["candidate_id"] == "SITE-001"
            assert abs(a1m["candidate_sites"][0]["avg_local_slope_deg"] - expected_slope) < 0.2

            # 8. Verify Proceed to A3
            a3_resp = client.post(
                "/api/v1/agents/a3/simulate",
                json={"site_id": "alpha", "run_id": analysis_id, "scenario_name": "A2 Handoff Verify"},
            )
            assert a3_resp.status_code == 200 and a3_resp.json()["run_id"] == analysis_id

            print(
                f"[PASS] Isolated A2 suite: slope={m['mean_slope_deg']} deg (expected {expected_slope:.2f}), "
                f"low_res={m['is_low_resolution']}, OBJ/report/Part11, A1 reg & A3 handoff passed!"
            )


if __name__ == "__main__":
    test_a2_known_geotiff_ascii_csv_and_a1_a3_integration()
    print("ALL A2 RECONSTRUCTION TESTS PASSED")
