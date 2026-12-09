import ctypes,platform
from dataclasses import dataclass
@dataclass
class Rect:
    left:int;top:int;right:int;bottom:int
    @property
    def width(self):return self.right-self.left
    @property
    def height(self):return self.bottom-self.top
def dpi():
    if platform.system()=='Windows':
        try:ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:ctypes.windll.user32.SetProcessDPIAware()
            except Exception:pass
def window_rect(title=None,handle=None):
    if platform.system()!='Windows':return Rect(0,0,0,0)
    import win32gui
    hwnd=handle
    if not hwnd and title:
        found=[]
        def cb(h,_):
            if win32gui.IsWindowVisible(h) and title.lower() in win32gui.GetWindowText(h).lower():found.append(h)
        win32gui.EnumWindows(cb,None);hwnd=found[0] if found else None
    hwnd=hwnd or win32gui.GetForegroundWindow();return Rect(*win32gui.GetWindowRect(hwnd))
