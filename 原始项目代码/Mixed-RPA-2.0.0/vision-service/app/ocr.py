from __future__ import annotations

import difflib
import re
import threading
import time
from typing import Any


class Engine:
    def __init__(self, idle_seconds: int = 300):
        self.engines: dict[str, Any] = {}
        self.lock = threading.Lock()
        self.last_used = 0.0
        self.idle_seconds = idle_seconds

    @property
    def loaded_languages(self) -> list[str]: return list(self.engines)

    def load(self, lang: str):
        self.last_used = time.monotonic()
        if lang in self.engines: return self.engines[lang]
        with self.lock:
            if lang not in self.engines:
                try:
                    from paddleocr import PaddleOCR
                    from .model_manager import model_kwargs
                    self.engines[lang] = PaddleOCR(use_angle_cls=True, lang=lang, show_log=False, **model_kwargs(lang))
                except Exception as exc:
                    raise RuntimeError("PaddleOCR unavailable: " + str(exc)) from exc
        return self.engines[lang]

    def unload(self, force: bool = False) -> bool:
        if force or (self.engines and time.monotonic() - self.last_used >= self.idle_seconds):
            self.engines.clear()
            try:
                import gc; gc.collect()
            except Exception: pass
            return True
        return False

    def _dictionary_correct(self, text: str, words: list[str], threshold: float) -> tuple[str, str | None]:
        if not words: return text, None
        best = max(words, key=lambda word: difflib.SequenceMatcher(None, text, word).ratio())
        score = difflib.SequenceMatcher(None, text, best).ratio()
        return (best, text) if score >= threshold and best != text else (text, None)

    def scan(self, image, target: str, mode: str, index: int, lang: str, custom_dictionary: list[str], dictionary_threshold: float, sort_strategy: str, min_confidence: float):
        raw = self.load(lang).ocr(image, cls=True)
        lines = raw[0] if raw and isinstance(raw[0], list) else raw
        candidates = []
        for item in lines or []:
            if not item or len(item) < 2: continue
            box, info = item[0], item[1]
            original = str(info[0]); text, corrected_from = self._dictionary_correct(original, custom_dictionary, dictionary_threshold)
            score = float(info[1])
            if score < min_confidence: continue
            try:
                matched = text == target if mode == "exact" else bool(re.search(target, text)) if mode == "regex" else target in text
            except re.error as exc:
                raise ValueError("Invalid OCR regular expression: " + str(exc)) from exc
            if matched:
                xs = [float(p[0]) for p in box]; ys = [float(p[1]) for p in box]
                candidates.append({"text": text, "originalText": corrected_from, "score": score, "box": box, "centerX": int(sum(xs) / len(xs)), "centerY": int(sum(ys) / len(ys)), "width": int(max(xs) - min(xs)), "height": int(max(ys) - min(ys))})
        if sort_strategy == "left_right": candidates.sort(key=lambda x: (x["centerX"], x["centerY"]))
        elif sort_strategy == "center":
            h, w = image.shape[:2]; candidates.sort(key=lambda x: (x["centerX"] - w / 2) ** 2 + (x["centerY"] - h / 2) ** 2)
        else: candidates.sort(key=lambda x: (x["centerY"], x["centerX"]))
        if index >= len(candidates): return {"matched": False, "reason": f"Found {len(candidates)} matches", "candidates": candidates}
        return {"matched": True, **candidates[index], "selectedIndex": index, "candidates": candidates}
