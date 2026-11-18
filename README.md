# LeafCheck

토마토 잎 사진으로 **정상, 겹무늬병, 잎곰팡이병, 셉토리아 잎반점병** 중 가장 가능성이 높은 범주를 예측하는 대학 기말 프로젝트입니다. Streamlit 화면에서 사진을 업로드하거나 테스트 세트의 예시를 선택할 수 있습니다. 분석 화면은 모델 점수, 질병 특징, 참고 링크를 표시하고, 모델 성능 화면은 CNN과 MobileNetV2의 테스트 결과를 비교합니다.

## 설치와 실행

Python 3.10 이상이 필요합니다. 아래는 Linux/macOS용 CPU 설치 예시이며, Python 3.12로 검증했습니다. Windows에서는 가상 환경을 `.venv\Scripts\activate`로 활성화합니다. CUDA를 사용할 경우 환경에 맞는 PyTorch·torchvision을 설치한 뒤 나머지 요구 사항을 설치하세요.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install torch==2.8.0 torchvision==0.23.0 --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r requirements.txt
python -m leafcheck.prepare
python -m leafcheck.train --epochs 8 --image-size 128
python -m streamlit run app.py
```

`prepare`는 저장소에 기록된 목록을 사용해 PlantVillage의 고정 커밋에서 원본 RGB 사진 1,440장과 잎 그룹 메타데이터를 내려받습니다. 저장 위치는 `data/plantvillage`입니다. 동일 폴더를 덮어쓰지 않으므로 다른 실험에는 `--output`을 지정하세요. 데이터 준비에는 GitHub 원본 파일 접근이 필요하며, 기본 MobileNetV2 학습은 PyTorch의 ImageNet 가중치를 처음 한 번 받습니다.

웹에서 10MB 이하의 JPG·PNG·WEBP 파일을 업로드할 수 있습니다. 명령줄에서 같은 모델로 사진을 예측하려면 다음을 실행하세요.

```bash
python -m leafcheck.model /path/to/leaf.jpg --checkpoint artifacts/mobilenet_v2/model.pt
```

## 모델 학습 및 평가

- **데이터 분할** — PlantVillage 메타데이터의 잎 그룹을 클래스 안에서 약 70/15/15로 분할합니다. 메타데이터에 없는 파일은 이름으로 묶으며, 정상 잎의 `GH_HL Leaf` 촬영 변형은 번호 기준으로 묶습니다. 이 실행에서 학습 1,022장, 검증 208장, 테스트 210장을 사용했습니다.
- **CNN** — 합성곱 블록 네 개와 분류기를 무작위 초기화해 학습합니다.
- **MobileNetV2** — ImageNet 가중치를 불러와 특징 추출부를 고정하고 분류기를 학습합니다. `--from-scratch`를 사용하면 전체 모델을 무작위 초기화해 학습합니다.
- **평가** — 모델마다 검증 Macro F1이 가장 높은 에포크를 선택한 뒤 테스트 세트에서 정확도, Macro F1, 범주별 정밀도·재현율을 계산합니다. 앱의 기본 모델도 검증 Macro F1 기준으로 선택됩니다.
- **산출물** — `artifacts/<모델>/` 아래에 `model.pt`, `metrics.json`, `learning_curves.png`, `confusion_matrix.png`가 생성됩니다. 생성된 데이터와 산출물은 Git에서 제외됩니다.

전체 PlantVillage ZIP을 가지고 있다면 `python -m leafcheck.prepare /path/to/archive.zip --output data/full`로 같은 네 범주의 전체 사진을 준비할 수 있습니다. `python -m leafcheck.train --data data/full --output artifacts/full`로 별도 학습하세요. 자체 데이터로 실험할 경우 `train/`, `val/`, `test/` 각각에 동일한 이름의 범주별 폴더를 두면 됩니다. 앱에서 별도 모델 폴더를 보려면 `LEAFCHECK_ARTIFACTS`를 설정하세요.

## 결과 해석

아래는 시드 42, 이미지 크기 128×128, 8 에포크로 학습한 결과입니다. PlantVillage 테스트 세트로 내부 성능을 측정했고, PlantDoc의 별도 테스트 폴더에서 지원하는 네 범주의 사진 34장으로 추가 점검했습니다.

| 모델 | PlantVillage 정확도 | PlantVillage Macro F1 | PlantDoc 정확도 | PlantDoc Macro F1 |
| --- | ---: | ---: | ---: | ---: |
| CNN | 96.67% (203/210) | 0.9661 | 32.35% (11/34) | 0.3083 |
| MobileNetV2 | 83.81% (176/210) | 0.8378 | 47.06% (16/34) | 0.3667 |

CNN은 PlantVillage 테스트에서 더 높은 정확도를 보였고, PlantDoc의 소규모 표본에서는 MobileNetV2가 더 많이 맞혔습니다. PlantDoc 결과는 촬영 조건이 달라지면 성능이 낮아질 수 있음을 보여줍니다. 모델 점수는 학습된 네 범주 간 상대 점수입니다. 다른 식물이나 지원 범주에 없는 병의 사진에서도 모델은 지원 범주 중 하나를 선택하므로 결과를 참고 정보로 사용하세요.

- 데이터와 잎 그룹 ([PlantVillage](https://github.com/spMohanty/PlantVillage-Dataset), [Mohanty et al. 2016](https://doi.org/10.3389/fpls.2016.01419))
- 별도 사진 점검 ([PlantDoc](https://github.com/pratikkayal/PlantDoc-Dataset), [Singh et al. 2020](https://doi.org/10.1145/3371158.3371196))
