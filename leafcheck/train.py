"""Train and compare leaf classifiers on a shared held-out test split."""

import argparse
import json
import random
from pathlib import Path
from time import perf_counter

import matplotlib
import numpy as np
import torch
from sklearn.metrics import ConfusionMatrixDisplay, accuracy_score, classification_report, f1_score
from torch import nn
from torch.utils.data import DataLoader
from torchvision.datasets import ImageFolder

matplotlib.use("Agg")
from matplotlib import pyplot as plt

from leafcheck.decision import decision_metrics
from leafcheck.devices import resolve_device
from leafcheck.images import photo_quality_issue, read_image
from leafcheck.metrics import classification_metrics
from leafcheck.model import MODEL_NAMES, build_model, image_transform


def run_epoch(model, loader, device, criterion, optimizer=None, frozen_features=False, probabilities=None):
    training = optimizer is not None
    model.train(training)
    if training and frozen_features:
        model.features.eval()
    total_loss = 0.0
    expected, predicted = [], []
    with torch.set_grad_enabled(training):
        for images, labels in loader:
            images, labels = images.to(device), labels.to(device)
            if training:
                optimizer.zero_grad(set_to_none=True)
            logits = model(images)
            loss = criterion(logits, labels)
            if training:
                loss.backward()
                optimizer.step()
            total_loss += loss.item() * labels.size(0)
            expected.extend(labels.cpu().tolist())
            predicted.extend(logits.argmax(dim=1).cpu().tolist())
            if probabilities is not None:
                probabilities.extend(logits.softmax(dim=1).cpu().tolist())
    return total_loss / len(expected), expected, predicted


def save_plots(output, history, expected, predicted, labels):
    fig, (loss_axis, accuracy_axis) = plt.subplots(1, 2, figsize=(9, 3.5), layout="constrained")
    for split, color in (("train", "#216a4c"), ("val", "#b06836")):
        epochs = [row["epoch"] for row in history]
        loss_axis.plot(epochs, [row[f"{split}_loss"] for row in history], "o-", label=split, color=color)
        accuracy_axis.plot(epochs, [row[f"{split}_accuracy"] for row in history], "o-", label=split, color=color)
    for axis, title in ((loss_axis, "Cross-entropy loss"), (accuracy_axis, "Accuracy")):
        axis.set(xlabel="Epoch", title=title)
        axis.set_xticks(epochs)
        axis.legend()
        axis.grid(alpha=0.2)
    accuracy_axis.set_ylim(0, 1)
    fig.savefig(output / "learning_curves.png", dpi=150)
    plt.close(fig)


    names = [label.replace("___", " / ").replace("_", " ").strip() for label in labels]
    size = max(6.5, min(0.34 * len(labels) + 4, 30))
    fig, axis = plt.subplots(figsize=(size, size), layout="constrained")
    ConfusionMatrixDisplay.from_predictions(
        expected, predicted, labels=list(range(len(labels))), display_labels=names,
        cmap="Greens", colorbar=False, xticks_rotation=90 if len(labels) > 15 else 35,
        include_values=len(labels) <= 15, ax=axis,
    )
    axis.tick_params(axis="both", labelsize=8)
    axis.set_title("Held-out test set")
    fig.savefig(output / "confusion_matrix.png", dpi=150)
    plt.close(fig)


def test_photo_quality(path):
    try:
        return photo_quality_issue(read_image(path))
    except (OSError, ValueError):
        return "unsupported"


def train_model(args, architecture, datasets, device):
    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    generator = torch.Generator().manual_seed(args.seed)
    loaders = {
        split: DataLoader(dataset, batch_size=args.batch_size, shuffle=(split == "train"),
                          num_workers=args.workers, generator=generator, pin_memory=device.type == "cuda")
        for split, dataset in datasets.items()
    }
    labels = datasets["train"].classes
    class_indices = list(range(len(labels)))
    transfer = architecture == "mobilenet_v2" and not args.from_scratch
    model = build_model(architecture, len(labels), pretrained=transfer).to(device)
    if transfer:
        model.features.requires_grad_(False)
    optimizer = torch.optim.AdamW(
        (parameter for parameter in model.parameters() if parameter.requires_grad), lr=args.learning_rate,
    )
    criterion = nn.CrossEntropyLoss()
    output = args.output / architecture
    output.mkdir(parents=True, exist_ok=True)
    history = []
    best_score, best_epoch, best_state = (-1.0, float("-inf")), 0, None
    started = perf_counter()

    for epoch in range(1, args.epochs + 1):
        train_loss, train_labels, train_predictions = run_epoch(
            model, loaders["train"], device, criterion, optimizer, frozen_features=transfer,
        )
        val_loss, val_labels, val_predictions = run_epoch(model, loaders["val"], device, criterion)
        val_f1 = f1_score(val_labels, val_predictions, labels=class_indices, average="macro", zero_division=0)
        history.append({
            "epoch": epoch, "train_loss": train_loss, "val_loss": val_loss, "val_macro_f1": val_f1,
            "train_accuracy": accuracy_score(train_labels, train_predictions),
            "val_accuracy": accuracy_score(val_labels, val_predictions),
        })
        if (val_f1, -val_loss) > best_score:
            best_score, best_epoch = (val_f1, -val_loss), epoch
            best_state = {key: value.detach().cpu().clone() for key, value in model.state_dict().items()}
        print(f"{MODEL_NAMES[architecture]} {epoch:02d}/{args.epochs}  "
              f"train acc={history[-1]['train_accuracy']:.3f}  val macro-F1={val_f1:.3f}", flush=True)

    seconds = perf_counter() - started
    model.load_state_dict(best_state)
    probabilities = []
    _, test_labels, test_predictions = run_epoch(model, loaders["test"], device, criterion, probabilities=probabilities)
    test_scores = (row[predicted] for row, predicted in zip(probabilities, test_predictions))
    test_quality = (test_photo_quality(path) for path, _ in datasets["test"].samples)
    test_metrics = classification_metrics(test_labels, test_predictions, probabilities)
    metrics = {
        "architecture": architecture,
        "labels": labels,
        "image_size": args.image_size,
        "initialization": "ImageNet (frozen features)" if transfer else "random",
        "seed": args.seed,
        "split_sizes": {split: len(dataset) for split, dataset in datasets.items()},
        "parameters": sum(p.numel() for p in model.parameters()),
        "trainable_parameters": sum(p.numel() for p in model.parameters() if p.requires_grad),
        "training_seconds": round(seconds, 2),
        "best_epoch": best_epoch,
        "validation_macro_f1": best_score[0],
        **{f"test_{name}": value for name, value in test_metrics.items()},
        "test_decision": decision_metrics(zip(test_labels, test_predictions, test_scores, test_quality)),
        "classification_report": classification_report(
            test_labels, test_predictions, labels=class_indices, target_names=labels,
            output_dict=True, zero_division=0,
        ),
        "history": history,
    }
    save_plots(output, history, test_labels, test_predictions, labels)
    torch.save({
        "format_version": 1, "architecture": architecture, "labels": labels,
        "image_size": args.image_size, "state_dict": best_state,
    }, output / "model.pt")
    (output / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(f"{MODEL_NAMES[architecture]} test accuracy={metrics['test_accuracy']:.4f} "
          f"macro-F1={metrics['test_macro_f1']:.4f} (n={len(test_labels)})", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/plantvillage"))
    parser.add_argument("--output", type=Path, default=Path("artifacts"))
    parser.add_argument("--model", choices=[*MODEL_NAMES, "both"], default="both")
    parser.add_argument("--epochs", type=int, default=12)
    parser.add_argument("--image-size", type=int, default=160)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--learning-rate", type=float, default=0.001)
    parser.add_argument("--workers", type=int, default=0)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto",
                        help="Training device (default: auto selects CUDA when available).")
    parser.add_argument("--from-scratch", action="store_true", help="Initialize MobileNetV2 randomly.")
    args = parser.parse_args()
    if min(args.epochs, args.batch_size) < 1 or args.image_size < 64 or args.workers < 0:
        parser.error("epochs and batch size must be positive, image size at least 64, and workers nonnegative")
    if not np.isfinite(args.learning_rate) or args.learning_rate <= 0:
        parser.error("learning rate must be positive and finite")
    try:
        device = resolve_device(args.device)
    except ValueError as error:
        parser.error(str(error))
    print(f"Training device: {device}", flush=True)
    torch.set_num_threads(min(4, torch.get_num_threads()))
    datasets = {
        split: ImageFolder(args.data / split, transform=image_transform(args.image_size, training=(split == "train")))
        for split in ("train", "val", "test")
    }
    mapping = datasets["train"].class_to_idx
    if len(mapping) < 2 or any(dataset.class_to_idx != mapping for dataset in datasets.values()):
        parser.error("train, val and test must contain the same two or more class folders")
    for architecture in (MODEL_NAMES if args.model == "both" else (args.model,)):
        train_model(args, architecture, datasets, device)


if __name__ == "__main__":
    main()
