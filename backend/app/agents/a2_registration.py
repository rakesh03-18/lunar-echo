"""Image-to-DEM spatial verification, CRS bounds matching, and human-assisted GCP affine registration."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Optional

import numpy as np

REGISTRATION_VERIFIED = "VERIFIED"
REGISTRATION_PARTIAL = "PARTIALLY MATCHED"
REGISTRATION_UNREGISTERED = "UNREGISTERED"
REGISTRATION_MISMATCHED = "MISMATCHED"
REGISTRATION_INSUFFICIENT = "INSUFFICIENT DATA"


def extract_image_georeferencing(image_path: Path) -> Optional[dict[str, Any]]:
    """Inspect GeoTIFF tags on uploaded lunar imagery if present; returns None for uncalibrated JPG/PNG."""
    if image_path.suffix.lower() not in {".tif", ".tiff"}:
        return None
    try:
        import rasterio

        with rasterio.open(str(image_path)) as src:
            crs_str = src.crs.to_string() if src.crs is not None else None
            tf = [float(v) for v in list(src.transform)[:6]] if src.transform else None
            has_tf = (
                tf is not None
                and not (
                    abs(tf[0] - 1.0) < 1e-6
                    and abs(tf[4] + 1.0) < 1e-6
                    and abs(tf[2]) < 1e-6
                    and abs(tf[5]) < 1e-6
                    and crs_str is None
                )
            )
            if crs_str is None and not has_tf:
                return None
            b = src.bounds
            return {
                "has_georeferencing": True,
                "crs": crs_str,
                "transform": tf,
                "bounds": {
                    "left": float(b.left),
                    "bottom": float(b.bottom),
                    "right": float(b.right),
                    "top": float(b.top),
                },
                "width": int(src.width),
                "height": int(src.height),
            }
    except Exception:
        return None


def _matrix_3x3_inv(m: list[list[float]]) -> list[list[float]]:
    arr = np.array(m, dtype=np.float64)
    inv = np.linalg.inv(arr)
    return [[float(inv[r, c]) for c in range(3)] for r in range(3)]


def apply_affine_point(mat_3x3: list[list[float]], x: float, y: float) -> tuple[float, float]:
    nx = mat_3x3[0][0] * x + mat_3x3[0][1] * y + mat_3x3[0][2]
    ny = mat_3x3[1][0] * x + mat_3x3[1][1] * y + mat_3x3[1][2]
    return float(nx), float(ny)


def fit_registration_from_control_points(
    control_points: list[dict[str, Any]],
    img_w: int,
    img_h: int,
    dem_w: int,
    dem_h: int,
) -> dict[str, Any]:
    """
    Solve a 2D coordinate transformation mapping Mission Control image pixels (x, y)
    onto DEM raster pixels (col, row), returning explicit residual error & status.
    - 2 control points -> 4-DOF similarity transform -> PARTIALLY MATCHED
    - >=3 non-collinear control points -> 6-DOF affine transform -> VERIFIED or PARTIALLY MATCHED
    """
    if img_w <= 1 or img_h <= 1 or dem_w <= 1 or dem_h <= 1:
        raise ValueError("Invalid image or DEM dimensions for registration.")
    if len(control_points) < 2:
        raise ValueError("At least 2 corresponding control points are required (3+ recommended for affine).")

    pts_src = []
    pts_dst = []
    cleaned_pts = []
    for i, cp in enumerate(control_points, start=1):
        ix = float(cp["image_x"])
        iy = float(cp["image_y"])
        dc = float(cp["dem_col"])
        dr = float(cp["dem_row"])
        if not (0.0 <= ix <= img_w and 0.0 <= iy <= img_h):
            raise ValueError(f"Control point #{i} image coords ({ix}, {iy}) lie outside {img_w}x{img_h}.")
        if not (0.0 <= dc <= dem_w and 0.0 <= dr <= dem_h):
            raise ValueError(f"Control point #{i} DEM coords ({dc}, {dr}) lie outside {dem_w}x{dem_h}.")
        pts_src.append([ix, iy])
        pts_dst.append([dc, dr])
        cleaned_pts.append({"image_x": round(ix, 2), "image_y": round(iy, 2), "dem_col": round(dc, 2), "dem_row": round(dr, 2)})

    src = np.array(pts_src, dtype=np.float64)
    dst = np.array(pts_dst, dtype=np.float64)

    if len(cleaned_pts) == 2:
        dx1, dy1 = src[1] - src[0]
        dx2, dy2 = dst[1] - dst[0]
        len1 = math.hypot(dx1, dy1)
        len2 = math.hypot(dx2, dy2)
        if len1 < 1e-3 or len2 < 1e-3:
            raise ValueError("Control points cannot be coincident.")
        scale = len2 / len1
        angle = math.atan2(dy2, dx2) - math.atan2(dy1, dx1)
        ca, sa = scale * math.cos(angle), scale * math.sin(angle)
        tx = float(dst[0, 0] - (ca * src[0, 0] - sa * src[0, 1]))
        ty = float(dst[0, 1] - (sa * src[0, 0] + ca * src[0, 1]))
        mat = [[ca, -sa, tx], [sa, ca, ty], [0.0, 0.0, 1.0]]
        inv_mat = _matrix_3x3_inv(mat)
        return {
            "registration_status": REGISTRATION_PARTIAL,
            "method": "operator_2pt_similarity",
            "rms_error_px": 0.0,
            "overlap_pct": _estimate_footprint_overlap(mat, img_w, img_h, dem_w, dem_h),
            "control_points": cleaned_pts,
            "affine_matrix": mat,
            "inverse_matrix": inv_mat,
            "notes": "2-point similarity transform applied (rotation + uniform scale + translation). Add a 3rd+ non-collinear point for full affine verification.",
        }

    # 3+ control points -> full least-squares affine transform [col, row] = M * [x, y, 1]
    design = np.column_stack([src[:, 0], src[:, 1], np.ones(len(src), dtype=np.float64)])
    rank = int(np.linalg.matrix_rank(design))
    if rank < 3:
        raise ValueError("Control points are collinear; pick 3+ non-collinear landmarks spanning the terrain.")

    coef_x, _, _, _ = np.linalg.lstsq(design, dst[:, 0], rcond=None)
    coef_y, _, _, _ = np.linalg.lstsq(design, dst[:, 1], rcond=None)

    mat = [
        [float(coef_x[0]), float(coef_x[1]), float(coef_x[2])],
        [float(coef_y[0]), float(coef_y[1]), float(coef_y[2])],
        [0.0, 0.0, 1.0],
    ]
    det = mat[0][0] * mat[1][1] - mat[0][1] * mat[1][0]
    if abs(det) < 1e-9:
        raise ValueError("Control points produce a singular/degenerate spatial mapping.")

    pred_x = design @ coef_x
    pred_y = design @ coef_y
    errs = np.sqrt((pred_x - dst[:, 0]) ** 2 + (pred_y - dst[:, 1]) ** 2)
    rms = round(float(np.sqrt(np.mean(errs ** 2))), 3)

    overlap_pct = _estimate_footprint_overlap(mat, img_w, img_h, dem_w, dem_h)
    inv_mat = _matrix_3x3_inv(mat)

    strict_thresh = max(2.5, 0.035 * float(min(dem_w, dem_h)))
    partial_thresh = max(6.0, 0.09 * float(min(dem_w, dem_h)))
    if det < 0:
        status = REGISTRATION_MISMATCHED
        notes = "Control points indicate mirrored/inverted axis orientation against DEM."
    elif overlap_pct < 5.0 or rms > partial_thresh:
        status = REGISTRATION_MISMATCHED
        notes = f"High control-point residual ({rms} DEM px) or negligible DEM overlap ({overlap_pct}%)."
    elif rms <= strict_thresh and overlap_pct >= 50.0:
        status = REGISTRATION_VERIFIED
        notes = f"Operator {len(cleaned_pts)}-point affine GCP registration verified (RMS={rms} DEM px, footprint overlap={overlap_pct}%)."
    else:
        status = REGISTRATION_PARTIAL
        notes = f"Operator {len(cleaned_pts)}-point affine GCP registration partially matched (RMS={rms} DEM px, footprint overlap={overlap_pct}%)."

    return {
        "registration_status": status,
        "method": "operator_gcp_affine",
        "rms_error_px": rms,
        "overlap_pct": overlap_pct,
        "control_points": cleaned_pts,
        "affine_matrix": mat,
        "inverse_matrix": inv_mat,
        "notes": notes,
    }


def build_extent_confirmation_registration(
    img_w: int,
    img_h: int,
    dem_w: int,
    dem_h: int,
    sub_bounds_norm: Optional[list[float]] = None,
    notes: str = "",
) -> dict[str, Any]:
    """
    Build an operator-confirmed extent mapping (e.g., whole DEM or specified normalized DEM sub-window [u0, v0, u1, v1]).
    Classified honestly as PARTIALLY MATCHED because it lacks multi-point GCP residual verification or embedded CRS.
    """
    u0, v0, u1, v1 = sub_bounds_norm if (sub_bounds_norm and len(sub_bounds_norm) == 4) else [0.0, 0.0, 1.0, 1.0]
    u0, u1 = max(0.0, min(1.0, float(u0))), max(0.0, min(1.0, float(u1)))
    v0, v1 = max(0.0, min(1.0, float(v0))), max(0.0, min(1.0, float(v1)))
    if u1 <= u0 + 0.02 or v1 <= v0 + 0.02:
        raise ValueError("Invalid DEM extent bounds for registration.")

    sx = ((u1 - u0) * float(dem_w - 1)) / float(max(1, img_w - 1))
    sy = ((v1 - v0) * float(dem_h - 1)) / float(max(1, img_h - 1))
    tx = u0 * float(dem_w - 1)
    ty = v0 * float(dem_h - 1)

    mat = [[sx, 0.0, tx], [0.0, sy, ty], [0.0, 0.0, 1.0]]
    inv_mat = _matrix_3x3_inv(mat)
    overlap_pct = _estimate_footprint_overlap(mat, img_w, img_h, dem_w, dem_h)

    return {
        "registration_status": REGISTRATION_PARTIAL,
        "method": "operator_extent_confirmation",
        "rms_error_px": None,
        "overlap_pct": overlap_pct,
        "control_points": [],
        "affine_matrix": mat,
        "inverse_matrix": inv_mat,
        "notes": notes.strip()
        or "Operator confirmed Mission Control image covers aligned DEM extent (no native image CRS tags; verify landmarks visually).",
    }


def _estimate_footprint_overlap(mat_3x3: list[list[float]], img_w: int, img_h: int, dem_w: int, dem_h: int) -> float:
    corners = [
        apply_affine_point(mat_3x3, 0.0, 0.0),
        apply_affine_point(mat_3x3, float(img_w - 1), 0.0),
        apply_affine_point(mat_3x3, float(img_w - 1), float(img_h - 1)),
        apply_affine_point(mat_3x3, 0.0, float(img_h - 1)),
    ]
    xs = [p[0] for p in corners]
    ys = [p[1] for p in corners]
    ix0 = max(0.0, min(xs))
    iy0 = max(0.0, min(ys))
    ix1 = min(float(dem_w - 1), max(xs))
    iy1 = min(float(dem_h - 1), max(ys))
    if ix1 <= ix0 or iy1 <= iy0:
        return 0.0
    inter_area = (ix1 - ix0) * (iy1 - iy0)
    dem_area = max(1.0, float((dem_w - 1) * (dem_h - 1)))
    return round(min(100.0, (inter_area / dem_area) * 100.0), 2)


def verify_geospatial_alignment(
    img_geo: dict[str, Any],
    dem_geo: dict[str, Any],
    img_w: int,
    img_h: int,
    dem_w: int,
    dem_h: int,
) -> dict[str, Any]:
    """Verify CRS compatibility & geographic bounding-box intersection when both image & DEM are georeferenced."""
    dem_bounds = dem_geo.get("bounds")
    img_bounds = img_geo.get("bounds")
    if not dem_bounds or not img_bounds:
        return {
            "registration_status": REGISTRATION_UNREGISTERED,
            "method": "geospatial_missing_bounds",
            "rms_error_px": None,
            "overlap_pct": None,
            "affine_matrix": None,
            "inverse_matrix": None,
            "notes": "GeoTIFF lacks complete spatial bounds/geotransform for automated matching.",
        }

    dem_crs = dem_geo.get("crs")
    img_crs = img_geo.get("crs")
    left_i, bottom_i, right_i, top_i = (
        float(img_bounds["left"]),
        float(img_bounds["bottom"]),
        float(img_bounds["right"]),
        float(img_bounds["top"]),
    )

    if img_crs and dem_crs and str(img_crs) != str(dem_crs):
        try:
            from rasterio.warp import transform_bounds

            left_i, bottom_i, right_i, top_i = transform_bounds(
                str(img_crs),
                str(dem_crs),
                left_i,
                bottom_i,
                right_i,
                top_i,
            )
        except Exception as exc:
            return {
                "registration_status": REGISTRATION_MISMATCHED,
                "method": "crs_transform_failed",
                "rms_error_px": None,
                "overlap_pct": 0.0,
                "affine_matrix": None,
                "inverse_matrix": None,
                "notes": f"Incompatible image CRS ({img_crs}) vs DEM CRS ({dem_crs}): {exc}",
            }
    elif (img_crs and not dem_crs) or (dem_crs and not img_crs):
        return {
            "registration_status": REGISTRATION_MISMATCHED,
            "method": "crs_incomplete",
            "rms_error_px": None,
            "overlap_pct": 0.0,
            "affine_matrix": None,
            "inverse_matrix": None,
            "notes": f"CRS mismatch: image CRS={img_crs or 'None'}, DEM CRS={dem_crs or 'None'}.",
        }

    d_left, d_bottom, d_right, d_top = (
        float(dem_bounds["left"]),
        float(dem_bounds["bottom"]),
        float(dem_bounds["right"]),
        float(dem_bounds["top"]),
    )
    inter_l = max(left_i, d_left)
    inter_b = max(bottom_i, d_bottom)
    inter_r = min(right_i, d_right)
    inter_t = min(top_i, d_top)
    if inter_r <= inter_l or inter_t <= inter_b:
        return {
            "registration_status": REGISTRATION_MISMATCHED,
            "method": "geospatial_disjoint_bounds",
            "rms_error_px": None,
            "overlap_pct": 0.0,
            "affine_matrix": None,
            "inverse_matrix": None,
            "notes": "Image and DEM cover disjoint geographic extents (0% overlap).",
        }

    inter_area = (inter_r - inter_l) * (inter_t - inter_b)
    dem_area = max(1e-9, (d_right - d_left) * (d_top - d_bottom))
    overlap_pct = round(min(100.0, (inter_area / dem_area) * 100.0), 2)
    if overlap_pct < 5.0:
        return {
            "registration_status": REGISTRATION_MISMATCHED,
            "method": "geospatial_negligible_overlap",
            "rms_error_px": None,
            "overlap_pct": overlap_pct,
            "affine_matrix": None,
            "inverse_matrix": None,
            "notes": f"Geographic overlap is only {overlap_pct}% — image and DEM do not represent the same region.",
        }

    # Affine mapping: image px (ix, iy) -> geo (X, Y) -> DEM px (col, row)
    span_ix = max(1, img_w - 1)
    span_iy = max(1, img_h - 1)
    span_dx = max(1e-9, d_right - d_left)
    span_dy = max(1e-9, d_top - d_bottom)

    geo_sx = (right_i - left_i) / float(span_ix)
    geo_sy = (top_i - bottom_i) / float(span_iy)

    # col = (left_i + ix * geo_sx - d_left) / span_dx * (dem_w - 1)
    # row = (d_top - (top_i - iy * geo_sy)) / span_dy * (dem_h - 1)
    sx = (geo_sx / span_dx) * float(max(1, dem_w - 1))
    tx = ((left_i - d_left) / span_dx) * float(max(1, dem_w - 1))
    sy = (geo_sy / span_dy) * float(max(1, dem_h - 1))
    ty = ((d_top - top_i) / span_dy) * float(max(1, dem_h - 1))

    mat = [[sx, 0.0, tx], [0.0, sy, ty], [0.0, 0.0, 1.0]]
    inv_mat = _matrix_3x3_inv(mat)
    status = REGISTRATION_VERIFIED if overlap_pct >= 80.0 else REGISTRATION_PARTIAL
    return {
        "registration_status": status,
        "method": "geotiff_crs_bounds",
        "rms_error_px": 0.0,
        "overlap_pct": overlap_pct,
        "affine_matrix": mat,
        "inverse_matrix": inv_mat,
        "notes": (
            f"GeoTIFF CRS & bounds aligned ({dem_crs or 'Local geotransform'}, overlap={overlap_pct}%)."
        ),
    }
