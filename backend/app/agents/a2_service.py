"""Scientific A2 3D Lunar Terrain Reconstruction Service (GeoTIFF/Rasterio + ASCII + CSV/XYZ)."""
from __future__ import annotations

import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import cv2
import numpy as np
from scipy.ndimage import generic_filter

from ..config import DEFAULT_MISSION_ID, DEMS_UPLOAD_DIR, REPORTS_DIR
from ..store import (
    ensure_analysis_run,
    generate_artifact_id,
    generate_run_id,
    get_a2_registration,
    get_artifact,
    list_agent_outputs,
    list_artifacts,
    save_a2_registration,
    save_agent_output,
    save_uploaded_artifact,
    update_artifact_metadata,
)
from .a1_service import _encode_image_data_url, get_a1_result, list_a1_results
from .a2_registration import (
    REGISTRATION_INSUFFICIENT,
    REGISTRATION_MISMATCHED,
    REGISTRATION_PARTIAL,
    REGISTRATION_UNREGISTERED,
    REGISTRATION_VERIFIED,
    apply_affine_point,
    build_extent_confirmation_registration,
    fit_registration_from_control_points,
    verify_geospatial_alignment,
)

MAX_DEM_BYTES = 80 * 1024 * 1024  # 80 MB DEM upload limit
SUPPORTED_DEM_EXTENSIONS = {".tif", ".tiff", ".asc", ".csv", ".xyz"}


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _parse_esri_ascii(text: str) -> dict[str, Any]:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    header: dict[str, float] = {}
    data_start = 0
    for idx, line in enumerate(lines):
        parts = line.split()
        if len(parts) == 2 and parts[0].lower() in {
            "ncols",
            "nrows",
            "xllcorner",
            "yllcorner",
            "xllcenter",
            "yllcenter",
            "cellsize",
            "nodata_value",
        }:
            header[parts[0].lower()] = float(parts[1])
            data_start = idx + 1
        else:
            break

    if "ncols" not in header or "nrows" not in header:
        raise ValueError("Invalid Esri ASCII DEM header (missing NCOLS/NROWS).")

    rows_list: list[list[float]] = []
    for line in lines[data_start:]:
        vals = [float(v) for v in line.replace(",", " ").split()]
        if vals:
            rows_list.append(vals)

    arr = np.array(rows_list, dtype=np.float32)
    if arr.ndim != 2 or arr.shape[0] < 4 or arr.shape[1] < 4:
        raise ValueError("Esri ASCII DEM must contain at least a 4×4 numeric elevation grid.")

    nodata = float(header["nodata_value"]) if "nodata_value" in header else None
    valid_mask = np.isfinite(arr)
    if nodata is not None:
        valid_mask = valid_mask & (~np.isclose(arr, nodata, equal_nan=True))
    if not np.any(valid_mask):
        raise ValueError("DEM contains zero valid elevation cells (all NoData/NaN).")

    cellsize = float(header["cellsize"]) if "cellsize" in header and header["cellsize"] > 0 else None
    scale_known = cellsize is not None

    x0 = header.get("xllcorner", header.get("xllcenter"))
    y0 = header.get("yllcorner", header.get("yllcenter"))
    bounds = None
    transform = None
    if x0 is not None and y0 is not None and cellsize is not None:
        bounds = {
            "left": round(float(x0), 4),
            "bottom": round(float(y0), 4),
            "right": round(float(x0 + arr.shape[1] * cellsize), 4),
            "top": round(float(y0 + arr.shape[0] * cellsize), 4),
        }
        transform = [cellsize, 0.0, float(x0), 0.0, -cellsize, float(y0 + arr.shape[0] * cellsize)]

    return {
        "elevation": arr,
        "valid_mask": valid_mask,
        "nodata_value": nodata,
        "dx_m": cellsize,
        "dy_m": cellsize,
        "scale_known": scale_known,
        "scale_source": "esri_ascii_cellsize" if scale_known else "unknown",
        "units": "meters" if scale_known else "Unknown",
        "crs": None,
        "transform": transform,
        "bounds": bounds,
        "format": "esri_ascii_grid",
        "dtype": "float32",
    }


def _parse_csv_or_xyz(text: str, user_cellsize_m: Optional[float] = None) -> dict[str, Any]:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    if not lines:
        raise ValueError("Uploaded CSV/XYZ DEM file is empty.")

    first_tokens = [t.strip() for t in (lines[0].split(",") if "," in lines[0] else lines[0].split()) if t.strip()]
    has_header = False
    try:
        [float(t) for t in first_tokens]
    except ValueError:
        has_header = True

    data_lines = lines[1:] if has_header else lines
    parsed_rows: list[list[float]] = []
    for line in data_lines:
        tokens = [t.strip() for t in (line.split(",") if "," in line else line.split()) if t.strip()]
        if not tokens:
            continue
        row_vals: list[float] = []
        for tok in tokens:
            if tok.lower() in {"nan", "null", "na", "nodata", ""}:
                row_vals.append(float("nan"))
            else:
                row_vals.append(float(tok))
        parsed_rows.append(row_vals)

    if not parsed_rows:
        raise ValueError("No numeric elevation values found in CSV/XYZ file.")

    col_counts = {len(r) for r in parsed_rows}
    if col_counts == {3} and len(parsed_rows) >= 16:
        pts = np.array(parsed_rows, dtype=np.float32)
        pts = pts[np.all(np.isfinite(pts), axis=1)]
        if len(pts) < 16:
            raise ValueError("XYZ point table contains fewer than 16 finite (x, y, z) points.")
        from scipy.interpolate import griddata

        xs, ys, zs = pts[:, 0], pts[:, 1], pts[:, 2]
        n = min(128, max(24, int(round(math.sqrt(len(pts))))))
        gx = np.linspace(float(xs.min()), float(xs.max()), n)
        gy = np.linspace(float(ys.min()), float(ys.max()), n)
        grid_x, grid_y = np.meshgrid(gx, gy)
        grid_z = griddata((xs, ys), zs, (grid_x, grid_y), method="linear").astype(np.float32)
        valid_mask = np.isfinite(grid_z)
        dx = float(xs.max() - xs.min()) / max(1, n - 1)
        dy = float(ys.max() - ys.min()) / max(1, n - 1)
        return {
            "elevation": grid_z,
            "valid_mask": valid_mask,
            "nodata_value": None,
            "dx_m": dx if dx > 0 else user_cellsize_m,
            "dy_m": dy if dy > 0 else user_cellsize_m,
            "scale_known": bool(dx > 0 and dy > 0),
            "scale_source": "xyz_coordinate_extent" if dx > 0 else "unknown",
            "units": "meters" if dx > 0 else "Unknown",
            "crs": None,
            "transform": [dx, 0.0, float(xs.min()), 0.0, -dy, float(ys.max())] if dx > 0 else None,
            "bounds": {
                "left": round(float(xs.min()), 4),
                "bottom": round(float(ys.min()), 4),
                "right": round(float(xs.max()), 4),
                "top": round(float(ys.max()), 4),
            },
            "format": "xyz_point_grid",
            "dtype": "float32",
        }

    if len(col_counts) != 1:
        raise ValueError("CSV elevation grid has inconsistent column counts across rows.")
    matrix = np.array(parsed_rows, dtype=np.float32)
    if matrix.ndim != 2 or matrix.shape[0] < 4 or matrix.shape[1] < 4:
        raise ValueError("CSV DEM matrix must be at least 4×4 or a 3-column (x, y, z) table.")

    valid_mask = np.isfinite(matrix) & (~np.isclose(matrix, -9999.0))
    if not np.any(valid_mask):
        raise ValueError("CSV DEM contains zero valid finite elevation cells.")

    scale_known = user_cellsize_m is not None and user_cellsize_m > 0
    return {
        "elevation": matrix,
        "valid_mask": valid_mask,
        "nodata_value": -9999.0 if np.any(np.isclose(matrix, -9999.0)) else None,
        "dx_m": user_cellsize_m if scale_known else None,
        "dy_m": user_cellsize_m if scale_known else None,
        "scale_known": scale_known,
        "scale_source": "user_supplied_cellsize_m" if scale_known else "unknown",
        "units": "meters" if scale_known else "Unknown",
        "crs": None,
        "transform": None,
        "bounds": None,
        "format": "csv_elevation_grid",
        "dtype": "float32",
    }


def _parse_geotiff_with_tifffile(file_bytes: bytes, user_cellsize_m: Optional[float] = None) -> dict[str, Any]:
    """Pure-Python GeoTIFF parser via tifffile + official GeoTIFF IFD tags (works even when GDAL DLLs are blocked)."""
    import io
    import tifffile

    with tifffile.TiffFile(io.BytesIO(file_bytes)) as tif:
        page = tif.pages[0]
        arr = page.asarray()
        if arr.ndim == 3:
            # Reject 3-channel RGB 8-bit photos without elevation tags
            has_geotags = any(code in page.tags for code in (33550, 33922, 34735, 42113))
            if arr.dtype == np.uint8 and not has_geotags:
                raise ValueError(
                    "Uploaded TIFF appears to be an ordinary 3-band 8-bit RGB image without elevation/CRS metadata. "
                    "A real elevation DEM raster is required."
                )
            arr = arr[..., 0]

        if arr.ndim != 2 or arr.shape[0] < 4 or arr.shape[1] < 4:
            raise ValueError(f"Raster dimensions {arr.shape} are too small (minimum 4×4).")

        orig_dtype = str(arr.dtype)
        band1 = arr.astype(np.float32)

        # Read official GeoTIFF / GDAL tags
        tags = page.tags
        nodata: Optional[float] = None
        if 42113 in tags:  # GDAL_NODATA ASCII
            try:
                nodata = float(str(tags[42113].value).strip().rstrip("\x00"))
            except ValueError:
                nodata = None

        valid_mask = np.isfinite(band1)
        if nodata is not None and math.isfinite(nodata):
            valid_mask = valid_mask & (~np.isclose(band1, nodata, equal_nan=True))
        if not np.any(valid_mask):
            raise ValueError("GeoTIFF DEM contains zero valid elevation cells (all NoData/NaN).")

        # GeoKeyDirectoryTag (34735) -> inspect ProjectedCSTypeGeoKey (3072) or GeographicTypeGeoKey (2048)
        crs_str: Optional[str] = None
        is_geographic = False
        if 34735 in tags:
            gk = list(tags[34735].value)
            if len(gk) >= 4:
                num_keys = int(gk[3])
                for k_idx in range(num_keys):
                    base = 4 + k_idx * 4
                    if base + 3 >= len(gk):
                        break
                    key_id, tiff_loc, _cnt, val_off = [int(x) for x in gk[base : base + 4]]
                    if key_id == 3072 and tiff_loc == 0 and val_off not in (0, 32767):
                        crs_str = f"EPSG:{val_off}"
                        is_geographic = False
                    elif key_id == 2048 and tiff_loc == 0 and val_off not in (0, 32767) and crs_str is None:
                        crs_str = f"EPSG:{val_off}"
                        is_geographic = True

        # ModelPixelScaleTag (33550) & ModelTiepointTag (33922)
        res_x, res_y = 0.0, 0.0
        if 33550 in tags:
            scale_vals = tags[33550].value
            if len(scale_vals) >= 2:
                res_x, res_y = float(scale_vals[0]), float(scale_vals[1])

        transform_vals: Optional[list[float]] = None
        bounds: Optional[dict[str, float]] = None
        rows, cols = band1.shape
        if 33922 in tags and res_x > 0 and res_y > 0:
            tp = tags[33922].value
            if len(tp) >= 6:
                px_i, py_j, _, gx, gy, _ = [float(v) for v in tp[:6]]
                left = gx - px_i * res_x
                top = gy + py_j * res_y
                right = left + cols * res_x
                bottom = top - rows * res_y
                transform_vals = [res_x, 0.0, left, 0.0, -res_y, top]
                bounds = {
                    "left": round(left, 6),
                    "bottom": round(bottom, 6),
                    "right": round(right, 6),
                    "top": round(top, 6),
                }

        dx_m: Optional[float] = None
        dy_m: Optional[float] = None
        scale_known = False
        scale_source = "unknown"
        units = "Unknown"

        if res_x > 0 and res_y > 0 and not is_geographic:
            dx_m, dy_m = res_x, res_y
            scale_known = True
            scale_source = "geotiff_projected_crs" if crs_str else "geotiff_pixel_scale_tag"
            units = "meters"
        elif user_cellsize_m is not None and user_cellsize_m > 0:
            dx_m = float(user_cellsize_m)
            dy_m = float(user_cellsize_m)
            scale_known = True
            scale_source = "user_supplied_cellsize_m"
            units = "meters"
        elif is_geographic:
            units = "degrees (geographic CRS)"

        return {
            "elevation": band1,
            "valid_mask": valid_mask,
            "nodata_value": nodata,
            "dx_m": dx_m,
            "dy_m": dy_m,
            "scale_known": scale_known,
            "scale_source": scale_source,
            "units": units,
            "crs": crs_str,
            "transform": transform_vals,
            "bounds": bounds,
            "format": "geotiff_dem",
            "dtype": orig_dtype,
        }


def _parse_geotiff_bytes(file_bytes: bytes, user_cellsize_m: Optional[float] = None) -> dict[str, Any]:
    """Read elevation raster, NoData mask, pixel resolution, CRS, and geotransform (Rasterio with pure-Python tifffile fallback)."""
    try:
        import rasterio
        from rasterio.io import MemoryFile

        with MemoryFile(file_bytes) as mem:
            with mem.open() as src:
                if src.width < 4 or src.height < 4:
                    raise ValueError(f"Raster dimensions {src.width}×{src.height} are too small (minimum 4×4).")
                if src.count == 3 and src.dtypes[0] == "uint8" and src.crs is None:
                    raise ValueError(
                        "Uploaded TIFF appears to be an ordinary 3-band 8-bit RGB image without elevation/CRS metadata. "
                        "A real elevation DEM raster is required."
                    )

                band1 = src.read(1, masked=False).astype(np.float32)
                nodata = float(src.nodata) if src.nodata is not None else None
                valid_mask = np.isfinite(band1)
                if nodata is not None and math.isfinite(nodata):
                    valid_mask = valid_mask & (~np.isclose(band1, nodata, equal_nan=True))
                if not np.any(valid_mask):
                    raise ValueError("GeoTIFF DEM contains zero valid elevation cells (all NoData/NaN).")

                crs_str = src.crs.to_string() if src.crs is not None else None
                is_geographic = bool(src.crs.is_geographic) if src.crs is not None else False
                linear_units = getattr(src.crs, "linear_units", None) if src.crs is not None else None

                res_x, res_y = (float(src.res[0]), float(src.res[1])) if src.res else (0.0, 0.0)
                transform_vals = [float(v) for v in list(src.transform)[:6]] if src.transform else None
                has_explicit_geotransform = (
                    transform_vals is not None
                    and not (
                        abs(transform_vals[0] - 1.0) < 1e-6
                        and abs(transform_vals[4] + 1.0) < 1e-6
                        and abs(transform_vals[2]) < 1e-6
                        and abs(transform_vals[5]) < 1e-6
                        and src.crs is None
                    )
                )

                dx_m: Optional[float] = None
                dy_m: Optional[float] = None
                scale_known = False
                scale_source = "unknown"
                units = "Unknown"

                if src.crs is not None and not is_geographic and res_x > 0 and res_y > 0:
                    dx_m, dy_m = res_x, res_y
                    scale_known = True
                    scale_source = "geotiff_projected_crs"
                    units = str(linear_units or "meters")
                elif user_cellsize_m is not None and user_cellsize_m > 0:
                    dx_m = float(user_cellsize_m)
                    dy_m = float(user_cellsize_m)
                    scale_known = True
                    scale_source = "user_supplied_cellsize_m"
                    units = "meters"
                elif has_explicit_geotransform and not is_geographic and res_x > 0 and res_y > 0:
                    dx_m, dy_m = res_x, res_y
                    scale_known = True
                    scale_source = "geotiff_affine_transform"
                    units = "raster units"
                elif is_geographic:
                    units = "degrees (geographic CRS)"

                bounds = None
                if has_explicit_geotransform and src.bounds is not None:
                    bounds = {
                        "left": round(float(src.bounds.left), 6),
                        "bottom": round(float(src.bounds.bottom), 6),
                        "right": round(float(src.bounds.right), 6),
                        "top": round(float(src.bounds.top), 6),
                    }

                return {
                    "elevation": band1,
                    "valid_mask": valid_mask,
                    "nodata_value": nodata,
                    "dx_m": dx_m,
                    "dy_m": dy_m,
                    "scale_known": scale_known,
                    "scale_source": scale_source,
                    "units": units,
                    "crs": crs_str,
                    "transform": transform_vals if has_explicit_geotransform else None,
                    "bounds": bounds,
                    "format": "geotiff_dem",
                    "dtype": str(src.dtypes[0]),
                }
    except (ImportError, OSError):
        try:
            return _parse_geotiff_with_tifffile(file_bytes, user_cellsize_m=user_cellsize_m)
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError(f"Invalid or unreadable GeoTIFF DEM file: {exc}") from exc
    except Exception as exc:
        if isinstance(exc, ValueError):
            raise
        raise ValueError(f"Invalid or unreadable GeoTIFF DEM file: {exc}") from exc


def parse_and_validate_dem_bytes(
    file_bytes: bytes,
    filename: str,
    user_cellsize_m: Optional[float] = None,
) -> dict[str, Any]:
    if not file_bytes:
        raise ValueError("Uploaded DEM file is empty.")
    if len(file_bytes) > MAX_DEM_BYTES:
        raise ValueError(f"DEM file exceeds maximum size ({MAX_DEM_BYTES // (1024 * 1024)} MB).")

    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_DEM_EXTENSIONS:
        raise ValueError(
            f"Unsupported DEM format '{ext}'. Supported DEM formats: GeoTIFF (.tif/.tiff), ASCII Grid (.asc), CSV/XYZ (.csv/.xyz)."
        )

    if ext in {".tif", ".tiff"}:
        return _parse_geotiff_bytes(file_bytes, user_cellsize_m=user_cellsize_m)
    if ext == ".asc":
        text = file_bytes.decode("utf-8", errors="replace")
        return _parse_esri_ascii(text)

    text = file_bytes.decode("utf-8", errors="replace")
    if "ncols" in text[:250].lower():
        return _parse_esri_ascii(text)
    return _parse_csv_or_xyz(text, user_cellsize_m=user_cellsize_m)


def store_dem_upload(
    file_bytes: bytes,
    filename: str,
    mime_type: str = "application/octet-stream",
    site_id: str = "alpha",
    run_id: Optional[str] = None,
    user_cellsize_m: Optional[float] = None,
    a1_analysis_id: Optional[str] = None,
    image_id: Optional[str] = None,
    is_demo: bool = False,
) -> dict[str, Any]:
    parsed = parse_and_validate_dem_bytes(file_bytes, filename, user_cellsize_m=user_cellsize_m)
    elev = parsed["elevation"]
    valid = parsed["valid_mask"]
    valid_vals = elev[valid]

    DEMS_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    artifact_id = generate_artifact_id("DEM")
    safe_ext = Path(filename).suffix.lower()
    target_path = DEMS_UPLOAD_DIR / f"{artifact_id}{safe_ext}"
    target_path.write_bytes(file_bytes)

    resolved_run = ensure_analysis_run(run_id, site_id) if run_id else None
    rows, cols = elev.shape
    total = int(elev.size)
    valid_cnt = int(np.sum(valid))

    linked_a1 = a1_analysis_id or (run_id if run_id and str(run_id).startswith("A1") else None)
    resolved_image_id = image_id
    if linked_a1 and not resolved_image_id:
        a1_rec = get_a1_result(linked_a1)
        if a1_rec:
            resolved_image_id = a1_rec.get("artifact_id")

    return save_uploaded_artifact(
        artifact_id=artifact_id,
        run_id=resolved_run,
        site_id=site_id,
        kind="dem_grid",
        filename=Path(filename).name,
        stored_path=str(target_path),
        mime_type=mime_type or "application/octet-stream",
        size_bytes=len(file_bytes),
        width=cols,
        height=rows,
        metadata={
            "format": parsed["format"],
            "dtype": parsed["dtype"],
            "dx_m": parsed["dx_m"],
            "dy_m": parsed["dy_m"],
            "scale_known": parsed["scale_known"],
            "scale_source": parsed["scale_source"],
            "units": parsed["units"],
            "crs": parsed["crs"],
            "transform": parsed["transform"],
            "bounds": parsed["bounds"],
            "nodata_value": parsed["nodata_value"],
            "valid_pct": round(valid_cnt / max(1, total) * 100.0, 2),
            "elevation_min": round(float(np.min(valid_vals)), 3),
            "elevation_max": round(float(np.max(valid_vals)), 3),
            "user_cellsize_m": user_cellsize_m,
            "linked_a1_analysis_id": linked_a1,
            "linked_image_id": resolved_image_id,
            "is_demo": bool(is_demo),
        },
    )


def _compute_real_metrics_and_grids(parsed: dict[str, Any], roughness_window: int = 3) -> dict[str, Any]:
    """
    Compute scientific terrain metrics on valid raster cells (masking NoData):
    - Elevation min, max, mean, median, range
    - Gradient X, Gradient Y, Slope in degrees (only when horizontal scale is known!)
    - Surface roughness = configurable local NxN (3x3, 5x5, or 7x7) elevation standard deviation
    """
    rw = int(roughness_window) if int(roughness_window) in {3, 5, 7} else 3
    elev = parsed["elevation"].astype(np.float32)
    valid = parsed["valid_mask"].astype(bool)
    rows, cols = elev.shape
    total_cells = int(elev.size)
    valid_cells = int(np.sum(valid))
    nodata_cells = total_cells - valid_cells
    valid_pct = round(valid_cells / max(1, total_cells) * 100.0, 2)
    nodata_pct = round(nodata_cells / max(1, total_cells) * 100.0, 2)

    valid_vals = elev[valid]
    min_e = float(np.min(valid_vals))
    max_e = float(np.max(valid_vals))
    mean_e = float(np.mean(valid_vals))
    median_e = float(np.median(valid_vals))
    range_e = max_e - min_e

    # Configurable local NxN neighborhood elevation standard deviation (masked cleanly)
    def _masked_std(win: np.ndarray) -> float:
        fin = win[np.isfinite(win)]
        if fin.size < 2:
            return float("nan")
        return float(np.std(fin))

    elev_masked = np.where(valid, elev, np.nan).astype(np.float32)
    rough_full = generic_filter(elev_masked, _masked_std, size=rw, mode="nearest")
    rough_valid = rough_full[np.isfinite(rough_full) & valid]
    mean_rough = round(float(np.mean(rough_valid)), 4) if rough_valid.size else 0.0
    max_rough = round(float(np.max(rough_valid)), 4) if rough_valid.size else 0.0

    # Real gradient & slope only when horizontal resolution is known!
    scale_known = bool(parsed["scale_known"] and parsed["dx_m"] and parsed["dy_m"])
    dx_m = float(parsed["dx_m"]) if scale_known else None
    dy_m = float(parsed["dy_m"]) if scale_known else None

    slope_full: Optional[np.ndarray] = None
    grad_x_full: Optional[np.ndarray] = None
    grad_y_full: Optional[np.ndarray] = None
    slope_stats: dict[str, Any] = {
        "calculable": False,
        "valid_slope_cells": 0,
        "mean_slope_deg": None,
        "median_slope_deg": None,
        "min_slope_deg": None,
        "max_slope_deg": None,
        "p95_slope_deg": None,
        "pct_slope_gt_10deg": None,
        "pct_slope_gt_15deg": None,
    }

    if scale_known and dx_m is not None and dy_m is not None:
        elev_for_grad = np.where(valid, elev, mean_e).astype(np.float32)
        grad_y, grad_x = np.gradient(elev_for_grad, dy_m, dx_m)
        grad_x_full = grad_x.astype(np.float32)
        grad_y_full = grad_y.astype(np.float32)
        slope_deg = np.degrees(np.arctan(np.sqrt(grad_x ** 2 + grad_y ** 2))).astype(np.float32)

        v_pad = np.pad(valid, 1, mode="edge")
        slope_valid_mask = (
            valid
            & v_pad[0:rows, 1 : cols + 1]
            & v_pad[2 : rows + 2, 1 : cols + 1]
            & v_pad[1 : rows + 1, 0:cols]
            & v_pad[1 : rows + 1, 2 : cols + 2]
        )
        if not np.any(slope_valid_mask):
            slope_valid_mask = valid

        slope_full = np.where(slope_valid_mask, slope_deg, np.nan).astype(np.float32)
        s_vals = slope_full[np.isfinite(slope_full)]
        if s_vals.size > 0:
            slope_stats = {
                "calculable": True,
                "valid_slope_cells": int(s_vals.size),
                "mean_slope_deg": round(float(np.mean(s_vals)), 3),
                "median_slope_deg": round(float(np.median(s_vals)), 3),
                "min_slope_deg": round(float(np.min(s_vals)), 3),
                "max_slope_deg": round(float(np.max(s_vals)), 3),
                "p95_slope_deg": round(float(np.percentile(s_vals, 95)), 3),
                "pct_slope_gt_10deg": round(float(np.mean(s_vals > 10.0) * 100.0), 2),
                "pct_slope_gt_15deg": round(float(np.mean(s_vals > 15.0) * 100.0), 2),
            }

    span_x_m = round(cols * dx_m, 2) if scale_known and dx_m is not None else None
    span_y_m = round(rows * dy_m, 2) if scale_known and dy_m is not None else None
    area_m2 = round(span_x_m * span_y_m, 2) if (span_x_m is not None and span_y_m is not None) else None
    is_low_res = bool(max(rows, cols) <= 64 or min(rows, cols) < 48)
    quality_tier = "LOW RESOLUTION" if is_low_res else ("STANDARD" if max(rows, cols) < 256 else "HIGH RESOLUTION")

    max_dim = 96
    if max(rows, cols) > max_dim:
        scale_f = max_dim / float(max(rows, cols))
        mesh_h = max(8, int(round(rows * scale_f)))
        mesh_w = max(8, int(round(cols * scale_f)))
    else:
        mesh_h, mesh_w = rows, cols

    filled_for_resize = np.where(valid, elev, mean_e).astype(np.float32)
    mesh_elev = cv2.resize(filled_for_resize, (mesh_w, mesh_h), interpolation=cv2.INTER_LINEAR)
    mesh_valid = cv2.resize(valid.astype(np.uint8), (mesh_w, mesh_h), interpolation=cv2.INTER_NEAREST) > 0
    mesh_rough = cv2.resize(
        np.where(np.isfinite(rough_full), rough_full, mean_rough).astype(np.float32),
        (mesh_w, mesh_h),
        interpolation=cv2.INTER_LINEAR,
    )

    mesh_slope = None
    if slope_full is not None:
        s_fill = np.where(np.isfinite(slope_full), slope_full, slope_stats["mean_slope_deg"] or 0.0).astype(np.float32)
        mesh_slope = cv2.resize(s_fill, (mesh_w, mesh_h), interpolation=cv2.INTER_LINEAR)

    return {
        "metrics": {
            "raster_width": cols,
            "raster_height": rows,
            "mesh_width": mesh_w,
            "mesh_height": mesh_h,
            "is_low_resolution": is_low_res,
            "quality_tier": quality_tier,
            "valid_cells": valid_cells,
            "nodata_cells": nodata_cells,
            "valid_pct": valid_pct,
            "nodata_pct": nodata_pct,
            "min_elevation_m": round(min_e, 3),
            "max_elevation_m": round(max_e, 3),
            "mean_elevation_m": round(mean_e, 3),
            "median_elevation_m": round(median_e, 3),
            "elevation_range_m": round(range_e, 3),
            "roughness_window": rw,
            "mean_roughness_m": mean_rough,
            "max_roughness_m": max_rough,
            "roughness_method": f"Local {rw}x{rw} neighborhood elevation standard deviation",
            "dx_m": round(dx_m, 4) if dx_m is not None else None,
            "dy_m": round(dy_m, 4) if dy_m is not None else None,
            "span_x_m": span_x_m,
            "span_y_m": span_y_m,
            "area_covered_m2": area_m2,
            "scale_known": scale_known,
            "scale_source": parsed["scale_source"],
            "units": parsed["units"],
            **slope_stats,
        },
        "full_elev": elev_masked,
        "full_valid": valid,
        "full_slope": slope_full,
        "full_grad_x": grad_x_full,
        "full_grad_y": grad_y_full,
        "mesh": {
            "grid_w": mesh_w,
            "grid_h": mesh_h,
            "elevation_grid": [
                [round(float(mesh_elev[r, c]), 3) if mesh_valid[r, c] else None for c in range(mesh_w)]
                for r in range(mesh_h)
            ],
            "valid_grid": [[bool(mesh_valid[r, c]) for c in range(mesh_w)] for r in range(mesh_h)],
            "slope_grid_deg": (
                [
                    [round(float(mesh_slope[r, c]), 2) if mesh_valid[r, c] else None for c in range(mesh_w)]
                    for r in range(mesh_h)
                ]
                if mesh_slope is not None
                else None
            ),
            "roughness_grid_m": [
                [round(float(mesh_rough[r, c]), 3) if mesh_valid[r, c] else None for c in range(mesh_w)]
                for r in range(mesh_h)
            ],
        },
    }


def _apply_scientific_lut_bgr(norm: np.ndarray, valid: np.ndarray) -> np.ndarray:
    """
    Color scale specified in Parts 3 & 4:
    Blue (low) -> Cyan/Green (intermediate) -> Yellow/Orange (high) -> Red (highest).
    NoData pixels rendered dark slate #090e1a.
    """
    h, w = norm.shape
    out = np.zeros((h, w, 3), dtype=np.uint8)
    out[~valid] = (26, 14, 9)  # Dark NoData background

    n = np.clip(norm, 0.0, 1.0)
    stops = np.array([0.0, 0.30, 0.58, 0.80, 1.0], dtype=np.float32)
    # BGR anchors: Blue -> Cyan/Teal -> Green-Yellow -> Orange -> Red
    r_ch = np.interp(n, stops, [29, 6, 34, 249, 239])
    g_ch = np.interp(n, stops, [78, 182, 197, 115, 68])
    b_ch = np.interp(n, stops, [216, 212, 94, 22, 68])

    out[valid, 0] = np.clip(b_ch[valid], 0, 255).astype(np.uint8)
    out[valid, 1] = np.clip(g_ch[valid], 0, 255).astype(np.uint8)
    out[valid, 2] = np.clip(r_ch[valid], 0, 255).astype(np.uint8)
    return out


def _render_dem_raster_pngs(
    analysis_id: str,
    full_elev: np.ndarray,
    full_valid: np.ndarray,
    full_slope: Optional[np.ndarray],
    metrics: dict[str, Any],
) -> dict[str, Optional[str]]:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    h, w = full_elev.shape
    max_px = 640
    if max(h, w) > max_px:
        s = max_px / float(max(h, w))
        dw, dh = max(64, int(round(w * s))), max(64, int(round(h * s)))
        disp_valid = cv2.resize(full_valid.astype(np.uint8), (dw, dh), interpolation=cv2.INTER_NEAREST) > 0
        e_filled = np.where(full_valid, full_elev, metrics["mean_elevation_m"]).astype(np.float32)
        disp_elev = cv2.resize(e_filled, (dw, dh), interpolation=cv2.INTER_LINEAR)
    else:
        disp_valid = full_valid
        disp_elev = np.where(full_valid, full_elev, metrics["mean_elevation_m"]).astype(np.float32)

    e_span = max(1e-5, float(metrics["elevation_range_m"]))
    e_norm = (disp_elev - float(metrics["min_elevation_m"])) / e_span
    elev_bgr = _apply_scientific_lut_bgr(e_norm, disp_valid)
    elev_file = f"a2_elev_{analysis_id}.png"
    cv2.imwrite(str(REPORTS_DIR / elev_file), elev_bgr)

    slope_file: Optional[str] = None
    if full_slope is not None and metrics.get("calculable"):
        s_valid_orig = np.isfinite(full_slope)
        s_filled = np.where(s_valid_orig, full_slope, float(metrics["mean_slope_deg"] or 0.0)).astype(np.float32)
        if max(h, w) > max_px:
            dw, dh = disp_elev.shape[1], disp_elev.shape[0]
            disp_slope = cv2.resize(s_filled, (dw, dh), interpolation=cv2.INTER_LINEAR)
            disp_s_valid = cv2.resize(s_valid_orig.astype(np.uint8), (dw, dh), interpolation=cv2.INTER_NEAREST) > 0
        else:
            disp_slope = s_filled
            disp_s_valid = s_valid_orig
        s_min = float(metrics["min_slope_deg"] or 0.0)
        s_max = float(metrics["max_slope_deg"] or 1.0)
        s_norm = (disp_slope - s_min) / max(1e-5, s_max - s_min)
        slope_bgr = _apply_scientific_lut_bgr(s_norm, disp_s_valid)
        slope_file = f"a2_slope_{analysis_id}.png"
        cv2.imwrite(str(REPORTS_DIR / slope_file), slope_bgr)

    return {"elevation_map": elev_file, "slope_map": slope_file}


def _hazard_color_hex(kind: str, label: str = "") -> str:
    txt = f"{kind} {label}".lower()
    if "crater" in txt:
        return "#ef4444"  # Red: Crater
    if "boulder" in txt:
        return "#f97316"  # Orange: Boulder
    if "rock" in txt:
        return "#eab308"  # Yellow: Rock
    return "#a855f7"      # Purple: Unknown terrain feature / depression


def _evaluate_a1_spatial_alignment(
    a1_res: Optional[dict[str, Any]],
    dem_artifact_id: str,
    dem_meta: dict[str, Any],
    metrics: dict[str, Any],
    full_elev: np.ndarray,
    full_valid: np.ndarray,
    full_slope: Optional[np.ndarray],
) -> dict[str, Any]:
    """
    Strictly check whether A1 image pixel coordinates can be transformed onto the loaded DEM via:
    1. Verified operator registration (GCP affine / similarity / extent confirmation) in SQLite, OR
    2. Native GeoTIFF CRS & bounds intersection via rasterio, OR
    3. Explicit registered_to_dem georeferencing metadata.
    Never invents fake 3D hazard or candidate-site coordinates from an uncalibrated 2D photo.
    """
    if a1_res is None:
        return {
            "a1_available": False,
            "a1_analysis_id": None,
            "a1_georeferenced": False,
            "registration_status": REGISTRATION_INSUFFICIENT,
            "registration_method": "none",
            "rms_error_px": None,
            "overlap_pct": None,
            "affine_matrix": None,
            "inverse_matrix": None,
            "texture_aligned": False,
            "mapping_status": "NO_A1_ANALYSIS",
            "mapping_message": "No A1 analysis available. Run Agent 1 in Mission Control first.",
            "projected_hazards": [],
            "unmapped_hazards": [],
            "candidate_sites": [],
            "unaligned_a1_evidence": None,
        }

    a1_id = a1_res["analysis_id"]
    img_info = a1_res.get("image_info") or {}
    img_w = max(1, int(img_info.get("width") or 1))
    img_h = max(1, int(img_info.get("height") or 1))
    rows, cols = full_elev.shape
    mesh_w, mesh_h = metrics["mesh_width"], metrics["mesh_height"]

    # Determine spatial registration
    reg_record = get_a2_registration(a1_id, dem_artifact_id)
    a1_geo = a1_res.get("georeferencing")
    dem_bounds = dem_meta.get("bounds")

    reg_status = REGISTRATION_UNREGISTERED
    reg_method = "none"
    rms_err: Optional[float] = None
    overlap_pct: Optional[float] = None
    affine_mat: Optional[list[list[float]]] = None
    inverse_mat: Optional[list[list[float]]] = None
    reg_notes = "Uploaded Mission Control image has no embedded CRS/geotransform and no operator GCP registration."

    if reg_record and reg_record.get("affine_matrix"):
        reg_status = str(reg_record["registration_status"])
        reg_method = str(reg_record["method"])
        rms_err = reg_record.get("rms_error_px")
        overlap_pct = reg_record.get("overlap_pct")
        affine_mat = reg_record["affine_matrix"]
        inverse_mat = reg_record.get("inverse_matrix")
        reg_notes = reg_record.get("notes") or reg_notes
    elif a1_geo and a1_geo.get("has_georeferencing") and dem_bounds:
        geo_check = verify_geospatial_alignment(
            img_geo=a1_geo,
            dem_geo=dem_meta,
            img_w=img_w,
            img_h=img_h,
            dem_w=cols,
            dem_h=rows,
        )
        reg_status = geo_check["registration_status"]
        reg_method = geo_check["method"]
        rms_err = geo_check.get("rms_error_px")
        overlap_pct = geo_check.get("overlap_pct")
        affine_mat = geo_check.get("affine_matrix")
        inverse_mat = geo_check.get("inverse_matrix")
        reg_notes = geo_check["notes"]
    elif a1_geo and dem_bounds and a1_geo.get("registered_to_dem") is True:
        # Normalized-extent explicit registration flag
        sx = float(cols - 1) / float(max(1, img_w - 1))
        sy = float(rows - 1) / float(max(1, img_h - 1))
        affine_mat = [[sx, 0.0, 0.0], [0.0, sy, 0.0], [0.0, 0.0, 1.0]]
        inv_sx = float(max(1, img_w - 1)) / float(max(1, cols - 1))
        inv_sy = float(max(1, img_h - 1)) / float(max(1, rows - 1))
        inverse_mat = [[inv_sx, 0.0, 0.0], [0.0, inv_sy, 0.0], [0.0, 0.0, 1.0]]
        reg_status = REGISTRATION_VERIFIED
        reg_method = "georeferenced_metadata"
        rms_err = 0.0
        overlap_pct = 100.0
        reg_notes = "Georeferenced A1 extent matched to DEM bounds."

    is_aligned = reg_status in {REGISTRATION_VERIFIED, REGISTRATION_PARTIAL} and affine_mat is not None

    unaligned_evidence = {
        "a1_analysis_id": a1_id,
        "artifact_id": a1_res.get("artifact_id"),
        "filename": img_info.get("filename"),
        "image_dimensions_px": img_info,
        "image_urls": a1_res["image_urls"],
        "image_data_urls": a1_res.get("image_data_urls"),
        "analysis_mode": a1_res.get("analysis_mode"),
        "hazard_count": len(a1_res.get("detections", [])),
        "detections": a1_res.get("detections", []),
        "preliminary_candidates": a1_res.get("initial_candidates", []),
        "note": reg_notes,
    }

    if not is_aligned:
        map_stat = "MISMATCHED" if reg_status == REGISTRATION_MISMATCHED else "NOT_GEOREFERENCED"
        return {
            "a1_available": True,
            "a1_analysis_id": a1_id,
            "a1_georeferenced": False,
            "registration_status": reg_status,
            "registration_method": reg_method,
            "rms_error_px": rms_err,
            "overlap_pct": overlap_pct,
            "affine_matrix": None,
            "inverse_matrix": None,
            "texture_aligned": False,
            "mapping_status": map_stat,
            "mapping_message": (
                f"HAZARD OVERLAY NOT SPATIALLY VERIFIED ({reg_status}) — {reg_notes}"
            ),
            "projected_hazards": [],
            "unmapped_hazards": [
                {
                    "id": d.get("detection_id") or d.get("id"),
                    "kind": d.get("class_name") or d.get("kind"),
                    "label": d.get("label"),
                    "reason": reg_status,
                }
                for d in a1_res.get("detections", [])
            ],
            "candidate_sites": [],
            "unaligned_a1_evidence": unaligned_evidence,
        }

    def _sample_dem_px(col_f: float, row_f: float) -> tuple[Optional[float], Optional[float], Optional[float], int, int, bool]:
        if col_f < -0.5 or row_f < -0.5 or col_f > (cols - 0.5) or row_f > (rows - 0.5):
            return None, None, None, int(round(row_f)), int(round(col_f)), False
        col = max(0, min(cols - 1, int(round(col_f))))
        row = max(0, min(rows - 1, int(round(row_f))))
        if not full_valid[row, col]:
            return None, None, None, row, col, True
        e_val = float(full_elev[row, col])
        s_val = float(full_slope[row, col]) if (full_slope is not None and np.isfinite(full_slope[row, col])) else None
        r_slice = full_elev[max(0, row - 1) : min(rows, row + 2), max(0, col - 1) : min(cols, col + 2)]
        r_fin = r_slice[np.isfinite(r_slice)]
        rough_val = float(np.std(r_fin)) if r_fin.size >= 2 else 0.0
        return e_val, s_val, rough_val, row, col, True

    projected_hazards: list[dict[str, Any]] = []
    unmapped_hazards: list[dict[str, Any]] = []

    for det in a1_res.get("detections", []):
        cx_px, cy_px = det.get("center_px") or [
            (det["normalized_center"][0] * img_w),
            (det["normalized_center"][1] * img_h),
        ]
        col_f, row_f = apply_affine_point(affine_mat, float(cx_px), float(cy_px))
        e_val, s_val, _r_val, r_idx, c_idx, in_bounds = _sample_dem_px(col_f, row_f)
        det_id = det.get("detection_id") or det.get("id")
        det_kind = det.get("class_name") or det.get("kind") or "unknown"
        if e_val is None:
            unmapped_hazards.append(
                {
                    "id": det_id,
                    "kind": det_kind,
                    "label": det.get("label"),
                    "image_center_px": [round(float(cx_px), 1), round(float(cy_px), 1)],
                    "dem_row": r_idx,
                    "dem_col": c_idx,
                    "mapping_status": "nodata_cell" if in_bounds else "out_of_dem_bounds",
                }
            )
            continue

        dnx = c_idx / float(max(1, cols - 1))
        dny = r_idx / float(max(1, rows - 1))
        projected_hazards.append(
            {
                "id": det_id,
                "detection_id": det_id,
                "kind": det_kind,
                "class_name": det.get("class_name") or det_kind,
                "label": det.get("label") or det_kind,
                "color_hex": _hazard_color_hex(str(det_kind), str(det.get("label") or "")),
                "image_bbox_px": det.get("bbox"),
                "image_center_px": [round(float(cx_px), 1), round(float(cy_px), 1)],
                "norm_x": round(dnx, 5),
                "norm_y": round(dny, 5),
                "dem_row": r_idx,
                "dem_col": c_idx,
                "elevation_m": round(e_val, 3),
                "local_slope_deg": round(s_val, 2) if s_val is not None else None,
                "confidence": det.get("confidence"),
                "detection_source": det.get("source") or det.get("detection_source") or "A1 Registered",
                "mapping_status": "mapped",
            }
        )

    candidate_sites: list[dict[str, Any]] = []
    for idx_c, cand in enumerate(a1_res.get("initial_candidates", []), start=1):
        nc = cand.get("normalized_center")
        cpx = cand.get("center_px")
        if cpx:
            ix, iy = float(cpx[0]), float(cpx[1])
        elif nc:
            ix, iy = float(nc[0]) * img_w, float(nc[1]) * img_h
        else:
            continue

        col_f, row_f = apply_affine_point(affine_mat, ix, iy)
        e_val, _s_val, r_val, row, col, in_bounds = _sample_dem_px(col_f, row_f)
        if e_val is None:
            continue

        dnx = col / float(max(1, cols - 1))
        dny = row / float(max(1, rows - 1))
        win_r = max(1, int(round(0.05 * min(rows, cols))))
        r0, r1 = max(0, row - win_r), min(rows, row + win_r + 1)
        c0, c1 = max(0, col - win_r), min(cols, col + win_r + 1)
        local_slopes = (
            full_slope[r0:r1, c0:c1][np.isfinite(full_slope[r0:r1, c0:c1])]
            if full_slope is not None
            else np.array([])
        )
        avg_slope = round(float(np.mean(local_slopes)), 2) if local_slopes.size else None
        max_slope = round(float(np.max(local_slopes)), 2) if local_slopes.size else None

        nearby_mapped = [
            ph["id"]
            for ph in projected_hazards
            if math.hypot(ph["dem_col"] - col, ph["dem_row"] - row) <= max(4.0, 0.12 * min(cols, rows))
        ]
        marker = "red" if (max_slope is not None and max_slope > 15.0) else ("yellow" if (avg_slope is not None and avg_slope > 7.0) else "emerald")
        cand_id = cand.get("candidate_id") or f"SITE-{idx_c:03d}"
        disp_name = cand.get("display_name") or cand.get("name") or f"Site {idx_c}"
        candidate_sites.append(
            {
                "candidate_id": cand_id,
                "display_name": disp_name,
                "name": disp_name,
                "source_a1_analysis": a1_id,
                "image_center_px": [round(ix, 1), round(iy, 1)],
                "norm_x": round(dnx, 5),
                "norm_y": round(dny, 5),
                "dem_col": col,
                "dem_row": row,
                "elevation_m": round(e_val, 3),
                "avg_local_slope_deg": avg_slope,
                "max_local_slope_deg": max_slope,
                "surface_roughness_m": round(r_val, 4) if r_val is not None else None,
                "nearby_hazard_markers": nearby_mapped,
                "nearby_hazard_evidence": f"{cand.get('nearby_hazard_count', 0)} A1 feature(s) nearby ({len(nearby_mapped)} mapped on DEM)",
                "data_quality": (
                    f"{reg_status} DEM + A1"
                    if avg_slope is not None
                    else f"{reg_status} Elevation Only (Slope Unknown)"
                ),
                "mapping_status": "mapped" if in_bounds else "out_of_dem_bounds",
                "marker_color": marker,
                "assessment": "Preliminary terrain candidate — requires downstream A3-A7 simulation and mandatory human review.",
                "limitations": cand.get("missing_terrain_info", []),
            }
        )

    return {
        "a1_available": True,
        "a1_analysis_id": a1_id,
        "a1_georeferenced": True,
        "registration_status": reg_status,
        "registration_method": reg_method,
        "rms_error_px": rms_err,
        "overlap_pct": overlap_pct,
        "affine_matrix": affine_mat,
        "inverse_matrix": inverse_mat,
        "texture_aligned": True,
        "mapping_status": "ALIGNED" if reg_status == REGISTRATION_VERIFIED else "PARTIAL_ALIGNMENT",
        "mapping_message": (
            f"{reg_status} ({reg_method}): mapped {len(projected_hazards)}/{len(a1_res.get('detections', []))} A1 hazard(s) "
            f"& {len(candidate_sites)} candidate(s) onto DEM ({mesh_w}×{mesh_h})."
        ),
        "projected_hazards": projected_hazards,
        "unmapped_hazards": unmapped_hazards,
        "candidate_sites": candidate_sites,
        "unaligned_a1_evidence": unaligned_evidence,
    }


def _build_terrain_insights(metrics: dict[str, Any], dem_meta: dict[str, Any], a1_map: dict[str, Any]) -> list[str]:
    insights = [
        f"Raster dimensions {metrics['raster_width']}×{metrics['raster_height']} px ({metrics['valid_pct']}% valid cells, {metrics['nodata_pct']}% NoData) — quality tier: {metrics['quality_tier']}.",
        f"Elevation spans {metrics['min_elevation_m']} to {metrics['max_elevation_m']} {metrics['units']} (median {metrics['median_elevation_m']}, mean {metrics['mean_elevation_m']}, relief {metrics['elevation_range_m']}).",
        f"{metrics['roughness_method']} averages {metrics['mean_roughness_m']} (peak {metrics['max_roughness_m']}).",
    ]
    if metrics.get("is_low_resolution"):
        insights.append(
            f"LOW RESOLUTION WARNING: {metrics['raster_width']}×{metrics['raster_height']} px DEM captures broad slope only; small boulders and sub-pixel craters cannot be resolved."
        )
    if metrics["calculable"]:
        insights.append(
            f"Gradient slope averages {metrics['mean_slope_deg']}° (median={metrics['median_slope_deg']}°, p95={metrics['p95_slope_deg']}°, max={metrics['max_slope_deg']}°)."
        )
    else:
        insights.append(
            "Horizontal spatial scale/CRS units are unavailable; slope angle in degrees and metric area coverage cannot be computed reliably."
        )
    insights.append(a1_map["mapping_message"])
    if dem_meta.get("crs"):
        insights.append(f"DEM Coordinate Reference System: {dem_meta['crs']}.")
    return insights


def reconstruct_from_dem(
    dem_artifact_id: str,
    a1_analysis_id: Optional[str] = None,
    site_id: str = "alpha",
    roughness_window: int = 3,
    allow_unmatched: bool = True,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    art = get_artifact(dem_artifact_id)
    if art is None or art["kind"] != "dem_grid":
        raise FileNotFoundError(f"DEM artifact '{dem_artifact_id}' not found.")

    raw_bytes = Path(art["stored_path"]).read_bytes()
    meta = art.get("metadata", {})
    parsed = parse_and_validate_dem_bytes(
        raw_bytes,
        art["filename"],
        user_cellsize_m=meta.get("user_cellsize_m") or meta.get("dx_m"),
    )

    calc = _compute_real_metrics_and_grids(parsed, roughness_window=roughness_window)
    metrics = calc["metrics"]

    # Retrieve specified or latest non-demo A1 analysis cleanly
    a1_res: Optional[dict[str, Any]] = None
    if a1_analysis_id:
        a1_res = get_a1_result(a1_analysis_id)
    if a1_res is None:
        a1_list = list_a1_results(limit=5)
        for item in a1_list:
            if item.get("status") == "COMPLETED":
                a1_res = item
                break
        if a1_res is None and a1_list:
            a1_res = a1_list[0]

    # Link DEM metadata cleanly with this Mission Control image if not yet tagged
    if a1_res and not meta.get("linked_a1_analysis_id"):
        update_artifact_metadata(
            dem_artifact_id,
            {
                "linked_a1_analysis_id": a1_res["analysis_id"],
                "linked_image_id": a1_res.get("artifact_id"),
            },
        )
        meta = {**meta, "linked_a1_analysis_id": a1_res["analysis_id"], "linked_image_id": a1_res.get("artifact_id")}

    analysis_id = generate_run_id("A2")
    ensure_analysis_run(analysis_id, site_id, title=f"A2 3D Reconstruction ({art['filename']})", status="IN_PROGRESS")

    png_files = _render_dem_raster_pngs(
        analysis_id=analysis_id,
        full_elev=calc["full_elev"],
        full_valid=calc["full_valid"],
        full_slope=calc["full_slope"],
        metrics=metrics,
    )

    a1_map = _evaluate_a1_spatial_alignment(
        a1_res=a1_res,
        dem_artifact_id=dem_artifact_id,
        dem_meta=meta,
        metrics=metrics,
        full_elev=calc["full_elev"],
        full_valid=calc["full_valid"],
        full_slope=calc["full_slope"],
    )

    insights = _build_terrain_insights(metrics, meta, a1_map)

    dem_summary = {
        "artifact_id": dem_artifact_id,
        "filename": art["filename"],
        "format": parsed["format"],
        "dtype": parsed["dtype"],
        "crs": parsed["crs"],
        "transform": parsed["transform"],
        "bounds": parsed["bounds"],
        "nodata_value": parsed["nodata_value"],
        "units": parsed["units"],
        "scale_known": parsed["scale_known"],
        "scale_source": parsed["scale_source"],
    }

    img_info = (a1_res or {}).get("image_info") or {}
    mesh_bundle = {
        "analysis_id": analysis_id,
        "grid_w": calc["mesh"]["grid_w"],
        "grid_h": calc["mesh"]["grid_h"],
        "raster_width": metrics["raster_width"],
        "raster_height": metrics["raster_height"],
        "dx_m": metrics["dx_m"],
        "dy_m": metrics["dy_m"],
        "span_x_m": metrics["span_x_m"],
        "span_y_m": metrics["span_y_m"],
        "min_elevation_m": metrics["min_elevation_m"],
        "max_elevation_m": metrics["max_elevation_m"],
        "mean_elevation_m": metrics["mean_elevation_m"],
        "units": metrics["units"],
        "texture_aligned": a1_map["texture_aligned"],
        "dem_to_img_inverse": a1_map.get("inverse_matrix"),
        "source_image_width": img_info.get("width"),
        "source_image_height": img_info.get("height"),
        **calc["mesh"],
    }

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    mesh_file = REPORTS_DIR / f"a2_mesh_{analysis_id}.json"
    mesh_file.write_text(json.dumps(mesh_bundle), encoding="utf-8")

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    created_at = _utc_now()

    terrain_status = "Complete" if metrics["calculable"] else "Partial"
    if metrics.get("is_low_resolution"):
        quality_status = "LOW RESOLUTION"
    elif a1_map["registration_status"] == REGISTRATION_MISMATCHED:
        quality_status = "IMAGE/DEM MISMATCH"
    elif a1_map["registration_status"] in {REGISTRATION_UNREGISTERED, REGISTRATION_PARTIAL}:
        quality_status = "PARTIALLY REGISTERED" if a1_map["registration_status"] == REGISTRATION_PARTIAL else "READY (UNREGISTERED)"
    else:
        quality_status = "READY"

    limitations = [
        "Terrain accuracy reflects uploaded DEM resolution and valid-cell coverage; A2 does not interpolate physical safety beyond DEM limits.",
    ]
    if metrics.get("is_low_resolution"):
        limitations.append(
            f"DEM grid is low-resolution ({metrics['raster_width']}×{metrics['raster_height']} px); mesh smoothness does not add real sub-pixel terrain detail."
        )
    if not metrics["scale_known"]:
        limitations.append("Horizontal resolution/units unavailable — physical area coverage and degree slope are withheld rather than fabricated.")
    if not a1_map["a1_georeferenced"]:
        limitations.append(
            "Image and DEM are not spatially registered (" + a1_map["registration_status"] + "); 2D A1 hazards are kept separate rather than placed on the 3D terrain."
        )

    total_a1_det = len((a1_res or {}).get("detections", []))
    mapped_cnt = len(a1_map["projected_hazards"])
    unmapped_cnt = max(0, total_a1_det - mapped_cnt)

    record_summary: dict[str, Any] = {
        # Part 10 canonical identifiers
        "reconstruction_id": analysis_id,
        "analysis_id": analysis_id,
        "mission_id": DEFAULT_MISSION_ID,
        "image_id": (a1_res or {}).get("artifact_id"),
        "a1_analysis_id": a1_map["a1_analysis_id"],
        "dem_id": dem_artifact_id,
        "site_id": site_id,
        "status": "COMPLETED",
        "registration_status": a1_map["registration_status"],
        "quality_status": quality_status,
        "service_statuses": {
            "dem_data": "Loaded",
            "model_3d": "Ready",
            "terrain_analysis": terrain_status,
        },
        "source": {
            "image_filename": img_info.get("filename"),
            "image_width": img_info.get("width"),
            "image_height": img_info.get("height"),
            "image_url": ((a1_res or {}).get("image_urls") or {}).get("original"),
            "annotated_image_url": ((a1_res or {}).get("image_urls") or {}).get("annotated") or ((a1_res or {}).get("image_urls") or {}).get("hazard_overlay"),
            "image_data_url": ((a1_res or {}).get("image_data_urls") or {}).get("original"),
            "annotated_data_url": ((a1_res or {}).get("image_data_urls") or {}).get("annotated") or ((a1_res or {}).get("image_data_urls") or {}).get("hazard_overlay"),
            "dem_filename": art["filename"],
        },
        "grid": {
            "width": metrics["raster_width"],
            "height": metrics["raster_height"],
            "valid_cells": metrics["valid_cells"],
            "nodata_cells": metrics["nodata_cells"],
        },
        "spatial": {
            "crs": parsed["crs"],
            "pixel_resolution_x": metrics["dx_m"],
            "pixel_resolution_y": metrics["dy_m"],
            "coverage_width": metrics["span_x_m"],
            "coverage_height": metrics["span_y_m"],
            "elevation_unit": parsed["units"],
        },
        "hazard_mapping": {
            "total_a1_detections": total_a1_det,
            "mapped_detections": mapped_cnt,
            "unmapped_detections": unmapped_cnt,
            "mapping_status": a1_map["mapping_status"],
        },
        "model": {
            "mesh_generated": True,
            "mesh_file": f"/api/a2/model/{analysis_id}?format=obj",
            "texture_aligned": a1_map["texture_aligned"],
        },
        "created_at": created_at,
        "processing_time_ms": elapsed_ms,
        "reconstruction_method": (
            f"Rasterio/NumPy Central-Diff DEM Mesh ({parsed['format']})"
            if parsed["format"] == "geotiff_dem"
            else f"NumPy/SciPy DEM Mesh ({parsed['format']})"
        ),
        "dem": dem_summary,
        "metrics": metrics,
        "a1_integration": a1_map,
        "insights": insights,
        "limitations": limitations,
        "image_urls": {
            "elevation_map": f"/api/a2/image/{analysis_id}/elevation_map",
            "slope_map": f"/api/a2/image/{analysis_id}/slope_map" if png_files["slope_map"] else None,
        },
        "image_data_urls": {
            "elevation_map": _encode_image_data_url(REPORTS_DIR / png_files["elevation_map"], max_dim=1024, quality=85),
            "slope_map": (
                _encode_image_data_url(REPORTS_DIR / png_files["slope_map"], max_dim=1024, quality=85)
                if png_files["slope_map"]
                else None
            ),
        },
        "endpoints": {
            "model": f"/api/a2/model/{analysis_id}",
            "reconstruction": f"/api/a2/reconstruction/{analysis_id}",
            "model_obj": f"/api/a2/model/{analysis_id}?format=obj",
            "elevation": f"/api/a2/elevation/{analysis_id}",
            "slope": f"/api/a2/slope/{analysis_id}",
            "metrics": f"/api/a2/metrics/{analysis_id}",
            "hazards": f"/api/a2/reconstruction/{analysis_id}/hazards",
            "candidates": f"/api/a2/candidates/{analysis_id}",
            "report_json": f"/api/a2/report/{analysis_id}?format=json",
            "report_markdown": f"/api/a2/report/{analysis_id}?format=markdown",
        },
    }

    internal_files = {
        "mesh": str(mesh_file),
        "elevation_map": str(REPORTS_DIR / png_files["elevation_map"]),
        "slope_map": str(REPORTS_DIR / png_files["slope_map"]) if png_files["slope_map"] else None,
    }
    (REPORTS_DIR / f"a2_record_{analysis_id}.json").write_text(
        json.dumps({"summary": record_summary, "files": internal_files}, indent=2),
        encoding="utf-8",
    )

    save_agent_output(
        run_id=analysis_id,
        site_id=site_id,
        agent_code="A2",
        status="COMPLETED",
        model_info=record_summary["reconstruction_method"],
        confidence=0.9 if (metrics["calculable"] and a1_map["a1_georeferenced"]) else 0.55,
        assumptions=insights[:4],
        inputs={"dem_artifact_id": dem_artifact_id, "a1_analysis_id": a1_map["a1_analysis_id"]},
        output=record_summary,
        evidence_finding=(
            f"A2 DEM Reconstruction {analysis_id} ({art['filename']}): {metrics['raster_width']}×{metrics['raster_height']} raster, "
            f"elev {metrics['min_elevation_m']}..{metrics['max_elevation_m']} {metrics['units']}, "
            + (f"avg slope {metrics['mean_slope_deg']}°, " if metrics["calculable"] else "slope unavailable (scale unknown), ")
            + f"registration={a1_map['registration_status']} ({mapped_cnt}/{total_a1_det} hazards mapped)."
        ),
        evidence_source=f"Agent A2 ({art['filename']})",
        evidence_confidence_label="DEM_REGISTERED" if a1_map["a1_georeferenced"] else "DEM_UNREGISTERED",
    )
    ensure_analysis_run(analysis_id, site_id, status="COMPLETED")

    return {**record_summary, "mesh": mesh_bundle}


def register_image_and_dem(
    a1_analysis_id: str,
    dem_artifact_id: str,
    control_points: Optional[list[dict[str, Any]]] = None,
    mode: str = "control_points",
    sub_bounds_norm: Optional[list[float]] = None,
    notes: str = "",
) -> dict[str, Any]:
    """Perform human-assisted GCP affine registration or extent confirmation and persist in SQLite."""
    a1_res = get_a1_result(a1_analysis_id)
    if a1_res is None:
        raise FileNotFoundError(f"A1 analysis '{a1_analysis_id}' not found.")
    dem_art = get_artifact(dem_artifact_id)
    if dem_art is None or dem_art["kind"] != "dem_grid":
        raise FileNotFoundError(f"DEM artifact '{dem_artifact_id}' not found.")

    img_info = a1_res.get("image_info") or {}
    img_w = int(img_info.get("width") or 0)
    img_h = int(img_info.get("height") or 0)
    dem_w = int(dem_art.get("width") or 0)
    dem_h = int(dem_art.get("height") or 0)

    if mode == "extent_confirmation":
        fit = build_extent_confirmation_registration(
            img_w=img_w,
            img_h=img_h,
            dem_w=dem_w,
            dem_h=dem_h,
            sub_bounds_norm=sub_bounds_norm,
            notes=notes,
        )
    else:
        fit = fit_registration_from_control_points(
            control_points=control_points or [],
            img_w=img_w,
            img_h=img_h,
            dem_w=dem_w,
            dem_h=dem_h,
        )

    saved = save_a2_registration(
        a1_analysis_id=a1_analysis_id,
        dem_artifact_id=dem_artifact_id,
        image_id=a1_res.get("artifact_id"),
        registration_status=fit["registration_status"],
        method=fit["method"],
        rms_error_px=fit.get("rms_error_px"),
        overlap_pct=fit.get("overlap_pct"),
        control_points=fit.get("control_points"),
        affine_matrix=fit["affine_matrix"],
        inverse_matrix=fit["inverse_matrix"],
        notes=fit["notes"],
    )
    update_artifact_metadata(
        dem_artifact_id,
        {
            "linked_a1_analysis_id": a1_analysis_id,
            "linked_image_id": a1_res.get("artifact_id"),
        },
    )
    return saved


def _load_a2_record(analysis_id: str) -> Optional[dict[str, Any]]:
    rec_path = REPORTS_DIR / f"a2_record_{Path(analysis_id).name}.json"
    if rec_path.exists():
        return json.loads(rec_path.read_text(encoding="utf-8"))
    outputs = list_agent_outputs(agent_code="A2", run_id=analysis_id, limit=1)
    if outputs and "analysis_id" in outputs[0]["output"]:
        return {"summary": outputs[0]["output"], "files": {}}
    return None


def get_a2_model(analysis_id: str) -> Optional[dict[str, Any]]:
    rec = _load_a2_record(analysis_id)
    if not rec:
        return None
    mesh_path = rec.get("files", {}).get("mesh")
    mesh_data = None
    if mesh_path and Path(mesh_path).exists():
        mesh_data = json.loads(Path(mesh_path).read_text(encoding="utf-8"))
    return {**rec["summary"], "mesh": mesh_data}


def export_a2_wavefront_obj(analysis_id: str) -> Optional[str]:
    """Generate a real Wavefront .obj 3D terrain mesh directly from reconstructed vertices."""
    data = get_a2_model(analysis_id)
    if not data or not data.get("mesh"):
        return None
    mesh = data["mesh"]
    gw, gh = int(mesh["grid_w"]), int(mesh["grid_h"])
    elev = mesh["elevation_grid"]
    valid = mesh["valid_grid"]
    mean_e = float(mesh["mean_elevation_m"])
    dx = float(mesh["dx_m"] or 1.0)
    dy = float(mesh["dy_m"] or 1.0)

    lines = [
        f"# LUNAR ECHO A2 Reconstructed DEM Mesh ({analysis_id})",
        f"# Grid: {gw}x{gh}, Units: {mesh['units']}",
        "o lunar_terrain_dem",
    ]
    vert_index = np.full((gh, gw), -1, dtype=np.int32)
    next_v = 1
    half_x = (gw - 1) * dx * 0.5
    half_z = (gh - 1) * dy * 0.5
    for r in range(gh):
        for c in range(gw):
            if valid[r][c] and elev[r][c] is not None:
                x = c * dx - half_x
                y = float(elev[r][c]) - mean_e
                z = r * dy - half_z
                lines.append(f"v {x:.4f} {y:.4f} {z:.4f}")
                vert_index[r, c] = next_v
                next_v += 1

    for r in range(gh - 1):
        for c in range(gw - 1):
            v00 = int(vert_index[r, c])
            v10 = int(vert_index[r, c + 1])
            v01 = int(vert_index[r + 1, c])
            v11 = int(vert_index[r + 1, c + 1])
            if v00 > 0 and v10 > 0 and v01 > 0 and v11 > 0:
                lines.append(f"f {v00} {v01} {v10}")
                lines.append(f"f {v10} {v01} {v11}")
    return "\n".join(lines) + "\n"


def get_a2_elevation_data(analysis_id: str) -> Optional[dict[str, Any]]:
    data = get_a2_model(analysis_id)
    if not data or not data.get("mesh"):
        return None
    m = data["mesh"]
    return {
        "analysis_id": analysis_id,
        "dem": data["dem"],
        "image_url": data["image_urls"]["elevation_map"],
        "min_elevation_m": data["metrics"]["min_elevation_m"],
        "max_elevation_m": data["metrics"]["max_elevation_m"],
        "mean_elevation_m": data["metrics"]["mean_elevation_m"],
        "elevation_range_m": data["metrics"]["elevation_range_m"],
        "units": data["metrics"]["units"],
        "grid_w": m["grid_w"],
        "grid_h": m["grid_h"],
        "elevation_grid": m["elevation_grid"],
        "valid_grid": m["valid_grid"],
    }


def get_a2_slope_data(analysis_id: str) -> Optional[dict[str, Any]]:
    data = get_a2_model(analysis_id)
    if not data or not data.get("mesh"):
        return None
    m = data["mesh"]
    met = data["metrics"]
    return {
        "analysis_id": analysis_id,
        "calculable": met["calculable"],
        "image_url": data["image_urls"]["slope_map"],
        "mean_slope_deg": met["mean_slope_deg"],
        "min_slope_deg": met["min_slope_deg"],
        "max_slope_deg": met["max_slope_deg"],
        "p95_slope_deg": met["p95_slope_deg"],
        "valid_slope_cells": met["valid_slope_cells"],
        "grid_w": m["grid_w"],
        "grid_h": m["grid_h"],
        "slope_grid_deg": m["slope_grid_deg"],
        "valid_grid": m["valid_grid"],
    }


def get_a2_metrics_data(analysis_id: str) -> Optional[dict[str, Any]]:
    rec = _load_a2_record(analysis_id)
    if not rec:
        return None
    return {
        "analysis_id": analysis_id,
        "dem": rec["summary"]["dem"],
        "metrics": rec["summary"]["metrics"],
        "insights": rec["summary"]["insights"],
        "limitations": rec["summary"]["limitations"],
    }


def get_a2_candidates_data(analysis_id: str) -> Optional[dict[str, Any]]:
    rec = _load_a2_record(analysis_id)
    if not rec:
        return None
    return {
        "analysis_id": analysis_id,
        **rec["summary"]["a1_integration"],
    }


def get_a2_hazards_data(analysis_id: str) -> Optional[dict[str, Any]]:
    rec = _load_a2_record(analysis_id)
    if not rec:
        return None
    a1m = rec["summary"]["a1_integration"]
    return {
        "analysis_id": analysis_id,
        "a1_analysis_id": a1m.get("a1_analysis_id"),
        "registration_status": a1m.get("registration_status", REGISTRATION_UNREGISTERED),
        "mapping_status": a1m.get("mapping_status"),
        "mapping_message": a1m.get("mapping_message"),
        "projected_hazards": a1m.get("projected_hazards", []),
        "unmapped_hazards": a1m.get("unmapped_hazards", []),
        "hazard_mapping": rec["summary"].get("hazard_mapping"),
    }


def get_a2_mesh_data(analysis_id: str) -> Optional[dict[str, Any]]:
    data = get_a2_model(analysis_id)
    if not data or not data.get("mesh"):
        return None
    return data["mesh"]


def get_a2_image_path(analysis_id: str, kind: str) -> Optional[Path]:
    if kind not in {"elevation_map", "slope_map"}:
        return None
    rec = _load_a2_record(analysis_id)
    if not rec:
        return None
    p_str = rec.get("files", {}).get(kind)
    if not p_str:
        return None
    p = Path(p_str)
    return p if p.exists() else None


def list_a2_history(limit: int = 15, a1_analysis_id: Optional[str] = None) -> list[dict[str, Any]]:
    outputs = list_agent_outputs(agent_code="A2", limit=max(limit * 2, 20))
    res: list[dict[str, Any]] = []
    for rec in outputs:
        out = rec["output"]
        if "analysis_id" not in out or "dem" not in out or "metrics" not in out:
            continue
        if a1_analysis_id:
            linked_a1 = out.get("a1_analysis_id") or (out.get("a1_integration") or {}).get("a1_analysis_id")
            if linked_a1 != a1_analysis_id:
                continue
        res.append(out)
        if len(res) >= limit:
            break
    return res


def build_a2_report(analysis_id: str, fmt: str = "json") -> Optional[tuple[str, str, str]]:
    rec = _load_a2_record(analysis_id)
    if not rec:
        return None
    s = rec["summary"]
    m = s["metrics"]
    d = s["dem"]
    a1m = s["a1_integration"]

    if fmt.strip().lower() in {"md", "markdown"}:
        area_txt = (
            f"{m['area_covered_m2']} m² ({m['span_x_m']}m × {m['span_y_m']}m)"
            if m["area_covered_m2"] is not None
            else "Unavailable (scale unknown)"
        )
        slope_txt = (
            f"Mean {m['mean_slope_deg']}°, Median {m.get('median_slope_deg')}°, Min {m['min_slope_deg']}°, Max {m['max_slope_deg']}°, p95 {m['p95_slope_deg']}°"
            if m["calculable"]
            else "Unavailable (horizontal scale unknown)"
        )
        lines = [
            f"# LUNAR ECHO — A2 3D Terrain Reconstruction Report ({analysis_id})",
            "",
            f"- **Timestamp (UTC):** {s['created_at']}",
            f"- **Source Image:** {(s.get('source') or {}).get('image_filename') or 'None'} (A1 Ref: {a1m.get('a1_analysis_id') or 'None'})",
            f"- **Source DEM:** {d['filename']} (Format: {d['format']}, CRS: {d['crs'] or 'None'}, Units: {d['units']})",
            f"- **Registration Status:** {s.get('registration_status', 'UNREGISTERED')} ({a1m.get('registration_method', 'none')})",
            f"- **Quality Tier:** {m.get('quality_tier', 'STANDARD')} ({s.get('quality_status', 'READY')})",
            f"- **Reconstruction Method:** {s['reconstruction_method']}",
            "",
            "## Terrain Metrics",
            f"- **Raster Dimensions:** {m['raster_width']} × {m['raster_height']} px ({m['valid_pct']}% valid cells, {m['nodata_pct']}% NoData)",
            f"- **Area Covered:** {area_txt}",
            f"- **Elevation Range:** {m['min_elevation_m']} to {m['max_elevation_m']} {m['units']} (Median: {m.get('median_elevation_m')}, Mean: {m['mean_elevation_m']}, Relief: {m['elevation_range_m']})",
            f"- **Slope (Degrees):** {slope_txt}",
            f"- **Surface Roughness ({m['roughness_method']}):** Mean {m['mean_roughness_m']} {m['units']}, Max {m['max_roughness_m']} {m['units']}",
            "",
            "## Key Terrain Insights",
            *[f"- {ins}" for ins in s["insights"]],
            "",
            "## Candidate Site Evaluation",
        ]
        if a1m["candidate_sites"]:
            for c in a1m["candidate_sites"]:
                lines.append(
                    f"- **{c['display_name']} ({c['candidate_id']})**: Elev={c['elevation_m']}m, Avg Slope={c['avg_local_slope_deg']}°, Max Slope={c['max_local_slope_deg']}°, Roughness={c['surface_roughness_m']} — {c['assessment']}"
                )
        else:
            lines.append("- No mapped candidate landing sites available (registration incomplete or no A1 candidates).")
        lines.extend(["", "## Data Limitations", *[f"- {lim}" for lim in s["limitations"]]])
        return "\n".join(lines) + "\n", "text/markdown; charset=utf-8", f"lunar_echo_a2_{analysis_id}.md"

    return json.dumps(s, indent=2), "application/json", f"lunar_echo_a2_{analysis_id}.json"


def build_a2_status(
    a1_analysis_id: Optional[str] = None,
    image_id: Optional[str] = None,
    include_demo: bool = False,
) -> dict[str, Any]:
    raw_dems = list_artifacts("dem_grid", limit=40)
    a1_list = list_a1_results(limit=15)

    active_a1: Optional[dict[str, Any]] = None
    if a1_analysis_id:
        active_a1 = get_a1_result(a1_analysis_id)
    if active_a1 is None and image_id:
        for item in a1_list:
            if item.get("artifact_id") == image_id:
                active_a1 = item
                break
    if active_a1 is None and a1_list:
        for item in a1_list:
            if item.get("status") == "COMPLETED":
                active_a1 = item
                break
        if active_a1 is None:
            active_a1 = a1_list[0]

    active_a1_id = active_a1["analysis_id"] if active_a1 else None
    active_img_id = active_a1.get("artifact_id") if active_a1 else image_id

    # Filter out hidden synthetic demo fixtures from mission workflow unless include_demo=True
    dems = [
        d for d in raw_dems
        if include_demo or not bool((d.get("metadata") or {}).get("is_demo"))
    ]

    uploaded_dems_out: list[dict[str, Any]] = []
    matching_dems: list[dict[str, Any]] = []
    for d in dems:
        dmeta = d.get("metadata") or {}
        reg = get_a2_registration(active_a1_id, d["artifact_id"]) if active_a1_id else None
        linked_to_active = bool(
            (active_a1_id and dmeta.get("linked_a1_analysis_id") == active_a1_id)
            or (active_img_id and dmeta.get("linked_image_id") == active_img_id)
            or reg is not None
        )
        entry = {
            "artifact_id": d["artifact_id"],
            "filename": d["filename"],
            "width": d["width"],
            "height": d["height"],
            "metadata": dmeta,
            "created_at": d["created_at"],
            "is_linked_to_active_image": linked_to_active,
            "registration_status": reg["registration_status"] if reg else (REGISTRATION_UNREGISTERED if linked_to_active else "UNLINKED"),
        }
        uploaded_dems_out.append(entry)
        if linked_to_active:
            matching_dems.append(entry)

    # Matching history for the active Mission Control A1 upload
    matched_history = list_a2_history(limit=5, a1_analysis_id=active_a1_id) if active_a1_id else list_a2_history(limit=5)
    latest_a2 = matched_history[0] if matched_history else None

    if active_a1 is not None:
        has_matching_dem = len(matching_dems) > 0
        dem_state = "Loaded" if has_matching_dem else "Missing"
    else:
        has_matching_dem = len(dems) > 0
        dem_state = "Loaded" if dems else "Missing"

    if not has_matching_dem:
        model_state = "Failed"
        terrain_state = "Failed"
    elif latest_a2:
        model_state = latest_a2["service_statuses"]["model_3d"]
        terrain_state = latest_a2["service_statuses"]["terrain_analysis"]
    else:
        model_state = "Ready"
        terrain_state = "Partial"

    source_image = None
    if active_a1:
        ii = active_a1.get("image_info") or {}
        urls = active_a1.get("image_urls") or {}
        data_urls = active_a1.get("image_data_urls") or {}
        source_image = {
            "a1_analysis_id": active_a1["analysis_id"],
            "image_id": active_a1.get("artifact_id"),
            "filename": ii.get("filename"),
            "width": ii.get("width"),
            "height": ii.get("height"),
            "georeferenced": bool((active_a1.get("georeferencing") or {}).get("has_georeferencing")),
            "image_url": urls.get("original"),
            "annotated_url": urls.get("annotated") or urls.get("hazard_overlay"),
            "image_data_url": data_urls.get("original"),
            "annotated_data_url": data_urls.get("annotated") or data_urls.get("hazard_overlay"),
            "hazard_count": len(active_a1.get("detections", [])),
            "candidate_count": len(active_a1.get("initial_candidates", [])),
        }

    available_missions = [
        {
            "a1_analysis_id": item["analysis_id"],
            "image_id": item.get("artifact_id"),
            "filename": (item.get("image_info") or {}).get("filename"),
            "width": (item.get("image_info") or {}).get("width"),
            "height": (item.get("image_info") or {}).get("height"),
            "hazard_count": len(item.get("detections", [])),
            "created_at": item.get("created_at"),
        }
        for item in a1_list[:10]
    ]

    return {
        "status": "ok",
        "mission_id": DEFAULT_MISSION_ID,
        "dem_available": has_matching_dem,
        "any_dem_uploaded": len(dems) > 0,
        "dem_count": len(matching_dems),
        "total_uploaded_dems": len(dems),
        "empty_state_message": None if has_matching_dem else "NO MATCHING ELEVATION DATA AVAILABLE",
        "source_image": source_image,
        "available_a1_uploads": available_missions,
        "matching_dems": matching_dems,
        "uploaded_dems": uploaded_dems_out,
        "latest_a1_analysis_id": active_a1_id,
        "latest_a2_analysis_id": latest_a2["analysis_id"] if latest_a2 else None,
        "service_statuses": {
            "dem_data": dem_state,
            "model_3d": model_state,
            "terrain_analysis": terrain_state,
        },
        "supported_formats": ["GeoTIFF (.tif, .tiff)", "Esri ASCII Grid (.asc)", "CSV / XYZ Grid (.csv, .xyz)"],
    }
