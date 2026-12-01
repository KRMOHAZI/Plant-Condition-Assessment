"""Prepare the PlantDoc pilot and compare LeafCheck models on a common test set."""

import argparse
import csv
import json
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote
from urllib.request import urlopen

from leafcheck import MODEL_NAMES
from leafcheck.diseases import TOMATO_DISEASES, display_name
from leafcheck.decision import checkpoint_digest, decision_metrics, load_threshold
from leafcheck.images import photo_quality_issue, read_image
from leafcheck.metrics import classification_metrics

MANIFEST = Path(__file__).with_name("plantdoc_field.tsv")
PLANTDOC_REVISION = "5467f6012d78d1c446145d5f582da6096f852ae8"
PLANTDOC_SOURCE = f"https://raw.githubusercontent.com/pratikkayal/PlantDoc-Dataset/{PLANTDOC_REVISION}"
DEFAULT_DATA = Path("data/plantdoc-field/test")
LABELS = sorted(TOMATO_DISEASES)


def download_plantdoc(row):
    url = f'{PLANTDOC_SOURCE}/{quote(row["source_path"])}'
    with urlopen(url, timeout=30) as response:
        content = response.read()
    if sha256(content).hexdigest() != row["sha256"]:
        raise ValueError(f'Unexpected checksum for {row["source_path"]}')
    read_image(BytesIO(content))
    return content


def prepare(output, manifest=MANIFEST):
    with manifest.open(encoding="utf-8", newline="") as handle:
        photos = {
            Path(row["label"]) / Path(row["source_path"]).name: row
            for row in csv.DictReader(handle, delimiter="\t") if row.get("exclusion", "-") == "-"
        }
    if output.exists():
        existing = {path.relative_to(output) for path in output.rglob("*") if path.is_file()}
        if existing != photos.keys() or any(
            sha256((output / path).read_bytes()).hexdigest() != row["sha256"] for path, row in photos.items()
        ):
            raise ValueError(f"{output} does not match the PlantDoc manifest. Use a new --output directory.")
        return len(photos)

    def download(item):
        path, row = item
        (staging / path).write_bytes(download_plantdoc(row))

    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temporary:
        staging = Path(temporary) / "test"
        for label in LABELS:
            (staging / label).mkdir(parents=True)
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(download, photos.items()))
        staging.rename(output)
    return len(photos)


def evaluate(data, artifacts, device):
    import torch
    from sklearn.metrics import classification_report, confusion_matrix
    from torchvision.datasets import ImageFolder

    from leafcheck.devices import resolve_device
    from leafcheck.model import Predictor

    device = resolve_device(device).type
    torch.set_num_threads(min(4, torch.get_num_threads()))
    dataset = ImageFolder(data, loader=read_image)
    if dataset.classes != LABELS:
        raise ValueError("The evaluation set must contain the four supported tomato classes.")

    models = {}
    results = {}
    for name in MODEL_NAMES:
        checkpoint = artifacts / name / "model.pt"
        models[name] = Predictor.from_checkpoint(checkpoint, device)
        if set(models[name].labels) != set(LABELS):
            raise ValueError(f"{checkpoint} must predict the same four classes as the evaluation set.")
        results[name] = {
            "checkpoint": str(checkpoint),
            "checkpoint_sha256": checkpoint_digest(checkpoint),
            "decision_threshold": load_threshold(checkpoint),
        }

    samples = []
    seen = {}
    probabilities = {name: [] for name in models}
    for filename, target in dataset.samples:
        path = Path(filename)
        content = path.read_bytes()
        image = read_image(BytesIO(content))
        key = (image.size, sha256(image.tobytes()).digest())
        relative = path.relative_to(data).as_posix()
        if key in seen:
            raise ValueError(f"Duplicate image: {relative} and {seen[key]}")
        seen[key] = relative
        predictions = {}
        for name, model in models.items():
            ranked = model.predict(image)
            label, score = ranked[0]
            scores = dict(ranked)
            predictions[name] = {"label": label, "score": score}
            probabilities[name].append([scores[label] for label in LABELS])
        samples.append({"path": relative, "sha256": sha256(content).hexdigest(), "pixel_sha256": key[1].hex(),
                        "quality_issue": photo_quality_issue(image),
                        "label": LABELS[target], "predictions": predictions})

    expected = [sample["label"] for sample in samples]
    indices = {label: index for index, label in enumerate(LABELS)}
    expected_indices = [indices[label] for label in expected]
    for name, result in results.items():
        predictions = [sample["predictions"][name] for sample in samples]
        predicted = [prediction["label"] for prediction in predictions]
        predicted_indices = [indices[label] for label in predicted]
        result.update(classification_metrics(expected_indices, predicted_indices, probabilities[name]))
        result.update(
            per_class=classification_report(expected, predicted, labels=LABELS, output_dict=True, zero_division=0),
            confusion_matrix=confusion_matrix(expected, predicted, labels=LABELS).tolist(),
            decision=decision_metrics(zip(expected, predicted,
                                          (prediction["score"] for prediction in predictions),
                                          (sample["quality_issue"] for sample in samples)),
                                      result["decision_threshold"]),
        )
    return {
        "data": str(data), "device": device, "count": len(samples),
        "labels": [{"id": label, "name": display_name(label)} for label in LABELS],
        "models": results, "samples": samples,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    download = commands.add_parser("prepare", help="Download and verify the curated PlantDoc pilot.")
    download.add_argument("--output", type=Path, default=DEFAULT_DATA)
    assessment = commands.add_parser("evaluate", help="Evaluate both models on the same labeled photos.")
    assessment.add_argument("--data", type=Path, default=DEFAULT_DATA)
    assessment.add_argument("--artifacts", type=Path, default=Path("artifacts"))
    assessment.add_argument("--output", type=Path, default=Path("artifacts/field-eval.json"))
    assessment.add_argument("--device", choices=("auto", "cpu", "cuda"), default="cpu")
    args = parser.parse_args()

    try:
        if args.command == "prepare":
            print(f"{prepare(args.output)} verified photos in {args.output}")
            return
        report = evaluate(args.data, args.artifacts, args.device)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError) as error:
        parser.error(str(error))
    for name, result in report["models"].items():
        print(f"{MODEL_NAMES[name]}: accuracy={result['accuracy']:.1%}, "
              f"macro-F1={result['macro_f1']:.4f} (n={report['count']})")
    print(args.output)


if __name__ == "__main__":
    main()
