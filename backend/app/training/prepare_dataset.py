"""CLI helper to initialize, import CVAT labels, split, and validate the Lunar YOLO dataset."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .lunar_dataset import (
    DEFAULT_DATASET_DIR,
    build_train_val_test_splits,
    import_cvat_xml_annotations,
    init_dataset_workspace,
    validate_lunar_dataset,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare and validate Lunar YOLO dataset.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init")
    p_init.add_argument("--dataset-dir", type=Path, default=DEFAULT_DATASET_DIR)

    p_cvat = sub.add_parser("import-cvat")
    p_cvat.add_argument("--xml", type=Path, required=True)
    p_cvat.add_argument("--images-dir", type=Path, required=True)
    p_cvat.add_argument("--reviewer", type=str, required=True)
    p_cvat.add_argument("--source", type=str, default="NASA LROC / ISRO PRADAN (CVAT verified)")
    p_cvat.add_argument("--human-verified", action="store_true", required=True)
    p_cvat.add_argument("--dataset-dir", type=Path, default=DEFAULT_DATASET_DIR)

    p_split = sub.add_parser("split")
    p_split.add_argument("--dataset-dir", type=Path, default=DEFAULT_DATASET_DIR)
    p_split.add_argument("--train", type=float, default=0.7)
    p_split.add_argument("--val", type=float, default=0.2)
    p_split.add_argument("--test", type=float, default=0.1)

    p_val = sub.add_parser("validate")
    p_val.add_argument("--dataset-dir", type=Path, default=DEFAULT_DATASET_DIR)

    args = parser.parse_args()
    if args.cmd == "init":
        out = init_dataset_workspace(args.dataset_dir)
    elif args.cmd == "import-cvat":
        out = import_cvat_xml_annotations(
            cvat_xml_path=args.xml,
            images_dir=args.images_dir,
            reviewer=args.reviewer,
            human_verified=args.human_verified,
            source_archive=args.source,
            dataset_dir=args.dataset_dir,
        )
    elif args.cmd == "split":
        out = build_train_val_test_splits(
            dataset_dir=args.dataset_dir,
            train_ratio=args.train,
            val_ratio=args.val,
            test_ratio=args.test,
        )
    else:
        out = validate_lunar_dataset(args.dataset_dir)

    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
