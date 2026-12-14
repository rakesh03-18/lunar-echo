"""Dataset preparation, CVAT annotation import, splitting, and validation for Lunar YOLO."""
from __future__ import annotations

import json
import random
import shutil
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import cv2
import yaml

from ..config import DATA_DIR

CLASS_NAMES = ["Crater", "Boulder", "Rock", "Surface Hazard"]
CLASS_TO_ID = {name.lower(): idx for idx, name in enumerate(CLASS_NAMES)}
CLASS_ALIASES = {
    "crater": 0,
    "craters": 0,
    "boulder": 1,
    "boulders": 1,
    "rock": 2,
    "rocks": 2,
    "surface hazard": 3,
    "surface_hazard": 3,
    "hazard": 3,
    "steep_slope": 3,
}

DEFAULT_DATASET_DIR = DATA_DIR / "datasets" / "lunar_yolo"
SUPPORTED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp"}

AUTHENTIC_LUNAR_SOURCES = [
    {
        "name": "NASA LROC PDS Archive",
        "url": "https://pds.lroc.im-ldi.com/data",
        "use": "High-resolution LROC NAC optical imagery (0.5–2 m/px) for human crater/boulder annotation and YOLO training.",
    },
    {
        "name": "NASA LOLA Elevation Data",
        "url": "https://imbrium.mit.edu/",
        "use": "Lunar Orbiter Laser Altimeter DEM/GDR grids for slope, elevation, and topographic depression ground truth.",
    },
    {
        "name": "ISRO PRADAN (ISS-DC)",
        "url": "https://pradan.issdc.gov.in/",
        "use": "Chandrayaan-2 OHRC & TMC-2 high-resolution optical and DEM products for multi-illumination lunar training.",
    },
]


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def init_dataset_workspace(dataset_dir: Path = DEFAULT_DATASET_DIR) -> dict[str, Any]:
    """Create standardized directory structure, manifest, data.yaml, and annotation instructions."""
    dirs = [
        dataset_dir / "raw_images",
        dataset_dir / "dem",
        dataset_dir / "cvat_exports",
        dataset_dir / "gemini_preannotations_unverified",
        dataset_dir / "annotations_human_verified" / "images",
        dataset_dir / "annotations_human_verified" / "labels",
        dataset_dir / "splits" / "train" / "images",
        dataset_dir / "splits" / "train" / "labels",
        dataset_dir / "splits" / "val" / "images",
        dataset_dir / "splits" / "val" / "labels",
        dataset_dir / "splits" / "test" / "images",
        dataset_dir / "splits" / "test" / "labels",
    ]
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)

    manifest_path = dataset_dir / "manifest.json"
    if not manifest_path.exists():
        manifest_path.write_text(
            json.dumps(
                {
                    "created_at": _utc_now(),
                    "classes": {str(i): name for i, name in enumerate(CLASS_NAMES)},
                    "sources": AUTHENTIC_LUNAR_SOURCES,
                    "records": {},
                },
                indent=2,
            ),
            encoding="utf-8",
        )

    data_yaml_path = dataset_dir / "data.yaml"
    yaml_content = {
        "path": str(dataset_dir.resolve()),
        "train": "splits/train/images",
        "val": "splits/val/images",
        "test": "splits/test/images",
        "nc": len(CLASS_NAMES),
        "names": {i: name for i, name in enumerate(CLASS_NAMES)},
    }
    data_yaml_path.write_text(yaml.safe_dump(yaml_content, sort_keys=False), encoding="utf-8")

    readme_path = dataset_dir / "README_ANNOTATION.md"
    if not readme_path.exists():
        readme_path.write_text(
            "# LUNAR ECHO YOLO Dataset & Human Verification Workflow\n\n"
            "1. Download authentic lunar images from:\n"
            "   - NASA LROC PDS: https://pds.lroc.im-ldi.com/data\n"
            "   - NASA LOLA DEM: https://imbrium.mit.edu/\n"
            "   - ISRO PRADAN (Chandrayaan-2 OHRC/TMC-2): https://pradan.issdc.gov.in/\n"
            "2. Annotate Crater, Boulder, Rock, and Surface Hazard boxes in CVAT (https://www.cvat.ai) "
            "or LabelImg.\n"
            "   - Optional Gemini preliminary proposals saved in `gemini_preannotations_unverified/` "
            "MUST be reviewed and corrected by a human before importing.\n"
            "3. Export verified annotations as CVAT XML 1.1 or YOLO 1.1 (`images/` + `labels/*.txt`).\n"
            "4. Run dataset preparation & validation before training `backend/data/models/lunar_hazards_yolo.pt`.\n",
            encoding="utf-8",
        )

    return {
        "dataset_dir": str(dataset_dir),
        "data_yaml": str(data_yaml_path),
        "manifest": str(manifest_path),
        "classes": CLASS_NAMES,
    }


def _load_manifest(dataset_dir: Path) -> dict[str, Any]:
    init_dataset_workspace(dataset_dir)
    manifest_path = dataset_dir / "manifest.json"
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def _save_manifest(dataset_dir: Path, manifest: dict[str, Any]) -> None:
    (dataset_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def ingest_human_verified_sample(
    image_path: Path,
    yolo_label_lines: list[str],
    human_verified: bool,
    reviewer: str,
    source_archive: str = "NASA LROC / ISRO PRADAN",
    dataset_dir: Path = DEFAULT_DATASET_DIR,
) -> dict[str, Any]:
    """
    Register one lunar image and its YOLO label file into annotations_human_verified/.
    Refuses ingestion if human_verified is False so model guesses never pollute supervised labels.
    """
    if not human_verified:
        raise ValueError(
            "Supervised YOLO dataset requires human_verified=True. "
            "Unverified Gemini/heuristic annotations belong in gemini_preannotations_unverified/ only."
        )
    if not image_path.exists() or image_path.suffix.lower() not in SUPPORTED_IMAGE_EXTS:
        raise ValueError(f"Invalid lunar image path: {image_path}")

    img = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError(f"Unreadable image file: {image_path}")

    init_dataset_workspace(dataset_dir)
    dest_img_dir = dataset_dir / "annotations_human_verified" / "images"
    dest_lbl_dir = dataset_dir / "annotations_human_verified" / "labels"

    stem = image_path.stem
    dest_img = dest_img_dir / image_path.name
    dest_lbl = dest_lbl_dir / f"{stem}.txt"

    if image_path.resolve() != dest_img.resolve():
        shutil.copy2(image_path, dest_img)

    cleaned_lines: list[str] = []
    for line in yolo_label_lines:
        parts = line.strip().split()
        if not parts:
            continue
        if len(parts) != 5:
            raise ValueError(f"Invalid YOLO annotation line (expected 5 columns): '{line}'")
        cls_id = int(parts[0])
        cx, cy, bw, bh = [float(v) for v in parts[1:]]
        if cls_id < 0 or cls_id >= len(CLASS_NAMES):
            raise ValueError(f"Class ID {cls_id} out of range 0..{len(CLASS_NAMES) - 1}")
        if not (0.0 <= cx <= 1.0 and 0.0 <= cy <= 1.0 and 0.0 < bw <= 1.0 and 0.0 < bh <= 1.0):
            raise ValueError(f"Normalized bbox values out of [0,1] bounds: '{line}'")
        cleaned_lines.append(f"{cls_id} {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f}")

    dest_lbl.write_text("\n".join(cleaned_lines) + ("\n" if cleaned_lines else ""), encoding="utf-8")

    manifest = _load_manifest(dataset_dir)
    manifest["records"][dest_img.name] = {
        "image": dest_img.name,
        "label": dest_lbl.name,
        "box_count": len(cleaned_lines),
        "human_verified": True,
        "reviewer": reviewer,
        "source_archive": source_archive,
        "width": int(img.shape[1]),
        "height": int(img.shape[0]),
        "ingested_at": _utc_now(),
    }
    _save_manifest(dataset_dir, manifest)
    return manifest["records"][dest_img.name]


def import_cvat_xml_annotations(
    cvat_xml_path: Path,
    images_dir: Path,
    reviewer: str,
    human_verified: bool = True,
    source_archive: str = "CVAT Annotated LROC/PRADAN",
    dataset_dir: Path = DEFAULT_DATASET_DIR,
) -> dict[str, Any]:
    """Convert CVAT for Images XML 1.1 bounding boxes into verified YOLO annotations."""
    if not human_verified:
        raise ValueError("Refusing to import unverified CVAT annotations into supervised training set.")
    tree = ET.parse(str(cvat_xml_path))
    root = tree.getroot()
    imported: list[dict[str, Any]] = []

    for img_el in root.findall(".//image"):
        img_name = img_el.attrib.get("name", "")
        width = float(img_el.attrib.get("width", 0))
        height = float(img_el.attrib.get("height", 0))
        src_img = images_dir / Path(img_name).name
        if not src_img.exists() or width <= 0 or height <= 0:
            continue

        yolo_lines: list[str] = []
        for box_el in img_el.findall("box"):
            raw_lbl = box_el.attrib.get("label", "").strip().lower()
            cls_id = CLASS_ALIASES.get(raw_lbl)
            if cls_id is None:
                continue
            xtl = max(0.0, float(box_el.attrib["xtl"]))
            ytl = max(0.0, float(box_el.attrib["ytl"]))
            xbr = min(width, float(box_el.attrib["xbr"]))
            ybr = min(height, float(box_el.attrib["ybr"]))
            bw = (xbr - xtl) / width
            bh = (ybr - ytl) / height
            if bw <= 0.001 or bh <= 0.001:
                continue
            cx = ((xtl + xbr) / 2.0) / width
            cy = ((ytl + ybr) / 2.0) / height
            yolo_lines.append(f"{cls_id} {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f}")

        if yolo_lines:
            rec = ingest_human_verified_sample(
                image_path=src_img,
                yolo_label_lines=yolo_lines,
                human_verified=True,
                reviewer=reviewer,
                source_archive=source_archive,
                dataset_dir=dataset_dir,
            )
            imported.append(rec)

    return {"imported_images": len(imported), "records": imported}


def save_unverified_gemini_preannotation(
    image_name: str,
    gemini_hazards: list[dict[str, Any]],
    dataset_dir: Path = DEFAULT_DATASET_DIR,
) -> Path:
    """
    Save Gemini qualitative hazard notes as an UNVERIFIED helper file for CVAT human annotators.
    Never written into annotations_human_verified/ or splits/.
    """
    init_dataset_workspace(dataset_dir)
    out = dataset_dir / "gemini_preannotations_unverified" / f"{Path(image_name).stem}_gemini_proposal.json"
    out.write_text(
        json.dumps(
            {
                "status": "PRELIMINARY_UNVERIFIED_REQUIRES_HUMAN_REVIEW",
                "warning": "Do NOT pass directly to YOLO training. Human must draw/verify exact bboxes in CVAT.",
                "image_name": image_name,
                "created_at": _utc_now(),
                "gemini_hazards": gemini_hazards,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return out


def build_train_val_test_splits(
    dataset_dir: Path = DEFAULT_DATASET_DIR,
    train_ratio: float = 0.7,
    val_ratio: float = 0.2,
    test_ratio: float = 0.1,
    seed: int = 42,
) -> dict[str, Any]:
    """Create reproducible train/val/test splits from human-verified images and labels."""
    if abs((train_ratio + val_ratio + test_ratio) - 1.0) > 1e-4:
        raise ValueError("train_ratio + val_ratio + test_ratio must sum to 1.0")

    manifest = _load_manifest(dataset_dir)
    verified_img_dir = dataset_dir / "annotations_human_verified" / "images"
    verified_lbl_dir = dataset_dir / "annotations_human_verified" / "labels"

    items: list[tuple[Path, Path]] = []
    for img_path in sorted(verified_img_dir.iterdir()):
        if not img_path.is_file() or img_path.suffix.lower() not in SUPPORTED_IMAGE_EXTS:
            continue
        rec = manifest.get("records", {}).get(img_path.name)
        if not rec or not rec.get("human_verified"):
            continue
        lbl_path = verified_lbl_dir / f"{img_path.stem}.txt"
        if lbl_path.exists():
            items.append((img_path, lbl_path))

    if len(items) < 3:
        raise ValueError(
            f"Need at least 3 human-verified annotated lunar images to create train/val/test splits (found {len(items)})."
        )

    rng = random.Random(seed)
    rng.shuffle(items)

    n = len(items)
    n_train = max(1, int(round(n * train_ratio)))
    n_val = max(1, int(round(n * val_ratio))) if n >= 2 else 0
    if n_train + n_val >= n and n >= 3:
        n_train = max(1, n - 2)
        n_val = 1
    n_test = max(0, n - n_train - n_val)

    split_map = {
        "train": items[:n_train],
        "val": items[n_train : n_train + n_val],
        "test": items[n_train + n_val :],
    }

    for split_name, pairs in split_map.items():
        s_img_dir = dataset_dir / "splits" / split_name / "images"
        s_lbl_dir = dataset_dir / "splits" / split_name / "labels"
        for existing in list(s_img_dir.glob("*")) + list(s_lbl_dir.glob("*")):
            if existing.is_file():
                existing.unlink()
        for src_img, src_lbl in pairs:
            shutil.copy2(src_img, s_img_dir / src_img.name)
            shutil.copy2(src_lbl, s_lbl_dir / src_lbl.name)

    return {
        "total_verified_images": n,
        "train_count": len(split_map["train"]),
        "val_count": len(split_map["val"]),
        "test_count": len(split_map["test"]),
        "seed": seed,
    }


def validate_lunar_dataset(dataset_dir: Path = DEFAULT_DATASET_DIR) -> dict[str, Any]:
    """Strictly validate dataset existence, splits, YOLO bounding boxes, and human verification."""
    if not (dataset_dir / "manifest.json").exists():
        return {
            "valid": False,
            "dataset_ready": False,
            "total_images": 0,
            "verified_images": 0,
            "split_counts": {"train": 0, "val": 0, "test": 0},
            "class_distribution": {name: 0 for name in CLASS_NAMES},
            "errors": ["Dataset workspace not initialized or no human-verified annotations imported yet."],
            "sources": AUTHENTIC_LUNAR_SOURCES,
        }

    manifest = _load_manifest(dataset_dir)
    records = manifest.get("records", {})
    errors: list[str] = []
    class_counts: Counter[str] = Counter()
    split_counts: dict[str, int] = {"train": 0, "val": 0, "test": 0}
    seen_stems: dict[str, str] = {}

    for split_name in ("train", "val", "test"):
        img_dir = dataset_dir / "splits" / split_name / "images"
        lbl_dir = dataset_dir / "splits" / split_name / "labels"
        if not img_dir.exists() or not lbl_dir.exists():
            errors.append(f"Missing split directories for '{split_name}'.")
            continue

        imgs = [p for p in sorted(img_dir.iterdir()) if p.is_file() and p.suffix.lower() in SUPPORTED_IMAGE_EXTS]
        split_counts[split_name] = len(imgs)

        for img_path in imgs:
            if img_path.name in seen_stems:
                errors.append(f"Data leakage: '{img_path.name}' appears in both {seen_stems[img_path.name]} and {split_name}.")
            seen_stems[img_path.name] = split_name

            rec = records.get(img_path.name)
            if not rec or not rec.get("human_verified"):
                errors.append(f"Image '{img_path.name}' lacks human_verified=True record in manifest.json.")

            lbl_path = lbl_dir / f"{img_path.stem}.txt"
            if not lbl_path.exists():
                errors.append(f"Missing label file for {split_name}/{img_path.name}.")
                continue

            for idx, line in enumerate(lbl_path.read_text(encoding="utf-8").splitlines(), start=1):
                parts = line.strip().split()
                if not parts:
                    continue
                if len(parts) != 5:
                    errors.append(f"{lbl_path.name}:{idx} invalid column count.")
                    continue
                try:
                    cls_id = int(parts[0])
                    cx, cy, bw, bh = [float(v) for v in parts[1:]]
                    if cls_id < 0 or cls_id >= len(CLASS_NAMES):
                        errors.append(f"{lbl_path.name}:{idx} invalid class ID {cls_id}.")
                    elif not (0.0 <= cx <= 1.0 and 0.0 <= cy <= 1.0 and 0.0 < bw <= 1.0 and 0.0 < bh <= 1.0):
                        errors.append(f"{lbl_path.name}:{idx} normalized bbox out of bounds.")
                    else:
                        class_counts[CLASS_NAMES[cls_id]] += 1
                except ValueError:
                    errors.append(f"{lbl_path.name}:{idx} non-numeric coordinate.")

    if split_counts["train"] == 0 or split_counts["val"] == 0:
        errors.append(
            f"Training requires non-empty train and val splits (found train={split_counts['train']}, val={split_counts['val']})."
        )

    verified_count = sum(1 for r in records.values() if r.get("human_verified"))
    total_boxes = sum(class_counts.values())
    if total_boxes == 0:
        errors.append("Dataset contains zero verified object bounding boxes.")

    valid = len(errors) == 0
    return {
        "valid": valid,
        "dataset_ready": valid,
        "dataset_dir": str(dataset_dir),
        "data_yaml": str(dataset_dir / "data.yaml"),
        "verified_images": verified_count,
        "total_images": sum(split_counts.values()),
        "total_boxes": total_boxes,
        "split_counts": split_counts,
        "class_distribution": {name: int(class_counts.get(name, 0)) for name in CLASS_NAMES},
        "errors": errors,
        "sources": AUTHENTIC_LUNAR_SOURCES,
    }


def get_training_pipeline_status(dataset_dir: Path = DEFAULT_DATASET_DIR) -> dict[str, Any]:
    """Non-mutating status summary for GET /api/a1/status."""
    if not (dataset_dir / "manifest.json").exists():
        return {
            "dataset_initialized": False,
            "dataset_ready": False,
            "verified_images": 0,
            "split_counts": {"train": 0, "val": 0, "test": 0},
            "class_distribution": {name: 0 for name in CLASS_NAMES},
            "sources": AUTHENTIC_LUNAR_SOURCES,
            "cli_entrypoint": "python -m app.training.lunar_yolo_trainer --help",
            "note": "No labelled lunar dataset imported yet. Use NASA LROC, LOLA, and ISRO PRADAN with CVAT human verification.",
        }
    val = validate_lunar_dataset(dataset_dir)
    val["dataset_initialized"] = True
    val["cli_entrypoint"] = "python -m app.training.lunar_yolo_trainer"
    return val
