import cv2
import numpy as np

MAX_IMAGE_DIMENSION = 2000


def preprocess_for_ocr(image: np.ndarray) -> np.ndarray:
    """Применяет baseline: оттенки серого и ограничение размера кадра."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    height, width = gray.shape[:2]
    longest_side = max(height, width)
    if longest_side > MAX_IMAGE_DIMENSION:
        scale = MAX_IMAGE_DIMENSION / longest_side
        gray = cv2.resize(
            gray,
            (max(1, round(width * scale)), max(1, round(height * scale))),
            interpolation=cv2.INTER_AREA,
        )
    return gray
