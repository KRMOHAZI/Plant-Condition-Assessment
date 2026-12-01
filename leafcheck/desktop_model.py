"""Train and cache a compact image CNN on LeafCheck's local reference photos."""

from collections import defaultdict, deque
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from pickle import UnpicklingError
from tempfile import NamedTemporaryFile

import numpy as np
from PIL import Image, ImageOps
import torch
from torch import nn

from leafcheck.decision import should_abstain
from leafcheck.diseases import desktop_label, label_parts
from leafcheck.images import photo_quality_issue, read_image
from leafcheck.metrics import classification_metrics

SIZE = 64
BATCH_SIZE = 32
MODEL_VERSION = 1
FILTER_WIDTHS = (16, 32, 48)
BEFORE_LAST_POOL = len(FILTER_WIDTHS) * 4 - 1
CHECKPOINT_ERRORS = (OSError, RuntimeError, KeyError, ValueError, TypeError, EOFError, UnpicklingError)


def build_model(classes):
    layers = []
    channels = 3
    for width in FILTER_WIDTHS:
        layers.extend((nn.Conv2d(channels, width, 3, padding=1, bias=False), nn.BatchNorm2d(width),
                       nn.ReLU(inplace=True), nn.MaxPool2d(2)))
        channels = width
    return nn.Sequential(*layers, nn.AdaptiveAvgPool2d(4), nn.Flatten(), nn.Linear(channels * 16, 96),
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


def checkpoint_settings(settings):
    return [settings.use_public, settings.use_feedback, settings.example_limit, settings.preset, settings.epochs]


def read_checkpoint(path):
    try:
        saved = torch.load(path, map_location="cpu", weights_only=True)
        if isinstance(saved, dict) and saved.get("version") == MODEL_VERSION:
            return saved
    except CHECKPOINT_ERRORS:
        pass
    return None


def checkpoint_model(saved):
    labels = saved["labels"]
    model = build_model(len(labels))
    model.load_state_dict(saved["weights"])
    return model.eval(), labels


def save_checkpoint(path, checkpoint):
    with NamedTemporaryFile(dir=path.parent, suffix=".pt", delete=False) as file:
        temporary = Path(file.name)
    try:
        torch.save(checkpoint, temporary)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def restore_previous(path, settings):
    saved = read_checkpoint(path)
    previous = (saved or {}).get("previous")
    if not isinstance(previous, dict) or previous.get("sources") != [settings.use_public, settings.use_feedback]:
        return False
    try:
        _, labels = checkpoint_model(previous)
        if any(desktop_label(label) != label for label in labels):
            return False
    except CHECKPOINT_ERRORS:
        return False
    save_checkpoint(path, {**previous, "restored_for": checkpoint_settings(settings)})
    return True


def load_or_train(path, examples, settings, progress, cancelled, *, force=False, review=None):
    labels = sorted({row[1] for row in examples})
    if len(labels) < 2 or cancelled():
        return None, labels

    device = torch.device("cpu")
    # Keep weights reusable across devices for the same data and training settings.
    fingerprint = sha256(f"{MODEL_VERSION}:{settings.epochs}:{settings.weight_decay}".encode())
    for _, label, _, thumbnail in examples:
        fingerprint.update(label.encode())
        fingerprint.update(sha256(thumbnail).digest())
    cache_key = fingerprint.hexdigest()
    sources = [settings.use_public, settings.use_feedback]
    torch.set_num_threads(min(torch.get_num_threads(), 4))
    saved = read_checkpoint(path)
    baseline = None
    with torch.random.fork_rng(devices=[]):
        torch.default_generator.manual_seed(42)
        model = build_model(len(labels))
        resumed = False
        rounds = 0
        if saved:
            try:
                with torch.random.fork_rng(devices=[]):
                    before, before_labels = checkpoint_model(saved)
                baseline = (before, before_labels)
                exact = saved.get("key") == cache_key
                restored = (saved.get("restored_for") == checkpoint_settings(settings)
                            and set(before_labels).issubset(labels))
                compatible = before_labels == labels and saved.get("sources") == sources
                if not force and (exact or restored):
                    return before.to(device), before_labels
                if exact or (force and compatible):
                    model.load_state_dict(saved["weights"])
                    resumed = True
                    rounds = saved.get("rounds", 1)
                    rounds = rounds if type(rounds) is int and rounds > 0 else 1
                    torch.default_generator.manual_seed(42 + rounds)
            except CHECKPOINT_ERRORS:
                baseline = None

        progress(0, settings.epochs, len(examples))
        pixels = torch.empty((len(examples), 3, SIZE, SIZE), dtype=torch.float32)
        for index, (_, _, _, thumbnail) in enumerate(examples):
            if cancelled():
                return None, labels
            pixels[index].copy_(model_input(read_image(BytesIO(thumbnail))))
        label_ids = {label: index for index, label in enumerate(labels)}
        targets = torch.tensor([label_ids[row[1]] for row in examples], dtype=torch.long)
        model.to(device)
        optimizer = torch.optim.AdamW(model.parameters(), lr=.001 if resumed else .002,
                                      weight_decay=settings.weight_decay)
        schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=settings.epochs, eta_min=.0003)
        class_weight = torch.bincount(targets, minlength=len(labels)).float().rsqrt()
        loss = nn.CrossEntropyLoss(weight=class_weight.to(device), label_smoothing=.05)
        for epoch in range(settings.epochs):
            for indices in torch.randperm(len(examples)).split(BATCH_SIZE):
                if cancelled():
                    return None, labels
                batch = pixels[indices]
                flips = torch.rand(len(batch)) < .5
                batch[flips] = batch[flips].flip(-1)
                batch = (batch + (torch.rand(len(batch), 1, 1, 1) - .5) * .22).clamp_(-1, 1)
                optimizer.zero_grad(set_to_none=True)
                loss(model(batch.to(device)), targets[indices].to(device)).backward()
                optimizer.step()
            schedule.step()
            progress(epoch + 1, settings.epochs, len(examples))

    if cancelled():
        return None, labels
    model.eval()
    if review is not None:
        review(*(baseline or (None, [])), model, labels)
    if cancelled():
        return None, labels
    previous = (saved or {}).get("previous")
    if force and baseline is not None:
        previous = {key: value for key, value in saved.items() if key not in {"previous", "restored_for"}}
    weights = {name: tensor.cpu() for name, tensor in model.state_dict().items()}
    save_checkpoint(path, {"key": cache_key, "weights": weights, "labels": labels, "sources": sources,
                           "version": MODEL_VERSION, "rounds": rounds + 1, "previous": previous})
    return model.eval(), labels


@torch.inference_mode()
def prediction_scores(model, image):
    device = next(model.parameters()).device
    batch = model_input(image).unsqueeze(0).to(device)
    return model(batch).softmax(dim=1)[0].cpu()


def predict(model, labels, image):
    return ranked_scores(labels, prediction_scores(model, image))[:3]


def ranked_scores(labels, scores):
    return [(labels[index], float(scores[index])) for index in scores.argsort(descending=True).tolist()]


@dataclass(frozen=True)
class LeafPrediction:
    plant: str
    plant_score: float | None
    plant_identified: bool
    states: list[tuple[str, float]]

    @property
    def guess(self):
        if len(self.states) >= 2 and not should_abstain(self.states[0][1]):
            return self.states[0][0]
        return None


def identify_leaf(ranked, selected_plant=None):
    """Pool the model's scores by plant before comparing states of that plant."""
    groups = defaultdict(list)
    for label, score in ranked:
        plant, _ = label_parts(label)
        groups[plant].append((label, score))
    totals = {plant: sum(score for _, score in states) for plant, states in groups.items()}

    if selected_plant is None:
        plant = max(totals, key=totals.get)
        confidence = min(totals[plant], 1.0)
        if len(groups) < 2 or should_abstain(confidence):
            return LeafPrediction(plant, confidence, False, [])
    else:
        plant, confidence = selected_plant, None

    total = totals.get(plant, 0)
    states = [(label, min(score / total, 1.0)) for label, score in groups[plant]] if total else []
    return LeafPrediction(plant, confidence, True, states)


def validation_counts(model, labels, photos, cancelled, *, evaluation_labels=None):
    if evaluation_labels is None:
        evaluation_labels = sorted(set(labels) | {label for label, _ in photos})
    indices = {label: index for index, label in enumerate(evaluation_labels)}
    model_indices = [indices[label] for label in labels]
    judged = correct = top_correct = 0
    plant_top_correct = plant_judged = plant_correct = 0
    per_class = defaultdict(lambda: [0, 0])
    expected_ids, predicted_ids, probabilities = [], [], []
    for actual, image in photos:
        if cancelled():
            break
        scores = prediction_scores(model, image)
        ranked = ranked_scores(labels, scores)
        predicted = ranked[0][0]
        leaf = identify_leaf(ranked)
        row = np.zeros(len(indices))
        row[model_indices] = scores.numpy()
        probabilities.append(row)
        expected_ids.append(indices[actual])
        predicted_ids.append(indices[predicted])
        matched = predicted == actual
        top_correct += matched
        plant_matched = leaf.plant == label_parts(actual)[0]
        plant_top_correct += plant_matched
        matches, total = per_class[actual]
        if photo_quality_issue(image) is None:
            if leaf.plant_identified:
                plant_judged += 1
                plant_correct += plant_matched
            guess = leaf.guess
            if guess is not None:
                judged += 1
                correct += guess == actual
        per_class[actual] = [matches + matched, total + 1]
    return {"total": len(expected_ids), "judged": judged, "correct": correct, "top_correct": top_correct,
            "plant_top_correct": plant_top_correct, "plant_judged": plant_judged, "plant_correct": plant_correct,
            "per_class": dict(per_class), **classification_metrics(expected_ids, predicted_ids, probabilities)}


def prediction_with_box(model, labels, image, *, selected_plant=None):
    """Identify the plant and leaf state, and locate the selected state's Grad-CAM region."""
    device = next(model.parameters()).device
    with torch.enable_grad():
        batch = model_input(image).unsqueeze(0).to(device).requires_grad_()
        maps = model[:BEFORE_LAST_POOL](batch)
        logits = model[BEFORE_LAST_POOL:](maps)[0]
        return scores_and_box(labels, logits, logits, maps, image.size, selected_plant)


def predictions_and_box(model, labels, logits, maps, image_size, *, selected_plant=None):
    """Keep ONNX GPU predictions and compute the Grad-CAM head on CPU."""
    with torch.enable_grad():
        maps.requires_grad_()
        head_logits = model[BEFORE_LAST_POOL:](maps)[0]
        return scores_and_box(labels, logits[0], head_logits, maps, image_size, selected_plant)


def scores_and_box(labels, logits, head_logits, maps, image_size, selected_plant):
    scores = logits.detach().softmax(dim=0).cpu()
    leaf = identify_leaf(ranked_scores(labels, scores), selected_plant)
    guess = leaf.guess
    if guess is None:
        return leaf, None
    gradients = torch.autograd.grad(head_logits[labels.index(guess)], maps)[0]
    saliency = (gradients.mean(dim=(2, 3), keepdim=True) * maps.detach()).sum(dim=1)[0].relu()
    return leaf, response_box(saliency.cpu().numpy(), image_size)


def response_box(saliency, image_size):
    if not np.isfinite(saliency).all() or saliency.max() <= 0:
        return None
    rows, columns = saliency.shape
    active = saliency >= saliency.max() * .60
    peak = np.unravel_index(saliency.argmax(), saliency.shape)
    region, pending = {peak}, [peak]
    while pending:
        row, col = pending.pop()
        for y, x in ((row - 1, col), (row + 1, col), (row, col - 1), (row, col + 1)):
            if 0 <= y < rows and 0 <= x < columns and active[y, x] and (y, x) not in region:
                region.add((y, x))
                pending.append((y, x))
    ys, xs = zip(*region)
    width, height = image_size
    side = min(width, height)
    left, top = (width - side) / 2, (height - side) / 2
    return ((left + min(xs) * side / columns) / width,
            (top + min(ys) * side / rows) / height,
            (left + (max(xs) + 1) * side / columns) / width,
            (top + (max(ys) + 1) * side / rows) / height)
