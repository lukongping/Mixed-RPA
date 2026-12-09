from __future__ import annotations

import base64
from typing import Any

import cv2
import numpy as np

from .platform import window_rect


def _monitor(req) -> dict[str, int]:
    if req.globalSearch or req.roiMode == "global" or not req.roi:
        return {}
    roi = req.roi
    if req.roiMode == "screen":
        return {"left": int(roi.x if roi.x is not None else roi.relative_rx), "top": int(roi.y if roi.y is not None else roi.relative_ry), "width": int(roi.width), "height": int(roi.height)}
    win_title = getattr(req.window, "title", None) if req.window else None
    win_handle = getattr(req.window, "handle", None) if req.window else None
    window = window_rect(win_title, win_handle)
    return {"left": window.left + int(roi.relative_rx), "top": window.top + int(roi.relative_ry), "width": int(roi.width), "height": int(roi.height)}


def _apply_exclusions(image: np.ndarray, req, origin: dict[str, int]) -> np.ndarray:
    out = image.copy()
    win_title = getattr(req.window, "title", None) if req.window else None
    win_handle = getattr(req.window, "handle", None) if req.window else None
    window = window_rect(win_title, win_handle) if any(x.coordinateSpace == "window" for x in req.excludeRois) else None
    for item in req.excludeRois:
        x, y = item.x, item.y
        if item.coordinateSpace == "screen": x -= origin["x"]; y -= origin["y"]
        elif item.coordinateSpace == "window" and window: x += window.left - origin["x"]; y += window.top - origin["y"]
        x1, y1 = max(0, x), max(0, y)
        x2, y2 = min(out.shape[1], x + item.width), min(out.shape[0], y + item.height)
        if x2 > x1 and y2 > y1:
            out[y1:y2, x1:x2] = 0
    return out


def capture(req):
    import mss
    with mss.mss() as sct:
        monitor = _monitor(req)
        if not monitor: monitor = dict(sct.monitors[0])
        image = np.asarray(sct.grab(monitor))[:, :, :3]
        origin = {"x": int(monitor["left"]), "y": int(monitor["top"])}
        return _apply_exclusions(image, req, origin), origin


def preprocess(image: np.ndarray, cfg: dict[str, Any], color_mode: str = "color") -> np.ndarray:
    out = image
    if color_mode == "grayscale" or cfg.get("grayscale"):
        out = cv2.cvtColor(out, cv2.COLOR_BGR2GRAY) if out.ndim == 3 else out
    if cfg.get("contrast"):
        alpha = float(cfg.get("contrast", 1.0)); beta = int(cfg.get("brightness", 0))
        out = cv2.convertScaleAbs(out, alpha=alpha, beta=beta)
    if cfg.get("denoise"):
        gray = out if out.ndim == 2 else cv2.cvtColor(out, cv2.COLOR_BGR2GRAY)
        out = cv2.fastNlMeansDenoising(gray)
    if cfg.get("binary"):
        gray = out if out.ndim == 2 else cv2.cvtColor(out, cv2.COLOR_BGR2GRAY)
        threshold = int(cfg.get("binaryThreshold", 0))
        _, out = cv2.threshold(gray, threshold, 255, cv2.THRESH_BINARY + (cv2.THRESH_OTSU if threshold == 0 else 0))
    if cfg.get("scale"):
        scale = float(cfg["scale"])
        out = cv2.resize(out, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    return out


def encode(image: np.ndarray) -> str:
    ok, data = cv2.imencode(".png", image)
    if not ok: raise RuntimeError("encode failed")
    return base64.b64encode(data).decode()


def decode(value: str) -> np.ndarray:
    if value.startswith("data:"): value = value.split(",", 1)[1]
    image = cv2.imdecode(np.frombuffer(base64.b64decode(value), dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None: raise ValueError("invalid template")
    return image


def annotate_ocr(image: np.ndarray, candidates: list[dict[str, Any]], selected: int | None = None) -> np.ndarray:
    out = image.copy()
    for index, item in enumerate(candidates):
        box = np.array(item["box"], dtype=np.int32).reshape((-1, 1, 2))
        cv2.polylines(out, [box], True, (255, 255, 255), 2 if index == selected else 1)
        p = tuple(box[0][0])
        cv2.putText(out, f"{index}:{item['text']} {item['score']:.2f}", (int(p[0]), max(14, int(p[1]) - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1, cv2.LINE_AA)
    return out


def annotate_orb(image: np.ndarray, polygons) -> np.ndarray:
    out = image.copy()
    if polygons and polygons and isinstance(polygons[0][0] if polygons[0] else None, (int, float)):
        polygons = [polygons]
    for index, polygon in enumerate(polygons or []):
        if polygon:
            points = np.array(polygon, dtype=np.int32).reshape((-1, 1, 2))
            cv2.polylines(out, [points], True, (255, 255, 255), 2 if index == 0 else 1)
            p = tuple(points[0][0]); cv2.putText(out, str(index), (int(p[0]), int(p[1]) + 14), cv2.FONT_HERSHEY_SIMPLEX, .5, (255,255,255), 1)
    return out
