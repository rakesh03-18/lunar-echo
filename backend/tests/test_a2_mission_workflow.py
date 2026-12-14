"""End-to-end verification of Mission Control -> A1 -> A2 DEM matching, registration, texture, hazards, candidates & PARI."""
from __future__ import annotations

import math
import re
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


def _write_geotiff_raster(
    path: Path,
    arr: np.ndarray,
    cellsize_m: float = 2.0,
    origin_x: float = 500000.0,
    origin_y: float = 4000000.0,
    epsg: int = 32618,
    nodata: float = -9999.0,
) -> None:
    extratags = [
        (33550, "d", 3, (cellsize_m, cellsize_m, 0.0), True),
        (33922, "d", 6, (0.0, 0.0, 0.0, origin_x, origin_y, 0.0), True),
        (34735, "H", 12, (1, 1, 0, 2, 1024, 0, 1, 1, 3072, 0, 1, epsg), True),
        (42113, "s", len(str(int(nodata))) + 1, str(int(nodata)), True),
    ]
    tifffile.imwrite(path, arr.astype(np.float32), extratags=extratags)


def _write_cratered_lunar_dem(path: Path, size: int = 128, cellsize_m: float = 2.0) -> np.ndarray:
    """Create a realistic 128x128 crater-and-ridge elevation raster for alignment/metric verification."""
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    z = 120.0 + 0.08 * xx - 0.04 * yy
    # Central large crater bowl + rim
    r1 = np.sqrt((xx - size * 0.48) ** 2 + (yy - size * 0.52) ** 2)
    z -= 18.0 * np.exp(-((r1 / (size * 0.16)) ** 2))
    z += 4.5 * np.exp(-(((r1 - size * 0.19) / (size * 0.04)) ** 2))
    # Upper-right secondary crater
    r2 = np.sqrt((xx - size * 0.78) ** 2 + (yy - size * 0.22) ** 2)
    z -= 11.0 * np.exp(-((r2 / (size * 0.10)) ** 2))
    # Put 2 NoData cells at bottom-right
    z[-1, -1] = -9999.0
    z[-1, -2] = -9999.0
    _write_geotiff_raster(path, z, cellsize_m=cellsize_m)
    return z


def test_a2_full_mission_workflow() -> None:
    import app.agents.a1_service as a1_srv
    import app.agents.a1_terrain as a1_ter
    import app.agents.a2_service as a2_srv
    import app.config as cfg
    import app.database as db
    import app.main as main_mod
    from app.database import init_db

    fig3 = BACKEND_DIR / "data" / "uploads" / "images" / "IMG-9243E2B95E.jpg"
    assert fig3.exists(), f"Missing Figure-3 source image: {fig3}"

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        tmp_db = tmp_path / "test_mission.db"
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
            with TestClient(main_mod.app) as client:
                # 1. Mission Control upload -> A1 analysis on real IMG-9243E2B95E.jpg (YOLO offline pass)
                a1_resp = client.post(
                    "/api/a1/analyze",
                    files={"file": (fig3.name, fig3.read_bytes(), "image/jpeg")},
                    data={"ai_provider": "yolo", "mode": "standard", "min_separation_px": "24"},
                )
                assert a1_resp.status_code == 200, a1_resp.text
                a1_data = a1_resp.json()
                a1_id = a1_data["analysis_id"]
                assert a1_data["image_info"]["width"] == 1899 and a1_data["image_info"]["height"] == 1920

                # 2. Seed a demo fixture DEM and verify A2 NEVER silently auto-selects it
                demo_path = tmp_path / "known_ramp_5m.tif"
                ramp = (100.0 + np.arange(32, dtype=np.float32)[None, :] * 1.0).repeat(32, axis=0)
                _write_geotiff_raster(demo_path, ramp, cellsize_m=5.0)
                demo_up = client.post(
                    "/api/a2/upload-dem",
                    files={"file": (demo_path.name, demo_path.read_bytes(), "image/tiff")},
                    data={"site_id": "alpha", "is_demo": "true"},
                )
                assert demo_up.status_code == 200

                # 3. Check A2 status for Mission Control A1 upload -> NO MATCHING ELEVATION DATA AVAILABLE
                st_a2 = client.get(f"/api/a2/status?a1_analysis_id={a1_id}").json()
                assert st_a2["dem_available"] is False
                assert st_a2["empty_state_message"] == "NO MATCHING ELEVATION DATA AVAILABLE"
                assert st_a2["source_image"]["filename"] == "IMG-9243E2B95E.jpg"
                assert st_a2["source_image"]["a1_analysis_id"] == a1_id
                assert len(st_a2["uploaded_dems"]) == 0, "Demo fixture must remain hidden from mission workflow"

                # 4. PARI explains missing DEM for Mission Control image
                p_miss = client.post("/api/pari/explain-results", json={"agent_id": "A2", "analysis_id": a1_id}).json()
                assert "matching elevation data" in p_miss["explanation"].lower()
                assert "IMG-9243E2B95E.jpg" in p_miss["explanation"]

                # 5. Upload cratered 128x128 DEM linked to IMG-9243E2B95E.jpg -> UNREGISTERED first
                dem_path = tmp_path / "lroc_crater_dem_2m.tif"
                _write_cratered_lunar_dem(dem_path, size=128, cellsize_m=2.0)
                up_dem = client.post(
                    "/api/a2/upload-dem",
                    files={"file": (dem_path.name, dem_path.read_bytes(), "image/tiff")},
                    data={"site_id": "alpha", "a1_analysis_id": a1_id, "image_id": a1_data["artifact_id"]},
                )
                assert up_dem.status_code == 200
                dem_id = up_dem.json()["artifact"]["artifact_id"]

                rec_unreg = client.post(
                    "/api/a2/reconstruct",
                    json={"dem_artifact_id": dem_id, "a1_analysis_id": a1_id, "site_id": "alpha", "roughness_window": 3},
                ).json()
                assert rec_unreg["registration_status"] == "UNREGISTERED"
                assert rec_unreg["a1_integration"]["a1_georeferenced"] is False
                assert rec_unreg["a1_integration"]["projected_hazards"] == []
                assert rec_unreg["model"]["texture_aligned"] is False
                assert "HAZARD OVERLAY NOT SPATIALLY VERIFIED" in rec_unreg["a1_integration"]["mapping_message"]
                r3_mean = rec_unreg["metrics"]["mean_roughness_m"]

                # 6. Operator performs 4-point GCP affine registration (img 1899x1920 -> DEM 128x128)
                gcps = [
                    {"image_x": 0, "image_y": 0, "dem_col": 0, "dem_row": 0},
                    {"image_x": 1898, "image_y": 0, "dem_col": 127, "dem_row": 0},
                    {"image_x": 1898, "image_y": 1919, "dem_col": 127, "dem_row": 127},
                    {"image_x": 0, "image_y": 1919, "dem_col": 0, "dem_row": 127},
                ]
                reg_resp = client.post(
                    "/api/a2/register-image-dem",
                    json={"a1_analysis_id": a1_id, "dem_artifact_id": dem_id, "mode": "control_points", "control_points": gcps},
                )
                assert reg_resp.status_code == 200, reg_resp.text
                assert reg_resp.json()["registration"]["registration_status"] == "VERIFIED"
                assert reg_resp.json()["registration"]["rms_error_px"] < 0.1

                # 7. Reconstruct again with 5x5 configurable roughness -> VERIFIED, texture aligned, hazards & candidates mapped!
                rec_reg = client.post(
                    "/api/a2/reconstruct",
                    json={"dem_artifact_id": dem_id, "a1_analysis_id": a1_id, "site_id": "alpha", "roughness_window": 5},
                ).json()
                assert rec_reg["registration_status"] == "VERIFIED"
                assert rec_reg["model"]["texture_aligned"] is True
                assert rec_reg["metrics"]["roughness_window"] == 5
                assert rec_reg["metrics"]["mean_roughness_m"] > r3_mean
                assert rec_reg["metrics"]["median_elevation_m"] is not None
                assert rec_reg["metrics"]["median_slope_deg"] is not None
                assert rec_reg["metrics"]["is_low_resolution"] is False
                assert rec_reg["hazard_mapping"]["mapped_detections"] > 0
                assert len(rec_reg["a1_integration"]["projected_hazards"]) == rec_reg["hazard_mapping"]["mapped_detections"]

                # Check Part 10 schema fields & hazards endpoint
                hz_ep = client.get(f"/api/a2/reconstruction/{rec_reg['reconstruction_id']}/hazards").json()
                assert hz_ep["registration_status"] == "VERIFIED"
                assert len(hz_ep["projected_hazards"]) > 0
                assert hz_ep["projected_hazards"][0]["color_hex"] == "#ef4444"

                # Verify candidate sites keep A1 IDs cleanly if any A1 candidates exist
                for cs in rec_reg["a1_integration"]["candidate_sites"]:
                    assert cs["candidate_id"].startswith("SITE-")
                    assert not re.search(r"\b(SAFE|LANDING APPROVED)\b", cs["assessment"].upper())

                # PARI now explains registered A2 + mapped A1 hazards
                p_ready = client.post("/api/pari/explain-results", json={"agent_id": "A2", "analysis_id": rec_reg["analysis_id"]}).json()
                assert "VERIFIED" in p_ready["explanation"]
                assert "hazard(s)" in p_ready["explanation"]

                # 8. Mismatched GeoTIFF CRS / Disjoint Bounds test
                img_tif = tmp_path / "ortho_disjoint.tif"
                img_u8 = np.full((64, 64), 120, dtype=np.uint8)
                tifffile.imwrite(
                    img_tif,
                    img_u8,
                    extratags=[
                        (33550, "d", 3, (2.0, 2.0, 0.0), True),
                        (33922, "d", 6, (0.0, 0.0, 0.0, 900000.0, 9000000.0, 0.0), True),  # completely disjoint coords!
                        (34735, "H", 12, (1, 1, 0, 2, 1024, 0, 1, 1, 3072, 0, 1, 32618), True),
                    ],
                )
                a1_geo_disjoint = client.post(
                    "/api/a1/analyze",
                    files={"file": (img_tif.name, img_tif.read_bytes(), "image/tiff")},
                    data={"ai_provider": "yolo", "mode": "standard"},
                ).json()
                rec_mismatch = client.post(
                    "/api/a2/reconstruct",
                    json={"dem_artifact_id": dem_id, "a1_analysis_id": a1_geo_disjoint["analysis_id"]},
                ).json()
                assert rec_mismatch["registration_status"] == "MISMATCHED"
                assert rec_mismatch["a1_integration"]["projected_hazards"] == []
                assert rec_mismatch["model"]["texture_aligned"] is False

                # 9. Low-resolution (32x32) honest disclosure check
                low_path = tmp_path / "lowres_moon_32x32.tif"
                _write_geotiff_raster(low_path, ramp, cellsize_m=5.0)
                up_low = client.post(
                    "/api/a2/upload-dem",
                    files={"file": (low_path.name, low_path.read_bytes(), "image/tiff")},
                    data={"site_id": "alpha", "a1_analysis_id": a1_id},
                ).json()["artifact"]
                rec_low = client.post(
                    "/api/a2/reconstruct",
                    json={"dem_artifact_id": up_low["artifact_id"], "a1_analysis_id": a1_id},
                ).json()
                assert rec_low["metrics"]["is_low_resolution"] is True
                assert rec_low["quality_status"] == "LOW RESOLUTION"

                print(
                    f"[PASS Workflow] IMG={fig3.name} ({a1_id}) -> DEM={dem_path.name} ({dem_id}) -> "
                    f"GCP Reg VERIFIED (mapped={rec_reg['hazard_mapping']['mapped_detections']}, "
                    f"r3={r3_mean}, r5={rec_reg['metrics']['mean_roughness_m']}), "
                    f"mismatch=MISMATCHED, lowres=LOW RESOLUTION."
                )


if __name__ == "__main__":
    test_a2_full_mission_workflow()
    print("ALL A2 MISSION WORKFLOW TESTS PASSED")
