"""Decode leaf photos and check for severe capture problems."""

import numpy as np
from PIL import Image, ImageOps

PHOTO_QUALITY_MESSAGES = {
    "dark": "사진이 너무 어둡습니다. 잎에 빛이 고르게 드는 곳에서 다시 찍어 주세요.",
    "bright": "사진이 너무 밝습니다. 직사광이나 플래시를 피하고 잎의 무늬가 보이도록 다시 찍어 주세요.",
    "blur": "사진이 흐립니다. 잎에 초점을 맞추고 카메라를 고정한 뒤 다시 찍어 주세요.",
}


def read_image(source):
    with Image.open(source) as image:
        if image.format not in {"JPEG", "PNG", "WEBP"}:
            raise ValueError("JPG, PNG 또는 WEBP 이미지가 필요합니다.")
        if image.width * image.height > 25_000_000:
            raise ValueError("2,500만 픽셀 이하의 이미지를 사용해 주세요.")
        return ImageOps.exif_transpose(image).convert("RGB")


def photo_quality_issue(image):
    """Check luminance and fine detail near the center at a consistent scale."""
    gray = image.convert("L")
    gray.thumbnail((256, 256), Image.Resampling.BILINEAR)
    pixels = np.asarray(gray, dtype=np.float32)
    height, width = pixels.shape
    y, x = height // 10, width // 10
    center = pixels[y:height - y, x:width - x]
    low, high = np.percentile(center, (10, 90))
    if high <= 45:
        return "dark"
    if low >= 235:
        return "bright"

    if min(center.shape) >= 3:
        edges = (4 * center[1:-1, 1:-1] - center[:-2, 1:-1] - center[2:, 1:-1]
                 - center[1:-1, :-2] - center[1:-1, 2:])
        if edges.var() < 12:
            return "blur"
    return None
