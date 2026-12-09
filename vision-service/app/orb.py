from __future__ import annotations

from typing import Any

import cv2
import numpy as np


def _orb_create(max_features: int, h: int, w: int):
    """按图像最小边动态调整 edgeThreshold/patchSize。

    ORB 默认 edgeThreshold=31：关键点必须距图像边缘至少 31px，且 patchSize=31。
    对矮小模板（例如 47px 高的按钮条），上下各扣 31px 后有效区域为负，
    导致 detectAndCompute 检不出任何关键点（templateKP=0），而场景是大图不受影响。
    因此小图自动缩小 edgeThreshold/patchSize，保证小模板也能提取特征。
    """
    min_dim = min(h, w)
    if min_dim >= 130:
        edge, patch = 31, 31
    elif min_dim >= 80:
        edge, patch = 15, 15
    elif min_dim >= 50:
        edge, patch = 10, 10
    else:
        edge, patch = 5, 5
    return cv2.ORB_create(nfeatures=max_features, edgeThreshold=edge, patchSize=patch)


def _orb_diagnose(scene: Any, template: Any, max_features: int) -> dict[str, int]:
    """返回 scene/template 各自检测到的 ORB 特征点数，用于排查打包后识别率低。"""
    a = cv2.cvtColor(template, cv2.COLOR_BGR2GRAY) if template.ndim == 3 else template
    b = cv2.cvtColor(scene, cv2.COLOR_BGR2GRAY) if scene.ndim == 3 else scene
    orb = _orb_create(max_features, min(a.shape[0], b.shape[0]), min(a.shape[1], b.shape[1]))
    try:
        ka, da = orb.detectAndCompute(a, None)
        kb, db = orb.detectAndCompute(b, None)
    except cv2.error as exc:
        return {
            "templateKP": -1, "sceneKP": -1,
            "templateDesc": -1, "sceneDesc": -1,
            "orbError": str(exc),
        }
    return {
        "templateKP": len(ka) if ka is not None else 0,
        "sceneKP": len(kb) if kb is not None else 0,
        "templateDesc": da.shape[0] if da is not None else 0,
        "sceneDesc": db.shape[0] if db is not None else 0,
    }


def _single(scene, template, max_features: int, threshold: float, min_matches: int) -> dict[str, Any]:
    a = cv2.cvtColor(template, cv2.COLOR_BGR2GRAY) if template.ndim == 3 else template
    b = cv2.cvtColor(scene, cv2.COLOR_BGR2GRAY) if scene.ndim == 3 else scene
    orb = _orb_create(max_features, min(a.shape[0], b.shape[0]), min(a.shape[1], b.shape[1]))
    try:
        key_a, desc_a = orb.detectAndCompute(a, None); key_b, desc_b = orb.detectAndCompute(b, None)
    except cv2.error as exc:
        return {
            "matched": False,
            "reason": f"ORB detectAndCompute OpenCV error: {exc}",
            "goodMatches": 0,
        }
    if desc_a is None or desc_b is None:
        tpl = len(key_a) if key_a is not None else 0
        scn = len(key_b) if key_b is not None else 0
        # 返回为什么不够：tpl/scn 各拿了多少关键点 / 描述子
        missing: list[str] = []
        if desc_a is None:
            missing.append(f"template(kp={tpl}) 无有效描述子")
        if desc_b is None:
            missing.append(f"scene(kp={scn}) 无有效描述子")
        return {
            "matched": False,
            "reason": "ORB 特征不足：" + "；".join(missing),
            "goodMatches": 0,
            "templateKP": tpl,
            "sceneKP": scn,
        }
    pairs = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(desc_a, desc_b, k=2)
    good = [m for pair in pairs if len(pair) == 2 for m, n in [pair] if m.distance < threshold * n.distance]
    if len(good) < min_matches:
        return {
            "matched": False,
            "reason": (
                f"ORB 仅 {len(good)}/{min_matches} 好匹配"
                f" (templateKP={len(key_a)}, sceneKP={len(key_b)}, threshold={threshold:.2f})"
            ),
            "goodMatches": len(good),
            "templateKP": len(key_a),
            "sceneKP": len(key_b),
        }
    src = np.float32([key_a[m.queryIdx].pt for m in good]).reshape(-1, 1, 2); dst = np.float32([key_b[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
    matrix, mask = cv2.findHomography(src, dst, cv2.RANSAC, 5)
    if matrix is None:
        return {
            "matched": False,
            "reason": f"Homography 失败 (RANSAC 无一内点；good={len(good)})",
            "goodMatches": len(good),
            "templateKP": len(key_a),
            "sceneKP": len(key_b),
        }
    h, w = a.shape[:2]; corners = np.float32([[0, 0], [w, 0], [w, h], [0, h]]).reshape(-1, 1, 2); polygon = cv2.perspectiveTransform(corners, matrix).reshape(-1, 2)
    center = polygon.mean(axis=0); inliers = int(mask.sum()) if mask is not None else 0; xs, ys = polygon[:, 0], polygon[:, 1]
    return {
        "matched": True,
        "centerX": int(center[0]), "centerY": int(center[1]),
        "polygon": polygon.tolist(),
        "boundingRect": {"x": int(xs.min()), "y": int(ys.min()), "width": int(xs.max() - xs.min()), "height": int(ys.max() - ys.min())},
        "goodMatches": len(good), "inliers": inliers,
        "confidence": inliers / max(len(good), 1),
        "templateKP": len(key_a), "sceneKP": len(key_b),
    }


def _best(scene, template, max_features, threshold, min_matches, adaptive, scales):
    attempts = [(threshold, max_features)]
    if adaptive: attempts += [(max(0.5, threshold - 0.04), int(max_features * 1.35)), (max(0.45, threshold - 0.08), int(max_features * 1.7))]
    best: dict[str, Any] = {"matched": False, "reason": "No ORB attempt succeeded", "goodMatches": 0}; history = []
    # 只在最高层拿一次总体诊断，避免多次调用 ORB
    diag = _orb_diagnose(scene, template, int(max_features * 2.2) if adaptive else max_features)
    for ratio, features in attempts:
        for scale in scales:
            current = template if abs(scale - 1.0) < 0.001 else cv2.resize(template, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC)
            if current.shape[0] < 12 or current.shape[1] < 12: continue
            result = _single(scene, current, features, ratio, min_matches)
            history.append({"threshold": ratio, "maxFeature": features, "scale": scale, "matched": result.get("matched"), "goodMatches": result.get("goodMatches", 0), "confidence": result.get("confidence", 0)})
            if result.get("matched"):
                result.update({"usedThreshold": ratio, "usedMaxFeature": features, "usedScale": scale, "adaptiveAttempts": history, "orbDiag": diag})
                return result
            if result.get("goodMatches", 0) > best.get("goodMatches", 0):
                best = dict(result)
    best["adaptiveAttempts"] = history
    best["orbDiag"] = diag
    return best


def match(scene, template, max_features: int = 800, threshold: float = 0.7, min_matches: int = 8, adaptive: bool = True, scales: list[float] | None = None, result_index: int = 0, sort_strategy: str = "center", max_results: int = 5) -> dict[str, Any]:
    scales = scales or [0.8, 1.0, 1.2]; working = scene.copy(); candidates = []; last_failure = {"matched": False, "reason": "No ORB attempt succeeded"}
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
    if result_index >= len(candidates):
        fail = dict(last_failure)
        # 在最外层失败时，给出更明确的综合诊断（打包后常见：OpenCV dll 被 UPX 压缩导致特征点只有几个）
        diag = fail.get("orbDiag") or {}
        tpl_kp = diag.get("templateKP", 0)
        scn_kp = diag.get("sceneKP", 0)
        if tpl_kp is not None and (tpl_kp < 5 or scn_kp < 5) and not diag.get("orbError"):
            tips = (
                "【提示】模板/场景 ORB 特征点过少。常见原因："
                "模板框选的区域过小或过于平滑（ORB 依赖角点/纹理），"
                "建议重新框选包含文字/图标边缘的更大区域；"
                "或打包版 opencv_world*.dll 被 UPX 压缩导致特征提取异常，"
                "请用 --exclude-binaries 排除 UPX 后重新打包。"
            )
            fail["reason"] = f"{fail.get('reason', '')} | {tips}"
            fail["diagnoseStage"] = "orb-low-kp"
        else:
            fail["diagnoseStage"] = "orb-match-fail"
        return {**fail, "matched": False, "reason": f"Found {len(candidates)} ORB matches: {fail.get('reason', '')}", "candidates": candidates}
    selected = dict(candidates[result_index]); selected["selectedIndex"] = result_index; selected["candidates"] = candidates; return selected
