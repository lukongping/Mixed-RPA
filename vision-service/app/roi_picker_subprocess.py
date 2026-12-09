"""
ROI 框选 / 坐标拾取 核心脚本.

支持两种调用方式:
  A) 同进程 (推荐, Lite build 无 Paddle-Tk 冲突):
         import this module, call  _pick_main(mode: str) -> dict
     直接返回 Python dict, 不需要 IPC.
  B) 子进程:
         python roi_picker_subprocess.py [roi|coords]
     通过 MIXED_RPA_OUTPUT 指定的临时文件写结果
     (PyInstaller console=False 时 sys.stdout=None).
"""
from __future__ import annotations

import json
import os
import sys
import traceback


def _pick_core(mode: str) -> dict:
    """
    核心 Tkinter 框选/坐标拾取逻辑. 与 IPC 方式无关.
    mode: "roi" | "coords"
    返回格式 (与旧 stdout JSON 完全兼容):
      ok:        {"status": "ok",      "x":..., ...}
      cancelled: {"status": "cancelled"}
      error:     {"status": "error",   "message": "..."}
    """
    import tkinter as tk
    import ctypes

    mode = (mode or "roi").lower()
    if mode not in ("roi", "coords"):
        mode = "roi"

    if sys.platform == 'win32':
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass

    user32 = ctypes.windll.user32
    SM_XVIRTUALSCREEN = 76
    SM_YVIRTUALSCREEN = 77
    SM_CXVIRTUALSCREEN = 78
    SM_CYVIRTUALSCREEN = 79
    vx = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
    vy = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
    vw = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
    vh = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)

    result = {"status": "cancelled"}
    start = {"x": 0, "y": 0}
    rect_id = None
    countdown_state = {"val": 2 if mode == "roi" else 0}

    root = tk.Tk()
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.attributes("-alpha", 0.3 if mode == "coords" else 0.25)
    root.configure(bg="black")
    root.config(cursor="cross" if mode == "roi" else "arrow")
    root.geometry(f"{vw}x{vh}+{vx}+{vy}")

    canvas = tk.Canvas(root, bg="black", highlightthickness=0)
    canvas.pack(fill=tk.BOTH, expand=True)

    countdown_label = tk.Label(
        root, text="", font=("Microsoft YaHei", 72, "bold"),
        fg="#00ff88", bg="black"
    )
    countdown_label.place(relx=0.5, rely=0.5, anchor="center")

    hint_text = ("请切换到目标窗口后，在屏幕上拖拽选择区域（按 Esc 取消）"
                 if mode == "roi" else
                 "实时坐标模式：点击屏幕任意位置获取坐标，按 Esc 取消")
    hint_label = tk.Label(
        root, text=hint_text,
        font=("Microsoft YaHei", 16), fg="#ffffff", bg="black"
    )
    hint_label.place(relx=0.5, rely=0.55, anchor="n")

    coord_label = None
    if mode == "coords":
        coord_label = tk.Label(
            root, text="X: 0  Y: 0",
            font=("Consolas", 22, "bold"),
            fg="#ffff00",
            bg="black", padx=12, pady=6,
            relief="solid", bd=2,
        )
        coord_label.place(x=vx + 20, y=vy + 20)

    enabled = {"val": mode == "coords"}

    def tick():
        if countdown_state["val"] > 0:
            countdown_label.config(text=str(countdown_state["val"]))
            countdown_state["val"] -= 1
            root.after(1000, tick)
        else:
            countdown_label.destroy()
            hint_label.destroy()
            enabled["val"] = True
            if mode == "roi":
                root.attributes("-alpha", 0.3)

    root.after(100, tick)

    def get_window_at(x, y):
        try:
            import win32gui
            hwnd = win32gui.WindowFromPoint((x, y))
            parent = win32gui.GetParent(hwnd)
            while parent:
                hwnd = parent
                parent = win32gui.GetParent(hwnd)
            try:
                className = win32gui.GetClassName(hwnd)
            except Exception:
                className = ""
            if (
                className.lower() in ("tk", "tkinter", "ttk")
                or not win32gui.IsWindowVisible(hwnd)
            ):
                hwnd = win32gui.GetForegroundWindow()
                try:
                    className = win32gui.GetClassName(hwnd)
                except Exception:
                    className = ""
            title = win32gui.GetWindowText(hwnd)
            rect = win32gui.GetWindowRect(hwnd)
            return {
                "handle": int(hwnd),
                "title": title, "className": className,
                "left": rect[0], "top": rect[1],
                "right": rect[2], "bottom": rect[3],
                "width": rect[2] - rect[0], "height": rect[3] - rect[1],
            }
        except Exception:
            return None

    def hide_and_sleep_for_window_probe():
        try:
            root.attributes("-alpha", 0)
            root.withdraw()
            root.update_idletasks()
            root.update()
            import time as _t
            _t.sleep(0.2)
        except Exception:
            pass

    if mode == "coords":
        def on_move(e):
            sx, sy = e.x + vx, e.y + vy
            if coord_label is not None:
                coord_label.config(text=f"X: {sx}   Y: {sy}")
                lw = max(coord_label.winfo_reqwidth(), 200)
                lh = max(coord_label.winfo_reqheight(), 40)
                lx = e.x + 20
                ly = e.y + 20
                if lx + lw > vw:
                    lx = e.x - lw - 10
                if ly + lh > vh:
                    ly = e.y - lh - 10
                if lx < 0:
                    lx = 0
                if ly < 0:
                    ly = 0
                coord_label.place(x=lx, y=ly)

        def on_click(e):
            if not enabled["val"]:
                return
            sx, sy = e.x + vx, e.y + vy
            result["status"] = "ok"
            result["x"] = sx
            result["y"] = sy
            hide_and_sleep_for_window_probe()
            try:
                w = get_window_at(sx, sy)
                if w:
                    result["window"] = w
            except Exception:
                pass
            cancel()

        canvas.bind("<Motion>", on_move)
        canvas.bind("<Button-1>", on_click)
    else:
        def on_press(e):
            if not enabled["val"]:
                return
            start["x"], start["y"] = e.x + vx, e.y + vy

        def on_drag(e):
            if not enabled["val"]:
                return
            nonlocal rect_id
            x1, y1 = start["x"] - vx, start["y"] - vy
            x2, y2 = e.x, e.y
            if rect_id:
                canvas.coords(rect_id, x1, y1, x2, y2)
            else:
                rect_id = canvas.create_rectangle(
                    x1, y1, x2, y2,
                    outline="#00ff88", width=2, fill="#00ff88", stipple="gray25"
                )

        def on_release(e):
            if not enabled["val"]:
                return
            end_x, end_y = e.x + vx, e.y + vy
            x = min(start["x"], end_x)
            y = min(start["y"], end_y)
            w, h = abs(end_x - start["x"]), abs(end_y - start["y"])
            if w > 3 and h > 3:
                cx, cy = x + w // 2, y + h // 2
                result["status"] = "ok"
                result["x"] = x
                result["y"] = y
                result["width"] = w
                result["height"] = h
                hide_and_sleep_for_window_probe()
                try:
                    win_info = get_window_at(cx, cy)
                    if win_info:
                        result["window"] = win_info
                except Exception:
                    pass
            cancel()

        canvas.bind("<ButtonPress-1>", on_press)
        canvas.bind("<B1-Motion>", on_drag)
        canvas.bind("<ButtonRelease-1>", on_release)

    def cancel(_e=None):
        result.setdefault("status", "cancelled")
        try:
            root.quit()
        except Exception:
            pass
        try:
            root.destroy()
        except Exception:
            pass

    canvas.bind("<Escape>", cancel)
    root.bind("<Escape>", cancel)
    root.protocol("WM_DELETE_WINDOW", cancel)

    root.after(50, lambda: (canvas.focus_force(), root.focus_force()))
    root.mainloop()

    try:
        if hasattr(tk, "_default_root"):
            setattr(tk, "_default_root", None)
    except Exception:
        pass
    import gc
    gc.collect()

    return result


def _pick_main(mode: str = "roi") -> dict:
    """
    同进程调用入口. roi_picker._run_inprocess() 会调用这个函数.
    返回 dict: {status, x, y, ...} 或 {status: "cancelled"} 或 {status: "error", message}.
    """
    try:
        return _pick_core(mode)
    except Exception:
        return {"status": "error", "message": traceback.format_exc()}


def _write_result_to_all_channels(out_path_env_key: str, obj: dict, exit_on_fail: bool = True) -> None:
    """
    将结果 obj 序列化为 JSON 后:
      1. 写入 MIXED_RPA_OUTPUT 指定的临时文件 (wb 覆盖整个文件)
      2. 写 sys.stdout.buffer (兜底)
      3. 两路都失败时:
         - exit_on_fail=True: 再尝试用 sys.stderr.buffer 写出错标记, 然后 sys.exit(1)
         - exit_on_fail=False: 抛 RuntimeError (让上层 try/except 接管)
    """
    out_text = json.dumps(obj, ensure_ascii=False)
    out_path = os.environ.get(out_path_env_key)
    _errors: list[str] = []
    _write_ok = False

    if out_path:
        try:
            with open(out_path, 'wb') as _f:
                _f.write(out_text.encode('utf-8'))
                _f.write(b'\n')
            _write_ok = True
        except Exception as _e:
            _errors.append(f"tempfile({out_path}) write failed: {type(_e).__name__}: {_e}")

    if not _write_ok and sys.stdout is not None and sys.stdout.buffer is not None:
        try:
            sys.stdout.buffer.write(out_text.encode("utf-8"))
            sys.stdout.buffer.write(b"\n")
            sys.stdout.buffer.flush()
            _write_ok = True
        except Exception as _e:
            _errors.append(f"stdout write failed: {type(_e).__name__}: {_e}")

    if _write_ok:
        return

    # 双失败: 再拼一次 stderr 兜底 (console=False 时 stderr 也可能是 None, 尽力而为)
    _msg = f"ALL OUTPUT CHANNELS FAILED | {'; '.join(_errors) or '(no errors captured)'}"
    if sys.stderr is not None and sys.stderr.buffer is not None:
        try:
            sys.stderr.buffer.write(
                json.dumps({"status": "error", "message": f"{_msg} | payload={out_text[:500]}"},
                           ensure_ascii=False).encode("utf-8")
            )
            sys.stderr.buffer.write(b"\n")
            sys.stderr.buffer.flush()
        except Exception:
            pass
    if exit_on_fail:
        sys.exit(1)
    raise RuntimeError(_msg)


def _subprocess_main():
    """
    子进程入口 (python roi_picker_subprocess.py [mode]).
    """
    try:
        mode = sys.argv[1] if len(sys.argv) > 1 else "roi"
        result = _pick_core(mode)
        _write_result_to_all_channels('MIXED_RPA_OUTPUT', result, exit_on_fail=True)

    except Exception:
        err = {"status": "error", "message": traceback.format_exc()}
        try:
            _write_result_to_all_channels('MIXED_RPA_OUTPUT', err, exit_on_fail=False)
        except Exception:
            # 终极兜底: 什么都写不出去了, 至少把异常写到 stderr
            if sys.stderr is not None and sys.stderr.buffer is not None:
                try:
                    sys.stderr.buffer.write(
                        json.dumps({"status": "error", "message": traceback.format_exc()},
                                   ensure_ascii=False).encode("utf-8") + b"\n"
                    )
                    sys.stderr.buffer.flush()
                except Exception:
                    pass
        sys.exit(1)


if __name__ == "__main__":
    _subprocess_main()
