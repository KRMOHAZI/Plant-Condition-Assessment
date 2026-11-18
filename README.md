# LeafCheck

잎 사진으로 **식물 종류와 잎의 상태**를 예측하는 대학 기말 프로젝트입니다. 모델은 데이터의 범주 폴더에서 분류 대상을 읽습니다. Streamlit에서 사진을 업로드하거나 테스트 세트의 예시를 선택하면 모델 점수를 볼 수 있고, 상세 자료가 등록된 범주에는 질병 특징과 참고 링크도 표시합니다. 모델 성능 화면에서는 CNN과 MobileNetV2의 테스트 결과를 비교합니다.

## 설치와 실행

### Windows 설치 프로그램

[LeafCheck-Setup-1.6.0.exe 다운로드](https://github.com/KRMOHAZI/Plant-Condition-Assessment/raw/refs/heads/windows-download/LeafCheck-Setup-1.6.0.exe)

Windows 10/11 x64에서는 내려받은 `LeafCheck-Setup-<버전>.exe`를 더블클릭하고 설치 대상과 위치를 선택하세요. 기본값은 **현재 Windows 사용자만**이며, 관리자 승인 없이 `%LOCALAPPDATA%\Programs\LeafCheck`에 설치됩니다. **이 컴퓨터의 모든 사용자**를 선택하면 Windows 관리자 승인이 필요하며 기본 위치는 `%ProgramFiles%\LeafCheck`입니다.

설치가 끝나면 **바탕화면**이나 **시작 메뉴**에서 LeafCheck를 여세요. 사진을 열거나 끌어다 놓고 **잎 사진 분석하기**를 누르세요. 제거하려면 **설정 → 앱 → 설치된 앱 → LeafCheck → 제거**를 선택하세요.

Windows 앱은 첫 분석에서 PlantVillage 공개 사진 912장(14개 작물, 38개 식물·상태 범주)을 받아 CPU에서 PyTorch CNN을 처음부터 학습합니다. 화면에 다운로드와 학습 진행 상황을 표시합니다. 학습을 마치면 식물 종류와 정상·질병 후보, 모델 점수, 후보별 참고 사진을 보여 줍니다. 공개 사진은 원본 링크를 열 수 있습니다.

**정답 확인·정정**으로 저장한 사진은 다음 새 사진을 분석할 때 학습에 반영됩니다. 저장한 사례나 학습 설정이 그대로면 `%LOCALAPPDATA%\LeafCheck\image-cnn-v1.pt`에 저장된 모델을 재사용합니다. 학습에는 최소 두 종류의 식물·상태 범주가 필요합니다.

**온라인 자료로 학습**을 누르면 사진을 열기 전에도 누락된 기본 자료와 추가 PlantVillage 공개 사진을 모아 CNN을 갱신할 수 있습니다. 추가 사진은 한 번에 최대 152장씩 총 456장까지 수집하며 원본의 해시를 확인해 저장합니다. 추가 자료를 모두 받은 뒤에도 저장된 사진으로 반복 학습할 수 있습니다. 분류 범주와 학습 자료 설정이 맞으면 기존 모델 가중치에서 이어 학습합니다.

분석 결과 오른쪽의 **예측 박스 켜짐/꺼짐** 버튼으로 사진 위 표시를 전환할 수 있습니다. 박스는 Grad-CAM으로 구한 CNN의 강한 반응 영역이며 실제 병변 경계는 다를 수 있습니다.

앱 상단의 **설정**에서 학습 자료, 최대 사례 수, 학습 반복 횟수(기본 24회), 정규화 강도를 바꿀 수 있습니다. **PlantVillage 공개 사진**을 끄고 **내가 확인한 사진 반영**을 켜면 직접 확인한 사진으로만 학습합니다. 설정은 `%LOCALAPPDATA%\LeafCheck\analysis-settings.json`에 보관됩니다. 입력한 사진은 PC에서 처리하며 확인한 정답·축소 사진과 공개 사진 캐시는 `%LOCALAPPDATA%\LeafCheck\reference-library-v1.sqlite3`에 저장합니다.

기본 공개 사진 912장으로 학습한 데스크톱 CNN을 잎 단위로 분리한 PlantVillage 테스트 사진 342장에서 평가했습니다. 237장을 맞혔으며 정확도는 69.3%, Macro F1은 0.6816입니다. 별도 검증 세트에서 범주별 정답 사진 3장씩(총 114장)을 추가한 뒤 다시 학습하니, 같은 테스트에서 246장(71.9%)을 맞혔고 Macro F1은 0.7110이었습니다. 사진 조건과 추가한 정답의 품질에 따라 실제 사용 성능이 달라집니다. 결과 화면의 모델 점수는 후보 순위를 표시하고, 하단의 일치 건수는 사용자가 직접 확인한 첫 후보를 집계합니다.

앱을 열면 시작 창이 나타납니다. 본 창이 45초 안에 열리지 않으면 시작을 중단하고 실행 기록 위치를 안내합니다. 실행 기록의 기본 경로는 `%LOCALAPPDATA%\LeafCheck\Logs\startup.log`입니다. 이전 버전이 창 없이 실행 중이라면 작업 관리자에서 **LeafCheck**를 종료한 뒤 최신 설치 파일을 실행하세요.

설치 프로그램은 새 실행 환경을 별도 폴더에 준비한 뒤 적용합니다. 파일을 쓸 수 없거나 경로가 너무 길면 설치를 중단하고 문제 경로를 한 번 표시합니다.

이전에 설치 파일을 직접 삭제해 실행 파일이 사라진 경우, 설치 마법사에서 새 위치를 선택할 수 있습니다. 설치를 완료하면 바탕화면과 시작 메뉴의 기존 LeafCheck 바로가기도 새 위치를 가리킵니다.

설치 프로그램을 다시 만들려면 Go 1.23 이상, NSIS 3.11 이상과 Python 3.11 이상 및 Pillow를 준비한 후 저장소 폴더에서 아래 명령을 실행하세요. 빌드 시 Windows용 Python은 NuGet, 실행 패키지는 PyPI, CPU 런타임은 PyTorch에서 받습니다. 같은 PyTorch 휠이 이미 있으면 `--torch-wheel`에 파일 경로를 지정할 수 있습니다.

```bash
python -m pip install Pillow
python packaging/windows/build.py
```

출력은 `dist/LeafCheck-Setup-<버전>.exe`입니다. 새 버전을 배포할 때는 `packaging/windows/build.py`의 `APP_VERSION`을 올리고, 생성된 파일명 그대로 `windows-download` 브랜치에 올린 뒤 이 README의 다운로드 이름과 링크를 갱신합니다.

아래 CNN 및 MobileNetV2 학습 절차는 Streamlit에서 모델을 비교하는 실험에 사용합니다.

### Windows 앱에서 ChatGPT 계정 연결

1. 앱 상단의 말풍선 **AI 채팅**을 눌러 오른쪽 패널을 엽니다.
2. **내려받고 ChatGPT로 로그인**을 누릅니다. 공식 OpenAI Windows용 Codex 패키지(약 180MB)를 내려받아 무결성을 확인한 뒤 기본 브라우저에 로그인 화면을 엽니다.
3. Codex를 사용할 수 있는 ChatGPT 계정으로 로그인한 후 앱으로 돌아옵니다. **연결됨**이 표시되면 질문을 입력하고 **보내기** 또는 `Ctrl+Enter`를 누릅니다.

공식 Codex가 브라우저 로그인과 로그인 정보를 관리합니다. 다음 실행에서도 로그인 상태를 확인하며, **로그아웃**으로 연결을 해제할 수 있습니다. 채팅창 상단의 **+**로 대화를 시작하고, 목록에서 앱을 실행하는 동안 만든 대화로 전환할 수 있습니다. 확대 버튼을 누르면 채팅창이 분석 영역까지 넓어집니다. 입력창 아래 **Codex** 버튼으로 모델을 검색하고 선택한 모델이 지원하는 추론 수준을 설정할 수 있습니다. Codex에는 채팅에 입력한 텍스트만 전송하며 잎 사진의 CNN 분석은 PC에서 실행합니다.

### 개발 환경 설치

Python 3.10 이상이 필요합니다. 아래는 Linux/macOS용 CPU 설치 예시이며, Python 3.12로 검증했습니다. Windows에서는 가상 환경을 `.venv\Scripts\activate`로 활성화합니다. CUDA를 사용할 경우 환경에 맞는 PyTorch·torchvision을 설치한 뒤 나머지 요구 사항을 설치하세요.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install torch==2.8.0 torchvision==0.23.0 --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r requirements.txt
```

### 여러 식물 학습

PlantVillage 전체 ZIP에는 사과, 옥수수, 포도, 감자, 토마토 등 14개 작물의 총 38개 식물·상태 범주가 있습니다. ZIP을 지정하면 `raw/color/` 아래의 범주를 모두 읽고 잎 그룹 기준으로 분할합니다.

```bash
mkdir -p data
curl -fL https://codeload.github.com/spMohanty/PlantVillage-Dataset/zip/7f7ecc7e1eaca78107e3affe7cb5abd9427e139a -o data/plantvillage.zip
python -m leafcheck.prepare data/plantvillage.zip --output data/plantvillage-all
python -m leafcheck.train --data data/plantvillage-all --output artifacts/multiplant --epochs 8 --image-size 128
LEAFCHECK_ARTIFACTS=artifacts/multiplant LEAFCHECK_SAMPLES=data/plantvillage-all/test python -m streamlit run app.py
```

전체 ZIP은 용량이 큽니다. 짧은 실험을 하려면 데이터 준비 시 `--limit-per-class 60`을 추가해 범주당 사진 수를 줄일 수 있습니다.

클라우드에서 범주당 60장, 총 2,280장으로 4 에포크를 학습했습니다(`--image-size 96`). 테스트 사진 342장에서 CNN은 정확도 38.89%와 Macro F1 0.3545, MobileNetV2는 정확도 76.02%와 Macro F1 0.7546을 기록했습니다.

### 자체 데이터로 새 식물 추가

사진을 `train/`, `val/`, `test/`로 나눈 다음 각 분할에 동일한 범주 폴더를 만들고 사진을 넣으세요.

```text
data/my-plants/
├── train/
│   ├── Basil___healthy/
│   ├── Basil___leaf_spot/
│   └── Lettuce___healthy/
├── val/   (같은 범주 폴더)
└── test/  (같은 범주 폴더)
```

같은 잎에서 찍은 사진은 한 분할에만 넣으세요. 폴더 이름이 `식물이름___상태`이면 웹 화면에 식물과 상태가 함께 표시됩니다. 정상은 `healthy`로 표기하세요. `python -m leafcheck.train --data data/my-plants --output artifacts/my-plants`로 학습하고, 실행할 때 `LEAFCHECK_ARTIFACTS=artifacts/my-plants`와 `LEAFCHECK_SAMPLES=data/my-plants/test`를 사용하세요. 지원 식물과 상태는 학습에 포함시킨 범주에 따라 달라집니다.

### 빠른 토마토 데모

```bash
python -m leafcheck.prepare
python -m leafcheck.train --epochs 8 --image-size 128
python -m streamlit run app.py
```

ZIP 없이 `prepare`를 실행하면 이전 토마토 데모를 재현하도록 고정된 RGB 사진 1,440장과 잎 그룹 메타데이터가 `data/plantvillage`에 저장됩니다. 데이터 준비 명령은 기존 폴더를 덮어쓰지 않습니다. 기본 MobileNetV2 학습은 PyTorch의 ImageNet 가중치를 처음 한 번 받습니다.

웹에서 10MB 이하의 JPG·PNG·WEBP 파일을 업로드할 수 있습니다. 명령줄에서 같은 모델로 사진을 예측하려면 다음을 실행하세요.

```bash
python -m leafcheck.model /path/to/leaf.jpg --checkpoint artifacts/mobilenet_v2/model.pt
```

## 모델 학습 및 평가

- **데이터 분할** — PlantVillage 메타데이터의 잎 그룹을 범주 안에서 약 70/15/15로 분할합니다. 메타데이터에 없는 파일은 이름으로 묶으며, 정상 잎의 `GH_HL Leaf` 촬영 변형은 번호 기준으로 묶습니다.
- **CNN** — 합성곱 블록 네 개와 분류기를 무작위 초기화해 학습합니다.
- **MobileNetV2** — ImageNet 가중치를 불러와 특징 추출부를 고정하고 분류기를 학습합니다. `--from-scratch`를 사용하면 전체 모델을 무작위 초기화해 학습합니다.
- **평가** — 모델마다 검증 Macro F1이 가장 높은 에포크를 선택한 뒤 테스트 세트에서 정확도, Macro F1, 범주별 정밀도·재현율을 계산합니다. 앱의 기본 모델도 검증 Macro F1 기준으로 선택됩니다.
- **산출물** — `artifacts/<모델>/` 아래에 `model.pt`, `metrics.json`, `learning_curves.png`, `confusion_matrix.png`가 생성됩니다. 생성된 데이터와 산출물은 Git에서 제외됩니다.

## 토마토 데모 평가 결과

아래는 시드 42, 이미지 크기 128×128, 8 에포크로 학습한 결과입니다. PlantVillage 테스트 세트로 내부 성능을 측정했고, PlantDoc의 별도 테스트 폴더에서 지원하는 네 범주의 사진 34장으로 추가 점검했습니다.

| 모델 | PlantVillage 정확도 | PlantVillage Macro F1 | PlantDoc 정확도 | PlantDoc Macro F1 |
| --- | ---: | ---: | ---: | ---: |
| CNN | 96.67% (203/210) | 0.9661 | 32.35% (11/34) | 0.3083 |
| MobileNetV2 | 83.81% (176/210) | 0.8378 | 47.06% (16/34) | 0.3667 |

CNN은 PlantVillage 테스트에서 더 높은 정확도를 보였고, PlantDoc의 소규모 표본에서는 MobileNetV2가 더 많이 맞혔습니다. PlantDoc 결과는 촬영 조건이 달라지면 성능이 낮아질 수 있음을 보여줍니다. 모델 점수는 학습된 네 범주 간 상대 점수입니다. 다른 식물이나 지원 범주에 없는 병의 사진에서도 모델은 지원 범주 중 하나를 선택하므로 결과를 참고 정보로 사용하세요.

- 데이터와 잎 그룹 ([PlantVillage](https://github.com/spMohanty/PlantVillage-Dataset), [Mohanty et al. 2016](https://doi.org/10.3389/fpls.2016.01419))
- 별도 사진 점검 ([PlantDoc](https://github.com/pratikkayal/PlantDoc-Dataset), [Singh et al. 2020](https://doi.org/10.1145/3371158.3371196))
