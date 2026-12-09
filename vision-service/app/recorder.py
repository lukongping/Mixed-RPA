"""系统级录制：用 pynput 全局钩子监听鼠标点击/滚轮/键盘输入，不依赖浏览器。

与浏览器录制（DOM 选择器）互补：本模块记录的是"系统 API 层面"的真实操作
（屏幕坐标 + 当时前台窗口信息），可用于录制任意软件（如抖音客户端、微信等），
生成 mouse_action / keyboard_action 节点（屏幕绝对坐标 + 可选窗口参考）。

- 点击：记录按下->松开的位置（拖动忽略）、按键、前台窗口标题/句柄
- 滚轮：记录滚动位置与 delta（相邻 200ms 内的连续滚动合并为一次）
- 键盘：记录文本框输入，连续按键（间隔 <=1.5s）合并为一段文本；回车单独记为一次按键
"""
import threading
import time
from typing import Optional

from pynput import keyboard, mouse


class SystemRecorder:
    """全局鼠标/键盘钩子录制器（单例使用）。"""

    def __init__(self) -> None:
        self._mouse: Optional[mouse.Listener] = None
        self._keyboard: Optional[keyboard.Listener] = None
        self._events: list[dict] = []
        self._lock = threading.Lock()
        self._down: Optional[tuple[int, int, object, float]] = None  # (x, y, button, t)
        self._last_scroll: Optional[dict] = None
        self._last_scroll_t = 0.0
        # 键盘输入合并缓冲：{text, x, y, windowTitle, timestamp}
        self._key_chunk: Optional[dict] = None
        self._last_key_t = 0.0
        # 最后一次成功读取的鼠标位置（on_press 中 Controller 可能不可用时的回退坐标）
        self._last_xy = (0, 0)

    @property
    def recording(self) -> bool:
        return bool(self._mouse and self._mouse.running)

    def start(self) -> dict:
        if self.recording:
            return {"recording": True, "note": "系统录制已在运行中"}
        self._events = []
        self._down = None
        self._last_scroll = None
        self._key_chunk = None
        started_at = time.time()

        def on_click(x: int, y: int, button, pressed: bool) -> None:
            if pressed:
                self._down = (x, y, button, time.time())
                return
            d = self._down
            self._down = None
            if not d:
                return
            # 拖动（按下到松开移动超过 12px）不视为点击，忽略
            if abs(x - d[0]) > 12 or abs(y - d[1]) > 12:
                return
            ev = {
                "type": "click",
                "x": x,
                "y": y,
                "button": str(button).replace("Button.", ""),  # left/right/middle
                "windowTitle": _foreground_title(),
                "windowHandle": _foreground_handle(),
                "timestamp": int(time.time() * 1000),
            }
            with self._lock:
                self._events.append(ev)

        def on_scroll(x: int, y: int, dx: int, dy: int) -> None:
            now = time.time()
            if self._last_scroll is not None and now - self._last_scroll_t < 0.2:
                # 同一瞬间的连续滚动合并成一次（避免一格一事件）
                self._last_scroll["dx"] += dx
                self._last_scroll["dy"] += dy
                self._last_scroll["timestamp"] = int(now * 1000)
            else:
                self._last_scroll = {
                    "type": "scroll",
                    "x": x,
                    "y": y,
                    "dx": dx,
                    "dy": dy,
                    "windowTitle": _foreground_title(),
                    "timestamp": int(now * 1000),
                }
                self._last_scroll_t = now
                with self._lock:
                    self._events.append(self._last_scroll)

        def flush_chunk() -> None:
            chunk = self._key_chunk
            self._key_chunk = None
            if chunk and chunk.get("text"):
                with self._lock:
                    self._events.append(chunk)

        def on_press(key) -> None:
            now = time.time()
            # 当前鼠标位置（通常落在正在输入的文本框里），作为该段输入的目标坐标。
            # 注意：pynput 的 Controller 在钩子监听线程中调用可能抛异常（部分 Windows 环境），
            # 一旦异常会导致整个键盘监听线程崩溃 → 文本框输入捕获失败，故必须 try/except 兜底。
            try:
                self._last_xy = mouse.Controller().position
            except Exception:
                pass  # Controller 不可用时沿用上一次成功的坐标
            x, y = self._last_xy
            # 超过 1.5s 未输入 → 结束上一段文本，另起一段
            if self._key_chunk is not None and now - self._last_key_t > 1.5:
                flush_chunk()
            try:
                char = key.char
            except AttributeError:
                char = None
            name = getattr(key, "name", None)
            if char is not None and len(char) == 1:
                # 可打印字符：合并进当前文本段（无则新建）。
                # 空格在部分情况下 key.char 就是 ' '（len==1），会走此分支正常入段
                if self._key_chunk is None:
                    self._key_chunk = {
                        "type": "input",
                        "text": "",
                        "x": x,
                        "y": y,
                        "windowTitle": _foreground_title(),
                        "timestamp": int(now * 1000),
                    }
                self._key_chunk["text"] += char
                self._last_key_t = now
                return
            if name == "space":
                # 中文输入法的确认空格：IME 组合期间空格常以特殊键（char 为 None）形式出现，
                # 若直接忽略会漏掉"上屏确认"，故统一作为文本字符追加进当前输入段。
                # 若此前没有任何输入（孤立空格）则忽略，避免生成空节点。
                if self._key_chunk is not None:
                    self._key_chunk["text"] += " "
                    self._key_chunk["timestamp"] = int(now * 1000)
                    self._last_key_t = now
                return
            # 非打印键：先结束当前文本段，回车单独记录为一次按键
            flush_chunk()
            if name in {"enter", "return"}:
                with self._lock:
                    self._events.append({
                        "type": "key_enter",
                        "x": x,
                        "y": y,
                        "windowTitle": _foreground_title(),
                        "timestamp": int(now * 1000),
                    })
                self._last_key_t = now

        self._mouse = mouse.Listener(on_click=on_click, on_scroll=on_scroll)
        self._mouse.daemon = True
        self._mouse.start()
        self._keyboard = keyboard.Listener(on_press=on_press)
        self._keyboard.daemon = True
        self._keyboard.start()
        return {"recording": True, "startedAt": started_at}

    def stop(self) -> dict:
        if self._mouse is not None:
            self._mouse.stop()
            self._mouse = None
        if self._keyboard is not None:
            self._keyboard.stop()
            self._keyboard = None
        self._flush_chunk()
        with self._lock:
            events = list(self._events)
        merged = _merge_click_events(events)
        return {"recording": False, "events": merged, "rawEventCount": len(events)}

    def _flush_chunk(self) -> None:
        chunk = self._key_chunk
        self._key_chunk = None
        if chunk and chunk.get("text"):
            with self._lock:
                self._events.append(chunk)


def _foreground_handle() -> Optional[int]:
    try:
        import win32gui

        return int(win32gui.GetForegroundWindow())
    except Exception:
        return None


def _foreground_title() -> str:
    try:
        import win32gui

        hwnd = win32gui.GetForegroundWindow()
        return win32gui.GetWindowText(hwnd) or ""
    except Exception:
        return ""


def _merge_click_events(events: list[dict]) -> list[dict]:
    """同一窗口、坐标差<=3px、间隔<600ms 的连续点击合并为一次（clickCount 累加）。

    注意：scroll / input / key_enter 事件没有 "button" 键，必须直接透传，
    绝不能参与合并判断，否则访问 ev["button"] 会抛 KeyError 导致停止录制失败。
    """
    merged: list[dict] = []
    for ev in events:
        if ev["type"] != "click":
            merged.append(ev)
            continue
        prev = merged[-1] if merged else None
        if (
            prev
            and prev["type"] == "click"
            and prev["button"] == ev["button"]
            and abs(prev["x"] - ev["x"]) <= 3
            and abs(prev["y"] - ev["y"]) <= 3
            and ev["timestamp"] - prev["timestamp"] < 600
        ):
            prev["clickCount"] = int(prev.get("clickCount", 1)) + 1
            prev["timestamp"] = ev["timestamp"]
        else:
            ev.setdefault("clickCount", 1)
            merged.append(ev)
    return merged


# 模块级单例，供 main.py 直接引用
system_recorder = SystemRecorder()
