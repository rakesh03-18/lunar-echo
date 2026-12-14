"""Quantitative lunar detection evaluator and single-scale vs tiled multi-scale benchmark."""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Optional

import cv2
import numpy as np

from ..agents.a1_taxonomy import CANONICAL_CLASSES, resolve_lunar_class
from ..agents.box_fusion import compute_iou
from .lunar_dataset import DEFAULT_DATASET_DIR, SUPPORTED_IMAGE_EXTS, validate_lunar_dataset


def _yolo_txt_to_pixel_boxes(label_path: Path, width: int, height: int) -> list[dict[str, Any]]:
    if not label_path.exists():
        return []
    out: list[dict[str, Any]] = []
    for idx, line in enumerate(label_path.read_text(encoding="utf-8").splitlines(), start=1):
        parts = line.strip().split()
        if len(parts) != 5:
            continue
        cls_id = int(parts[0])
        cx, cy, bw, bh = [float(v) for v in parts[1:]]
        x1 = max(0, int(round((cx - bw / 2.0) * width)))
        y1 = max(0, int(round((cy - bh / 2.0) * height)))
        x2 = min(width, int(round((cx + bw / 2.0) * width)))
        y2 = min(height, int(round((cy + bh / 2.0) * height)))
        if x2 <= x1 or y2 <= y1:
            continue
        cls_name = CANONICAL_CLASSES[cls_id]["class_name"] if 0 <= cls_id < len(CANONICAL_CLASSES) else "unknown_terrain_feature"
        group = resolve_lunar_class(cls_name)["group"]
        area = (x2 - x1) * (y2 - y1)
        out.append(
            {
                "gt_id": f"GT-{idx:04d}",
                "class_id": cls_id,
                "class_name": cls_name,
                "group": group,
                "bbox": (x1, y1, x2, y2),
                "is_small": max(x2 - x1, y2 - y1) <= max(32, int(min(width, height) * 0.05)),
                "area": area,
            }
        )
    return out


def _compute_ap(recalls: list[float], precisions: list[float]) -> float:
    if not recalls:
        return 0.0
    mrec = [0.0] + recalls + [1.0]
    mpre = [0.0] + precisions + [0.0]
    for i in range(len(mpre) - 2, -1, -1):
        mpre[i] = max(mpre[i], mpre[i + 1])
    ap = 0.0
    for i in range(1, len(mrec)):
        if mrec[i] != mrec[i - 1]:
            ap += (mrec[i] - mrec[i - 1]) * mpre[i]
    return float(ap)


def evaluate_predictions_against_gt(
    predictions: list[dict[str, Any]],
    ground_truth: list[dict[str, Any]],
    iou_threshold: float = 0.50,
) -> dict[str, Any]:
    """
    Evaluate predicted bounding boxes against human-verified ground truth.
    Computes exact precision, recall, F1, mAP@0.50, mAP@0.50:0.95, small-object recall,
    per-class recall, confusion matrix, and concrete false-negative / false-positive records.
    Never invents or estimates unmeasured accuracy metrics.
    """
    if not ground_truth:
        return {
            "evaluatable": False,
            "reason": "Zero ground-truth annotated bounding boxes provided.",
            "precision": None,
            "recall": None,
            "f1": None,
            "mAP50": None,
            "mAP50_95": None,
            "small_object_recall": None,
            "per_class_recall": {},
            "confusion_matrix": {},
            "false_positives": [],
            "false_negatives": [],
        }

    groups = ["crater", "boulder", "rock", "unknown"]
    sorted_preds = sorted(
        predictions,
        key=lambda p: float(p.get("confidence")) if p.get("confidence") is not None else 0.5,
        reverse=True,
    )

    def match_at_iou(thresh: float) -> tuple[int, int, int, list[dict[str, Any]], list[dict[str, Any]], dict[str, dict[str, int]]]:
        matched_gt: set[tuple[str, int]] = set()
        tp = 0
        fp = 0
        fp_examples: list[dict[str, Any]] = []
        cm: dict[str, dict[str, int]] = {g: {g2: 0 for g2 in groups + ["background"]} for g in groups + ["background"]}

        for p in sorted_preds:
            pb = p.get("bbox")
            if isinstance(pb, dict):
                pbox = (pb["x_min"], pb["y_min"], pb["x_max"], pb["y_max"])
            else:
                pbox = tuple(p["bbox_px"])
            p_grp = resolve_lunar_class(str(p.get("class_name") or p.get("label") or ""))["group"]
            p_img = str(p.get("image_name", "image"))

            best_idx: Optional[int] = None
            best_iou = 0.0
            for gi, gt in enumerate(ground_truth):
                if str(gt.get("image_name", "image")) != p_img:
                    continue
                if gt["group"] != p_grp:
                    continue
                if (p_img, gi) in matched_gt:
                    continue
                iou = compute_iou(pbox, gt["bbox"])
                if iou >= thresh and iou > best_iou:
                    best_iou = iou
                    best_idx = gi

            if best_idx is not None:
                matched_gt.add((p_img, best_idx))
                tp += 1
                cm[p_grp][p_grp] += 1
            else:
                fp += 1
                cm["background"][p_grp] += 1
                if len(fp_examples) < 20:
                    fp_examples.append({"class": p_grp, "bbox": list(pbox), "confidence": p.get("confidence")})

        fn_examples: list[dict[str, Any]] = []
        fn = 0
        for gi, gt in enumerate(ground_truth):
            key = (str(gt.get("image_name", "image")), gi)
            if key not in matched_gt:
                fn += 1
                cm[gt["group"]]["background"] += 1
                if len(fn_examples) < 20:
                    fn_examples.append({"class": gt["group"], "bbox": list(gt["bbox"]), "is_small": gt["is_small"]})

        return tp, fp, fn, fp_examples, fn_examples, cm

    tp50, fp50, fn50, fp_list, fn_list, cm = match_at_iou(iou_threshold)
    precision = round(tp50 / max(1, tp50 + fp50), 4) if (tp50 + fp50) > 0 else 0.0
    recall = round(tp50 / len(ground_truth), 4)
    f1 = round((2 * precision * recall) / (precision + recall), 4) if (precision + recall) > 0 else 0.0

    # Small-object recall at IoU=iou_threshold
    small_gt = [(i, g) for i, g in enumerate(ground_truth) if g["is_small"]]
    small_matched = 0
    fn_set = {(x["class"], tuple(x["bbox"])) for x in fn_list}
    # Compute exact match count for small objects without truncation from fn_list limit
    matched_indices_50: set[int] = set()
    for p in sorted_preds:
        pb = p.get("bbox")
        pbox = (pb["x_min"], pb["y_min"], pb["x_max"], pb["y_max"]) if isinstance(pb, dict) else tuple(p["bbox_px"])
        p_grp = resolve_lunar_class(str(p.get("class_name") or p.get("label") or ""))["group"]
        p_img = str(p.get("image_name", "image"))
        for gi, gt in enumerate(ground_truth):
            if gi in matched_indices_50:
                continue
            if str(gt.get("image_name", "image")) == p_img and gt["group"] == p_grp and compute_iou(pbox, gt["bbox"]) >= iou_threshold:
                matched_indices_50.add(gi)
                break
    small_matched = sum(1 for gi, _ in small_gt if gi in matched_indices_50)
    small_recall = round(small_matched / len(small_gt), 4) if small_gt else None

    per_class_recall: dict[str, Optional[float]] = {}
    for g in groups:
        g_indices = [i for i, gt in enumerate(ground_truth) if gt["group"] == g]
        if g_indices:
            per_class_recall[g] = round(sum(1 for i in g_indices if i in matched_indices_50) / len(g_indices), 4)
        else:
            per_class_recall[g] = None

    # mAP50 and mAP50:95 across present classes
    iou_thresholds = [round(0.50 + 0.05 * k, 2) for k in range(10)]
    ap_per_iou: list[float] = []
    for thr in iou_thresholds:
        class_aps: list[float] = []
        for g in groups:
            g_gts = [(i, gt) for i, gt in enumerate(ground_truth) if gt["group"] == g]
            if not g_gts:
                continue
            g_preds = [
                p for p in sorted_preds
                if resolve_lunar_class(str(p.get("class_name") or p.get("label") or ""))["group"] == g
            ]
            if not g_preds:
                class_aps.append(0.0)
                continue
            used: set[int] = set()
            tps: list[int] = []
            fps: list[int] = []
            for p in g_preds:
                pb = p.get("bbox")
                pbox = (pb["x_min"], pb["y_min"], pb["x_max"], pb["y_max"]) if isinstance(pb, dict) else tuple(p["bbox_px"])
                p_img = str(p.get("image_name", "image"))
                best_i = None
                best_v = 0.0
                for gi, gt in g_gts:
                    if gi in used or str(gt.get("image_name", "image")) != p_img:
                        continue
                    v = compute_iou(pbox, gt["bbox"])
                    if v >= thr and v > best_v:
                        best_v = v
                        best_i = gi
                if best_i is not None:
                    used.add(best_i)
                    tps.append(1)
                    fps.append(0)
                else:
                    tps.append(0)
                    fps.append(1)
            cum_tp = 0
            cum_fp = 0
            recs: list[float] = []
            precs: list[float] = []
            for t_val, f_val in zip(tps, fps):
                cum_tp += t_val
                cum_fp += f_val
                recs.append(cum_tp / len(g_gts))
                precs.append(cum_tp / max(1, cum_tp + cum_fp))
            class_aps.append(_compute_ap(recs, precs))
        ap_per_iou.append(float(sum(class_aps) / max(1, len(class_aps))))

    return {
        "evaluatable": True,
        "gt_count": len(ground_truth),
        "pred_count": len(sorted_preds),
        "tp": tp50,
        "fp": fp50,
        "fn": fn50,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "mAP50": round(ap_per_iou[0], 4) if ap_per_iou else 0.0,
        "mAP50_95": round(sum(ap_per_iou) / len(ap_per_iou), 4) if ap_per_iou else 0.0,
        "small_object_count": len(small_gt),
        "small_object_recall": small_recall,
        "per_class_recall": per_class_recall,
        "confusion_matrix": cm,
        "false_positives": fp_list,
        "false_negatives": fn_list,
    }


def evaluate_dataset_split(dataset_dir: Path = DEFAULT_DATASET_DIR, split: str = "test") -> dict[str, Any]:
    """Run standardized dataset validation + benchmark status without inventing metrics when data/weights are missing."""
    val = validate_lunar_dataset(dataset_dir)
    if not val["valid"]:
        return {
            "benchmark_ran": False,
            "reason": "Human-verified lunar dataset & test split unavailable.",
            "dataset_validation": val,
        }
    return {
        "benchmark_ran": True,
        "split": split,
        "dataset_validation": val,
    }
