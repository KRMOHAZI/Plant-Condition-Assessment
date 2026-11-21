"""Select per-model abstention thresholds using a labeled field calibration split."""

import argparse
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from leafcheck.decision import MIN_MODEL_SCORE, decision_metrics, threshold_path
from leafcheck.field_eval import DEFAULT_DATA, evaluate, prepare

CALIBRATION_DATA = Path("data/plantdoc-calibration/val")
CALIBRATION_MANIFEST = Path(__file__).with_name("plantdoc_calibration.tsv")
THRESHOLDS = tuple(value / 100 for value in range(30, 91, 5))


def summarize(samples, model, threshold):
    counts = decision_metrics(
        ((sample["label"], sample["predictions"][model]["label"],
          sample["predictions"][model]["score"], sample["quality_issue"]) for sample in samples),
        threshold,
    )
    return {
        "threshold": threshold, **counts,
        "coverage": counts["judged"] / counts["total"],
        "accuracy": counts["correct"] / counts["judged"] if counts["judged"] else None,
    }


def write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def calibrate(data, test, artifacts, device, target, min_judged):
    validation = evaluate(data, artifacts, device)
    holdout = evaluate(test, artifacts, device)
    if ({sample["pixel_sha256"] for sample in validation["samples"]}
            & {sample["pixel_sha256"] for sample in holdout["samples"]}):
        raise ValueError("Calibration and test sets share photos.")

    results = {}
    for model, metadata in validation["models"].items():
        if metadata["checkpoint_sha256"] != holdout["models"][model]["checkpoint_sha256"]:
            raise ValueError("A checkpoint changed during calibration.")
        candidates = [summarize(validation["samples"], model, threshold) for threshold in THRESHOLDS]
        eligible = [row for row in candidates if row["judged"] >= min_judged and row["accuracy"] >= target]
        choice = max(eligible, key=lambda row: (row["judged"], row["accuracy"], row["threshold"]),
                     default=None)
        threshold = choice["threshold"] if choice else MIN_MODEL_SCORE
        results[model] = {
            "checkpoint_sha256": metadata["checkpoint_sha256"],
            "threshold": threshold,
            "target_met": choice is not None,
            "validation_candidates": candidates,
            "test_baseline": summarize(holdout["samples"], model, MIN_MODEL_SCORE),
            "test_selected": summarize(holdout["samples"], model, threshold),
        }
    return {"calibration": str(data), "test": str(test), "target_accuracy": target,
            "min_judged": min_judged, "models": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", action="store_true", help="Download the pinned calibration photos.")
    parser.add_argument("--data", type=Path, default=CALIBRATION_DATA)
    parser.add_argument("--test", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--artifacts", type=Path, default=Path("artifacts"))
    parser.add_argument("--device", default="cpu", choices=("cpu", "cuda", "auto"))
    parser.add_argument("--target-accuracy", type=float, default=.60)
    parser.add_argument("--min-judged", type=int, default=8)
    parser.add_argument("--apply", action="store_true", help="Save the thresholds to the checkpoint directories.")
    args = parser.parse_args()
    if not 0 < args.target_accuracy <= 1 or args.min_judged < 1:
        parser.error("Set a target accuracy in (0, 1] and at least one judged photo.")
    try:
        if args.prepare:
            print(f"{prepare(args.data, CALIBRATION_MANIFEST)} verified calibration photos in {args.data}")
            return
        report = calibrate(args.data, args.test, args.artifacts, args.device, args.target_accuracy, args.min_judged)
        output = args.artifacts / "abstention-calibration.json"
        write_json(output, report)
        for name, result in report["models"].items():
            print(f'{name}: {result["threshold"]:.0%} (validation target met: {result["target_met"]})')
            if args.apply:
                write_json(threshold_path(args.artifacts / name / "model.pt"), {
                    "checkpoint_sha256": result["checkpoint_sha256"], "threshold": result["threshold"],
                })
        print(output)
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
