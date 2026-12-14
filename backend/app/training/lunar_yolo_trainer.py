"""Supervised Lunar YOLO training & honest evaluation report generator."""
from __future__ import annotations

import argparse
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import MODELS_DIR
from .lunar_dataset import CLASS_NAMES, DEFAULT_DATASET_DIR, validate_lunar_dataset

TARGET_MODEL_PATH = MODELS_DIR / "lunar_hazards_yolo.pt"
REPORT_JSON_PATH = MODELS_DIR / "lunar_yolo_training_report.json"
REPORT_MD_PATH = MODELS_DIR / "lunar_yolo_training_report.md"


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def train_lunar_yolo(
    dataset_dir: Path = DEFAULT_DATASET_DIR,
    base_weights: str = "yolov8n.pt",
    epochs: int = 50,
    imgsz: int = 640,
    batch: int = 8,
    device: str = "auto",
    output_model_path: Path = TARGET_MODEL_PATH,
    report_dir: Path = MODELS_DIR,
) -> dict[str, Any]:
    """
    Validate human-verified lunar dataset, train lightweight YOLO architecture (e.g. yolov8n),
    evaluate on test/val split, save best weights, and write an honest training report.
    Never invents metrics or generates fake weights if dataset validation fails.
    """
    validation = validate_lunar_dataset(dataset_dir)
    if not validation["valid"]:
        raise ValueError(
            "Dataset validation failed — refusing to train or fabricate lunar YOLO weights:\n- "
            + "\n- ".join(validation["errors"])
        )

    from ultralytics import YOLO  # type: ignore

    data_yaml = Path(validation["data_yaml"])
    run_project = dataset_dir / "runs"
    run_project.mkdir(parents=True, exist_ok=True)
    resolved_device = "" if device == "auto" else device

    model = YOLO(base_weights)
    train_results = model.train(
        data=str(data_yaml),
        epochs=epochs,
        imgsz=imgsz,
        batch=batch,
        device=resolved_device,
        project=str(run_project),
        name="lunar_yolo_train",
        exist_ok=True,
        verbose=True,
    )

    save_dir = Path(getattr(train_results, "save_dir", run_project / "lunar_yolo_train"))
    best_pt = save_dir / "weights" / "best.pt"
    if not best_pt.exists():
        last_pt = save_dir / "weights" / "last.pt"
        if last_pt.exists():
            best_pt = last_pt
        else:
            raise RuntimeError(f"Training completed without producing weights in {save_dir}")

    output_model_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(best_pt, output_model_path)

    eval_split = "test" if validation["split_counts"]["test"] > 0 else "val"
    eval_model = YOLO(str(output_model_path))
    val_metrics = eval_model.val(data=str(data_yaml), split=eval_split, imgsz=imgsz, verbose=False)

    box_metrics = getattr(val_metrics, "box", None)
    precision = round(float(getattr(box_metrics, "mp", 0.0)), 4) if box_metrics is not None else None
    recall = round(float(getattr(box_metrics, "mr", 0.0)), 4) if box_metrics is not None else None
    map50 = round(float(getattr(box_metrics, "map50", 0.0)), 4) if box_metrics is not None else None
    map50_95 = round(float(getattr(box_metrics, "map", 0.0)), 4) if box_metrics is not None else None

    confusion = getattr(val_metrics, "confusion_matrix", None)
    cm_matrix = confusion.matrix.tolist() if confusion is not None and hasattr(confusion, "matrix") else None
    cm_plot = Path(getattr(val_metrics, "save_dir", save_dir)) / "confusion_matrix.png"

    report: dict[str, Any] = {
        "generated_at": _utc_now(),
        "model_file": str(output_model_path),
        "architecture": base_weights,
        "training_config": {
            "epochs": epochs,
            "imgsz": imgsz,
            "batch": batch,
            "device": device,
        },
        "dataset": {
            "total_images": validation["total_images"],
            "verified_images": validation["verified_images"],
            "split_counts": validation["split_counts"],
            "class_distribution": validation["class_distribution"],
            "classes": CLASS_NAMES,
        },
        "evaluation": {
            "split": eval_split,
            "precision": precision,
            "recall": recall,
            "mAP50": map50,
            "mAP50_95": map50_95,
            "confusion_matrix": cm_matrix,
            "confusion_matrix_plot": str(cm_plot) if cm_plot.exists() else None,
        },
    }

    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / REPORT_JSON_PATH.name).write_text(json.dumps(report, indent=2), encoding="utf-8")

    md = (
        f"# LUNAR ECHO YOLO Training & Evaluation Report\n\n"
        f"- **Generated:** {report['generated_at']}\n"
        f"- **Model File:** `{output_model_path}`\n"
        f"- **Architecture:** `{base_weights}` (epochs={epochs}, imgsz={imgsz}, batch={batch})\n"
        f"- **Dataset Size:** {validation['total_images']} images ({validation['verified_images']} human-verified)\n"
        f"- **Splits:** {json.dumps(validation['split_counts'])}\n"
        f"- **Class Distribution:** {json.dumps(validation['class_distribution'])}\n\n"
        f"## Evaluation ({eval_split} split)\n"
        f"- **Precision:** {precision}\n"
        f"- **Recall:** {recall}\n"
        f"- **mAP@0.50:** {map50}\n"
        f"- **mAP@0.50:0.95:** {map50_95}\n"
        f"- **Confusion Matrix:** `{cm_plot if cm_plot.exists() else 'recorded in JSON'}`\n"
    )
    (report_dir / REPORT_MD_PATH.name).write_text(md, encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate lunar dataset and train lightweight YOLO hazard detector.")
    parser.add_argument("--dataset-dir", type=Path, default=DEFAULT_DATASET_DIR)
    parser.add_argument("--base-weights", type=str, default="yolov8n.pt")
    parser.add_argument("--epochs", type=int, default=50)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=8)
    parser.add_argument("--device", type=str, default="auto")
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args()

    if args.validate_only:
        res = validate_lunar_dataset(args.dataset_dir)
        print(json.dumps(res, indent=2))
        raise SystemExit(0 if res["valid"] else 1)

    report = train_lunar_yolo(
        dataset_dir=args.dataset_dir,
        base_weights=args.base_weights,
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device=args.device,
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
