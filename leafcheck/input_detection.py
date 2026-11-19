"""Screen leaf photos by similarity to labeled reference images."""

import argparse
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
import torch
from torchvision.models import MobileNetV2

from leafcheck.images import read_image
from leafcheck.model import Predictor, image_transform

PROFILE_NAME = "input-profile.npz"
ENCODER_PATH = Path("mobilenet_v2/model.pt")
MAX_PER_CLASS = 48


class InputDetector:
    def __init__(self, checkpoint):
        predictor = Predictor.from_checkpoint(checkpoint)
        if not isinstance(predictor.model, MobileNetV2):
            raise ValueError("The reference encoder must be a MobileNetV2 checkpoint.")
        self.features = predictor.model.features
        self.labels = set(predictor.labels)
        self.transform = image_transform(160)
        self.checksum = sha256(checkpoint.read_bytes()).hexdigest()
        torch.set_num_threads(min(4, torch.get_num_threads()))

    @torch.inference_mode()
    def embed(self, images):
        batch = torch.stack([self.transform(image) for image in images])
        features = self.features(batch).mean(dim=(2, 3))
        return torch.nn.functional.normalize(features).numpy()

    def fit(self, reference):
        if {path.name for path in reference.iterdir() if path.is_dir()} != self.labels:
            raise ValueError("Reference folders must match the checkpoint labels.")
        vectors = []
        for label in sorted(self.labels):
            photos = sorted(path for path in (reference / label).rglob("*")
                            if path.is_file() and path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"})
            if len(photos) < 3:
                raise ValueError(f"{label} needs at least three reference photos.")
            indices = np.linspace(0, len(photos) - 1, min(MAX_PER_CLASS, len(photos)), dtype=int)
            for start in range(0, len(indices), 16):
                vectors.append(self.embed([read_image(photos[index]) for index in indices[start:start + 16]]))
        self.vectors = np.concatenate(vectors)
        similarities = self.vectors @ self.vectors.T
        np.fill_diagonal(similarities, -1)
        self.threshold = float(np.quantile(similarities.max(axis=1), .05))

    def load(self, profile):
        with np.load(profile, allow_pickle=False) as saved:
            if saved["encoder"].item() != self.checksum:
                raise ValueError("The input profile was built for a different checkpoint.")
            self.vectors = saved["vectors"]
            self.threshold = float(saved["threshold"].item())
        if (self.vectors.ndim != 2 or self.vectors.shape[1] != self.features[-1].out_channels
                or not len(self.vectors) or not np.isfinite(self.vectors).all()
                or not -1 <= self.threshold <= 1):
            raise ValueError("Invalid input profile.")
        return self

    def save(self, output):
        with NamedTemporaryFile(dir=output.parent, suffix=".npz", delete=False) as file:
            temporary = Path(file.name)
        try:
            np.savez_compressed(temporary, encoder=self.checksum, vectors=self.vectors, threshold=self.threshold)
            temporary.replace(output)
        finally:
            temporary.unlink(missing_ok=True)

    def rejects(self, image):
        return bool((self.vectors @ self.embed([image])[0]).max() < self.threshold)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, default=Path("artifacts"))
    parser.add_argument("--reference", type=Path, required=True)
    args = parser.parse_args()
    try:
        detector = InputDetector(args.artifacts / ENCODER_PATH)
        detector.fit(args.reference)
        output = args.artifacts / PROFILE_NAME
        detector.save(output)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f"{output}: {len(detector.vectors)} reference vectors, cutoff {detector.threshold:.4f}")


if __name__ == "__main__":
    main()
