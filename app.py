"""Streamlit interface for leaf photo prediction and model evaluation."""

import base64
import hashlib
import json
import os
import pickle
from collections import defaultdict
from html import escape
from io import BytesIO
from pathlib import Path
from zipfile import BadZipFile

import streamlit as st
from PIL import Image, UnidentifiedImageError

from leafcheck import MODEL_NAMES
from leafcheck.decision import ABSTAIN_TITLE, MIN_MODEL_SCORE, RETAKE_MESSAGE, load_threshold, should_abstain, threshold_path
from leafcheck.devices import DEVICE_LABELS, cuda_available, cuda_device_name
from leafcheck.diseases import (
    TOMATO_DISEASES, condition_name, display_name, health_status, label_parts, plant_name,
)
from leafcheck.images import PHOTO_QUALITY_MESSAGES, photo_quality_issue, read_image
from leafcheck.metrics import DETAIL_METRICS, METRIC_EXPLANATION

ROOT = Path(__file__).resolve().parent
ARTIFACTS = Path(os.environ.get("LEAFCHECK_ARTIFACTS", ROOT / "artifacts"))
FIELD_REPORT = Path(os.environ.get("LEAFCHECK_FIELD_REPORT", ARTIFACTS / "field-eval.json"))
INPUT_PROFILE = ARTIFACTS / "input-profile.npz"
INPUT_ENCODER = ARTIFACTS / "mobilenet_v2/model.pt"
SAMPLES = Path(os.environ.get("LEAFCHECK_SAMPLES", ROOT / "data/plantvillage/test"))
STYLE = ROOT / "assets/style.css"


@st.cache_resource
def load_predictor(path, revision, device="cpu"):
    if path.suffix == ".onnx":
        from leafcheck.onnx_predictor import OnnxPredictor

        return OnnxPredictor(path)

    import torch

    from leafcheck.model import Predictor

    torch.set_num_threads(min(4, torch.get_num_threads()))
    return Predictor.from_checkpoint(path, device)


@st.cache_resource
def load_input_detector(profile, encoder, revisions):
    from leafcheck.input_detection import InputDetector

    return InputDetector(encoder).load(profile)


@st.cache_data
def hero_photo(path):
    if not path.is_file():
        return ""
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f'<img class="hero-photo" src="data:image/jpeg;base64,{encoded}" alt="">'


def get_reports():
    reports = {}
    for model, name in MODEL_NAMES.items():
        path = ARTIFACTS / model / "metrics.json"
        if path.is_file():
            try:
                reports[model] = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                st.warning(f"{name} 평가 파일을 읽을 수 없습니다. 학습 결과를 확인해 주세요.")
    return reports


def sample_picker(labels):
    by_plant = defaultdict(list)
    for label in labels:
        if (SAMPLES / label).is_dir():
            by_plant[label_parts(label)[0]].append(label)
    if not by_plant:
        return
    st.divider()
    st.markdown("#### 예시 사진")
    plants = list(by_plant)
    plant = plants[0]
    if len(plants) > 1:
        plant = st.selectbox("예시 식물", plants, format_func=lambda item: plant_name(item) or "기타 범주")
    samples = []
    for label in by_plant[plant]:
        photos = sorted(path for path in (SAMPLES / label).iterdir()
                        if path.is_file() and path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"})
        if photos:
            samples.append((label, photos[0]))
    for start in range(0, len(samples), 4):
        row = samples[start:start + 4]
        for column, (label, sample) in zip(st.columns(len(row), gap="small"), row):
            with column:
                st.image(str(sample), width="stretch")
                st.button(condition_name(label), key=f"example_{label}", width="stretch",
                          on_click=choose_sample, args=(sample,))


def choose_sample(sample=None):
    st.session_state.sample = sample
    st.session_state.upload_revision = st.session_state.get("upload_revision", 0) + 1


def show_prediction(label_scores, threshold=MIN_MODEL_SCORE):
    label, score = label_scores[0]
    if should_abstain(score, threshold):
        st.warning(f"**{ABSTAIN_TITLE}**\n\n{RETAKE_MESSAGE}")
        return
    disease = TOMATO_DISEASES.get(label)
    status = health_status(label)
    st.html(f"""
    <div class="prediction">
      <div class="prediction-label">{status}</div>
      <strong>{escape(display_name(label))}</strong>
      <span>{score:.1%} <small>모델 점수</small></span>
    </div>
    """)
    st.markdown("#### 모델 점수 분포")
    for result_label, probability in label_scores[:5]:
        st.progress(probability, text=f"{display_name(result_label)} · {probability:.1%}")
    caption = "모델 점수는 지원 범주 사이의 상대 점수입니다."
    if len(label_scores) > 5:
        caption = f"전체 {len(label_scores)}개 범주 중 상위 5개를 표시합니다. {caption}"
    st.caption(caption)
    if disease:
        st.markdown("#### 특징과 참고 정보")
        st.write(disease.description)
        st.link_button("미네소타대학교 농업지도 자료 ↗", disease.reference)


@st.cache_data
def model_threshold(path, model_revision, profile_revision):
    return load_threshold(path)


def diagnosis(reports):
    left, right = st.columns(2, gap="large", border=True)
    with left:
        st.markdown("### 사진 입력")
        st.caption("잎 한 장이 화면을 채우는 사진을 선택하세요.")
        available = {}
        for model in MODEL_NAMES:
            for filename in ("model.pt", "model.onnx"):
                path = ARTIFACTS / model / filename
                if path.is_file():
                    available[model] = path
                    break
        model, revision, predictor = None, None, None
        threshold = MIN_MODEL_SCORE
        device = "cpu"
        if available:
            preferred = max(available, key=lambda item: reports.get(item, {}).get("validation_macro_f1", -1))
            model = st.selectbox("분석 모델", list(available), index=list(available).index(preferred),
                                 format_func=MODEL_NAMES.get)
            try:
                path = available[model]
                is_onnx = path.suffix == ".onnx"
                gpu_available = not is_onnx and cuda_available()
                device = st.selectbox("실행 장치", list(DEVICE_LABELS) if gpu_available else ["cpu"],
                                      format_func=DEVICE_LABELS.get, disabled=not gpu_available)
                if is_onnx:
                    st.caption("ONNX 모델은 CPU에서 실행됩니다.")
                elif not gpu_available:
                    st.caption("GPU를 사용하려면 NVIDIA 드라이버와 CUDA 지원 PyTorch가 필요합니다.")
                revision = path.stat().st_mtime_ns
                predictor = load_predictor(path, revision, device)
                if device == "cuda":
                    name = cuda_device_name()
                    if name:
                        st.caption(f"사용 중인 GPU · {name}")
                profile = threshold_path(path)
                if profile.is_file():
                    threshold = model_threshold(path, revision, profile.stat().st_mtime_ns)
                st.caption(f"판별 점수 기준 {threshold:.0%}")
            except (OSError, RuntimeError, ValueError, KeyError, TypeError, AttributeError, EOFError, ImportError,
                    pickle.UnpicklingError):
                if device == "cuda":
                    st.error("GPU에서 모델을 불러올 수 없습니다. CUDA 환경을 확인하거나 CPU를 선택하세요.")
                else:
                    st.error("모델을 읽을 수 없습니다. 학습 결과 파일을 확인해 주세요.")
        else:
            st.info("학습된 모델이 필요합니다. 저장소에서 `python -m leafcheck.train`을 실행해 주세요.")

        labels = predictor.labels if predictor is not None else []
        if labels:
            with st.expander(f"이 모델의 지원 범주 · {len(labels)}개"):
                st.text("\n".join(display_name(label) for label in labels))

        uploaded = st.file_uploader(
            "잎 사진", type=["jpg", "jpeg", "png", "webp"],
            label_visibility="collapsed", key=f"upload_{st.session_state.get('upload_revision', 0)}",
        )
        selection = st.session_state.get("sample")
        if selection and selection.parent.name not in labels:
            st.session_state.pop("sample", None)
            selection = None
        image, digest = None, None
        try:
            if uploaded is not None:
                content = uploaded.getvalue()
            elif selection is not None:
                content = selection.read_bytes()
                st.caption("선택한 예시 사진을 사용합니다.")
            else:
                content = None
            if content is not None:
                image = read_image(BytesIO(content))
                digest = hashlib.sha256(content).hexdigest()
        except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError):
            st.error("이미지를 읽을 수 없습니다. 2,500만 픽셀 이하의 JPG, PNG 또는 WEBP 파일을 선택하세요.")

        quality_issue = photo_quality_issue(image) if image is not None else None
        profile_revisions = tuple(path.stat().st_mtime_ns if path.is_file() else None
                                  for path in (INPUT_PROFILE, INPUT_ENCODER))
        signature = (digest, model, revision, device, profile_revisions, threshold)
        if st.button("잎 사진 분석", type="primary", width="stretch",
                     disabled=image is None or predictor is None or quality_issue is not None):
            try:
                with st.spinner("잎 사진을 분석하고 있습니다."):
                    rejected = False
                    if profile_revisions[0] is not None:
                        try:
                            detector = load_input_detector(INPUT_PROFILE, INPUT_ENCODER, profile_revisions)
                            if detector.labels == set(labels):
                                rejected = detector.rejects(image)
                            else:
                                st.warning("이 모델과 일치하는 미지원 입력 검사 기준이 없습니다.")
                        except (OSError, ValueError, RuntimeError, ImportError, KeyError, EOFError, BadZipFile):
                            st.warning("미지원 입력 검사 기준을 불러오지 못했습니다.")
                    scores = None if rejected else predictor.predict(image)
                    st.session_state.prediction = (signature, scores)
            except (OSError, RuntimeError, ValueError):
                st.session_state.pop("prediction", None)
                st.error("모델을 읽거나 실행할 수 없습니다. 학습 결과 파일을 확인해 주세요.")

        if selection is not None:
            st.button("예시 선택 해제", on_click=choose_sample)
        sample_picker(labels)

    with right:
        st.markdown("### 분석 결과")
        if image is not None:
            preview = image.copy()
            preview.thumbnail((600, 350))
            st.image(preview, caption="입력 이미지")
        result = st.session_state.get("prediction")
        if quality_issue:
            st.warning(f"**사진 품질 확인**\n\n{PHOTO_QUALITY_MESSAGES[quality_issue]}")
        elif image is not None and result is not None and result[0] == signature:
            if result[1] is None:
                st.warning("**미지원 입력 의심**\n\n지원 범주의 참고 사진과 차이가 큽니다. "
                           "지원 식물의 잎 한 장이 화면을 채우게 다시 찍어 주세요.")
            else:
                show_prediction(result[1], threshold)
        elif image is not None:
            st.info("사진이 준비됐습니다. 사진 입력 영역에서 **잎 사진 분석**을 누르세요.")
        else:
            st.html("""
            <div class="empty-state">
              <div class="empty-mark" aria-hidden="true">◎</div>
              <strong>분석할 사진을 선택하세요</strong>
              <span>잎 사진을 입력하면<br>모델이 예측한 식물과 상태를 확인할 수 있습니다.</span>
            </div>
            """)


PERFORMANCE_METRICS = ("보류 적용 전 정확도", "판별률", "판별 정확도")


def performance_points(model, accuracy, counts):
    rates = [(accuracy, f"{accuracy:.1%}", f"{accuracy:.1%}")]
    for numerator, denominator, empty_label in (
        ("judged", "total", "평가 사진 없음"),
        ("correct", "judged", "판별 0건"),
    ):
        if counts is None:
            rates.append((None, "미측정", "미측정"))
        elif counts[denominator]:
            rate = counts[numerator] / counts[denominator]
            rates.append((rate, f"{rate:.1%}", f"{rate:.1%} ({counts[numerator]}/{counts[denominator]}장)"))
        else:
            rates.append((None, empty_label, empty_label))
    return [{"model": model, "metric": metric, "rate": rate, "position": rate or 0, "label": label, "detail": detail}
            for metric, (rate, label, detail) in zip(PERFORMANCE_METRICS, rates)]


def performance_chart(points):
    if not points:
        return
    metric_order = list(PERFORMANCE_METRICS)
    st.vega_lite_chart(points, {
        "description": "모델별 보류 적용 전 정확도, 판별률, 판별 정확도를 비교하는 가로 막대 그래프",
        "height": 76 * len({point["model"] for point in points}),
        "encoding": {
            "x": {"field": "position", "type": "quantitative", "title": None, "scale": {"domain": [0, 1]},
                  "axis": {"format": ".0%", "values": [0, .25, .50, .75, 1]}},
            "y": {"field": "model", "type": "nominal", "title": None, "sort": list(MODEL_NAMES.values()),
                  "axis": {"labelFontSize": 13, "labelLimit": 160}},
            "yOffset": {"field": "metric", "type": "nominal", "sort": metric_order},
            "tooltip": [
                {"field": "model", "title": "모델"},
                {"field": "metric", "title": "지표"},
                {"field": "detail", "title": "결과"},
            ],
        },
        "layer": [
            {
                "transform": [{"filter": "isValid(datum.rate) && datum.rate > 0"}],
                "mark": {"type": "bar", "cornerRadiusEnd": 4},
                "encoding": {
                    "color": {"field": "metric", "type": "nominal", "title": None,
                              "scale": {"domain": metric_order, "range": ["#24674f", "#7277a0", "#b36a36"]},
                              "legend": {"orient": "top", "columns": 2, "labelLimit": 160}},
                },
            },
            {
                "mark": {"type": "text", "fontSize": 11,
                         "align": {"expr": "datum.position > 0.82 ? 'right' : 'left'"},
                         "dx": {"expr": "datum.position > 0.82 ? -6 : 5"},
                         "color": {"expr": "datum.position > 0.82 ? '#ffffff' : '#475869'"}},
                "encoding": {"text": {"field": "label", "type": "nominal"}},
            },
        ],
    }, theme=None)


def metric_columns(report, by_class, prefix=""):
    averages = by_class.get("macro avg", {})
    columns = {}
    for key, label in DETAIL_METRICS:
        value = report.get(f"{prefix}{key}")
        if value is None and key.startswith("macro_"):
            value = averages.get(key.removeprefix("macro_"))
        columns[label] = f"{value:.4f}" if value is not None else "미측정"
    return columns


def field_performance():
    if not FIELD_REPORT.is_file():
        return
    st.markdown("### 현장 사진 평가")
    try:
        report = json.loads(FIELD_REPORT.read_text(encoding="utf-8"))
        models = report["models"]
        points = [point for key, result in models.items()
                  for point in performance_points(MODEL_NAMES[key], result["accuracy"], result.get("decision"))]
        rows = [{
            "모델": MODEL_NAMES[key],
            "정확도": f"{result['accuracy']:.1%}",
            "평가 사진": report.get("count"),
            **metric_columns(result, result.get("per_class", {})),
        } for key, result in models.items()]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        st.warning("현장 사진 평가 파일을 읽을 수 없습니다.")
        return
    performance_chart(points)
    st.dataframe(rows, hide_index=True, width="stretch")


def performance(reports):
    st.markdown("### CNN과 MobileNetV2 비교")
    st.caption("판별률은 전체 평가 사진 중 품질 검사와 모델 점수 기준을 모두 통과한 비율입니다. "
               "판별 정확도는 해당 사진 중 정답을 맞힌 비율입니다. 이 지표에는 미지원 입력 검사를 반영하지 않습니다.")
    st.caption(METRIC_EXPLANATION)
    if not reports:
        st.info("학습을 실행하면 정확도, Macro F1, 혼동 행렬이 여기에 표시됩니다.")
        field_performance()
        return
    performance_chart([point for key, report in reports.items()
                       for point in performance_points(MODEL_NAMES[key], report["test_accuracy"], report.get("test_decision"))])
    rows = [{
        "모델": MODEL_NAMES[key],
        "정확도": f"{report['test_accuracy']:.1%}",
        **metric_columns(report, report["classification_report"], "test_"),
        "테스트 이미지": report["split_sizes"]["test"],
        "파라미터": f"{report['parameters']:,}",
        "초기화": report["initialization"],
        "학습 시간(초)": report["training_seconds"],
    } for key, report in reports.items()]
    st.dataframe(rows, hide_index=True, width="stretch")
    st.caption("초기화 방식과 학습 가능한 파라미터 수도 결과에 영향을 줍니다.")
    model = st.selectbox("자세히 볼 모델", list(reports), format_func=MODEL_NAMES.get, key="report_model")
    report = reports[model]
    st.caption(f"검증 Macro F1 기준으로 선택한 에포크는 {report['best_epoch']}입니다.")
    left, right = st.columns(2)
    for column, file, label in (
        (left, "learning_curves.png", "학습 곡선"),
        (right, "confusion_matrix.png", "테스트 혼동 행렬"),
    ):
        with column:
            st.markdown(f"#### {label}")
            chart = ARTIFACTS / model / file
            if chart.is_file():
                st.image(str(chart), width="stretch")
    st.markdown("#### 범주별 성능")
    st.dataframe([{
        "범주": display_name(label),
        "정밀도": f"{report['classification_report'][label]['precision']:.3f}",
        "재현율": f"{report['classification_report'][label]['recall']:.3f}",
        "F1": f"{report['classification_report'][label]['f1-score']:.3f}",
        "이미지 수": int(report["classification_report"][label]["support"]),
    } for label in report["labels"]], hide_index=True, width="stretch")
    field_performance()


def main():
    st.set_page_config(page_title="LeafCheck | 식물 잎 건강 분석", page_icon="🌿", layout="wide")
    st.html(STYLE)
    st.html("""
    <div class="masthead">
      <div class="brand"><span class="brand-mark" aria-hidden="true"></span><strong>LeafCheck</strong></div>
      <span class="masthead-caption">식물 잎 건강 분석</span>
    </div>
    """)
    st.html(f"""
    <section class="hero">
      {hero_photo(ROOT / "assets/hero.jpg")}
      <div class="hero-content">
        <div class="hero-kicker">식물 잎 이미지 분석</div>
        <h1>잎 사진으로 살펴보는<br>식물의 건강</h1>
        <p>잎 사진 한 장을 올리면 모델이 학습한 범주에서<br>식물과 잎의 상태를 예측합니다.</p>
      </div>
    </section>
    """)
    reports = get_reports()
    analyze, evaluate = st.tabs(["사진 분석", "모델 성능"])
    with analyze:
        diagnosis(reports)
    with evaluate:
        performance(reports)
    st.caption("학습에 포함된 범주만 예측합니다. 현장 사진에서는 정확도가 낮아질 수 있으므로 참고용으로 사용하세요.")


if __name__ == "__main__":
    main()
