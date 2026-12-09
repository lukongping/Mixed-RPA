from __future__ import annotations

import os
# 在任何三方库（尤其 PaddleOCR / PaddlePaddle）import matplotlib 之前设置 Agg 后端
os.environ.setdefault("MPLBACKEND", "Agg")

import asyncio
import sys
import time
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from datetime import datetime
import cv2
import json

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .capture import annotate_ocr, annotate_orb, capture, decode, encode, preprocess
from .input import click, drag, hover, key_input, press, release, scroll
from .models import Capture, Click, Drag, Hover, KeyInput, Ocr, Orb, Press, Release, Response, Scroll, Window
from .roi_picker import get_last_error, pick_coords, pick_roi
from .model_manager import install_zip, status as model_status
from .ocr import Engine
from .orb import match
from .platform import dpi, window_rect

# 调试截图目录
DEBUG_DIR = Path(os.getenv("MIXED_RPA_HOME", Path.home() / ".mixed-rpa")) / "runtime" / "debug_screenshots"
DEBUG_DIR.mkdir(parents=True, exist_ok=True)


def _save_debug_screenshot(image, request_obj, label: str, data: dict | None = None, extra_text: str = ""):
    """ 保存调试截图（在 ROI 模式下画框）到本地，返回路径 """
    try:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
        fname = f"{ts}_{label}.png"
        out = image.copy()
        h, w = out.shape[:2]
        # 如果是 ROI 模式，且知道 ROI 相对截图原点（0,0），则画矩形
        try:
            roi = request_obj.roi
            if roi and not getattr(request_obj, "globalSearch", False) and getattr(request_obj, "roiMode", "window") != "global":
                x1 = y1 = 0
                x2, y2 = w, h
                # 截图本身就是 ROI，所以整个图都是 ROI，画一条边框即可
                cv2.rectangle(out, (0, 0), (w - 1, h - 1), (0, 0, 255), 2)
                cv2.putText(out, f"ROI: {w}x{h}", (4, min(16, h - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 1, cv2.LINE_AA)
        except Exception:
            pass
        if extra_text:
            cv2.putText(out, extra_text[:80], (4, min(h - 4, 32)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1, cv2.LINE_AA)
        # 保存图片
        save_path = DEBUG_DIR / fname
        cv2.imwrite(str(save_path), out)
        # 保存元数据
        meta = {
            "timestamp": ts,
            "label": label,
            "imageSize": {"width": w, "height": h},
            "matched": (data or {}).get("matched"),
            "reason": (data or {}).get("reason"),
            "candidates": [{
                "text": c.get("text", ""),
                "score": c.get("score"),
                "box": c.get("box")
            } for c in (data or {}).get("candidates", [])[:30]],
        }
        try:
            (DEBUG_DIR / f"{ts}_{label}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass
        return str(save_path)
    except Exception:
        return None

# 预加载 setuptools —— Paddle 内部 cpp_extension 模块在某些环境下会隐式依赖它，
# 如果缺少会在 PaddleOCR() 实例化时抛 "No module named 'setuptools'"。
try:
    import setuptools  # noqa: F401
except Exception:
    pass

dpi(); engine = Engine()
_ocr_available = False
_ocr_init_reason: str | None = None

# 进程启动时间戳: 用于打印各阶段耗时, 定位启动慢 (配合 Electron 侧埋点)
_START_TS = time.time()

# ============ OCR 内存保护 ============
# 大批量识别时 Paddle 内部会累积推理缓存/中间张量, 长时间运行内存只涨不降.
# 超过阈值后由 unload_loop 强制卸载引擎释放内存, 下次请求自动懒加载重载.
# 环境变量 MIXED_RPA_OCR_MAX_MEM_MB 可覆盖, 默认 3GB (正常使用 ~1.5-2GB).
OCR_MAX_MEM_MB = int(os.getenv("MIXED_RPA_OCR_MAX_MEM_MB", "3072"))


def _process_rss_mb() -> int:
    """返回当前进程物理内存 (MB); 获取失败返回 0 (跳过内存检查)."""
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes

            _psapi = ctypes.WinDLL("psapi", use_last_error=True)

            class _PMC(ctypes.Structure):
                _fields_ = [
                    ("cb", wintypes.DWORD),
                    ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            _c = _PMC()
            _c.cb = ctypes.sizeof(_PMC)
            _psapi.GetProcessMemoryInfo(
                ctypes.windll.kernel32.GetCurrentProcess(), ctypes.byref(_c), _c.cb
            )
            return int(_c.WorkingSetSize / (1024 * 1024))
        import resource

        return int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
    except Exception:
        return 0


async def unload_loop():
    global _ocr_available, _ocr_init_reason
    while True:
        await asyncio.sleep(30)
        engine.unload()  # 空闲超时卸载 (现有逻辑)
        if OCR_MAX_MEM_MB > 0 and _process_rss_mb() > OCR_MAX_MEM_MB:
            # 内存超限: 强制卸载 OCR 引擎释放 Paddle 缓存, 下次请求重新懒加载
            if engine.unload(force=True):
                _ocr_available = False
                _ocr_init_reason = None
                print(
                    f"[vision-service] OCR engine unloaded (mem > {OCR_MAX_MEM_MB}MB), "
                    "lazy reload on next request"
                )


@asynccontextmanager
async def lifespan(app):
    global _ocr_available, _ocr_init_reason
    # OCR 改为懒加载: 启动时不再预载 PaddleOCR。
    #   旧行为: 主线程同步 engine.load("ch") 阻塞 6~13.5s, 期间 /health 不就绪,
    #           前端一直"正在初始化后端"转圈 (加上 onefile 解压共 ~40s 才进软件)。
    #   不用后台线程预载的原因: roi_picker 同进程会创建 Tk 解释器 (roi_picker_subprocess),
    #           非主线程初始化 PaddleOCR 有 Tcl_AsyncDelete 跨线程崩溃风险 (C 层 fatal, 无法捕获)。
    #   因此: /health 立即就绪 → 用户马上能进软件; 首次 /ocr/scan 请求时才同步加载
    #         (引擎带锁, 失败原因缓存, 之后请求快速返回 503)。
    _ocr_available = False
    _ocr_init_reason = None
    print(f"[vision-service] HTTP ready in {time.time() - _START_TS:.2f}s (OCR lazy-load)")
    task = asyncio.create_task(unload_loop())
    yield
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task


app = FastAPI(title="Mixed-RPA Vision Service", version="2.0.0", lifespan=lifespan)
# 允许前端（localhost:5173）和 workflow-service 跨域调用
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(Exception)
async def errors(request: Request, exc: Exception):
    return JSONResponse(status_code=500, content={"code": 1, "msg": str(exc), "data": None})


@app.get("/health")
async def health():
    # ⚠️ 不要调用 engine.detail_status() —— 它内部会 available("ch") 触发惰性加载,
    # 首次加载 6~13.5s 会阻塞 /health, 导致前端一直转圈等"后端初始化".
    return Response(data={
        "service": "vision", "version": "2.0.0",
        "ocrAvailable": _ocr_available,
        "ocrInitError": _ocr_init_reason,
        "ocrLoadedLanguages": engine.loaded_languages,
        "ocrLazy": (not _ocr_available and not _ocr_init_reason),  # 懒加载待命(尚未尝试加载)
    })


@app.get("/models/status")
async def models_status():
    return Response(data=model_status())


@app.post("/models/install")
async def models_install(payload: dict):
    import base64
    engine.unload(True)
    return Response(data=install_zip(base64.b64decode(payload["archiveBase64"]), payload.get("language", "ch"), payload.get("sha256")))


@app.post("/capture_roi")
async def cap(request: Capture):
    image, origin = capture(request)
    return Response(data={"imageBase64": encode(image), "origin": origin, "width": image.shape[1], "height": image.shape[0]})


@app.post("/ocr/scan")
async def ocr(request: Ocr):
    global _ocr_available, _ocr_init_reason
    # OCR 懒加载: 首次请求在此同步加载 (主线程, 避免 Tcl_AsyncDelete 跨线程崩溃).
    # 加载失败原因会被 Engine 缓存 (_init_error), 后续请求直接走下方快速 503.
    if not _ocr_available:
        try:
            engine.load(request.language or "ch")
            _ocr_available = True
            _ocr_init_reason = None
        except Exception as _load_err:
            _ocr_available = False
            _ocr_init_reason = engine.get_init_error() or str(_load_err)
            detail = engine.detail_status(probe=False)
            hint = ""
            if detail.get("missingSubdirs") and detail["missingSubdirs"].get("ch"):
                hint = f" 缺失模型子目录: ch/{','.join(detail['missingSubdirs']['ch'])}"
            return JSONResponse(
                status_code=503,
                content={
                    "code": 1,
                    "msg": f"OCR 引擎未加载{('：' + _ocr_init_reason[:200]) if _ocr_init_reason else ''}。请安装 PaddleOCR 模型（设置 -> 模型管理 -> 安装 OCR 模型）{hint}",
                    "data": {"ocrInitError": _ocr_init_reason, "ocrDetail": detail},
                }
            )
    image, origin = capture(request)
    processed = preprocess(image, request.preprocess, request.colorMode)
    try:
        data = engine.scan(processed, request.targetText, request.matchMode, request.resultIndex, request.language, request.customDictionary, request.dictionaryThreshold, request.sortStrategy, request.minConfidence)
    except RuntimeError as _ocr_err:
        avail, reason = engine.available(request.language or "ch")
        return JSONResponse(
            status_code=503,
            content={
                "code": 1,
                "msg": f"OCR 引擎错误: {str(_ocr_err)[:200]}",
                "data": {"ocrAvailable": avail, "ocrInitError": reason or engine.get_init_error()},
            }
        )
    # 增强失败原因：区分"没有任何识别结果"和"识别出了文字但没有匹配目标"
    if not data.get("matched"):
        cands = data.get("candidates") or []
        if len(cands) == 0:
            data["reason"] = "OCR 在截图中未识别到任何文字 (检测 0 行)"
            data["diagnoseStage"] = "ocr-empty"
        else:
            all_texts = " | ".join(f"'{c.get('text','')}'({c.get('score',0):.2f})" for c in cands[:10])
            data["reason"] = (
                f"OCR 识别到 {len(cands)} 行文字，但 {request.matchMode} 匹配 '{request.targetText}' 无命中。"
                f" 候选: {all_texts}"
            )
            data["diagnoseStage"] = "ocr-no-match"
            data["ocrTexts"] = [{"text": c.get("text"), "score": c.get("score"), "originalText": c.get("originalText")} for c in cands[:50]]
    if data.get("matched"):
        data["screenX"] = origin["x"] + data["centerX"]; data["screenY"] = origin["y"] + data["centerY"]
        data["boundingRect"] = {"x": origin["x"] + data["centerX"] - data["width"] // 2, "y": origin["y"] + data["centerY"] - data["height"] // 2, "width": data["width"], "height": data["height"]}
    data["origin"] = origin
    win_info = {}
    try:
        if request.roiMode == "window" and not request.globalSearch:
            w_title = (request.window.title) if request.window else None
            w_handle = (request.window.handle) if request.window else None
            rect = window_rect(w_title, w_handle)
            win_info = {"windowTitle": w_title, "windowHandle": w_handle, "windowRect": {"left": rect.left, "top": rect.top, "right": rect.right, "bottom": rect.bottom, "width": rect.width, "height": rect.height}, "monitor": dict(origin)}
            data["windowDebug"] = win_info
    except Exception:
        pass
    # 失败或无匹配候选时保存调试截图 + 窗口坐标诊断信息
    if not data.get("matched") or not data.get("candidates"):
        try:
            roi_info = ""
            if request.roi:
                roi_info = f"roi=({request.roi.relative_rx},{request.roi.relative_ry}) {request.roi.width}x{request.roi.height}" if request.roiMode != "screen" else f"roi=({request.roi.x},{request.roi.y}) {request.roi.width}x{request.roi.height}"
            win_rect_text = ""
            if win_info and win_info.get("windowRect"):
                wr = win_info["windowRect"]
                win_rect_text = f"win=({wr['left']},{wr['top']}) {wr['width']}x{wr['height']}"
            extra = f"target='{request.targetText}' mode={request.matchMode} {roi_info} {win_rect_text}"
            saved = _save_debug_screenshot(image, request, f"OCR_fail_{request.matchMode}", data, extra)
            if saved:
                data["debugScreenshot"] = saved
        except Exception:
            pass
    if request.annotate:
        data["annotatedBase64"] = encode(annotate_ocr(image, data.get("candidates", []), data.get("selectedIndex")))
    return Response(data=data)


@app.post("/ocr/unload")
async def unload_ocr():
    return Response(data={"unloaded": engine.unload(True)})


@app.post("/orb/match")
async def orb(request: Orb):
    image, origin = capture(request)
    data = match(preprocess(image, request.preprocess), decode(request.templateBase64), request.maxFeature, request.threshold, request.minMatches, request.adaptive, request.scales, request.resultIndex, request.sortStrategy, request.maxResults)
    if data.get("matched"):
        data["screenX"] = origin["x"] + data["centerX"]; data["screenY"] = origin["y"] + data["centerY"]
        rect = data.get("boundingRect")
        if rect:
            data["boundingRect"] = {"x": origin["x"] + rect["x"], "y": origin["y"] + rect["y"], "width": rect["width"], "height": rect["height"]}
    data["origin"] = origin
    if not data.get("matched"):
        try:
            saved = _save_debug_screenshot(image, request, "ORB_fail", data, f"threshold={request.threshold} minMatches={request.minMatches}")
            if saved:
                data["debugScreenshot"] = saved
        except Exception:
            pass
    if request.annotate:
        data["annotatedBase64"] = encode(annotate_orb(image, [x.get("polygon") for x in data.get("candidates", [])] or ([data.get("polygon")] if data.get("polygon") else [])))
    return Response(data=data)


@app.post("/input/click")
async def inp(request: Click):
    click(request.x, request.y, request.button, request.curve, request.randomDelay, request.pressDurationMinMs, request.pressDurationMaxMs, request.count)
    return Response(data={"x": request.x, "y": request.y, "button": request.button, "count": request.count})


@app.post("/input/hover")
async def inp_hover(request: Hover):
    hover(request.x, request.y, request.curve, request.durationMs)
    return Response(data={"x": request.x, "y": request.y, "durationMs": request.durationMs})


@app.post("/input/drag")
async def inp_drag(request: Drag):
    drag(request.x, request.y, request.endX, request.endY, request.curve, request.durationMs, request.steps, request.button)
    return Response(data={"x": request.x, "y": request.y, "endX": request.endX, "endY": request.endY, "button": request.button})


@app.post("/input/press")
async def inp_press(request: Press):
    """按下鼠标键（长按）。holdMs>0 时按住指定毫秒后自动松开"""
    press(request.x, request.y, request.button, request.curve, request.holdMs)
    return Response(data={"x": request.x, "y": request.y, "button": request.button, "holdMs": request.holdMs, "autoReleased": request.holdMs > 0})


@app.post("/input/release")
async def inp_release(request: Release):
    """松开已按下的鼠标键"""
    release(request.x, request.y, request.button, request.curve, request.moveCursor)
    return Response(data={"button": request.button, "moveCursor": request.moveCursor, "x": request.x, "y": request.y})


@app.post("/input/key")
async def key(request: KeyInput):
    key_input(request.key, request.text, request.intervalMinMs, request.intervalMaxMs)
    return Response(data={"key": request.key, "typed": request.text is not None})


# === 新增：滚轮操作（scroll_wheel 使用）===
@app.post("/input/scroll")
async def inp_scroll(request: Scroll):
    scroll(request.deltaX, request.deltaY, request.x, request.y, request.curve)
    return Response(data={"deltaX": request.deltaX, "deltaY": request.deltaY})


@app.post("/window/rect")
async def rect(request: Window):
    # 使用 window_rect_ex 返回详细诊断信息，便于多显示器环境下定位"为什么匹配到了另一块屏幕的窗口"
    from .platform import window_rect_ex
    r = window_rect_ex(request.title, request.handle)
    return Response(data={
        "left": r.rect.left, "top": r.rect.top,
        "right": r.rect.right, "bottom": r.rect.bottom,
        "width": r.rect.width, "height": r.rect.height,
        "_diagnose": {
            "hwnd": r.hwnd,
            "matched_by": r.matched_by,          # handle | title | foreground
            "matched_title": r.matched_title,    # 实际命中的窗口标题
            "handle_valid": r.handle_valid,      # 传入的handle是否有效(IsWindow)
            "title_match_count": r.title_match_count,  # 标题模糊匹配命中的窗口数
            "requested_title": request.title,
            "requested_handle": request.handle,
        }
    })


# === 新增：获取前台窗口（ROI 框选时识别鼠标下的窗口信息）===
@app.post("/window/foreground")
async def foreground_info():
    if sys.platform != 'win32':
        return Response(data={"title": "", "className": "", "handle": 0})
    import win32gui
    hwnd = win32gui.GetForegroundWindow()
    title = win32gui.GetWindowText(hwnd)
    try:
        className = win32gui.GetClassName(hwnd)
    except Exception:
        className = ""
    rc = win32gui.GetWindowRect(hwnd)
    return Response(data={
        "title": title,
        "className": className,
        "handle": hwnd,
        "left": rc[0], "top": rc[1], "right": rc[2], "bottom": rc[3],
        "width": rc[2] - rc[0], "height": rc[3] - rc[1],
    })


# === 新增：获取坐标点处的窗口（ROI 框选后关联目标窗口，避免识别成软件自身）===
@app.post("/window/at_point")
async def window_at_point(request: dict):
    from .platform import window_at_point as _window_at_point
    info = _window_at_point(request.get("x"), request.get("y"))
    if info is None:
        return Response(data=None, msg="window not found")
    return Response(data=info)


# === 新增：ROI 框选（Tkinter 全屏半透明遮罩，返回屏幕坐标 + 窗口信息）===
@app.post("/input/pick_roi")
async def api_pick_roi():
    result = await asyncio.to_thread(pick_roi)
    if result is None:
        err = get_last_error()
        if err:
            return JSONResponse(status_code=500, content={"code": 1, "msg": f"ROI 框选失败: {err}", "data": None})
        return Response(data=None, msg="cancelled")
    return Response(data=result)


# === 新增：系统级录制（pynput 全局钩子，不依赖浏览器，可录制任意软件）===
@app.post("/record/system/start")
async def record_system_start():
    try:
        from .recorder import system_recorder
    except Exception as exc:
        return JSONResponse(status_code=500, content={"code": 1, "msg": f"系统录制组件不可用（缺少 pynput 等依赖）: {exc}", "data": None})
    try:
        return Response(data=system_recorder.start())
    except Exception as exc:
        return JSONResponse(status_code=500, content={"code": 1, "msg": f"启动系统录制失败: {exc}", "data": None})


@app.post("/record/system/stop")
async def record_system_stop():
    try:
        from .recorder import system_recorder
    except Exception as exc:
        return JSONResponse(status_code=500, content={"code": 1, "msg": f"系统录制组件不可用（缺少 pynput 等依赖）: {exc}", "data": None})
    try:
        return Response(data=system_recorder.stop())
    except Exception as exc:
        return JSONResponse(status_code=500, content={"code": 1, "msg": f"停止系统录制失败: {exc}", "data": None})


# === 新增：坐标拾取（Tkinter 全屏半透明遮罩+实时XY显示，点击返回坐标，Esc取消）===
@app.post("/input/pick_coords")
async def api_pick_coords():
    result = await asyncio.to_thread(pick_coords)
    if result is None:
        err = get_last_error()
        if err:
            return JSONResponse(status_code=500, content={"code": 1, "msg": f"坐标拾取失败: {err}", "data": None})
        return Response(data=None, msg="cancelled")
    return Response(data=result)
