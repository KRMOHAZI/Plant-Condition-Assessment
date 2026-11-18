"""Decode an uploaded leaf photo for inference."""

from PIL import Image, ImageOps


def read_image(source):
    with Image.open(source) as image:
        if image.format not in {"JPEG", "PNG", "WEBP"}:
            raise ValueError("JPG, PNG 또는 WEBP 이미지가 필요합니다.")
        if image.width * image.height > 25_000_000:
            raise ValueError("2,500만 픽셀 이하의 이미지를 사용해 주세요.")
        return ImageOps.exif_transpose(image).convert("RGB")
