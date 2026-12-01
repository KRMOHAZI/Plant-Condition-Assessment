"""Classification metrics shared by test, field and desktop evaluations."""

DETAIL_METRICS = (
    ("macro_precision", "정밀도 (Macro)"),
    ("macro_recall", "재현율 (Macro)"),
    ("macro_f1", "F1-score (Macro)"),
    ("rmse", "RMSE"),
    ("mae", "MAE"),
)
METRIC_EXPLANATION = (
    "표는 보류 적용 전 평가 결과입니다. 정밀도·재현율·F1은 평가 사진이 있는 범주별 점수의 평균입니다. "
    "RMSE와 MAE는 각 범주의 예측 확률과 정답(해당 범주 1, 나머지 0)의 오차이며 낮을수록 좋습니다."
)


def classification_metrics(expected, predicted, probabilities):
    """Score class indices and probabilities in a common class order before abstention."""
    import numpy as np

    if len(expected) == 0:
        return {}
    expected = np.asarray(expected, dtype=np.intp)
    predicted = np.asarray(predicted, dtype=np.intp)
    errors = np.array(probabilities, dtype=np.float64)
    sample_indices = np.arange(len(expected))
    errors[sample_indices, expected] -= 1

    counts = np.zeros((errors.shape[1], errors.shape[1]), dtype=np.int64)
    np.add.at(counts, (expected, predicted), 1)
    support = counts.sum(axis=1)
    evaluated = support > 0
    correct = counts.diagonal()[evaluated]
    actual = support[evaluated]
    guessed = counts.sum(axis=0)[evaluated]
    return {
        "accuracy": float(correct.sum() / len(expected)),
        "macro_precision": float((correct / np.maximum(guessed, 1)).mean()),
        "macro_recall": float((correct / actual).mean()),
        "macro_f1": float((2 * correct / (actual + guessed)).mean()),
        "rmse": float(np.sqrt(np.square(errors).mean())),
        "mae": float(np.abs(errors).mean()),
    }
