"""Shared decision rule for user-facing predictions."""

import hashlib
import json

MIN_MODEL_SCORE = 0.60
ABSTAIN_TITLE = "판별 보류"
RETAKE_MESSAGE = "잎 한 장이 화면을 채우도록 밝은 곳에서 선명하게 다시 찍어 주세요."


def should_abstain(top_score, threshold=MIN_MODEL_SCORE):
    return not threshold <= top_score <= 1.0


def decision_metrics(outcomes, threshold=MIN_MODEL_SCORE):
    """Count all test photos, including those stopped by the photo quality check."""
    total = judged = correct = 0
    for actual, predicted, score, quality_issue in outcomes:
        total += 1
        if quality_issue is None and not should_abstain(score, threshold):
            judged += 1
            correct += actual == predicted
    return {"total": total, "judged": judged, "correct": correct}


def checkpoint_digest(checkpoint):
    digest = hashlib.sha256()
    with checkpoint.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def threshold_path(checkpoint):
    return checkpoint.with_suffix(".abstention.json")


def load_threshold(checkpoint):
    try:
        profile = json.loads(threshold_path(checkpoint).read_text(encoding="utf-8"))
        threshold = profile["threshold"]
        if (type(threshold) in (int, float) and 0 < threshold <= 1
                and profile["checkpoint_sha256"] == checkpoint_digest(checkpoint)):
            return threshold
    except (OSError, TypeError, ValueError, KeyError):
        pass
    return MIN_MODEL_SCORE
