"""Shared preprocessing, model definitions and checkpoint-based inference."""

import argparse
import json
from dataclasses import dataclass

import torch
from PIL import Image, ImageOps
from torch import nn
from torchvision import models, transforms

MODEL_NAMES = {"cnn": "CNN", "mobilenet_v2": "MobileNetV2"}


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


def read_image(source):
    with Image.open(source) as image:
        if image.format not in {"JPEG", "PNG", "WEBP"}:
            raise ValueError("JPG, PNG 또는 WEBP 이미지가 필요합니다.")
        if image.width * image.height > 25_000_000:
            raise ValueError("2,500만 픽셀 이하의 이미지를 사용해 주세요.")
        return ImageOps.exif_transpose(image).convert("RGB")


@dataclass
class Predictor:
    model: nn.Module
    labels: list[str]
    transform: transforms.Compose

    @classmethod
    def from_checkpoint(cls, path):
        checkpoint = torch.load(path, map_location="cpu", weights_only=True)
        if checkpoint.get("format_version") != 1:
            raise ValueError("Unsupported checkpoint format.")
        labels = checkpoint["labels"]
        model = build_model(checkpoint["architecture"], len(labels))
        model.load_state_dict(checkpoint["state_dict"])
        return cls(model.eval(), labels, image_transform(checkpoint["image_size"]))

    @torch.inference_mode()
    def predict(self, image):
        scores = self.model(self.transform(image).unsqueeze(0)).softmax(dim=1)[0]
        return [
            (self.labels[index], float(scores[index]))
            for index in scores.argsort(descending=True).tolist()
        ]


def main():
    parser = argparse.ArgumentParser(description="Predict the class of a leaf photo.")
    parser.add_argument("image")
    parser.add_argument("--checkpoint", default="artifacts/mobilenet_v2/model.pt")
    args = parser.parse_args()
    predictor = Predictor.from_checkpoint(args.checkpoint)
    print(json.dumps(dict(predictor.predict(read_image(args.image))), indent=2))


if __name__ == "__main__":
    main()
