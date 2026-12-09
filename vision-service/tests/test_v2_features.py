from __future__ import annotations

import cv2
import numpy as np

from app.capture import annotate_orb, preprocess
from app.orb import match


def test_adaptive_orb_records_attempts():
    template = np.zeros((100, 140, 3), dtype=np.uint8)
    cv2.rectangle(template, (8, 8), (132, 92), (255, 255, 255), 2)
    cv2.putText(template, "MIX", (20, 65), cv2.FONT_HERSHEY_SIMPLEX, 1.3, (255, 255, 255), 3)
    scene = np.zeros((360, 500, 3), dtype=np.uint8)
    resized = cv2.resize(template, None, fx=1.1, fy=1.1)
    h, w = resized.shape[:2]
    scene[100:100+h, 180:180+w] = resized
    result = match(scene, template, 900, .72, 4, True, [1.0, 1.1])
    assert result["matched"]
    assert result["adaptiveAttempts"]
    assert "boundingRect" in result


def test_preprocess_and_annotation():
    image = np.zeros((60, 80, 3), dtype=np.uint8)
    gray = preprocess(image, {"binary": True}, "grayscale")
    assert gray.ndim == 2
    annotated = annotate_orb(image, [[1, 1], [50, 1], [50, 40], [1, 40]])
    assert annotated.shape == image.shape
