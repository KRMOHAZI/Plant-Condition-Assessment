"""Shared preprocessing, model definitions and checkpoint-based inference."""

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import torch
from torch import nn
from torchvision import models, transforms

from leafcheck import MODEL_NAMES
from leafcheck.decision import ABSTAIN_TITLE, RETAKE_MESSAGE, load_threshold, should_abstain
from leafcheck.devices import DeviceUnavailableError, resolve_device
from leafcheck.diseases import display_name
from leafcheck.images import read_image


class LeafCNN(nn.Module):
    def __init__(self, classes):
        super().__init__()
        layers = []
        channels = 3
        for width in (24, 48, 96, 128):
            layers.extend((
                nn.Conv2d(channels, width, 3, padding=1, bias=False),
                nn.BatchNorm2d(width),
                nn.ReLU(inplace=True),
                nn.MaxPool2d(2),
            ))
            channels = width
        self.features = nn.Sequential(
            *layers, nn.AdaptiveAvgPool2d(2), nn.Flatten(),
        )
        self.classifier = nn.Sequential(
            nn.Linear(512, 128), nn.ReLU(), nn.Dropout(0.25), nn.Linear(128, classes),
        )

    def forward(self, images):
        return self.classifier(self.features(images))


def build_model(name, classes, pretrained=False):
    if name == "cnn":
        return LeafCNN(classes)
    if name == "mobilenet_v2":
        weights = models.MobileNet_V2_Weights.DEFAULT if pretrained else None
        model = models.mobilenet_v2(weights=weights)
        model.classifier[1] = nn.Linear(model.last_channel, classes)
        return model
    raise ValueError(f"Unknown model: {name}")


def image_transform(size, training=False):
    if training:
        steps = [
            transforms.RandomResizedCrop(size, scale=(0.8, 1.0)),
            transforms.RandomHorizontalFlip(),
            transforms.RandomRotation(18),
            transforms.ColorJitter(0.15, 0.15, 0.1),
        ]
    else:
        steps = [transforms.Resize((size, size))]
    return transforms.Compose([
        *steps, transforms.ToTensor(),
        transforms.Normalize((0.485, 0.456, 0.406), (0.229, 0.224, 0.225)),
    ])


@dataclass
class Predictor:
    model: nn.Module
    labels: list[str]
    transform: transforms.Compose

    @classmethod
    def from_checkpoint(cls, path, device="cpu"):
        device = resolve_device(device)
        checkpoint = torch.load(path, map_location="cpu", weights_only=True)
        if checkpoint.get("format_version") != 1:
            raise ValueError("Unsupported checkpoint format.")
        labels = checkpoint["labels"]
        model = build_model(checkpoint["architecture"], len(labels))
        model.load_state_dict(checkpoint["state_dict"])
        return cls(model.to(device).eval(), labels, image_transform(checkpoint["image_size"]))

    @torch.inference_mode()
    def predict(self, image):
        device = next(self.model.parameters()).device
        batch = self.transform(image).unsqueeze(0).to(device)
        scores = self.model(batch).softmax(dim=1)[0].cpu()
        return [
            (self.labels[index], float(scores[index]))
            for index in scores.argsort(descending=True).tolist()
        ]


def main():
    parser = argparse.ArgumentParser(description="Predict the class of a leaf photo.")
    parser.add_argument("image")
    parser.add_argument("--checkpoint", type=Path, default=Path("artifacts/mobilenet_v2/model.pt"))
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="cpu",
                        help="Inference device (default: cpu).")
    parser.add_argument("--raw-labels", action="store_true", help="Output raw scores with original checkpoint labels.")
    args = parser.parse_args()
    try:
        predictor = Predictor.from_checkpoint(args.checkpoint, args.device)
    except DeviceUnavailableError as error:
        parser.error(str(error))
    predictions = predictor.predict(read_image(args.image))
    scores = dict(predictions)
    if not args.raw_labels and should_abstain(predictions[0][1], load_threshold(args.checkpoint)):
        scores = {"status": "abstained", "title": ABSTAIN_TITLE, "message": RETAKE_MESSAGE}
    elif not args.raw_labels:
        names = [display_name(label) for label in scores]
        # A custom label can share a display name. Preserve every score in JSON.
        if len(set(names)) == len(names):
            scores = dict(zip(names, scores.values()))
    print(json.dumps(scores, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
