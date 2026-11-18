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

import streamlit as st
from PIL import Image, UnidentifiedImageError

from leafcheck import MODEL_NAMES
from leafcheck.diseases import (
    TOMATO_DISEASES, condition_name, display_name, health_status, label_parts, plant_name,
)
from leafcheck.images import read_image

ROOT = Path(__file__).resolve().parent
ARTIFACTS = Path(os.environ.get("LEAFCHECK_ARTIFACTS", ROOT / "artifacts"))
SAMPLES = Path(os.environ.get("LEAFCHECK_SAMPLES", ROOT / "data/plantvillage/test"))
STYLE = ROOT / "assets/style.css"


@st.cache_resource
def load_predictor(path, revision):
    if path.suffix == ".onnx":
        from leafcheck.onnx_predictor import OnnxPredictor

        return OnnxPredictor(path)

    import torch

    from leafcheck.model import Predictor

    torch.set_num_threads(min(4, torch.get_num_threads()))
    return Predictor.from_checkpoint(path)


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


def show_prediction(label_scores):
    label, score = label_scores[0]
    disease = TOMATO_DISEASES.get(label)
    status = health_status(label)
    st.html(f"""
    <div class="prediction">
      <div class="prediction-label">{status}</div>
      <strong>{escape(display_name(label))}</strong>
      <span>{score:.1%} <small>모델 점수</small></span>
    </div>
    """)
    if score < 0.6:
        st.warning("여러 범주에 점수가 분산되어 있습니다. 잎 한 장이 선명하게 보이는 사진으로 다시 시도해 보세요.")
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
        if available:
            preferred = max(available, key=lambda item: reports.get(item, {}).get("validation_macro_f1", -1))
            model = st.selectbox("분석 모델", list(available), index=list(available).index(preferred),
                                 format_func=MODEL_NAMES.get)
            try:
                revision = available[model].stat().st_mtime_ns
                predictor = load_predictor(available[model], revision)
            except (OSError, RuntimeError, ValueError, KeyError, TypeError, AttributeError, EOFError, ImportError,
                    pickle.UnpicklingError):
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

        signature = (digest, model, revision)
        if st.button("잎 사진 분석", type="primary", width="stretch", disabled=image is None or predictor is None):
            try:
                with st.spinner("잎 사진을 분석하고 있습니다."):
                    st.session_state.prediction = (signature, predictor.predict(image))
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
        if image is not None and result is not None and result[0] == signature:
            show_prediction(result[1])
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


def performance(reports):
    st.markdown("### CNN과 MobileNetV2 비교")
    if not reports:
        st.info("학습을 실행하면 정확도, Macro F1, 혼동 행렬이 여기에 표시됩니다.")
        return
    rows = [{
        "모델": MODEL_NAMES[key],
        "정확도": f"{report['test_accuracy']:.2%}",
        "Macro F1": f"{report['test_macro_f1']:.4f}",
        "테스트 이미지": report["split_sizes"]["test"],
        "파라미터": f"{report['parameters']:,}",
        "초기화": report["initialization"],
        "학습 시간(초)": report["training_seconds"],
    } for key, report in reports.items()]
    st.dataframe(rows, hide_index=True, width="stretch")
    st.caption("Macro F1은 각 범주의 F1 점수에 같은 가중치를 줍니다. 초기화 방식과 학습 가능한 파라미터 수도 결과에 영향을 줍니다.")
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
