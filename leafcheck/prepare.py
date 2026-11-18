"""Prepare grouped train, validation and test splits from a PlantVillage ZIP."""

import argparse
import json
import random
import re
import shutil
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from time import sleep
from urllib.parse import quote
from urllib.request import urlopen
from zipfile import ZipFile

REVISION = "7f7ecc7e1eaca78107e3affe7cb5abd9427e139a"
SOURCE = f"https://raw.githubusercontent.com/spMohanty/PlantVillage-Dataset/{REVISION}"
MANIFEST = Path(__file__).with_name("plantvillage_demo.txt")
LEAF_MAP = "leaf_grouping/leaf-map.json"


def download_image(path):
    for attempt in range(3):
        try:
            with urlopen(f"{SOURCE}/{quote(path)}", timeout=30) as response:
                return response.read()
        except OSError:
            if attempt == 2:
                raise
            sleep(0.5 * (attempt + 1))


def fetch_demo_archive(destination):
    paths = MANIFEST.read_text(encoding="utf-8").splitlines()
    with ZipFile(destination, "w") as archive, ThreadPoolExecutor(max_workers=16) as pool:
        archive.writestr(f"PlantVillage/{LEAF_MAP}", download_image(LEAF_MAP))
        for index, (path, content) in enumerate(zip(paths, pool.map(download_image, paths)), 1):
            archive.writestr(f"PlantVillage/{path}", content)
            if index % 200 == 0 or index == len(paths):
                print(f"Downloaded {index}/{len(paths)} photos", flush=True)


def leaf_id(filename, label, leaf_map):
    identifier = PurePosixPath(filename).stem.rsplit("___", 1)[-1]
    key = identifier.casefold().split("copy", 1)[0].strip()
    for group in leaf_map.get(key, ()):
        if group.split(":::", 1)[0] == label:
            return group
    greenhouse_leaf = re.fullmatch(r"(gh_hl leaf \d+)(?:\.\d+)?", key)
    if greenhouse_leaf:
        return greenhouse_leaf[1]
    return key


def prepare(archive_path, output, limit, seed, dataset_source, class_order=()):
    if output.exists():
        raise ValueError(f"{output} already exists. Choose a new directory.")
    output.parent.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    counts = {}
    with ZipFile(archive_path) as archive, TemporaryDirectory(dir=output.parent) as temp:
        work = Path(temp) / "dataset"
        entries = sorted(archive.namelist())
        map_entry = next((name for name in entries if name == LEAF_MAP or name.endswith(f"/{LEAF_MAP}")), None)
        if map_entry is None:
            raise ValueError("The archive is missing the PlantVillage leaf grouping metadata.")
        leaf_map = json.loads(archive.read(map_entry))
        by_class = {label: defaultdict(list) for label in class_order}
        for name in entries:
            path = PurePosixPath(name)
            if len(path.parts) < 4 or path.parts[-4:-2] != ("raw", "color"):
                continue
            label = path.parent.name
            if label in {".", ".."} or (class_order and label not in class_order):
                continue
            if path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}:
                groups = by_class.setdefault(label, defaultdict(list))
                groups[leaf_id(path.name, label, leaf_map)].append(name)

        if len(by_class) < 2:
            raise ValueError("The archive must contain at least two class folders under raw/color.")

        for label, grouped_images in by_class.items():
            groups = list(grouped_images.values())
            rng.shuffle(groups)
            if len(groups) < 3:
                raise ValueError(f"{label} needs at least three distinct leaf groups.")
            held_out = max(1, round(len(groups) * 0.15))
            splits = {
                "test": groups[:held_out],
                "val": groups[held_out:2 * held_out],
                "train": groups[2 * held_out:],
            }
            counts[label] = {}
            for split, split_groups in splits.items():
                images = [image for group in split_groups for image in group]
                rng.shuffle(images)
                if limit is not None:
                    images = images[:max(1, round(limit * (0.7 if split == "train" else 0.15)))]
                destination = work / split / label
                destination.mkdir(parents=True)
                for image in images:
                    with archive.open(image) as source, (destination / PurePosixPath(image).name).open("xb") as target:
                        shutil.copyfileobj(source, target)
                counts[label][split] = len(images)

        (work / "dataset.json").write_text(json.dumps({
            "source": dataset_source,
            "seed": seed,
            "split_unit": "leaf group",
            "counts": counts,
        }, indent=2), encoding="utf-8")
        work.rename(output)
    print(json.dumps(counts, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, nargs="?",
                        help="Local PlantVillage ZIP. Includes all RGB classes. Omit to download the demo subset.")
    parser.add_argument("--output", type=Path, default=Path("data/plantvillage"))
    parser.add_argument("--limit-per-class", type=int)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if args.limit_per_class is not None and args.limit_per_class < 10:
        parser.error("--limit-per-class must be at least 10")
    if args.output.exists():
        parser.error(f"{args.output} already exists. Choose a new directory with --output.")
    if args.archive:
        prepare(args.archive, args.output, args.limit_per_class, args.seed, "PlantVillage RGB archive")
    else:
        with TemporaryDirectory() as temporary:
            archive = Path(temporary) / "plantvillage_demo.zip"
            fetch_demo_archive(archive)
            from leafcheck.diseases import TOMATO_DISEASES

            prepare(archive, args.output, args.limit_per_class, args.seed,
                    f"PlantVillage RGB demo @ {REVISION}", tuple(TOMATO_DISEASES))


if __name__ == "__main__":
    main()
