# LeafCheck

LeafCheck는 잎 사진으로 **식물 종류와 잎의 상태**를 예측하는 대학 기말 프로젝트입니다. PlantVillage의 식물 이름과 병명을 한국어로 표시하고, 등록된 범주에는 질병 특징과 참고 자료도 제공합니다. 지원 범주는 사용 중인 모델의 학습 데이터에 따라 달라집니다.

| 사용 목적 | 시작하기 |
| --- | --- |
| Windows에서 잎 사진 분석 및 온라인 학습 | [Windows 설치 프로그램 1.9.1](#windows-설치-프로그램) |
| 웹에서 토마토 예시 사진 분석 및 CNN·MobileNetV2 비교 | [개발 환경 설치](#개발-환경-설치) → [빠른 토마토 데모](#빠른-토마토-데모) |
| 실제 사진으로 성능 확인 | [PlantDoc 평가](#현장-사진-평가용-파일럿) 또는 [직접 촬영한 사진 평가](#직접-촬영한-사진으로-별도-평가하기) |
| 기말 프로젝트의 실험 조건·결과·오분류 사례 확인 | [최종 보고서 다운로드 (Word)](https://github.com/KRMOHAZI/Plant-Condition-Assessment/raw/3591cae094aa175d40825da3b7abc37d50fc02e4/docs/LeafCheck_Final_Report.docx) |

### Windows 1.9.1에서 사용할 수 있는 기능

- **식물과 잎 상태 판별** — 식물 종류를 자동으로 추정하거나 직접 지정하면 해당 식물의 잎 상태를 비교합니다. 점수가 낮으면 판별을 보류하고, 사용자가 확인하거나 정정한 사진을 다음 학습에 반영할 수 있습니다.
- **학습 자료** — 토마토와 딸기는 PlantVillage 공개 사진 2,304장(기본 288장과 온라인 추가 2,016장)을 사용합니다. 단풍나무·은행나무·소나무·감은 사용자가 정답을 확인해 저장한 사진으로 학습합니다.
- **실행 장치** — 사진 분석은 CPU 또는 GPU(DirectML)를 선택할 수 있고, 온라인 학습은 CPU에서 실행합니다. GPU 모델명은 설정에서 확인합니다.

## 설치와 실행

### Windows 설치 프로그램

[LeafCheck-Setup-1.9.1.exe 다운로드](https://github.com/KRMOHAZI/Plant-Condition-Assessment/blob/windows-download/LeafCheck-Setup-1.9.1.exe)

GitHub 파일 페이지에서 **Download raw file**을 눌러 설치 파일을 받으세요.

Windows 10/11 x64에서는 내려받은 `LeafCheck-Setup-<버전>.exe`를 더블클릭하고 설치 대상과 위치를 선택하세요. 기본값은 **현재 Windows 사용자만**이며, 관리자 승인 없이 `%LOCALAPPDATA%\Programs\LeafCheck`에 설치됩니다. **이 컴퓨터의 모든 사용자**를 선택하면 Windows 관리자 승인이 필요하며 기본 위치는 `%ProgramFiles%\LeafCheck`입니다.

설치가 끝나면 **바탕화면**이나 **시작 메뉴**에서 LeafCheck를 여세요. 사진을 열거나 끌어다 놓고 **잎 사진 분석하기**를 누르세요. 제거하려면 **설정 → 앱 → 설치된 앱 → LeafCheck → 제거**를 선택하세요.

#### 사진 분석과 온라인 학습

현재 Windows 앱 소스의 지원 식물은 **토마토, 딸기, 단풍나무, 은행나무, 소나무, 감**입니다. 기본 설정에서 첫 분석에 사용하는 PlantVillage 공개 사진은 토마토와 딸기의 12개 식물·상태 범주, 288장입니다. 단풍나무·은행나무·소나무·감은 사용자가 정답으로 저장한 사진에서 학습합니다. 화면에 다운로드·학습 진행률과 예측 후보별 점수 및 참고 사진이 표시됩니다.

**식물 종류**에서 기본값인 **자동 판별**을 사용하면, CNN이 같은 식물에 속한 상태 점수를 합쳐 식물을 먼저 선택합니다. 결과에 현재 모델이 학습한 **자동 판별 범위**가 표시됩니다. 종류를 알고 있다면 직접 지정할 수 있습니다. 잎 상태는 선택된 식물에서 학습한 상태끼리 비교합니다. 식물 점수나 잎 상태 점수가 60%에 미치지 못하면 해당 단계에서 판별을 보류합니다. 자동 판별에는 학습한 식물이 두 종류 이상 필요하고, 잎 상태 판별에는 해당 식물의 상태 범주가 두 가지 이상 필요합니다.

**정답 확인·정정**에서 여섯 식물 중 하나를 선택하고 잎 상태를 저장합니다. 목록에 없는 잎 상태는 직접 입력할 수 있습니다. 내 사진을 학습에 사용하는 설정에서는 저장한 사례가 다음 분석에 반영됩니다. 기존 기록은 로컬에 보관하며, 현재 지원하는 식물의 기록만 학습에 사용합니다. 저장한 사례나 학습 설정이 그대로면 `%LOCALAPPDATA%\LeafCheck\image-cnn-v1.pt`의 호환 모델을 재사용합니다. 학습에는 최소 두 종류의 식물·상태 범주가 필요합니다.

**온라인 자료로 학습**을 누르면 사진을 열기 전에도 누락된 기본 자료와 추가 PlantVillage 공개 사진을 모아 CNN을 갱신할 수 있습니다. 기본 288장과 온라인 추가 2,016장으로 **총 2,304장**이며, 한 번 실행할 때 빠진 기본 자료와 추가 사진 최대 480장을 받습니다. 기존 684장을 받은 경우 남은 사진부터 이어받습니다. 추가 자료를 모두 받은 뒤에도 저장된 사진으로 반복 학습할 수 있습니다. 분류 범주와 학습 자료 설정이 맞으면 기존 모델 가중치에서 이어 학습합니다.

신규 1,620장은 공식 PlantVillage 저장소의 고정 리비전에서 토마토·딸기의 원본 RGB 사진과 라벨을 사용했습니다. 동일 잎 그룹과 중복 사진을 걸러 기존 학습·평가 자료와 겹치지 않게 선별했고, 앱은 다운로드한 원본의 SHA-256을 목록과 비교한 뒤 저장합니다. 12개 범주 중 정상 딸기는 100장, 다른 범주는 200~201장입니다. 자료의 수집 조건은 PlantVillage와 같으며, 현장 사진 성능은 별도로 평가합니다. [PlantVillage 원본](https://github.com/spMohanty/PlantVillage-Dataset/tree/7f7ecc7e1eaca78107e3affe7cb5abd9427e139a)

확대 효과를 비교하기 위해 684장과 2,304장으로 각각 CPU에서 8에포크씩 새로 학습했습니다. 배치 크기는 32, 입력은 64×64, 시드는 42였습니다. AdamW의 초기 학습률은 0.002, 가중치 감쇠는 0.0005로 두고 코사인 스케줄로 학습률을 0.0003까지 낮췄습니다. 두 학습 목록에 없는 잎 그룹에서 PlantVillage 사진을 범주당 12장씩 골라 144장으로 평가했습니다.

| 보류 적용 전 평가 지표 | 684장 학습 | 2,304장 학습 |
| --- | ---: | ---: |
| PlantVillage 144장 · 식물과 상태를 모두 맞힌 비율 | 81.9% (118/144) | 88.9% (128/144) |
| PlantVillage 144장 · Macro F1 | 0.815 | 0.889 |
| PlantDoc 현장 토마토 26장 · 식물 종류를 맞힌 비율 | 76.9% (20/26) | 84.6% (22/26) |
| PlantDoc 현장 토마토 26장 · 식물과 상태를 모두 맞힌 비율 | 11.5% (3/26) | 15.4% (4/26) |

분석 결과 오른쪽의 **예측 박스 켜짐/꺼짐** 버튼으로 사진 위 표시를 전환할 수 있습니다. 박스는 Grad-CAM으로 구한 CNN의 강한 반응 영역이며 실제 병변 경계는 다를 수 있습니다.

앱 상단의 **설정**에서 학습 자료, 최대 사례 수, 학습 반복 횟수(기본 24회), 정규화 강도를 바꿀 수 있습니다. **PlantVillage 공개 사진**을 끄고 **내가 확인한 사진 반영**을 켜면 직접 확인한 사진으로만 학습합니다. 설정은 `%LOCALAPPDATA%\LeafCheck\analysis-settings.json`에 보관됩니다. 입력한 사진은 PC에서 처리하며 확인한 정답·축소 사진과 공개 사진 캐시는 `%LOCALAPPDATA%\LeafCheck\reference-library-v1.sqlite3`에 저장합니다.

최대 학습 사례는 새 설정에서 기본 2,304장이고 3,072장까지 선택할 수 있습니다. 이전에 2,304장보다 작은 한도를 저장했다면 **설정 → 분류기 → 최대 학습 사례**에서 값을 올려 전체 공개 자료를 학습에 사용할 수 있습니다. 공개 사진 2,304장과 내가 확인한 사진을 함께 쓰려면 3,072장을 선택할 수 있습니다. 학습에 사용하는 사진을 늘리면 학습 시간도 늘어날 수 있습니다.

**온라인 자료로 학습** 버튼 위에 공개 사진 저장 진행률과 다음 실행에서 받을 최대 장수가 표시됩니다. 다운로드 중에는 이번에 확인한 장수와 실제 새로 저장한 장수를 따로 보여 줍니다. 연결이 끊기거나 앱을 닫아도 저장을 마친 사진은 남아 있어, 다음 온라인 학습에서 미저장 사진을 이어받습니다.

지원 범위 변경 전에는 온라인 자료 확대 효과를 보기 위해 이전 한도 1,024장과 확대 후 공개 자료 2,128장으로 각각 4에포크 학습했습니다. 두 학습 목록에 없는 잎 그룹에서 범주당 8장씩 고른 PlantVillage 사진 304장에서 최고 후보 정확도는 47.0%에서 55.6%로, Macro F1은 0.4306에서 0.5317로 올랐습니다. 판별 보류를 적용하기 전의 별도 실험입니다.

**온라인 자료로 학습**을 마치면 결과 화면에 **모델 성능**이 표시됩니다. 학습 목록에 없는 토마토와 딸기 잎 그룹에서 범주당 3장씩 최대 36장을 사용하며, 앱에 정답으로 저장한 동일 사진은 평가에서 제외합니다. 식물 종류 정확도와 판별률을 잎 상태 지표와 따로 표시합니다. 식물·상태 조합의 정밀도·재현율·F1 범주 평균과 RMSE·MAE도 확인할 수 있습니다. 첫 학습은 새 모델의 성능을 표시하고, 다음부터는 같은 사진과 같은 범주 목록으로 이전·새 모델을 비교합니다. 평가 사진을 모두 받지 못한 경우에도 학습을 완료할 수 있습니다. 평가 사진은 받은 뒤 로컬에 저장합니다.

**이전 모델 복원**을 누르면 마지막 온라인 학습 직전의 호환 모델로 한 단계 돌아갈 수 있습니다. 복원한 모델은 다음 사진 분석에도 사용되며, 온라인 학습을 다시 실행하거나 학습 설정을 변경하면 모델을 갱신할 수 있습니다. 저장한 사진과 정답 기록은 유지됩니다.

#### Windows 개발 환경과 실행 장치

Windows 설치판에서는 **설정 → 분류기 → 실행 장치 → GPU (DirectML)**를 선택해 사진 분석에 GPU를 사용할 수 있습니다. DirectX 12를 지원하는 그래픽 장치와 드라이버가 필요합니다. GPU 모델명은 설정에서 확인할 수 있습니다. 메인 사진 화면에는 분석·학습 장치 유형이 표시됩니다.

Windows 앱의 실행 장치는 **CPU**와 **GPU (DirectML)** 중에서 선택합니다. 온라인 학습은 CPU에서 진행됩니다. 이전 버전에서 CUDA를 선택했다면 CPU 설정으로 열리며, 호환 장치가 있으면 설정에서 DirectML을 선택할 수 있습니다.

Windows에서 소스를 직접 실행하려면 Python 3.12 가상 환경에 CPU용 PyTorch와 Windows 앱 의존성을 설치합니다. PowerShell에서 저장소 루트로 이동해 실행하세요.

```powershell
python -m pip install torch==2.8.0 --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r packaging/windows/requirements.txt
$env:PYTHONPATH = (Get-Location).Path
python packaging/windows/desktop.py
```

#### 데스크톱 평가 기록

지원 범위 변경 전, 기본 공개 사진 912장으로 학습한 데스크톱 CNN을 잎 단위로 분리한 PlantVillage 테스트 사진 342장에서 평가했습니다. 237장을 맞혔으며 정확도는 69.3%, Macro F1은 0.6816입니다. 별도 검증 세트에서 범주별 정답 사진 3장씩(총 114장)을 추가한 뒤 다시 학습하니, 같은 테스트에서 246장(71.9%)을 맞혔고 Macro F1은 0.7110이었습니다. 사진 조건과 추가한 정답의 품질에 따라 실제 사용 성능이 달라집니다. 결과 화면의 모델 점수는 후보 순위를 표시하고, 하단의 일치 건수는 사용자가 직접 확인한 첫 후보를 집계합니다.

#### 시작 문제 해결

앱을 열면 시작 창이 나타납니다. 본 창이 45초 안에 열리지 않으면 시작을 중단하고 실행 기록 위치를 안내합니다. 실행 기록의 기본 경로는 `%LOCALAPPDATA%\LeafCheck\Logs\startup.log`입니다. 이전 버전이 창 없이 실행 중이라면 작업 관리자에서 **LeafCheck**를 종료한 뒤 최신 설치 파일을 실행하세요.

설치 프로그램은 새 실행 환경을 별도 폴더에 준비한 뒤 적용합니다. 파일을 쓸 수 없거나 경로가 너무 길면 설치를 중단하고 문제 경로를 한 번 표시합니다.

이전에 설치 파일을 직접 삭제해 실행 파일이 사라진 경우, 설치 마법사에서 새 위치를 선택할 수 있습니다. 설치를 완료하면 바탕화면과 시작 메뉴의 기존 LeafCheck 바로가기도 새 위치를 가리킵니다.

#### 설치 프로그램 빌드

설치 프로그램을 다시 만들려면 Go 1.23 이상, NSIS 3.11 이상과 Python 3.11 이상 및 Pillow를 준비한 후 저장소 폴더에서 아래 명령을 실행하세요. 빌드 시 Windows용 Python은 NuGet, 실행 패키지는 PyPI, CPU 런타임은 PyTorch에서 받습니다. 같은 PyTorch 휠이 이미 있으면 `--torch-wheel`에 파일 경로를 지정할 수 있습니다.

```bash
python -m pip install Pillow
python packaging/windows/build.py
```

출력은 `dist/LeafCheck-Setup-<버전>.exe`입니다. 새 버전을 배포할 때는 `packaging/windows/build.py`의 `APP_VERSION`을 올리고, 생성된 파일명 그대로 `windows-download` 브랜치에 올립니다. 배포 브랜치에는 최신 설치 파일을 한 개만 유지합니다. GitHub 파일 한도를 넘는 설치 파일은 Git LFS로 저장합니다. 배포 후 이 README의 다운로드 이름과 링크를 갱신합니다.

1.9.1 설치 파일의 SHA-256은 `132b6c1a7b012395ef45631e146fb980a0c0b32068c852286d326c329de5b652`입니다.

### Windows 앱에서 ChatGPT 계정 연결

1. 앱 상단의 말풍선 **AI 채팅**을 눌러 오른쪽 패널을 엽니다.
2. **내려받고 ChatGPT로 로그인**을 누릅니다. 공식 OpenAI Windows용 Codex 패키지(약 180MB)를 내려받아 무결성을 확인한 뒤 기본 브라우저에 로그인 화면을 엽니다.
3. Codex를 사용할 수 있는 ChatGPT 계정으로 로그인한 후 앱으로 돌아옵니다. **연결됨**이 표시되면 질문을 입력하고 **보내기** 또는 `Ctrl+Enter`를 누릅니다.

공식 Codex가 브라우저 로그인과 로그인 정보를 관리합니다. 다음 실행에서도 로그인 상태를 확인하며, **로그아웃**으로 연결을 해제할 수 있습니다. 채팅창 상단의 **+**로 대화를 시작하고, 목록에서 앱을 실행하는 동안 만든 대화로 전환할 수 있습니다. 확대 버튼을 누르면 채팅창이 분석 영역까지 넓어집니다. 입력창 아래 **Codex** 버튼으로 모델을 검색하고 선택한 모델이 지원하는 추론 수준을 설정할 수 있습니다. Codex에는 채팅에 입력한 텍스트만 전송하며 잎 사진의 CNN 분석은 PC에서 실행합니다.

## 웹 앱과 모델 개발

### 개발 환경 설치

Python 3.10 이상이 필요합니다. 아래는 Python 3.12와 Linux에서 검증한 CPU 설치 예시입니다. Windows PowerShell에서는 가상 환경을 `.\.venv\Scripts\Activate.ps1`로 활성화합니다. macOS에서는 가상 환경을 만든 뒤 기본 PyPI에서 `python -m pip install -r requirements.txt`로 설치하세요.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install torch==2.8.0 torchvision==0.23.0 --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r requirements.txt
```

NVIDIA GPU를 사용하려면 호환 드라이버가 설치된 환경에서 CPU 휠 설치 명령 대신 다음 명령을 사용한 뒤 `requirements.txt`를 설치하세요. 이미 CPU 휠을 설치했다면 새 가상 환경에서 진행하세요. 마지막 명령의 출력이 `True`이면 PyTorch가 CUDA GPU를 감지한 상태입니다.

```bash
python -m pip install torch==2.8.0 torchvision==0.23.0 --index-url https://download.pytorch.org/whl/cu128
python -c "import torch; print(torch.cuda.is_available())"
```

학습 CLI의 `--device auto`는 기본값이며 사용 가능한 CUDA GPU를 자동 선택합니다. `--device cpu`나 `--device cuda`로 장치를 지정할 수 있습니다. Streamlit의 **실행 장치**는 CPU가 기본값이고, CUDA를 사용할 수 있을 때 PyTorch 모델의 **GPU (CUDA)**를 선택할 수 있습니다. ONNX 모델은 CPU에서 실행됩니다.

### 빠른 토마토 데모

토마토의 정상, 겹무늬병, 잎곰팡이병, 셉토리아 잎반점병을 지원하는 1에포크 데모입니다. 설치를 마친 뒤 저장소 루트에서 실행하세요.

```bash
python -m leafcheck.prepare --output data/tomato-demo --limit-per-class 30
python -m leafcheck.train --data data/tomato-demo --output artifacts/tomato-demo --device cpu --epochs 1 --image-size 64
LEAFCHECK_ARTIFACTS=artifacts/tomato-demo LEAFCHECK_SAMPLES=data/tomato-demo/test python -m streamlit run app.py
```

ZIP 없이 실행하는 `prepare`는 고정된 RGB 사진 1,440장과 잎 그룹 메타데이터를 받습니다. 이 예시의 `--limit-per-class 30`은 분할별로 사진을 골라 범주당 학습 21장, 검증 4장, 테스트 4장을 저장합니다. 데이터 준비 명령은 새 폴더를 만들므로, 이미 준비한 경우 학습 명령부터 실행하세요. 기본 MobileNetV2 학습은 PyTorch의 ImageNet 가중치를 처음 한 번 받습니다.

Windows PowerShell에서는 위 실행 명령의 환경 변수를 아래처럼 설정합니다.

```powershell
$env:LEAFCHECK_ARTIFACTS = "artifacts/tomato-demo"
$env:LEAFCHECK_SAMPLES = "data/tomato-demo/test"
python -m streamlit run app.py
```

웹에서 10MB 이하의 JPG·PNG·WEBP 파일을 업로드할 수 있습니다. PlantVillage 범주의 식물 이름과 병명은 한국어로 표시되며, 사용자 정의 범주는 폴더 이름을 바탕으로 표시됩니다. 명령줄에서도 같은 모델로 한국어 결과를 확인할 수 있습니다. 원본 체크포인트 라벨이 필요한 경우 `--raw-labels`를 추가하세요.

```bash
python -m leafcheck.model /path/to/leaf.jpg --checkpoint artifacts/tomato-demo/mobilenet_v2/model.pt --device cpu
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

## 모델 학습 및 평가

### 학습 설정과 데이터 분할

| 항목 | 웹 실험 `leafcheck.train` 기본값 | Windows 온라인 학습 기본값 |
| --- | --- | --- |
| 학습·검증·테스트 | PlantVillage의 잎 그룹을 범주별로 약 70%·15%·15%로 나눕니다. 빠른 토마토 데모는 사진 기준 84장·16장·16장입니다. | 공개 사진은 기본 288장과 추가 2,016장, 검증 세트는 사용하지 않으며, 테스트는 분리한 잎 그룹에서 최대 36장입니다. 실제 학습 장수는 저장 자료와 설정에 따라 달라집니다. |
| 에포크 | 12회, 빠른 토마토 데모는 1회 | 24회, 12회·36회 선택 가능 |
| 배치 크기 | 32 | 32 |
| 학습률 | 0.001 고정 | 새 학습 0.002, 이어서 학습 0.001로 시작해 코사인 스케줄로 0.0003까지 감소 |
| 최적화 알고리즘 | AdamW, 가중치 감쇠 0.01 | AdamW, 가중치 감쇠 기본 0.0005 또는 강하게 설정 시 0.01 |
| 손실 함수 | 교차 엔트로피 | 범주별 가중치를 적용한 교차 엔트로피, 라벨 평활화 0.05 |
| 입력 크기·학습 시드 | 160×160, 시드 42. 빠른 토마토 데모는 64×64 | 64×64, 최초 시드 42. 이어서 학습할 때는 42에 이전 학습 횟수를 더합니다. |
| 모델 선택 및 평가 | 검증 Macro F1이 가장 높은 에포크를 선택하고, 동점이면 검증 손실이 낮은 모델로 테스트합니다. | 마지막 에포크의 모델을 저장합니다. 온라인 학습 뒤 학습에 사용하지 않은 사진에서 이전·새 모델을 평가합니다. |

위 표는 학습 코드의 기본 설정입니다. 1.9.1 설치판의 온라인 학습 결과는 최대 36장의 별도 평가 사진을 사용합니다. 위에서 소개한 144장 평가는 공개 학습 자료 확대 효과를 측정하기 위해 별도로 실행한 실험입니다.

- **잎 그룹 기준** — PlantVillage 메타데이터에 없는 파일은 이름으로 묶으며, 정상 잎의 `GH_HL Leaf` 촬영 변형은 번호 기준으로 묶습니다.
- **웹 CNN** — 합성곱 블록 네 개와 분류기를 무작위 초기화해 학습합니다. Windows 설치판의 온라인 학습은 별도의 소형 CNN을 사용합니다.
- **MobileNetV2** — ImageNet 가중치를 불러와 특징 추출부를 고정하고 분류기를 학습합니다. `--from-scratch`를 사용하면 전체 모델을 무작위 초기화해 학습합니다.
- **평가** — 모델마다 검증 Macro F1이 가장 높은 에포크를 선택한 뒤 테스트 세트에서 정확도, 범주별 및 Macro 정밀도·재현율·F1, RMSE, MAE를 계산합니다. 웹 앱의 **모델 성능**에서 확인할 수 있습니다. Macro는 평가 사진이 있는 범주에 같은 가중치를 줍니다. RMSE·MAE는 각 범주의 예측 확률과 정답(해당 범주 1, 나머지 0)의 차이를 전체 사진과 범주에 대해 계산하며, 낮을수록 좋습니다. 기존 결과에서 확률 오차가 `미측정`이면 웹 학습이나 현장 평가 명령을 다시 실행하세요.
- **산출물** — `--output`으로 지정한 폴더의 모델별 하위 폴더에 `model.pt`, `metrics.json`, `learning_curves.png`, `confusion_matrix.png`가 생성됩니다. 생성된 데이터와 산출물은 Git에서 제외됩니다.

| 웹 실행 환경 변수 | 용도 | 기본 경로 |
| --- | --- | --- |
| `LEAFCHECK_ARTIFACTS` | 체크포인트와 학습 결과가 든 폴더 | `artifacts/` |
| `LEAFCHECK_SAMPLES` | 범주별 예시 사진 폴더 | `data/plantvillage/test/` |
| `LEAFCHECK_FIELD_REPORT` | **모델 성능**의 현장 사진 평가 보고서 | 모델 폴더의 `field-eval.json` |

## 토마토 데모 평가 결과

아래는 사진 수 제한을 두지 않은 토마토 데이터로 두 웹 모델을 시드 42, 이미지 크기 128×128, 8에포크로 학습한 실험 기록입니다. PlantVillage 테스트 세트에서 내부 성능을 측정했고, PlantDoc 테스트 폴더의 네 범주 사진 34장으로 추가 점검했습니다. 두 정확도는 보류 기준 적용 전 최고 후보로 계산했습니다.

| 모델 | PlantVillage 정확도 | PlantVillage Macro F1 | PlantDoc 정확도 | PlantDoc Macro F1 |
| --- | ---: | ---: | ---: | ---: |
| CNN | 96.67% (203/210) | 0.9661 | 32.35% (11/34) | 0.3083 |
| MobileNetV2 | 83.81% (176/210) | 0.8378 | 47.06% (16/34) | 0.3667 |

CNN은 PlantVillage 테스트에서 더 높은 정확도를 보였고, PlantDoc의 소규모 표본에서는 MobileNetV2가 더 많이 맞혔습니다. 촬영 조건이 달라지면 성능도 달라질 수 있습니다. 모델 점수는 학습된 범주 안에서의 상대값이므로 분석 결과는 참고 정보로 사용하세요.

- 데이터와 잎 그룹 ([PlantVillage](https://github.com/spMohanty/PlantVillage-Dataset), [Mohanty et al. 2016](https://doi.org/10.3389/fpls.2016.01419))
- 별도 사진 점검 ([PlantDoc](https://github.com/pratikkayal/PlantDoc-Dataset), [Singh et al. 2020](https://doi.org/10.1145/3371158.3371196))

## 현장 사진 평가용 파일럿

위의 PlantDoc 34장 평가를 바탕으로 사진을 검토해 **겹무늬병 8장, 잎곰팡이병 4장, 셉토리아 잎반점병 8장, 정상 6장**을 골랐습니다. 안내 슬라이드와 합성 이미지, 흰색·검은색 배경의 분리 잎을 제외했습니다. 같은 잎으로 추정한 앞뒷면은 한 장만 남겼습니다. [매니페스트](leafcheck/plantdoc_field.tsv)에 원본 경로, 범주, SHA-256, 제외 사유를 기록했습니다. `-`는 평가에 포함한 사진입니다.

자료는 웹에서 수집된 Cropped-PlantDoc 테스트 사진이며, 촬영 장소와 식물 개체 ID는 제공되지 않습니다. 출처는 [PlantDoc 원본과 CC BY 4.0 라이선스](https://github.com/pratikkayal/PlantDoc-Dataset/tree/5467f6012d78d1c446145d5f582da6096f852ae8)입니다.

```bash
python -m leafcheck.field_eval prepare
python -m leafcheck.field_eval evaluate --artifacts artifacts/tomato-demo --output artifacts/tomato-demo/field-eval.json
```

첫 명령은 출처가 고정된 26장을 내려받아 SHA-256을 확인하고 `data/plantdoc-field/test`에 저장합니다. 두 번째 명령은 같은 사진에 두 모델을 실행합니다. `--artifacts`에 지정한 폴더에는 토마토 4개 범주를 지원하는 `cnn/model.pt`와 `mobilenet_v2/model.pt`가 필요합니다. 이미 준비한 클라우드 데모를 사용한다면 `--artifacts`와 `--output`의 모델 폴더를 `artifacts/cloud-demo`로 바꾸세요.

결과 파일 `artifacts/tomato-demo/field-eval.json`에는 두 모델의 보류 적용 전 정확도, 정밀도·재현율·F1의 범주 평균, RMSE·MAE, 범주별 성능, 혼동 행렬, 판별 건수, 사진별 정답과 예측이 들어갑니다. 빠른 토마토 데모를 실행하면 **모델 성능** 탭의 **현장 사진 평가**에서 지표를 비교할 수 있습니다. 혼동 행렬은 행이 정답이고 열이 예측이며, 행과 열의 순서는 보고서의 `labels`를 따릅니다.

### 판별 보류

Streamlit의 **모델 성능**은 전체 평가 사진 중 결과가 표시된 비율인 **판별률**과, 결과가 표시된 사진 중 정답 비율인 **판별 정확도**를 보류 적용 전 정확도와 함께 가로 막대 그래프로 보여 줍니다. 막대에 마우스를 올리면 해당 지표의 세부 값을 볼 수 있습니다. 두 지표에는 사진 품질 검사와 모델 점수 기준을 모두 반영합니다. 이전 평가 파일은 새 지표를 `미측정`으로, 판별 결과가 없는 평가에서는 판별 정확도를 `판별 0건`으로 표시합니다.

현장 사진 평가를 함께 표시하려면 평가 명령에 `--output <모델 폴더>/field-eval.json`을 지정하세요. 다른 위치에 있으면 Streamlit을 시작할 때 `LEAFCHECK_FIELD_REPORT`에 보고서 경로를 지정하세요.

웹과 데스크톱 앱은 사진을 열면 먼저 중앙 영역의 밝기와 선명도를 검사합니다. 기준을 완화해 밝기나 초점이 다소 부족한 사진도 분석할 수 있게 했습니다. 매우 심한 저조도, 과노출, 흐림을 감지하면 분석 버튼을 비활성화하고 해당 문제에 맞는 재촬영 방법을 표시합니다. 품질 검사를 통과한 뒤에는 아래의 모델 점수 기준을 적용합니다. 품질 검사는 간단한 영상 지표를 사용하므로 배경과 잎의 무늬에 따라 결과가 달라질 수 있습니다.

웹과 데스크톱 앱은 최고 모델 점수가 기준 미만이면 **판별 보류**와 재촬영 안내를 표시합니다. 기본 기준은 60%입니다. 예측 CLI도 보류 상태를 JSON의 `"status": "abstained"`로 출력합니다. `--raw-labels`는 평가나 연동에 쓸 원본 라벨과 점수를 출력합니다.

60%는 기존 낮은 점수 경고를 바탕으로 한 초기 기준입니다. 1에포크 데모 모델로 PlantDoc 파일럿 26장을 비교했을 때 CNN은 26장, MobileNetV2는 24장을 보류했습니다. 모델 점수는 학습한 범주 사이의 상대값이라, 미지원 작물이나 잎이 없는 사진도 기준을 넘을 수 있습니다.

#### 모델별 보류 기준 검증

PlantDoc 검증 사진 48장에서 30~90% 기준을 5%p 간격으로 비교합니다. 기본 조건은 **판별 8건 이상과 판별 정확도 60% 이상**입니다. 이 조건을 충족하는 후보 중 가장 많은 사진을 판별한 기준을 선택합니다. 조건을 충족한 기준이 없으면 60%를 사용합니다. 선택한 기준은 별도 파일럿 26장에서도 평가합니다. 현재 실험의 데모 및 보강 모델은 모두 60%를 유지했습니다.

```bash
python -m leafcheck.field_eval prepare
python -m leafcheck.calibrate --prepare
python -m leafcheck.calibrate --artifacts artifacts/tomato-demo
```

결과는 모델 폴더의 `abstention-calibration.json`에 저장됩니다. 결과를 적용하려면 같은 명령에 `--apply`를 추가합니다. Streamlit과 예측 CLI는 체크포인트 해시가 일치하는 파일에서 기준을 읽습니다. 데스크톱의 온라인 학습 모델은 기본 60%를 사용합니다. 새 기준을 적용한 뒤 현장 성능 화면을 갱신하려면 `leafcheck.field_eval evaluate`를 다시 실행하세요. 검증 사진은 [출처 목록](leafcheck/plantdoc_calibration.tsv)에 기록했습니다.

### 자주 혼동한 병의 학습 데이터 보강

1에포크 데모에서 두 모델 모두 잎곰팡이병·셉토리아 잎반점병을 자주 놓쳤고, 겹무늬병을 정상으로 자주 예측했습니다. PlantDoc의 학습 폴더에서 세 병의 사진을 12장씩 선별했습니다. 잎을 가까이 찍은 사진, 실제 배경과 조명이 포함된 사진을 골랐고, 합성 자료와 평가 후보 34장 또는 기존 데이터의 유사 중복 후보를 제외했습니다. 원본 경로와 해시는 [학습 사진 매니페스트](leafcheck/plantdoc_training.tsv)에 기록했습니다.

아래 명령은 기존 학습·검증·테스트 폴더를 새 위치에 복사하고 학습 폴더에만 36장을 추가합니다. 동일한 시드, 4에포크, 64픽셀 입력으로 두 실험을 실행했습니다. 온보딩의 축소 PlantVillage 데모를 기준으로 학습 사진이 84장에서 120장으로 늘었습니다.

```bash
python -m leafcheck.field_training --base data/tomato-demo --output data/plantvillage-field-boost
python -m leafcheck.train --data data/tomato-demo --device cpu --epochs 4 --image-size 64 --output artifacts/field-baseline
python -m leafcheck.train --data data/plantvillage-field-boost --device cpu --epochs 4 --image-size 64 --output artifacts/field-boost
python -m leafcheck.field_eval evaluate --artifacts artifacts/field-baseline --output artifacts/field-baseline-eval.json
python -m leafcheck.field_eval evaluate --artifacts artifacts/field-boost --output artifacts/field-boost-eval.json
```

| 모델 | 파일럿 정확도 전 → 후 | Macro F1 전 → 후 | 보류 전 → 후 |
| --- | ---: | ---: | ---: |
| CNN | 30.8% → 30.8% | 0.2500 → 0.2517 | 26장 → 26장 |
| MobileNetV2 | 30.8% → 38.5% | 0.2536 → 0.2936 | 22장 → 23장 |

정확도와 Macro F1은 보류를 적용하기 전 최고 점수 예측으로 계산했습니다. MobileNetV2의 셉토리아 잎반점병 정답은 8장 중 3장에서 6장으로 늘었고, 정상 정답은 6장 중 2장에서 1장으로 줄었습니다. 파일럿은 보강할 범주를 고를 때 사용했으며, PlantDoc의 촬영 장소와 개체 ID는 제공되지 않습니다. 이 결과는 같은 소규모 파일럿에서의 비교이며, 개체 단위로 분리한 직접 촬영 세트에서 후속 검증을 할 수 있습니다.

### 결과 분석

토마토 4개 범주의 **1에포크 웹 데모 MobileNetV2**를 PlantDoc 파일럿 26장으로 다시 평가했습니다. 아래 사례에는 사진 품질 검사와 최고 점수 60% 기준만 적용했습니다. [평가 사진 출처와 정답 라벨](leafcheck/plantdoc_field.tsv)

| 구분 | 사진 | 정답 | 모델 최고 후보 | 평가 결과와 해석 |
| --- | --- | --- | --- | --- |
| 성공 | `IMG_1246.jpg` | 정상 | 정상 67.9% | 정답을 표시했습니다. 잎 한 장이 화면 대부분을 차지해 잎의 형태와 색을 보기 쉽습니다. |
| 실패 · 판별 보류 | `RARZ4.jpg` | 셉토리아 잎반점병 | 셉토리아 잎반점병 44.6% | 최고 후보가 정답과 일치했지만 기준 미달로 결과를 보류했습니다. 사진에는 반점이 있는 여러 잎과 줄기가 함께 보입니다. |
| 오분류 · 잘못된 결과 표시 | `Shoemaker_7068.JPG.jpg` | 겹무늬병 | 정상 61.9% | 기준을 통과해 정상으로 잘못 표시했습니다. 녹색 잎에 국소적인 갈색 반점이 보이며, 병반 확대 입력이 오분류를 줄이는지는 추가 실험이 필요합니다. |

MobileNetV2는 보류 전 **9/26장(34.6%)**을 맞혔습니다. 60% 기준을 적용하면 **2/26장(7.7%)**만 판별했고, 그중 **1/2장(50.0%)**이 정답이었습니다. 겹무늬병 8장 중 4장은 보류 전 최고 후보가 정상이었습니다. 표의 오분류 사례는 그중 하나이며, 점수 기준을 통과해도 병든 잎을 정상으로 표시할 수 있음을 보여줍니다. 판별 정확도는 판별률과 함께 해석해야 합니다.

별도의 **Windows용 데스크톱 CNN 실험**에서는 학습 사진을 684장에서 2,304장으로 늘렸을 때 PlantVillage 평가 정확도가 **81.9%에서 88.9%**로 올랐습니다. PlantDoc 토마토 사진에서는 식물 종류 정답이 **20/26장에서 22/26장**으로, 식물과 상태를 모두 맞힌 수가 **3/26장에서 4/26장**으로 늘었습니다. 자료 확대 효과는 PlantVillage 평가에서 더 뚜렷했고, 현장 사진에서는 식물 종류 판별보다 상태 판별이 더 어려웠습니다. [데스크톱 실험 설정](#사진-분석과-온라인-학습)

### 한계점과 개선 방향

| 확인한 한계 | 개선 방향과 검증 방법 |
| --- | --- |
| 현장 사진에는 복잡한 배경, 겹친 잎, 크기가 작은 병반이 들어갑니다. 소형 입력으로 줄였을 때 병반의 세부 특징이 약해질 수 있습니다. | 여러 장소·조명에서 찍은 사진과 초기 병반 사례를 보강합니다. 전체 사진 입력과 잎을 잘라 확대하는 입력을 같은 테스트 세트에서 비교하고, 병별 재현율과 정상으로 잘못 표시한 건수를 확인합니다. |
| 공개 데스크톱 학습 자료는 토마토와 딸기에 집중돼 있습니다. 단풍나무·은행나무·소나무·감은 사용자가 확인한 정답 사진에 의존합니다. | 네 식물의 종류가 확인된 사진을 먼저 모아 종류별 성능을 측정하고, 전문가나 신뢰할 수 있는 출처가 확인한 병명 라벨로 상태 학습 자료를 보강합니다. 식물 종류 정확도와 상태별 F1을 따로 평가합니다. |
| PlantDoc 파일럿은 토마토 26장으로 작고 촬영 장소·식물 개체 ID가 없습니다. 이 표본을 학습 보강에 필요한 범주를 고르는 데도 사용했습니다. | 새 장소에서 직접 찍은 사진에 개체 ID와 라벨 확인 방법을 기록합니다. 학습·검증·테스트에 서로 다른 개체를 배정하고, 손대지 않은 별도 테스트 세트에서 Macro F1과 병별 재현율을 확인합니다. |
| 60% 기준을 넘어서는 오분류가 있었습니다. 현재 미지원 입력 검사에도 놓치는 사례가 있습니다. | 별도 검증 세트에서 모델별 기준을 조정하고, 미지원 식물과 비식물 사진을 포함해 독립 테스트를 진행합니다. 판별률·판별 정확도, 미지원 입력 검출률, 병든 잎을 정상으로 표시한 건수를 함께 비교합니다. |

### 직접 촬영한 사진으로 별도 평가하기

- `data/field-local/test/<범주>/`에 사진을 모읍니다. 범주 폴더 이름에는 `Tomato___Early_blight`, `Tomato___Leaf_Mold`, `Tomato___Septoria_leaf_spot`, `Tomato___healthy`를 사용합니다. 사진마다 파일명, 식물 개체 ID, 촬영 장소와 날짜, 라벨 확인 방법을 별도 표에 남깁니다.
- 평가용 식물은 학습·검증에 사용한 개체와 분리합니다. 같은 개체에서 여러 장을 찍었다면 대표 사진 한 장을 골라, 사진 수가 많은 개체가 지표에 더 크게 반영되는 일을 줄입니다. 판별이 어려운 사진은 라벨을 확인할 때까지 별도 폴더에 보관합니다.
- `python -m leafcheck.field_eval evaluate --data data/field-local/test --artifacts artifacts/tomato-demo --output artifacts/field-local-eval.json`으로 직접 촬영 세트를 별도 평가합니다.

### 미지원 입력 감지

Streamlit은 사진 품질 검사 뒤, 사진이 지원 범주의 참고 사진과 충분히 비슷한지 확인합니다. 기준 아래이면 **미지원 입력 의심**을 표시하고 병명 결과를 보류합니다. MobileNetV2 특징을 사용하며 기준 파일은 해당 체크포인트에 연결됩니다. CNN과 MobileNetV2의 지원 범주가 같으면 같은 기준 파일을 사용합니다.

보강 학습 사진을 준비한 환경에서 다음 명령으로 빠른 토마토 데모에 사용할 기준 파일을 만들 수 있습니다. 다른 체크포인트를 쓸 경우 그 체크포인트가 지원하는 범주의 학습 사진으로 다시 만드세요.

```bash
python -m leafcheck.input_detection --artifacts artifacts/tomato-demo --reference data/plantvillage-field-boost/train
LEAFCHECK_ARTIFACTS=artifacts/tomato-demo LEAFCHECK_SAMPLES=data/tomato-demo/test python -m streamlit run app.py
```

이 명령은 `input-profile.npz`를 만듭니다. 기준 파일이 없으면 품질 검사와 모델 점수 기준으로 판별합니다. 보고서의 판별률과 판별 정확도는 품질 검사와 모델 점수 기준으로 계산되므로, 미지원 입력 검사를 사용하는 웹 앱의 실제 판별률과 다를 수 있습니다.

초기 기준으로 PlantVillage 지원 사진 16장 중 0장과 PlantDoc 지원 사진 26장 중 4장이 걸러졌습니다. PlantDoc의 사과·감자·옥수수·포도 32장 중 11장, 미지원 토마토 역병 8장 중 3장, 건물·꽃 예시 2장 중 2장이 걸러졌습니다. 작물이 달라도 생김새가 비슷하면 통과할 수 있고, 지원 작물이라도 촬영 조건이 다르면 보류될 수 있습니다.
