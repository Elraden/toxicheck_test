"""Image recognition adapted from the ML prototype; catalog access stays in the API."""

import base64
from io import BytesIO
from typing import Optional

import cv2
import numpy as np
import pytesseract
from PIL import Image

from app.schemas.ocr import OCR_VERSION as OCR_VERSION
from app.services.label_boundaries import (
    extract_allergens_block as extract_allergens_block,
    extract_composition_block as extract_composition_block,
)
from app.services.ocr_preprocessing import preprocess_for_ocr as preprocess_for_ocr

TESSERACT_LANG = "rus"
TESSERACT_CONFIG = "--oem 3 --psm 6"
CONFIDENCE_RETAKE_THRESHOLD = 0.45

def decode_base64_image(base64_string: str) -> Optional[np.ndarray]:
    try:
        image_bytes = base64.b64decode(base64_string, validate=True)
        if len(image_bytes) > 12 * 1024 * 1024:
            return None
        # Inspect dimensions before OpenCV allocates the decoded pixel buffer.
        with Image.open(BytesIO(image_bytes)) as header:
            if header.format not in {"JPEG", "PNG", "WEBP"} or header.width * header.height > 25_000_000:
                return None
        image_array = np.frombuffer(image_bytes, dtype=np.uint8)
        return cv2.imdecode(image_array, cv2.IMREAD_COLOR)
    except Exception:
        return None


def reconstruct_text_from_data(data: dict) -> str:
    lines: dict = {}
    for i, word in enumerate(data["text"]):
        if not word.strip():
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        lines.setdefault(key, []).append(word)
    return "\n".join(" ".join(words) for words in lines.values())


def run_ocr(gray_image: np.ndarray) -> tuple:
    data = pytesseract.image_to_data(
        gray_image, lang=TESSERACT_LANG, config=TESSERACT_CONFIG,
        output_type=pytesseract.Output.DICT,
        timeout=25,
    )
    raw_text = reconstruct_text_from_data(data)
    confidences = [float(c) for word, c in zip(data["text"], data["conf"])
                   if word.strip() and float(c) >= 0]
    mean_confidence = round(sum(confidences) / len(confidences) / 100, 3) if confidences else 0.0
    return raw_text, mean_confidence
