"""Train and cache a compact image CNN on LeafCheck's local reference photos."""

from collections import defaultdict, deque
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from pickle import UnpicklingError
from tempfile import NamedTemporaryFile

import numpy as np
from PIL import Image, ImageOps
import torch
from torch import nn

from leafcheck.images import read_image

SIZE = 64
BATCH_SIZE = 32
MODEL_VERSION = 1


def build_model(classes):
    layers = []
    channels = 3
    for width in (16, 32, 48):
        layers.extend((nn.Conv2d(channels, width, 3, padding=1, bias=False), nn.BatchNorm2d(width),
                       nn.ReLU(inplace=True), nn.MaxPool2d(2)))
        channels = width
    return nn.Sequential(*layers, nn.AdaptiveAvgPool2d(4), nn.Flatten(), nn.Linear(768, 96),
                         nn.ReLU(inplace=True), nn.Dropout(.2), nn.Linear(96, classes))


def model_input(image):
    # Both examples and queries use the same crop, including photos from old installs.
    pixels = np.asarray(ImageOps.fit(image, (SIZE, SIZE), Image.Resampling.BILINEAR), dtype=np.float32)
    return torch.from_numpy(pixels.transpose(2, 0, 1)).div_(127.5).sub_(1)


def select_examples(rows, limit):
    """Take one photo per class each round, preferring confirmed examples within a class."""
    grouped = defaultdict(deque)
    for row in rows:
        grouped[row[1]].append(row)
    queues = deque(sorted(grouped.values(), key=lambda group: bool(group[0][0])))
    selected = []
    while queues and len(selected) < limit:
        group = queues.popleft()
        selected.append(group.popleft())
        if group:
            queues.append(group)
    return selected


def load_or_train(path, examples, settings, progress, cancelled):
    labels = sorted({row[1] for row in examples})
    if len(labels) < 2 or cancelled():
        return None, labels

    # Make the cache depend on the exact training images and their confirmed labels.
    fingerprint = sha256(f"{MODEL_VERSION}:{settings.epochs}:{settings.weight_decay}".encode())
    for _, label, _, thumbnail in examples:
        fingerprint.update(label.encode())
        fingerprint.update(sha256(thumbnail).digest())
    cache_key = fingerprint.hexdigest()
    torch.set_num_threads(min(torch.get_num_threads(), 4))
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(42)
        model = build_model(len(labels))
        if path.is_file():
            try:
                saved = torch.load(path, map_location="cpu", weights_only=True)
                if isinstance(saved, dict) and saved.get("key") == cache_key:
                    model.load_state_dict(saved["weights"])
                    return model.eval(), labels
            except (OSError, RuntimeError, KeyError, ValueError, TypeError, EOFError, UnpicklingError):
                pass

        progress(0, settings.epochs, len(examples))
        pixels = torch.stack([model_input(read_image(BytesIO(row[3]))) for row in examples])
        label_ids = {label: index for index, label in enumerate(labels)}
        targets = torch.tensor([label_ids[row[1]] for row in examples], dtype=torch.long)
        optimizer = torch.optim.AdamW(model.parameters(), lr=.002, weight_decay=settings.weight_decay)
        schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=settings.epochs, eta_min=.0003)
        class_weight = torch.bincount(targets, minlength=len(labels)).float().rsqrt()
        loss = nn.CrossEntropyLoss(weight=class_weight, label_smoothing=.05)
        for epoch in range(settings.epochs):
            for indices in torch.randperm(len(examples)).split(BATCH_SIZE):
                if cancelled():
                    return None, labels
                batch = pixels[indices]
                flips = torch.rand(len(batch)) < .5
                batch[flips] = batch[flips].flip(-1)
                batch = (batch + (torch.rand(len(batch), 1, 1, 1) - .5) * .22).clamp_(-1, 1)
                optimizer.zero_grad(set_to_none=True)
                loss(model(batch), targets[indices]).backward()
                optimizer.step()
            schedule.step()
            progress(epoch + 1, settings.epochs, len(examples))

    if cancelled():
        return None, labels
    with NamedTemporaryFile(dir=path.parent, suffix=".pt", delete=False) as file:
        temporary = Path(file.name)
    try:
        torch.save({"key": cache_key, "weights": model.state_dict()}, temporary)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    return model.eval(), labels


@torch.inference_mode()
def predict(model, labels, image):
    scores = model(model_input(image).unsqueeze(0)).softmax(dim=1)[0]
    return [(labels[index], float(scores[index])) for index in scores.argsort(descending=True)[:3].tolist()]
