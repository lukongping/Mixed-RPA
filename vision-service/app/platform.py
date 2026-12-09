import ctypes, platform
from dataclasses import dataclass
from typing import Optional


@dataclass
class Rect:
    left: int; top: int; right: int; bottom: int
    @property
    def width(self): return self.right - self.left
    @property
    def height(self): return self.bottom - self.top


def dpi():
    if platform.system() == 'Windows':
        try: ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
        except Exception:
            try: ctypes.windll.user32.SetProcessDPIAware()
            except Exception: pass


@dataclass
class WindowRectResult:
    rect: Rect
    hwnd: int | None
    matched_by: str          # "handle" | "title" | "foreground"
    matched_title: str       # 实际找到的窗口标题（方便诊断是否匹配到了错误屏幕的窗口）
    handle_valid: bool       # 传入的 handle 是否有效（IsWindow）
    title_match_count: int   # 模糊匹配到的窗口数量


def window_rect_ex(title: Optional[str] = None, handle: Optional[int] = None) -> WindowRectResult:
    """
    获取窗口屏幕矩形 + 匹配详情（多显示器诊断用）。
    优先级：handle（窗口句柄，100%精确） > title（模糊匹配，可能匹配到错误屏幕的重名窗口）> 前台窗口
    """
    if platform.system() != 'Windows':
        return WindowRectResult(Rect(0, 0, 0, 0), None, "foreground", "", False, 0)
    import win32gui

    def _safe_get_title(h) -> str:
        try: return win32gui.GetWindowText(h) or ""
        except Exception: return ""

    matched_by = "foreground"
    matched_title = ""
    handle_valid = False
    title_match_count = 0
    hwnd = None

    # 1) 优先用句柄定位，这是窗口实例唯一标识，绝不错位
    if handle is not None and handle not in (0, "0", ""):
        try:
            if isinstance(handle, str) and handle.isdigit():
                handle = int(handle)
            handle_int = int(handle)
            if win32gui.IsWindow(handle_int):
                hwnd = handle_int
                handle_valid = True
                matched_by = "handle"
                matched_title = _safe_get_title(hwnd)
        except Exception:
            handle_valid = False
            hwnd = None

    # 2) 句柄无效时 fallback 到标题模糊匹配（注意：多开Chrome会匹配到错误屏幕）
    if not hwnd and title:
        found = []
        def cb(h, _):
            try:
                if win32gui.IsWindowVisible(h) and title.lower() in (_safe_get_title(h) or '').lower():
                    found.append(h)
            except Exception: pass
        try:
            win32gui.EnumWindows(cb, None)
        except Exception:
            pass
        title_match_count = len(found)
        if found:
            hwnd = found[0]
            matched_by = "title"
            matched_title = _safe_get_title(hwnd)

    # 3) 最后 fallback：前台窗口（最不准确）
    if not hwnd:
        try:
            hwnd = win32gui.GetForegroundWindow()
            matched_by = "foreground"
            matched_title = _safe_get_title(hwnd)
        except Exception:
            return WindowRectResult(Rect(0, 0, 0, 0), None, "foreground", "", False, 0)
    try:
        rect = Rect(*win32gui.GetWindowRect(hwnd))
    except Exception:
        rect = Rect(0, 0, 0, 0)
    return WindowRectResult(rect, hwnd, matched_by, matched_title, handle_valid, title_match_count)


def window_rect(title: Optional[str] = None, handle: Optional[int] = None) -> Rect:
    """简单接口（兼容旧调用），仅返回Rect"""
    return window_rect_ex(title, handle).rect


def window_at_point(x: int, y: int) -> Optional[dict]:
    """
    返回屏幕坐标 (x, y) 处最上层的可见窗口信息（物理像素坐标）。
    用于 ROI 框选之后识别"鼠标框选区域属于哪个窗口"：
      - Electron 遮罩关闭后，前台窗口会回到 Mixed-RPA 自身，
        用 GetForegroundWindow 会识别成软件窗口（错误）；
      - 而用 WindowFromPoint 能拿到框选区域正下方的目标窗口（正确）。
    与 roi_picker_subprocess.py 内的 get_window_at 逻辑保持一致。
    """
    if platform.system() != 'Windows':
        return None
    try:
        import win32gui
        hwnd = win32gui.WindowFromPoint((int(x), int(y)))
        parent = win32gui.GetParent(hwnd)
        while parent:
            hwnd = parent
            parent = win32gui.GetParent(hwnd)
        try:
            className = win32gui.GetClassName(hwnd)
        except Exception:
            className = ""
        # 遮罩残留的 Tk/不可见窗口 -> 退回前台窗口
        if className.lower() in ("tk", "tkinter", "ttk") or not win32gui.IsWindowVisible(hwnd):
            hwnd = win32gui.GetForegroundWindow()
            try:
                className = win32gui.GetClassName(hwnd)
            except Exception:
                className = ""
        title = win32gui.GetWindowText(hwnd)
        rc = win32gui.GetWindowRect(hwnd)
        return {
            "handle": int(hwnd),
            "title": title,
            "className": className,
            "left": rc[0], "top": rc[1], "right": rc[2], "bottom": rc[3],
            "width": rc[2] - rc[0], "height": rc[3] - rc[1],
        }
    except Exception:
        return None
