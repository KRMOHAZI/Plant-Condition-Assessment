"""Streamlit interface for leaf photo prediction and model evaluation."""

import base64
import hashlib
import json
import os
import pickle
from html import escape
from io import BytesIO
from pathlib import Path

import streamlit as st
import torch
from PIL import Image, UnidentifiedImageError

from leafcheck.diseases import TOMATO_DISEASES, display_name
from leafcheck.model import MODEL_NAMES, Predictor, read_image

ROOT = Path(__file__).resolve().parent
ARTIFACTS = Path(os.environ.get("LEAFCHECK_ARTIFACTS", ROOT / "artifacts"))
SAMPLES = Path(os.environ.get("LEAFCHECK_SAMPLES", ROOT / "data/plantvillage/test"))
STYLE = ROOT / "assets/style.css"


@st.cache_resource
def load_predictor(path, revision):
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


def sample_picker():
    samples = {}
    for label in TOMATO_DISEASES:
        photos = sorted(path for path in (SAMPLES / label).glob("*") if path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"})
        if photos:
            samples[label] = photos[0]
    if not samples:
        return
    st.markdown("#### 예시 사진")
    st.caption("테스트 세트에서 가져온 잎 사진으로 분석을 체험하세요.")
    for column, (label, sample) in zip(st.columns(len(samples), gap="small"), samples.items()):
        with column:
            st.image(str(sample), width="stretch")
            st.button(display_name(label), key=f"example_{label}", width="stretch",
                      on_click=choose_sample, args=(sample,))


def choose_sample(sample=None):
    st.session_state.sample = sample
    st.session_state.upload_revision = st.session_state.get("upload_revision", 0) + 1


def show_prediction(label_scores):
    label, score = label_scores[0]
    disease = TOMATO_DISEASES.get(label)
    status = "정상 추정" if disease and disease.healthy else "질병 의심" if disease else "예측 범주"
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
    for result_label, probability in label_scores:
        st.progress(probability, text=f"{display_name(result_label)} · {probability:.1%}")
    st.caption("모델 점수는 지원 범주 사이의 상대 점수입니다.")
    if disease:
        st.markdown("#### 특징과 참고 정보")
        st.write(disease.description)
        st.link_button("미네소타대학교 농업지도 자료 ↗", disease.reference)


def diagnosis(reports):
    left, right = st.columns(2, gap="large", border=True)
    with left:
        st.markdown("### 사진 입력")
        st.caption("토마토 잎 한 장이 화면을 채우는 사진을 선택하세요.")
        uploaded = st.file_uploader(
            "잎 사진", type=["jpg", "jpeg", "png", "webp"],
            label_visibility="collapsed", key=f"upload_{st.session_state.get('upload_revision', 0)}",
        )
        selection = st.session_state.get("sample")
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

        available = {
            model: ARTIFACTS / model / "model.pt" for model in MODEL_NAMES
            if (ARTIFACTS / model / "model.pt").is_file()
        }
        model, revision, signature = None, None, None
        if available:
            preferred = max(available, key=lambda item: reports.get(item, {}).get("validation_macro_f1", -1))
            model = st.selectbox("분석 모델", list(available), index=list(available).index(preferred),
                                 format_func=MODEL_NAMES.get)
            revision = available[model].stat().st_mtime_ns
            signature = (digest, model, revision)
        else:
            st.info("학습된 모델이 필요합니다. 저장소에서 `python -m leafcheck.train`을 실행해 주세요.")

        if st.button("잎 사진 분석", type="primary", width="stretch", disabled=image is None or model is None):
            try:
                with st.spinner("잎 사진을 분석하고 있습니다."):
                    predictor = load_predictor(available[model], revision)
                    st.session_state.prediction = (signature, predictor.predict(image))
            except (OSError, RuntimeError, ValueError, KeyError, TypeError, AttributeError, EOFError, pickle.UnpicklingError):
                st.session_state.pop("prediction", None)
                st.error("모델을 읽거나 실행할 수 없습니다. 학습 결과 파일을 확인해 주세요.")

        if selection is not None:
            st.button("예시 선택 해제", on_click=choose_sample)
        st.divider()
        sample_picker()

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
              <span>직접 업로드하거나 예시 사진을 선택하면<br>예측 범주와 잎의 특징을 확인할 수 있습니다.</span>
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
        <div class="hero-kicker">토마토 잎 이미지 분석</div>
        <h1>잎 사진으로 살펴보는<br>토마토의 건강</h1>
        <p>토마토 잎 사진 한 장을 올리면 정상 여부와<br>세 가지 질병의 가능성을 확인할 수 있습니다.</p>
      </div>
    </section>
    """)
    reports = get_reports()
    analyze, evaluate = st.tabs(["사진 분석", "모델 성능"])
    with analyze:
        diagnosis(reports)
    with evaluate:
        performance(reports)
    st.caption("지원 범주 · 정상, 겹무늬병, 잎곰팡이병, 셉토리아 잎반점병. 현장 사진에서는 정확도가 낮아질 수 있으므로 참고용으로 사용하세요.")


if __name__ == "__main__":
    main()
