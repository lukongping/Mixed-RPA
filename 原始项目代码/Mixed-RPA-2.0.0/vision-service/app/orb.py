from __future__ import annotations

from typing import Any

import cv2
import numpy as np


def _single(scene, template, max_features: int, threshold: float, min_matches: int) -> dict[str, Any]:
    a = cv2.cvtColor(template, cv2.COLOR_BGR2GRAY) if template.ndim == 3 else template
    b = cv2.cvtColor(scene, cv2.COLOR_BGR2GRAY) if scene.ndim == 3 else scene
    orb = cv2.ORB_create(nfeatures=max_features)
    key_a, desc_a = orb.detectAndCompute(a, None); key_b, desc_b = orb.detectAndCompute(b, None)
    if desc_a is None or desc_b is None: return {"matched": False, "reason": "Insufficient ORB features", "goodMatches": 0}
    pairs = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(desc_a, desc_b, k=2)
    good = [m for pair in pairs if len(pair) == 2 for m, n in [pair] if m.distance < threshold * n.distance]
    if len(good) < min_matches: return {"matched": False, "reason": f"Only {len(good)} good matches", "goodMatches": len(good)}
    src = np.float32([key_a[m.queryIdx].pt for m in good]).reshape(-1, 1, 2); dst = np.float32([key_b[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
    matrix, mask = cv2.findHomography(src, dst, cv2.RANSAC, 5)
    if matrix is None: return {"matched": False, "reason": "Homography failed", "goodMatches": len(good)}
    h, w = a.shape[:2]; corners = np.float32([[0, 0], [w, 0], [w, h], [0, h]]).reshape(-1, 1, 2); polygon = cv2.perspectiveTransform(corners, matrix).reshape(-1, 2)
    center = polygon.mean(axis=0); inliers = int(mask.sum()) if mask is not None else 0; xs, ys = polygon[:, 0], polygon[:, 1]
    return {"matched": True, "centerX": int(center[0]), "centerY": int(center[1]), "polygon": polygon.tolist(), "boundingRect": {"x": int(xs.min()), "y": int(ys.min()), "width": int(xs.max() - xs.min()), "height": int(ys.max() - ys.min())}, "goodMatches": len(good), "inliers": inliers, "confidence": inliers / max(len(good), 1)}


def _best(scene, template, max_features, threshold, min_matches, adaptive, scales):
    attempts = [(threshold, max_features)]
    if adaptive: attempts += [(max(0.5, threshold - 0.04), int(max_features * 1.35)), (max(0.45, threshold - 0.08), int(max_features * 1.7))]
    best: dict[str, Any] = {"matched": False, "reason": "No ORB attempt succeeded", "goodMatches": 0}; history = []
    for ratio, features in attempts:
        for scale in scales:
            current = template if abs(scale - 1.0) < 0.001 else cv2.resize(template, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC)
            if current.shape[0] < 12 or current.shape[1] < 12: continue
            result = _single(scene, current, features, ratio, min_matches)
            history.append({"threshold": ratio, "maxFeature": features, "scale": scale, "matched": result.get("matched"), "goodMatches": result.get("goodMatches", 0), "confidence": result.get("confidence", 0)})
            if result.get("matched"):
                result.update({"usedThreshold": ratio, "usedMaxFeature": features, "usedScale": scale, "adaptiveAttempts": history}); return result
            if result.get("goodMatches", 0) > best.get("goodMatches", 0): best = result
    best["adaptiveAttempts"] = history; return best


def match(scene, template, max_features: int = 800, threshold: float = 0.7, min_matches: int = 8, adaptive: bool = True, scales: list[float] | None = None, result_index: int = 0, sort_strategy: str = "center", max_results: int = 5) -> dict[str, Any]:
    scales = scales or [1.0]; working = scene.copy(); candidates = []; last_failure = {"matched": False, "reason": "No ORB attempt succeeded"}
    for _ in range(max(1, max_results)):
        result = _best(working, template, max_features, threshold, min_matches, adaptive, scales)
        if not result.get("matched"): last_failure = result; break
        candidates.append(result)
        rect = result["boundingRect"]; pad = 4
        x1, y1 = max(0, rect["x"] - pad), max(0, rect["y"] - pad); x2, y2 = min(working.shape[1], rect["x"] + rect["width"] + pad), min(working.shape[0], rect["y"] + rect["height"] + pad)
        working[y1:y2, x1:x2] = 0
    if sort_strategy == "left_right": candidates.sort(key=lambda x: (x["centerX"], x["centerY"]))
    elif sort_strategy == "top_down": candidates.sort(key=lambda x: (x["centerY"], x["centerX"]))
    else:
        h, w = scene.shape[:2]; candidates.sort(key=lambda x: (x["centerX"] - w / 2) ** 2 + (x["centerY"] - h / 2) ** 2)
    if result_index >= len(candidates): return {**last_failure, "matched": False, "reason": f"Found {len(candidates)} ORB matches", "candidates": candidates}
    selected = dict(candidates[result_index]); selected["selectedIndex"] = result_index; selected["candidates"] = candidates; return selected
