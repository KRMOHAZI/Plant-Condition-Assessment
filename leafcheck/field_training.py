"""Copy a tomato dataset and add curated PlantDoc photos to its training split."""

import argparse
import csv
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory

from leafcheck.field_eval import LABELS, MANIFEST as EVALUATION_MANIFEST, download_plantdoc

TRAINING_MANIFEST = Path(__file__).with_name("plantdoc_training.tsv")


def read_manifest(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def prepare_training(base, output):
    if output.exists() or output.is_relative_to(base):
        raise ValueError("Choose a new output directory outside the base dataset.")
    for split in ("train", "val", "test"):
        if sorted(path.name for path in (base / split).iterdir() if path.is_dir()) != LABELS:
            raise ValueError(f"{base / split} must contain the four supported tomato class folders.")

    rows = read_manifest(TRAINING_MANIFEST)
    held_out = {row["sha256"] for row in read_manifest(EVALUATION_MANIFEST)}
    hashes = {row["sha256"] for row in rows}
    if len(hashes) != len(rows) or hashes & held_out:
        raise ValueError("Training manifest contains duplicate or held-out photos.")
    if any(not row["source_path"].startswith("train/") or row["label"] not in LABELS for row in rows):
        raise ValueError("Expected labeled photos from the PlantDoc training split.")

    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temporary:
        staging = Path(temporary) / "dataset"
        for split in ("train", "val", "test"):
            copytree(base / split, staging / split)
        with ThreadPoolExecutor(max_workers=8) as pool:
            for row, content in zip(rows, pool.map(download_plantdoc, rows)):
                filename = f'plantdoc-{row["sha256"][:16]}{Path(row["source_path"]).suffix.lower()}'
                with (staging / "train" / row["label"] / filename).open("xb") as handle:
                    handle.write(content)
        staging.rename(output)
    return Counter(row["label"] for row in rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=Path("data/plantvillage"))
    parser.add_argument("--output", type=Path, default=Path("data/plantvillage-field-boost"))
    args = parser.parse_args()
    try:
        counts = prepare_training(args.base.resolve(), args.output.resolve())
    except (OSError, ValueError) as error:
        parser.error(str(error))
    for label, count in sorted(counts.items()):
        print(f"{label}: +{count}")


if __name__ == "__main__":
    main()
