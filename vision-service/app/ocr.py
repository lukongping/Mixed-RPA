from __future__ import annotations

import difflib
import re
import threading
import time
from typing import Any

import cv2


class Engine:
    def __init__(self, idle_seconds: int = 300):
        self.engines: dict[str, Any] = {}
        self.lock = threading.Lock()
        self.last_used = 0.0
        self.idle_seconds = idle_seconds
        self._init_error: str | None = None
        self._probed: dict[str, bool] = {}

    # ============ 对外诊断接口 ============
    def available(self, language: str = "ch") -> tuple[bool, str | None]:
        """
        返回 (是否可用, 不可用原因).
        会尝试惰性初始化一次, 失败则把原因缓存.
        """
        if language in self._probed:
            if language in self.engines:
                return True, None
            return False, self._init_error
        try:
            self.load(language)
            return True, None
        except Exception as exc:
            return False, str(exc)

    def get_init_error(self) -> str | None:
        return self._init_error

    def detail_status(self, probe: bool = True) -> dict[str, Any]:
        """返回 OCR 引擎诊断信息.

        probe=True: 会调用 available("ch") 触发惰性加载 (若尚未加载, 阻塞 6~13.5s).
        probe=False: 只读当前状态, 绝不触发加载 —— /health 用它避免阻塞就绪.
        """
        from .model_manager import MODEL_ROOT, model_kwargs
        missing: dict[str, list[str]] = {}
        for lang in ("ch", "en"):
            lang_dir = MODEL_ROOT / lang
            subdirs = {}
            miss: list[str] = []
            for sub in ("det", "rec", "cls"):
                p = lang_dir / sub
                has_pdmodel = (p / "inference.pdmodel").exists()
                has_pdiparams = (p / "inference.pdiparams").exists()
                if not (has_pdmodel and has_pdiparams):
                    miss.append(sub)
                subdirs[sub] = {
                    "path": str(p),
                    "hasModel": has_pdmodel,
                    "hasParams": has_pdiparams,
                }
            if miss:
                missing[lang] = miss
        if probe:
            avail, reason = self.available("ch")
        else:
            avail = "ch" in self.engines
            reason = self._init_error if self._probed.get("ch") else None
        return {
            "modelRoot": str(MODEL_ROOT),
            "loadedLanguages": list(self.engines.keys()),
            "ocrAvailable": avail,
            "initError": reason,
            "modelKwargs": model_kwargs("ch"),
            "missingSubdirs": missing,
        }

    @property
    def loaded_languages(self) -> list[str]:
        return list(self.engines)

    def load(self, lang: str):
        self.last_used = time.monotonic()
        if lang in self.engines:
            return self.engines[lang]
        with self.lock:
            if lang not in self.engines:
                # 如果之前加载失败过, 且缓存的 init_error 不为空, 直接重抛, 避免
                # 每次请求都去 import paddleocr 一遍 (大库 import 很慢).
                if self._probed.get(lang) and self._init_error:
                    raise RuntimeError(self._init_error)
                self._probed[lang] = True
                # 启动前的前置 setuptools, 避免 Paddle 内部 cpp_extension 报
                # "No module named 'setuptools'".
                try:
                    import setuptools  # noqa: F401
                except Exception:
                    pass
                try:
                    from paddleocr import PaddleOCR  # type: ignore
                    from .model_manager import model_kwargs

                    kwargs = model_kwargs(lang)
                    self.engines[lang] = PaddleOCR(
                        use_angle_cls=True, lang=lang, show_log=False, **kwargs
                    )
                    self._init_error = None
                except Exception as exc:
                    err = "PaddleOCR unavailable: " + str(exc)
                    self._init_error = err
                    raise RuntimeError(err) from exc
        return self.engines[lang]

    def unload(self, force: bool = False) -> bool:
        if force or (
            self.engines and time.monotonic() - self.last_used >= self.idle_seconds
        ):
            self.engines.clear()
            try:
                import gc

                gc.collect()
            except Exception:
                pass
            return True
        return False

    def _dictionary_correct(
        self, text: str, words: list[str], threshold: float
    ) -> tuple[str, str | None]:
        if not words:
            return text, None
        best = max(
            words,
            key=lambda word: difflib.SequenceMatcher(None, text, word).ratio(),
        )
        score = difflib.SequenceMatcher(None, text, best).ratio()
        return (best, text) if score >= threshold and best != text else (text, None)

    def scan(
        self,
        image,
        target: str,
        mode: str,
        index: int,
        lang: str,
        custom_dictionary: list[str],
        dictionary_threshold: float,
        sort_strategy: str,
        min_confidence: float,
    ):
        # ============ 大图保护: 输入降采样 ============
        # 超长/超大截图 (8K 屏、超长页面) 直接送 PaddleOCR 会吃爆内存甚至 OOM.
        # 最长边超过 MAX_SIDE 时按比例缩小后识别, 返回坐标按 1/scale 还原到原图.
        scale = 1.0
        _max_side = 4096
        _h, _w = image.shape[:2]
        if max(_h, _w) > _max_side:
            scale = _max_side / max(_h, _w)
            image = cv2.resize(
                image, (int(_w * scale), int(_h * scale)), interpolation=cv2.INTER_AREA
            )
        raw = self.load(lang).ocr(image, cls=True)
        lines = raw[0] if raw and isinstance(raw[0], list) else raw
        candidates = []
        for item in lines or []:
            if not item or len(item) < 2:
                continue
            box, info = item[0], item[1]
            if scale != 1.0:
                # 缩小图坐标 -> 原图坐标
                box = [[float(p[0]) / scale, float(p[1]) / scale] for p in box]
            original = str(info[0])
            text, corrected_from = self._dictionary_correct(
                original, custom_dictionary, dictionary_threshold
            )
            score = float(info[1])
            if score < min_confidence:
                continue
            try:
                matched = (
                    text == target
                    if mode == "exact"
                    else bool(re.search(target, text))
                    if mode == "regex"
                    else target in text
                )
            except re.error as exc:
                raise ValueError(
                    "Invalid OCR regular expression: " + str(exc)
                ) from exc
            if matched:
                xs = [float(p[0]) for p in box]
                ys = [float(p[1]) for p in box]
                candidates.append(
                    {
                        "text": text,
                        "originalText": corrected_from,
                        "score": score,
                        "box": box,
                        "centerX": int(sum(xs) / len(xs)),
                        "centerY": int(sum(ys) / len(ys)),
                        "width": int(max(xs) - min(xs)),
                        "height": int(max(ys) - min(ys)),
                    }
                )
        if sort_strategy == "left_right":
            candidates.sort(key=lambda x: (x["centerX"], x["centerY"]))
        elif sort_strategy == "center":
            h, w = image.shape[:2]
            candidates.sort(
                key=lambda x: (x["centerX"] - w / 2) ** 2
                + (x["centerY"] - h / 2) ** 2
            )
        else:
            candidates.sort(key=lambda x: (x["centerY"], x["centerX"]))
        if index >= len(candidates):
            if len(candidates) == 0:
                return {
                    "matched": False,
                    "reason": "OCR 在截图中未识别到任何文字 (检测 0 行)",
                    "diagnoseStage": "ocr-empty",
                    "candidates": candidates,
                }
            return {
                "matched": False,
                "reason": f"OCR 识别到 {len(candidates)} 行文字，但索引 {index} 超出范围 (0-{len(candidates) - 1})",
                "diagnoseStage": "ocr-index-out-of-range",
                "candidates": candidates,
            }
        return {
            "matched": True,
            **candidates[index],
            "selectedIndex": index,
            "candidates": candidates,
        }
