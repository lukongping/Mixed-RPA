from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


class Roi(BaseModel):
    relative_rx: int = 0
    relative_ry: int = 0
    x: int | None = None
    y: int | None = None
    width: int
    height: int


class ExcludeRoi(BaseModel):
    x: int = 0
    y: int = 0
    width: int
    height: int
    coordinateSpace: Literal["roi", "screen", "window"] = "roi"


class Window(BaseModel):
    title: str | None = None
    handle: int | None = None


class Capture(BaseModel):
    roi: Roi | None = None
    window: Window = Field(default_factory=Window)
    roiMode: Literal["window", "screen", "global"] = "window"
    globalSearch: bool = False
    excludeRois: list[ExcludeRoi] = Field(default_factory=list)


class Ocr(Capture):
    targetText: str
    matchMode: Literal["exact", "contains", "regex"] = "contains"
    resultIndex: int = 0
    language: str = "ch"
    preprocess: dict[str, Any] = Field(default_factory=dict)
    customDictionary: list[str] = Field(default_factory=list)
    dictionaryThreshold: float = 0.82
    sortStrategy: Literal["top_down", "left_right", "center"] = "top_down"
    colorMode: Literal["color", "grayscale"] = "color"
    annotate: bool = False
    minConfidence: float = 0.0


class Orb(Capture):
    templateBase64: str
    threshold: float = 0.7
    maxFeature: int = 800
    resultIndex: int = 0
    minMatches: int = 8
    preprocess: dict[str, Any] = Field(default_factory=dict)
    adaptive: bool = True
    scales: list[float] = Field(default_factory=lambda: [1.0, 0.9, 1.1, 0.8, 1.2, 0.7, 1.3, 1.4])
    sortStrategy: Literal["top_down", "left_right", "center"] = "center"
    annotate: bool = False
    maxResults: int = 5


class Click(BaseModel):
    x: int
    y: int
    button: Literal["left", "right", "middle"] = "left"
    curve: bool = True
    randomDelay: bool = True
    pressDurationMinMs: int = 35
    pressDurationMaxMs: int = 130
    count: int = 1  # 1=单击, 2=双击, 3=三击


class Hover(BaseModel):
    x: int
    y: int
    curve: bool = True
    durationMs: int = 500


class Drag(BaseModel):
    x: int
    y: int
    endX: int
    endY: int
    curve: bool = True
    durationMs: int = 800
    steps: int = 30
    button: Literal["left", "right", "middle"] = "left"


class KeyInput(BaseModel):
    key: str = ""
    text: str | None = None
    intervalMinMs: int = 20
    intervalMaxMs: int = 80


class Scroll(BaseModel):
    deltaX: int = 0
    deltaY: int = 3
    x: int | None = None
    y: int | None = None
    curve: bool = True


class Press(BaseModel):
    """按下鼠标不松开（长按）"""
    x: int
    y: int
    button: Literal["left", "right", "middle"] = "left"
    curve: bool = True
    holdMs: int = 0  # 0=按下不松开直到release，>0=按住指定毫秒后自动松开


class Release(BaseModel):
    """松开已按下的鼠标键"""
    button: Literal["left", "right", "middle"] = "left"
    x: int | None = None  # 可选：松开前移动到此坐标
    y: int | None = None
    curve: bool = True
    moveCursor: bool = False  # 是否在松开前移动鼠标到 x/y


class Response(BaseModel):
    code: int = 0
    msg: str = "ok"
    data: Any = None
