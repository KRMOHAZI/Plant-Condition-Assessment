"""Display plant and condition labels, with reference details where available."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Disease:
    name: str
    english: str
    healthy: bool
    description: str
    reference: str


TOMATO_DISEASES = {
    "Tomato___healthy": Disease(
        "정상", "Healthy", True,
        "정상 범주와 가장 유사합니다. 잎에 새 반점이나 황변이 생기는지 관찰해 보세요.",
        "https://extension.umn.edu/planting-and-growing-guides/growing-tomatoes",
    ),
    "Tomato___Early_blight": Disease(
        "겹무늬병", "Early blight", False,
        "오래된 아래쪽 잎부터 갈색 반점이 나타날 수 있습니다. 반점 안에 동심원 무늬가 "
        "생기고 주변이 노랗게 변하는 것이 대표적인 특징입니다.",
        "https://extension.umn.edu/disease-management/early-blight-tomato-and-potato",
    ),
    "Tomato___Leaf_Mold": Disease(
        "잎곰팡이병", "Leaf mold", False,
        "잎 윗면에 연한 노란 반점이, 같은 위치의 뒷면에는 올리브색 또는 갈색 곰팡이층이 "
        "나타날 수 있습니다. 습도가 높은 환경에서 흔합니다.",
        "https://extension.umn.edu/disease-management/tomato-leaf-mold",
    ),
    "Tomato___Septoria_leaf_spot": Disease(
        "셉토리아 잎반점병", "Septoria leaf spot", False,
        "잎에 가장자리가 짙고 가운데가 회백색인 작은 원형 반점이 여럿 생길 수 있습니다. "
        "반점 중심에는 작은 검은 점이 보이기도 합니다.",
        "https://extension.umn.edu/disease-management/tomato-leaf-spot-diseases",
    ),
}

PLANT_NAMES = {
    "Apple": "사과",
    "Blueberry": "블루베리",
    "Cherry_(including_sour)": "체리",
    "Corn_(maize)": "옥수수",
    "Grape": "포도",
    "Orange": "오렌지",
    "Peach": "복숭아",
    "Pepper,_bell": "피망",
    "Potato": "감자",
    "Raspberry": "라즈베리",
    "Soybean": "대두",
    "Squash": "호박",
    "Strawberry": "딸기",
    "Tomato": "토마토",
}


def label_parts(label):
    plant, _, condition = label.partition("___")
    if plant and condition:
        return plant, condition
    return None, label


def plant_name(plant):
    return PLANT_NAMES.get(plant, plant.replace("_", " ").strip()) if plant else ""


def condition_name(label):
    reference = TOMATO_DISEASES.get(label)
    if reference:
        return reference.name
    _, condition = label_parts(label)
    return "정상" if condition.casefold() == "healthy" else condition.replace("_", " ").strip()


def health_status(label):
    plant, condition = label_parts(label)
    if plant is None:
        return "예측 범주"
    return "정상 추정" if condition.casefold() == "healthy" else "질병·이상 의심"


def display_name(label):
    plant, _ = label_parts(label)
    condition = condition_name(label)
    return f"{plant_name(plant)} · {condition}" if plant else condition
