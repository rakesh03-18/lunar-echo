from __future__ import annotations

import csv
import io
import math
from pathlib import Path
from typing import Any, Optional

import cv2
import numpy as np
from scipy.interpolate import griddata
from scipy.ndimage import gaussian_filter, maximum_filter, minimum_filter

from ..config import DEMS_UPLOAD_DIR
from ..store import (
    ensure_analysis_run,
    generate_artifact_id,
    get_artifact,
    get_latest_agent_output,
    save_agent_output,
    save_uploaded_artifact,
)


def _parse_esri_ascii(text: str) -> tuple[np.ndarray, float]:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    header: dict[str, float] = {}
    data_start = 0
    for idx, line in enumerate(lines):
        parts = line.split()
        if len(parts) == 2 and parts[0].lower() in {
            "ncols", "nrows", "xllcorner", "yllcorner", "xllcenter", "yllcenter", "cellsize", "nodata_value"
        }:
            header[parts[0].lower()] = float(parts[1])
            data_start = idx + 1
        else:
            break

    if "ncols" not in header or "nrows" not in header:
        raise ValueError("Invalid Esri ASCII DEM header (missing NCOLS/NROWS).")

    cellsize = float(header.get("cellsize", 2.0))
    nodata = header.get("nodata_value", -9999.0)
    rows: list[list[float]] = []
    for line in lines[data_start:]:
        vals = [float(v) for v in line.replace(",", " ").split()]
        if vals:
            rows.append(vals)
    arr = np.array(rows, dtype=np.float32)
    if arr.size == 0:
        raise ValueError("DEM ASCII grid contains no elevation values.")
    mask = np.isclose(arr, nodata) | ~np.isfinite(arr)
    if np.any(mask):
        valid_mean = float(np.mean(arr[~mask])) if np.any(~mask) else 0.0
        arr[mask] = valid_mean
    return arr, cellsize


def _parse_csv_or_xyz(text: str, cellsize_m: float = 2.0) -> tuple[np.ndarray, float]:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    if not lines:
        raise ValueError("Empty DEM CSV/XYZ file.")

    # Check if header row exists
    first_tokens = [t.strip() for t in lines[0].replace(",", " ").split()]
    has_header = False
    try:
        [float(t) for t in first_tokens]
    except ValueError:
        has_header = True

    data_lines = lines[1:] if has_header else lines
    parsed_rows: list[list[float]] = []
    for line in data_lines:
        tokens = [t.strip() for t in (line.split(",") if "," in line else line.split()) if t.strip()]
        if tokens:
            parsed_rows.append([float(t) for t in tokens])

    if not parsed_rows:
        raise ValueError("No numeric elevation rows found in DEM file.")

    col_counts = {len(r) for r in parsed_rows}
    # Case 1: 3-column (x, y, z) point cloud
    if col_counts == {3} and len(parsed_rows) >= 16:
        pts = np.array(parsed_rows, dtype=np.float32)
        xs, ys, zs = pts[:, 0], pts[:, 1], pts[:, 2]
        n = min(96, max(24, int(math.sqrt(len(pts)))))
        gx = np.linspace(float(xs.min()), float(xs.max()), n)
        gy = np.linspace(float(ys.min()), float(ys.max()), n)
        grid_x, grid_y = np.meshgrid(gx, gy)
        grid_z = griddata((xs, ys), zs, (grid_x, grid_y), method="linear")
        if np.any(~np.isfinite(grid_z)):
            nearest_z = griddata((xs, ys), zs, (grid_x, grid_y), method="nearest")
            grid_z = np.where(np.isfinite(grid_z), grid_z, nearest_z)
        span_x = max(1.0, float(xs.max() - xs.min()))
        return grid_z.astype(np.float32), span_x / max(1, n - 1)

    # Case 2: 2D elevation matrix
    min_cols = min(len(r) for r in parsed_rows)
    if min_cols < 4 or len(parsed_rows) < 4:
        raise ValueError("DEM matrix must be at least 4x4 or an (x, y, z) point table.")
    matrix = np.array([r[:min_cols] for r in parsed_rows], dtype=np.float32)
    return matrix, cellsize_m


def _parse_dem_bytes(
    file_bytes: bytes,
    filename: str,
    cellsize_m: float = 2.0,
    elevation_min_m: float = -8.0,
    elevation_max_m: float = 8.0,
) -> tuple[np.ndarray, float, str]:
    ext = Path(filename).suffix.lower()
    if ext == ".asc":
        text = file_bytes.decode("utf-8", errors="replace")
        arr, cs = _parse_esri_ascii(text)
        return arr, cs, "esri_ascii_grid"
    if ext in {".csv", ".xyz", ".txt"}:
        text = file_bytes.decode("utf-8", errors="replace")
        if "ncols" in text[:200].lower():
            arr, cs = _parse_esri_ascii(text)
            return arr, cs, "esri_ascii_grid"
        arr, cs = _parse_csv_or_xyz(text, cellsize_m=cellsize_m)
        return arr, cs, "csv_or_xyz_dem"
    if ext in {".tif", ".tiff", ".png"}:
        buf = np.frombuffer(file_bytes, dtype=np.uint8)
        raw = cv2.imdecode(buf, cv2.IMREAD_UNCHANGED)
        if raw is None:
            raise ValueError("Could not decode heightmap image as DEM.")
        if raw.ndim == 3:
            raw = cv2.cvtColor(raw, cv2.COLOR_BGR2GRAY)
        raw_f = raw.astype(np.float32)
        r_min, r_max = float(np.min(raw_f)), float(np.max(raw_f))
        span = max(1e-6, r_max - r_min)
        norm = (raw_f - r_min) / span
        elev = elevation_min_m + norm * (elevation_max_m - elevation_min_m)
        return elev.astype(np.float32), cellsize_m, "raster_heightmap_dem"

    raise ValueError(f"Unsupported DEM format '{ext}'. Supported: .csv, .asc, .xyz, .txt, .tif, .tiff, .png")


def store_uploaded_dem(
    file_bytes: bytes,
    filename: str,
    mime_type: str,
    site_id: str,
    run_id: Optional[str] = None,
    cellsize_m: float = 2.0,
    elevation_min_m: float = -8.0,
    elevation_max_m: float = 8.0,
) -> dict[str, Any]:
    grid, resolved_cellsize, fmt = _parse_dem_bytes(
        file_bytes,
        filename,
        cellsize_m=cellsize_m,
        elevation_min_m=elevation_min_m,
        elevation_max_m=elevation_max_m,
    )

    DEMS_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    artifact_id = generate_artifact_id("DEM")
    safe_ext = Path(filename).suffix.lower() or ".csv"
    target_path = DEMS_UPLOAD_DIR / f"{artifact_id}{safe_ext}"
    target_path.write_bytes(file_bytes)

    resolved_run = ensure_analysis_run(run_id, site_id) if run_id else None
    rows, cols = grid.shape

    return save_uploaded_artifact(
        artifact_id=artifact_id,
        run_id=resolved_run,
        site_id=site_id,
        kind="dem_grid",
        filename=filename,
        stored_path=str(target_path),
        mime_type=mime_type or "text/plain",
        size_bytes=len(file_bytes),
        width=int(cols),
        height=int(rows),
        metadata={
            "format": fmt,
            "cellsize_m": float(resolved_cellsize),
            "elevation_min_m": round(float(np.min(grid)), 3),
            "elevation_max_m": round(float(np.max(grid)), 3),
            "configured_min_m": float(elevation_min_m),
            "configured_max_m": float(elevation_max_m),
        },
    )


def _generate_sample_site_dem(site_id: str, size: int = 72) -> tuple[np.ndarray, float, dict[str, Any]]:
    """
    Generate deterministic sample DEM grids for Alpha (gentle basin), Beta (crater rim + pocket),
    and Gamma (steep crater wall + rough ridge) for offline demonstration when no orbital DTM is uploaded.
    """
    extent_m = 160.0  # 160m x 160m patch (-80m to +80m)
    cellsize = extent_m / float(size - 1)
    coords = np.linspace(-80.0, 80.0, size, dtype=np.float32)
    xx, zz = np.meshgrid(coords, coords)

    def bowl(cx: float, cz: float, r: float, depth: float, rim: float) -> np.ndarray:
        d = np.sqrt((xx - cx) ** 2 + (zz - cz) ** 2) / r
        res = np.zeros_like(xx)
        inside = d < 1.0
        res[inside] -= ((1.0 - d[inside] ** 2) ** 1.35) * depth
        res += np.exp(-((d - 1.03) ** 2) / 0.045) * rim
        return res

    # Subtle reproducible regolith undulations
    base = (
        0.55 * np.sin(xx * 0.045 + 0.4) * np.cos(zz * 0.042 - 0.3)
        + 0.22 * np.sin(xx * 0.13 - zz * 0.09)
    )

    site = site_id.lower()
    if site == "alpha":
        # Gentle floor around center (-25..+25m) with mild outer craters (<8 deg p95 slope)
        elev = base * 0.45
        elev += bowl(-50.0, -38.0, 22.0, 1.5, 0.45)
        elev += bowl(50.0, 40.0, 20.0, 1.4, 0.4)
        elev += bowl(38.0, -46.0, 16.0, 1.1, 0.35)
        # Flatten nominal center landing zone
        center_r = np.sqrt((xx + 4.0) ** 2 + (zz - 4.0) ** 2)
        flatten = np.clip(1.0 - np.exp(-(center_r ** 2) / 680.0), 0.2, 1.0)
        elev *= flatten
        desc = "Sample South Pole DEM — Site Alpha (gentle mare-like floor with mild outer craters)"
    elif site == "beta":
        # Moderate rim undulation near touchdown zone
        elev = base * 1.15 + 0.045 * xx
        elev += bowl(18.0, -14.0, 24.0, 5.8, 1.8)
        elev += bowl(-36.0, 26.0, 17.0, 3.9, 1.2)
        elev += bowl(-14.0, -38.0, 13.0, 2.9, 0.9)
        desc = "Sample South Pole DEM — Site Beta (crater rim undulation and moderate gradient)"
    else:
        # Gamma: steep wall and overlapping craters
        elev = base * 1.45 + 0.145 * (xx * 0.65 - zz * 0.75)
        elev += bowl(8.0, -6.0, 26.0, 8.2, 2.5)
        elev += bowl(-22.0, 18.0, 20.0, 6.1, 1.9)
        elev += bowl(38.0, 28.0, 16.0, 4.5, 1.4)
        desc = "Sample South Pole DEM — Site Gamma (steep crater wall & high-relief ridge)"

    return elev.astype(np.float32), cellsize, {
        "description": desc,
        "synthetic": True,
        "extent_m": extent_m,
    }


def _resample_and_analyze_dem(
    raw_grid: np.ndarray,
    cellsize_m: float,
    target_dim: int = 72,
) -> dict[str, Any]:
    grid = cv2.resize(raw_grid.astype(np.float32), (target_dim, target_dim), interpolation=cv2.INTER_LINEAR)
    orig_rows, orig_cols = raw_grid.shape
    span_x_m = max(10.0, float(orig_cols - 1) * cellsize_m)
    span_z_m = max(10.0, float(orig_rows - 1) * cellsize_m)
    dx_m = span_x_m / float(target_dim - 1)
    dz_m = span_z_m / float(target_dim - 1)

    # Central finite differences for physical slope in degrees
    grad_z, grad_x = np.gradient(grid, dz_m, dx_m)
    slope_rad = np.arctan(np.sqrt(grad_x ** 2 + grad_z ** 2))
    slope_deg = np.degrees(slope_rad)

    # Terrain Ruggedness Index (mean abs difference from 3x3 neighborhood)
    smoothed = gaussian_filter(grid, sigma=1.0)
    tri_grid = np.abs(grid - smoothed)

    # Identify topographic crater depressions (local elevation minima)
    local_min = minimum_filter(grid, size=9)
    local_max = maximum_filter(grid, size=11)
    min_mask = (grid == local_min) & ((local_max - grid) > max(0.8, float(np.std(grid)) * 0.65))
    min_coords = np.argwhere(min_mask)
    topo_craters: list[dict[str, Any]] = []
    half_x = span_x_m / 2.0
    half_z = span_z_m / 2.0
    for idx, (r, c) in enumerate(min_coords[:12]):
        x_m = -half_x + float(c) * dx_m
        z_m = -half_z + float(r) * dz_m
        depth_est = float(local_max[r, c] - grid[r, c])
        topo_craters.append({
            "id": f"DEM-DEP-{idx + 1:02d}",
            "x_m": round(x_m, 2),
            "z_m": round(z_m, 2),
            "elevation_m": round(float(grid[r, c]), 2),
            "relief_depth_m": round(depth_est, 2),
        })

    return {
        "grid_dim": target_dim,
        "span_x_m": round(span_x_m, 2),
        "span_z_m": round(span_z_m, 2),
        "dx_m": round(dx_m, 3),
        "dz_m": round(dz_m, 3),
        "elevation_grid": np.round(grid, 3).tolist(),
        "slope_grid_deg": np.round(slope_deg, 2).tolist(),
        "stats": {
            "min_elevation_m": round(float(np.min(grid)), 2),
            "max_elevation_m": round(float(np.max(grid)), 2),
            "mean_elevation_m": round(float(np.mean(grid)), 2),
            "relief_range_m": round(float(np.max(grid) - np.min(grid)), 2),
            "mean_slope_deg": round(float(np.mean(slope_deg)), 2),
            "max_slope_deg": round(float(np.max(slope_deg)), 2),
            "p95_slope_deg": round(float(np.percentile(slope_deg, 95)), 2),
            "pct_slope_gt_10deg": round(float(np.mean(slope_deg > 10.0) * 100.0), 2),
            "pct_slope_gt_15deg": round(float(np.mean(slope_deg > 15.0) * 100.0), 2),
            "mean_tri_m": round(float(np.mean(tri_grid)), 3),
        },
        "topographic_depressions": topo_craters,
    }


def sample_grid_elevation_and_slope(
    a2_output: dict[str, Any],
    x_m: float,
    z_m: float,
) -> tuple[float, float]:
    """Bilinear lookup of elevation (m) and slope (deg) at physical (x_m, z_m) coordinates."""
    if "elevation_grid" not in a2_output and "analysis_id" in a2_output:
        import json
        from ..config import REPORTS_DIR

        mesh_file = REPORTS_DIR / f"a2_mesh_{Path(str(a2_output['analysis_id'])).name}.json"
        if mesh_file.exists():
            a2_output = {**a2_output, **json.loads(mesh_file.read_text(encoding="utf-8"))}

    mean_e = float(a2_output.get("mean_elevation_m", 0.0) or 0.0)
    raw_elev = a2_output.get("elevation_grid") or [[0.0, 0.0], [0.0, 0.0]]
    elev = np.array([[mean_e if v is None else float(v) for v in row] for row in raw_elev], dtype=np.float32)

    raw_slope = a2_output.get("slope_grid_deg")
    if raw_slope is None:
        slope = np.zeros_like(elev, dtype=np.float32)
    else:
        slope = np.array([[0.0 if v is None else float(v) for v in row] for row in raw_slope], dtype=np.float32)

    rows, cols = elev.shape
    span_x = float(a2_output.get("span_x_m") or 160.0)
    span_z = float(a2_output.get("span_z_m") or a2_output.get("span_y_m") or span_x)

    u = np.clip((x_m + span_x / 2.0) / max(1e-6, span_x), 0.0, 1.0) * (cols - 1)
    v = np.clip((z_m + span_z / 2.0) / max(1e-6, span_z), 0.0, 1.0) * (rows - 1)

    c0 = int(math.floor(u))
    r0 = int(math.floor(v))
    c1 = min(cols - 1, c0 + 1)
    r1 = min(rows - 1, r0 + 1)
    fx = u - c0
    fz = v - r0

    e = (
        elev[r0, c0] * (1 - fx) * (1 - fz)
        + elev[r0, c1] * fx * (1 - fz)
        + elev[r1, c0] * (1 - fx) * fz
        + elev[r1, c1] * fx * fz
    )
    s = (
        slope[r0, c0] * (1 - fx) * (1 - fz)
        + slope[r0, c1] * fx * (1 - fz)
        + slope[r1, c0] * (1 - fx) * fz
        + slope[r1, c1] * fx * fz
    )
    return float(e), float(s)


def run_a2_reconstruction(
    site_id: str = "alpha",
    run_id: Optional[str] = None,
    dem_artifact_id: Optional[str] = None,
    use_sample_dem: bool = True,
    save_to_evidence: bool = True,
) -> dict[str, Any]:
    site = site_id.lower()
    resolved_run = ensure_analysis_run(run_id, site)

    if dem_artifact_id:
        art = get_artifact(dem_artifact_id)
        if art is None or art["kind"] != "dem_grid":
            raise FileNotFoundError(f"Uploaded DEM artifact '{dem_artifact_id}' not found.")
        raw_bytes = Path(art["stored_path"]).read_bytes()
        meta = art.get("metadata", {})
        raw_grid, cellsize_m, fmt = _parse_dem_bytes(
            raw_bytes,
            art["filename"],
            cellsize_m=float(meta.get("cellsize_m", 2.0)),
            elevation_min_m=float(meta.get("configured_min_m", -8.0)),
            elevation_max_m=float(meta.get("configured_max_m", 8.0)),
        )
        dem_source = f"Uploaded DEM: {art['filename']} ({fmt})"
        is_sample_dem = False
        model_info = f"NumPy/SciPy DEM Mesh & Central-Diff Slope ({fmt})"
    elif use_sample_dem:
        raw_grid, cellsize_m, info = _generate_sample_site_dem(site)
        dem_source = info["description"]
        is_sample_dem = True
        model_info = "NumPy/SciPy Mesh on Synthetic Sample Site DEM (Non-orbital Demo)"
    else:
        raise ValueError(
            "Actual DEM elevation data is required. Ordinary 2D photographs cannot produce accurate elevation; "
            "upload a DEM file (.csv, .asc, .xyz, .tif, .png heightmap) or enable Sample Site DEM."
        )

    mesh = _resample_and_analyze_dem(raw_grid, cellsize_m, target_dim=72)

    # Pull A1 hazard detections (from same run_id across sites if present, else latest for this site)
    a1_rec = (
        get_latest_agent_output("A1", run_id=resolved_run)
        or get_latest_agent_output("A1", site_id=site, run_id=resolved_run)
        or get_latest_agent_output("A1", site_id=site)
    )
    projected_hazards: list[dict[str, Any]] = []
    if a1_rec:
        a1_out = a1_rec["output"]
        span_x = mesh["span_x_m"]
        span_z = mesh["span_z_m"]
        source_items = a1_out.get("craters", []) + a1_out.get("boulders", [])
        if not source_items and a1_out.get("detections"):
            source_items = a1_out.get("detections", [])
        for item in source_items:
            nx, ny = item["normalized_center"]
            x_m = (nx - 0.5) * span_x
            z_m = (ny - 0.5) * span_z
            temp_a2 = {
                "elevation_grid": mesh["elevation_grid"],
                "slope_grid_deg": mesh["slope_grid_deg"],
                "span_x_m": span_x,
                "span_z_m": span_z,
            }
            elev_m, slope_here = sample_grid_elevation_and_slope(temp_a2, x_m, z_m)
            projected_hazards.append({
                "id": item["id"],
                "kind": item["kind"],
                "x_m": round(x_m, 2),
                "y_elevation_m": round(elev_m, 2),
                "z_m": round(z_m, 2),
                "local_slope_deg": round(slope_here, 2),
                "diameter_m": item.get("diameter_m"),
                "confidence": item.get("confidence"),
            })

    confidence = 0.88 if not is_sample_dem else 0.58
    if not a1_rec:
        confidence = round(confidence * 0.85, 3)

    assumptions = [
        f"Grid resampled to {mesh['grid_dim']}x{mesh['grid_dim']} vertices ({mesh['span_x_m']}m x {mesh['span_z_m']}m patch, dx={mesh['dx_m']}m).",
        "Slope computed via 2nd-order central finite differences on resampled elevation postings.",
    ]
    if is_sample_dem:
        assumptions.append(
            "Using synthetic demonstration DEM for candidate site rather than flight LOLA/LROC NAC DTM."
        )
    if a1_rec:
        assumptions.append(
            f"Projected {len(projected_hazards)} A1 detections onto 3D surface assuming co-registered image/DEM footprint."
        )
    else:
        assumptions.append("No upstream A1 hazard detections linked yet; 3D mesh shows elevation & slope only.")

    limitations = [
        "3D surface accuracy is strictly bounded by source DEM spatial and vertical resolution.",
        "2D optical images are never converted into synthetic height measurements.",
    ]

    output_payload: dict[str, Any] = {
        "run_id": resolved_run,
        "site_id": site,
        "dem_source": dem_source,
        "dem_artifact_id": dem_artifact_id,
        "is_sample_dem": is_sample_dem,
        "linked_a1_run_id": a1_rec["run_id"] if a1_rec else None,
        "projected_hazards": projected_hazards,
        "limitations": limitations,
        **mesh,
    }

    stats = mesh["stats"]
    finding = (
        f"A2 built {mesh['grid_dim']}x{mesh['grid_dim']} 3D mesh from {dem_source}: "
        f"mean slope {stats['mean_slope_deg']} deg (p95 {stats['p95_slope_deg']} deg, max {stats['max_slope_deg']} deg), "
        f"relief {stats['relief_range_m']}m, {len(projected_hazards)} A1 hazards projected."
    )

    saved = save_agent_output(
        run_id=resolved_run,
        site_id=site,
        agent_code="A2",
        status="COMPLETED",
        model_info=model_info,
        confidence=confidence,
        assumptions=assumptions,
        inputs={
            "dem_artifact_id": dem_artifact_id,
            "use_sample_dem": use_sample_dem,
            "linked_a1_run_id": a1_rec["run_id"] if a1_rec else None,
        },
        output=output_payload,
        evidence_finding=finding if save_to_evidence else None,
        evidence_source=f"A2 3D Reconstruction ({'Uploaded DEM' if not is_sample_dem else 'Sample DEM'})",
        evidence_confidence_label=f"{'REAL DEM' if not is_sample_dem else 'SAMPLE DEM'} (conf={confidence:.2f})",
    )
    output_payload["output_id"] = saved["id"]
    output_payload["status"] = "COMPLETED"
    output_payload["confidence"] = confidence
    output_payload["model_info"] = model_info
    output_payload["assumptions"] = assumptions
    output_payload["created_at"] = saved["created_at"]
    return output_payload
