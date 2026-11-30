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
    "Ginkgo": "은행나무",
    "Maple": "단풍나무",
    "Orange": "오렌지",
    "Peach": "복숭아",
    "Persimmon": "감",
    "Pine": "소나무",
    "Pepper,_bell": "피망",
    "Potato": "감자",
    "Raspberry": "라즈베리",
    "Soybean": "대두",
    "Squash": "호박",
    "Strawberry": "딸기",
    "Tomato": "토마토",
}

DESKTOP_PLANTS = ("Tomato", "Strawberry", "Maple", "Ginkgo", "Pine", "Persimmon")
DESKTOP_PLANT_ALIASES = {
    **{plant.casefold(): plant for plant in DESKTOP_PLANTS},
    **{PLANT_NAMES[plant]: plant for plant in DESKTOP_PLANTS},
    "감나무": "Persimmon",
}

GINKGO_LEAF_SPOT = "Ginkgo___잎반점병"
GINKGO_LEAF_SPOT_NAME = "잎반점병(점무늬병)"
DESKTOP_FEEDBACK_LABELS = frozenset({
    "Strawberry___잿빛곰팡이병",
    "Strawberry___흰가루병",
    "Strawberry___탄저병",
    "Strawberry___점무늬병",
    "Strawberry___시들음병",
    "Maple___타르반점병",
    "Maple___탄저병",
    "Maple___흰가루병",
    GINKGO_LEAF_SPOT,
    "Pine___잎녹병",
    "Pine___잎떨림병",
    "Pine___붉은띠잎마름병",
    "Persimmon___둥근무늬낙엽병",
    "Persimmon___모무늬낙엽병",
    "Persimmon___흰가루병",
})
DESKTOP_FEEDBACK_ALIASES = {
    "Ginkgo___점무늬병": GINKGO_LEAF_SPOT,
    f"Ginkgo___{GINKGO_LEAF_SPOT_NAME}": GINKGO_LEAF_SPOT,
    "Ginkgo___잎반점병_(점무늬병)": GINKGO_LEAF_SPOT,
}

PLANTVILLAGE_DISEASE_NAMES = {
    "Apple___Apple_scab": "검은별무늬병",
    "Apple___Black_rot": "검은썩음병",
    "Apple___Cedar_apple_rust": "붉은별무늬병",
    "Cherry_(including_sour)___Powdery_mildew": "흰가루병",
    "Corn_(maize)___Cercospora_leaf_spot Gray_leaf_spot": "회색잎반점병",
    "Corn_(maize)___Common_rust_": "녹병",
    "Corn_(maize)___Northern_Leaf_Blight": "그을음무늬병",
    "Grape___Black_rot": "검은썩음병",
    "Grape___Esca_(Black_Measles)": "에스카병",
    "Grape___Leaf_blight_(Isariopsis_Leaf_Spot)": "갈색무늬병",
    "Orange___Haunglongbing_(Citrus_greening)": "감귤 황룡병",
    "Peach___Bacterial_spot": "세균구멍병",
    "Pepper,_bell___Bacterial_spot": "세균점무늬병",
    "Potato___Early_blight": "겹무늬병",
    "Potato___Late_blight": "역병",
    "Squash___Powdery_mildew": "흰가루병",
    "Strawberry___Leaf_scorch": "잎마름병",
    "Tomato___Bacterial_spot": "세균점무늬병",
    "Tomato___Late_blight": "역병",
    "Tomato___Spider_mites Two-spotted_spider_mite": "점박이응애 피해",
    "Tomato___Target_Spot": "표적무늬병",
    "Tomato___Tomato_Yellow_Leaf_Curl_Virus": "토마토황화잎말림바이러스병",
    "Tomato___Tomato_mosaic_virus": "토마토모자이크바이러스병",
}


def label_parts(label):
    plant, _, condition = label.partition("___")
    if plant and condition:
        return plant, condition
    return None, label


def desktop_label(label):
    """Return the desktop category ID, including names from older feedback."""
    if not isinstance(label, str):
        return None
    plant, condition = label_parts(label)
    canonical = DESKTOP_PLANT_ALIASES.get(plant.strip().casefold()) if plant else None
    if canonical and condition.strip():
        label = f"{canonical}___{condition}"
        return DESKTOP_FEEDBACK_ALIASES.get(label, label)
    return None


def plant_name(plant):
    return PLANT_NAMES.get(plant, plant.replace("_", " ").strip()) if plant else ""


def condition_name(label):
    if label == GINKGO_LEAF_SPOT:
        return GINKGO_LEAF_SPOT_NAME
    reference = TOMATO_DISEASES.get(label)
    if reference:
        return reference.name
    if label in PLANTVILLAGE_DISEASE_NAMES:
        return PLANTVILLAGE_DISEASE_NAMES[label]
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
