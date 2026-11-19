"""Shared decision rule for user-facing predictions."""

MIN_MODEL_SCORE = 0.60
ABSTAIN_TITLE = "판별 보류"
RETAKE_MESSAGE = "잎 한 장이 화면을 채우도록 밝은 곳에서 선명하게 다시 찍어 주세요."


def should_abstain(top_score):
    return not MIN_MODEL_SCORE <= top_score <= 1.0


def decision_metrics(outcomes):
    """Count all test photos, including those stopped by the photo quality check."""
    total = judged = correct = 0
    for actual, predicted, score, quality_issue in outcomes:
        total += 1
        if quality_issue is None and not should_abstain(score):
            judged += 1
            correct += actual == predicted
    return {"total": total, "judged": judged, "correct": correct}
