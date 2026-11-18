"""Export LeafCheck checkpoints for the portable ONNX inference app."""

import argparse
import json
import shutil
from pathlib import Path

import onnx
import torch

from leafcheck import MODEL_NAMES
from leafcheck.model import Predictor


def export(source, destination):
    torch.set_num_threads(2)
    for name in MODEL_NAMES:
        checkpoint = source / name / "model.pt"
        if not checkpoint.is_file():
            raise FileNotFoundError(checkpoint)
        predictor = Predictor.from_checkpoint(checkpoint)
        size = predictor.transform.transforms[0].size[0]
        output = destination / name
        output.mkdir(parents=True, exist_ok=True)
        path = output / "model.onnx"
        torch.onnx.export(
            predictor.model, torch.zeros(1, 3, size, size), str(path),
            input_names=["image"], output_names=["logits"], opset_version=17, dynamo=False,
        )
        model = onnx.load(path)
        onnx.helper.set_model_props(model, {"labels": json.dumps(predictor.labels), "image_size": str(size)})
        onnx.checker.check_model(model)
        onnx.save(model, path)
        for filename in ("metrics.json", "confusion_matrix.png", "learning_curves.png"):
            shutil.copy2(source / name / filename, output / filename)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    export(args.source, args.destination)
