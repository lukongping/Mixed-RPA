from __future__ import annotations

import asyncio
import json
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .ai_assistant import diagnose, generate_workflow, optimize_workflow
from .ai_provider import get_ai_config, save_ai_config, test_connection
from .assets import AssetStore
from .clients import Clients
from .distributed import AgentRegistry
from .events import EventBus
from .migrations import migrate_workflow
from .models import (
    AiGenerateRequest, AssetCreateRequest, DecryptRequest, DistributedAgentRequest,
    EncryptRequest, LoadRequest, PluginToggleRequest, Response, ScheduleRequest,
    StartRequest, Status, VersionCreateRequest, VisionTestRequest, Workflow,
)
from .plugins import plugin_manager
from .runtime import Runtime
from .scheduler import ScheduleManager
from .security import decrypt_workflow, encrypt_workflow
from .versioning import VersionStore

bus = EventBus()
clients = Clients()
runtime = Runtime(bus, clients)
assets = AssetStore()
versions = VersionStore()
agents = AgentRegistry()


async def execute_schedule(item: dict[str, Any]) -> None:
    raw = json.loads(Path(item["workflowPath"]).read_text(encoding="utf-8"))
    migrated, _ = migrate_workflow(raw)
    child = Runtime(bus, clients, parent=runtime)
    child.load(Workflow.model_validate(migrated))
    await child.start(item.get("variables", {}))
    await child.task


scheduler = ScheduleManager(execute_schedule)


@asynccontextmanager
async def lifespan(app):
    scheduler.start()
    yield
    scheduler.shutdown()
    await clients.close()


app = FastAPI(title="Mixed-RPA Workflow Service", version="2.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(Exception)
async def errors(request: Request, exc: Exception):
    return JSONResponse(status_code=500, content={"code": 1, "msg": str(exc), "data": None})


@app.get("/health")
async def health():
    return Response(data={"service": "workflow", "version": "2.0.0", "status": runtime.status})


def parse_workflow(value: dict[str, Any] | Workflow) -> tuple[Workflow, list[str]]:
    if isinstance(value, Workflow):
        raw = value.model_dump(mode="json")
    else:
        raw = value
    migrated, notes = migrate_workflow(raw)
    return Workflow.model_validate(migrated), notes


@app.post("/api/workflow/migrate")
async def migrate(request: LoadRequest):
    workflow, notes = parse_workflow(request.workflow)
    return Response(data={"workflow": workflow.model_dump(mode="json"), "notes": notes})


@app.post("/api/workflow/export")
async def export_workflow(payload: dict[str, Any]):
    workflow, notes = parse_workflow(payload["workflow"])
    raw = workflow.model_dump(mode="json")
    if payload.get("mode", "reference") == "embedded": raw = assets.embed_workflow(raw)
    return Response(data={"workflow": raw, "mode": payload.get("mode", "reference"), "migrationNotes": notes})


@app.post("/api/workflow/import")
async def import_workflow(payload: dict[str, Any]):
    imported, mapping = assets.import_manifest(payload["workflow"])
    workflow, notes = parse_workflow(imported)
    return Response(data={"workflow": workflow.model_dump(mode="json"), "assetMapping": mapping, "migrationNotes": notes})


@app.post("/api/workflow/load")
async def load(request: LoadRequest):
    workflow, notes = parse_workflow(request.workflow)
    runtime.load(workflow)
    return Response(data={**runtime.snapshot(), "migrationNotes": notes, "workflow": workflow.model_dump(mode="json")})


@app.post("/api/workflow/start")
async def start(request: StartRequest):
    if request.workflow:
        # 若上一次运行尚未结束（如无限循环流程），先停止旧任务再加载新流程，
        # 避免直接 load 抛出 "Cannot load while running" 导致 500。
        if runtime.status in {Status.RUNNING, Status.PAUSED, Status.STOPPING}:
            await runtime.stop()
            if runtime.task:
                try:
                    await asyncio.wait_for(runtime.task, timeout=30)
                except (asyncio.TimeoutError, asyncio.CancelledError):
                    runtime.task.cancel()  # 兜底强制取消
        workflow, _ = parse_workflow(request.workflow)
        runtime.load(workflow)
    resume = runtime.snapshots.get(request.resumeSnapshotId) if request.resumeSnapshotId else None
    if resume and not runtime.workflow:
        workflow, _ = parse_workflow(resume["workflow"])
        runtime.load(workflow)
    return Response(data={"runId": await runtime.start(request.variables, request.startNodeId, resume)})


@app.post("/api/workflow/pause")
async def pause():
    await runtime.pause(); return Response(data=runtime.snapshot())


@app.post("/api/workflow/resume")
async def resume():
    await runtime.resume(); return Response(data=runtime.snapshot())


@app.post("/api/workflow/step")
async def step(payload: dict[str, Any] | None = None):
    # 单步执行：每次只执行一个节点，执行完自动暂停。
    # 运行/暂停中：放行一个节点（配合断点/暂停使用）；
    # 空闲/已结束时：自动以单步模式启动流程（附带 workflow 时先加载），
    # 避免"流程没在运行，点了单步没反应"。
    if runtime.status in {Status.RUNNING, Status.PAUSED, Status.STOPPING}:
        await runtime.step()
    else:
        if payload and payload.get("workflow"):
            workflow, _ = parse_workflow(payload["workflow"])
            runtime.load(workflow)
        if not runtime.workflow:
            raise RuntimeError("没有可执行的流程：请先打开/导入一个工作流，再点击【单步】")
        # 必须先置 step_once 再 start()，否则异步任务可能先跑完首个节点才收到标记、不会暂停
        await runtime.step()
        await runtime.start()
    return Response(data=runtime.snapshot())


@app.post("/api/workflow/stop")
async def stop():
    await runtime.stop(); return Response(data=runtime.snapshot())


@app.get("/api/workflow/status")
async def status():
    return Response(data=runtime.snapshot())


@app.get("/api/runtime/metrics")
async def metrics():
    return Response(data=runtime.metrics.report())


@app.get("/api/runtime/snapshots")
async def snapshots(runId: str | None = None):
    return Response(data=runtime.snapshots.list(runId))


@app.get("/api/runtime/snapshots/{snapshot_id}")
async def get_snapshot(snapshot_id: str):
    return Response(data=runtime.snapshots.get(snapshot_id))


@app.post("/api/vision/test")
async def vision_test(request: VisionTestRequest):
    payload = {**request.payload, "annotate": request.annotate}
    return Response(data=await clients.vision("/ocr/scan" if request.mode == "ocr" else "/orb/match", payload))


@app.post("/api/vision/pick_roi")
async def vision_pick_roi():
    return Response(data=await clients.vision("/input/pick_roi"))


@app.post("/api/vision/pick_coords")
async def vision_pick_coords():
    return Response(data=await clients.vision("/input/pick_coords"))


@app.post("/api/vision/window_rect")
async def vision_window_rect(request: dict[str, Any]):
    return Response(data=await clients.vision("/window/rect", request))


@app.post("/api/vision/window_foreground")
async def vision_window_foreground():
    return Response(data=await clients.vision("/window/foreground"))


@app.post("/api/vision/window_at_point")
async def vision_window_at_point(request: dict[str, Any]):
    return Response(data=await clients.vision("/window/at_point", request))


# 系统级录制代理：经 workflow-service 中转（自动等待 vision 就绪+重试），避免浏览器
# 直连 8766 在 vision 未就绪/崩溃时直接 Network Error
@app.post("/api/vision/system_record_start")
async def vision_system_record_start():
    return Response(data=await clients.vision("/record/system/start"))


@app.post("/api/vision/system_record_stop")
async def vision_system_record_stop():
    return Response(data=await clients.vision("/record/system/stop"))


# ======================== 系统对话框（文件/文件夹选择）========================
@app.post("/api/system/pick_file")
async def system_pick_file(request: dict[str, Any]):
    """弹出系统文件选择对话框。请求可含 title, initialdir, filetypes, save(是否保存对话框)。"""
    def run():
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        try:
            title = request.get("title") or "选择文件"
            initialdir = request.get("initialdir") or "."
            filetypes = request.get("filetypes") or [("所有文件", "*.*")]
            if request.get("save"):
                path = filedialog.asksaveasfilename(title=title, initialdir=initialdir, filetypes=filetypes)
            else:
                path = filedialog.askopenfilename(title=title, initialdir=initialdir, filetypes=filetypes)
            return path if path else None
        finally:
            root.destroy()
    return Response(data=await asyncio.to_thread(run))


@app.post("/api/system/pick_folder")
async def system_pick_folder(request: dict[str, Any]):
    """弹出系统文件夹选择对话框。请求可含 title, initialdir。"""
    def run():
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        try:
            title = request.get("title") or "选择文件夹"
            initialdir = request.get("initialdir") or "."
            path = filedialog.askdirectory(title=title, initialdir=initialdir)
            return path if path else None
        finally:
            root.destroy()
    return Response(data=await asyncio.to_thread(run))


@app.post("/api/system/write_file")
async def system_write_file(request: dict[str, Any]):
    """将内容写入指定路径（供前端保存工作流/文本文件时覆盖导入路径使用）。"""
    path = str(request.get("path") or "").strip()
    content = str(request.get("content") or "")
    if not path:
        return Response(code=1, msg="path 不能为空", data=None)
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(content, encoding="utf-8")
        return Response(data={"path": path, "written": True})
    except Exception as exc:
        return Response(code=1, msg=f"写入失败: {exc}", data=None)


@app.get("/api/system/list_windows")
async def system_list_windows():
    """列出当前所有可见窗口，返回 [{hwnd, title, pid}, ...]"""
    def run():
        import win32gui
        windows = []
        def cb(hwnd, _):
            try:
                if win32gui.IsWindowVisible(hwnd):
                    title = win32gui.GetWindowText(hwnd)
                    if title:
                        windows.append({
                            "hwnd": hwnd,
                            "title": title,
                            "class_name": win32gui.GetClassName(hwnd) or "",
                        })
            except Exception:
                pass
        try:
            win32gui.EnumWindows(cb, None)
        except Exception:
            pass
        windows.sort(key=lambda w: w["title"].lower())
        return windows
    return Response(data=await asyncio.to_thread(run))


# ======================== 坐标回测功能 ========================

async def _probe_screen_rect_for_node(node_cfg: dict[str, Any], clients: Clients) -> dict[str, Any] | None:
    """
    根据节点类型计算「屏幕坐标(中心)」以及额外的诊断信息。
    返回 {x, y, w, h, desc, kind}；无法计算则返回 None。
    """
    ntype = node_cfg.get("type", "")
    cfg = node_cfg.get("config", {}) or {}
    action = cfg.get("action")

    # === 1. OCR / ORB / 视觉动作 类节点 ===
    uses_vision_roi = False
    if ntype in {"ocr_locate", "orb_locate", "desktop_action", "vision_action"}:
        uses_vision_roi = True
    if uses_vision_roi or (ntype == "dom_locate" and cfg.get("roiMode")):
        roi_mode = cfg.get("roiMode", "window")
        roi = dict(cfg.get("roi") or {})
        if cfg.get("globalSearch") or roi_mode == "global":
            return {"kind": ntype, "desc": "全局搜索（无固定坐标）", "skip": True}
        try:
            if roi_mode == "dom_anchor":
                anchor = cfg.get("domAnchor") or {}
                rect = await clients.browser("/dom/screen-rect", anchor)
                if not rect:
                    return {"kind": ntype, "desc": "DOM 锚点无法定位", "error": True}
                x = int(rect["x"] + roi.get("relative_rx", roi.get("x", 0)))
                y = int(rect["y"] + roi.get("relative_ry", roi.get("y", 0)))
                w = int(roi.get("width", rect.get("width", 0) or 0))
                h = int(roi.get("height", rect.get("height", 0) or 0))
                return {"kind": ntype, "x": x + w // 2, "y": y + h // 2, "w": w, "h": h, "rect": {"x": x, "y": y, "width": w, "height": h}, "desc": f"[dom_anchor] ROI {w}x{h}"}
            if roi_mode == "screen":
                x = int(roi.get("x", roi.get("relative_rx", 0)) or 0)
                y = int(roi.get("y", roi.get("relative_ry", 0)) or 0)
                w = int(roi.get("width", 0) or 0)
                h = int(roi.get("height", 0) or 0)
                return {"kind": ntype, "x": x + w // 2, "y": y + h // 2, "w": w, "h": h, "rect": {"x": x, "y": y, "width": w, "height": h}, "desc": f"[screen] ROI {w}x{h}"}
            # window 模式：调用 vision-service /window/rect 拿到窗口屏幕位置
            win_cfg = cfg.get("window") or {}
            has_handle = bool(win_cfg.get("handle"))
            has_snapshot = bool(isinstance(win_cfg.get("snapshotAtRoiPick"), dict)
                                and isinstance((win_cfg.get("snapshotAtRoiPick") or {}).get("width"), int))
            cfg_handle = win_cfg.get("handle")
            cfg_title = win_cfg.get("title") or ""
            # 先用 (title + handle) 定位，优先走句柄精确定位
            rect = None
            diagnose = None
            used_fallback_title_only = False
            if has_handle:
                rect = await clients.vision("/window/rect", {"title": cfg_title, "handle": cfg_handle})
                diagnose = (rect or {}).get("_diagnose") if isinstance(rect, dict) else None
                # 如果句柄无效（matched_by != "handle" 或窗口尺寸全0），降级为仅title模糊查找
                matched_by = (diagnose or {}).get("matched_by") if isinstance(diagnose, dict) else None
                w0 = int((rect or {}).get("width", 0) or 0)
                h0 = int((rect or {}).get("height", 0) or 0)
                if matched_by != "handle" or (w0 <= 0 and h0 <= 0):
                    rect2 = await clients.vision("/window/rect", {"title": cfg_title})
                    if rect2 and (int((rect2 or {}).get("width", 0) or 0) > 0
                                  or int((rect2 or {}).get("height", 0) or 0) > 0):
                        rect = rect2
                        diagnose = (rect2 or {}).get("_diagnose") if isinstance(rect2, dict) else None
                        used_fallback_title_only = True
            else:
                rect = await clients.vision("/window/rect", {"title": cfg_title})
                diagnose = (rect or {}).get("_diagnose") if isinstance(rect, dict) else None
            left = int((rect or {}).get("left", 0))
            top = int((rect or {}).get("top", 0))
            win_w = int((rect or {}).get("width", 0))
            win_h = int((rect or {}).get("height", 0))
            rx = int(roi.get("relative_rx", roi.get("x", 0)) or 0)
            ry = int(roi.get("relative_ry", roi.get("y", 0)) or 0)
            rw = int(roi.get("width", 0) or 0)
            rh = int(roi.get("height", 0) or 0)
            extras = []
            warnings = []
            # === 关键诊断：1) matched_by 非 handle 说明没按句柄定位 ===
            matched_by = (diagnose or {}).get("matched_by") if isinstance(diagnose, dict) else None
            title_match_count = int((diagnose or {}).get("title_match_count", 0) or 0) if isinstance(diagnose, dict) else 0
            if has_handle and matched_by and matched_by != "handle":
                handle_valid = (diagnose or {}).get("handle_valid", False) if isinstance(diagnose, dict) else False
                warnings.append(
                    f"⚠️未按句柄定位！配置有handle={cfg_handle}(有效={handle_valid})，"
                    f"但实际用了【{matched_by}】匹配。原因：句柄对应的窗口已关闭/重开，"
                    f"请重新框选ROI绑定新窗口句柄！"
                )
            if matched_by == "title" and title_match_count and title_match_count > 1:
                warnings.append(
                    f"⚠️标题模糊匹配命中 {title_match_count} 个同名窗口！"
                    f"多开Chrome时极易匹配到其他屏幕的错误窗口，请务必用句柄定位（重新框选ROI）。"
                )
            # === 关键诊断：2) snapshot vs 当前查询 尺寸/位置 差异大 = 跨屏幕或另一个窗口 ===
            snapshot = win_cfg.get("snapshotAtRoiPick") or {}
            if isinstance(snapshot, dict) and isinstance(snapshot.get("width"), int):
                snap_left = int(snapshot.get("left", 0))
                snap_top = int(snapshot.get("top", 0))
                snap_w = int(snapshot.get("width", 0))
                snap_h = int(snapshot.get("height", 0))
                dx = left - snap_left if (rect and win_w > 0) else 0
                dy = top - snap_top if (rect and win_h > 0) else 0
                dw = win_w - snap_w
                dh = win_h - snap_h
                # 尺寸差异>100 = 这绝对不是同一个窗口（最大化/窗口化可能产生200左右差异，但跨屏+尺寸变=两个窗口）
                moved_or_swapped = (abs(dx) > 100) or (abs(dy) > 100) or (abs(dw) > 100) or (abs(dh) > 100)
                if moved_or_swapped and rect and win_w > 0:
                    tag = "🔴疑似匹配到错误窗口" if (abs(dw) > 100 or abs(dh) > 100) else "⚠️窗口已移动/跨屏"
                    warnings.append(
                        f"{tag}：框选ROI时窗口在({snap_left},{snap_top}){snap_w}x{snap_h}，"
                        f"当前查询到的在({left},{top}){win_w}x{win_h}（偏移dx={dx}, dy={dy}, 尺寸差Δw={dw},Δh={dh}）。"
                        f"请重新框选ROI！"
                    )
                if used_fallback_title_only:
                    warnings.append(
                        "⚠️窗口句柄已失效（原窗口被关闭重开）：已降级为按标题模糊匹配，"
                        "多开Chrome时可能匹配到其他屏幕的错误窗口，请重新框选ROI绑定新句柄！"
                    )
            else:
                # 老配置（没保存snapshot）无法校验
                if has_handle and used_fallback_title_only:
                    warnings.append("⚠️窗口句柄失效：已降级按标题查找，多开Chrome可能匹配错误窗口！")
            # 配置本身的问题（没handle也没snapshot）
            if not has_handle:
                warnings.append(
                    "⚠️配置缺少窗口句柄(handle)：这是旧版ROI框选或手工导入的配置，"
                    "在多显示器+多开Chrome环境下100%会匹配到错误窗口！请立即重新框选ROI。"
                )
            if not has_snapshot:
                warnings.append("ℹ️配置缺少框选时窗口快照：无法自动检测窗口跨屏移动，请重新框选ROI生成快照。")
            # 注意：warnings 不再拼进 desc，由前端单独打印，避免日志重复显示
            extra = " ".join(extras).strip()
            has_error = bool(not rect or (win_w <= 0 and win_h <= 0))
            return {
                "kind": ntype,
                "x": left + rx + rw // 2,
                "y": top + ry + rh // 2,
                "w": rw, "h": rh,
                "rect": {"x": left + rx, "y": top + ry, "width": rw, "height": rh},
                "window": {"left": left, "top": top, "width": win_w, "height": win_h},
                "windowMoved": bool(warnings),
                "warnings": warnings,
                "desc": f"[window] win=({left},{top}){win_w}x{win_h} + roi_rel=({rx},{ry}) {rw}x{rh} {extra}".strip(),
                "error": has_error,
                # 调试信息（前端可打印）
                "_debug": {
                    "has_handle": has_handle,
                    "has_snapshot": has_snapshot,
                    "cfg_handle": cfg_handle,
                    "cfg_title": cfg_title,
                    "matched_by": matched_by,
                    "title_match_count": title_match_count,
                    "used_fallback_title_only": used_fallback_title_only,
                },
            }
        except Exception as e:
            return {"kind": ntype, "desc": f"计算坐标出错: {e}", "error": True}

    # === 2. DOM Locate / BrowserAction (DOM 点击或系统模式点击) ===
    if ntype == "dom_locate" or (ntype == "browser_action" and action in {"click", "double_click", "middle_click", "hover"}):
        dom = cfg.get("dom") if ntype == "dom_locate" else cfg
        sel = (dom or {}).get("selector") if isinstance(dom, dict) else None
        if sel:
            try:
                # 先 try locate，然后转屏幕 rect
                locate = await clients.browser("/dom/action", {"selector": sel, "timeoutMs": dom.get("timeoutMs", 3000) if isinstance(dom, dict) else 3000, "action": "locate"})
                rect = await clients.browser("/dom/screen-rect", {"selector": sel})
                if rect and rect.get("width"):
                    x, y, w, h = int(rect["x"]), int(rect["y"]), int(rect["width"]), int(rect["height"])
                    return {"kind": ntype, "x": x + w // 2, "y": y + h // 2, "w": w, "h": h, "rect": {"x": x, "y": y, "width": w, "height": h}, "desc": f"[DOM] {sel} -> ({x},{y}){w}x{h}"}
                else:
                    return {"kind": ntype, "desc": f"[DOM] 选择器 {sel} 定位成功但无法转屏幕坐标（可能页面未激活）", "error": True}
            except Exception as e:
                return {"kind": ntype, "desc": f"[DOM] 选择器 {sel} 定位失败: {e}", "error": True}
        # 系统模式但无 selector，兜底
        mode = cfg.get("interactionMode", "dom")
        if mode == "system":
            return {"kind": ntype, "desc": "[系统模式] 需依赖前面节点结果，无法独立计算坐标", "skip": True}
        return {"kind": ntype, "desc": "无选择器配置", "skip": True}

    # === 3. scroll_wheel / scroll ===
    if ntype == "browser_action" and action in {"scroll", "scroll_wheel"}:
        # scroll_wheel（系统鼠标滚轮）需要把鼠标移到窗口中心才能生效 → 计算 window 中心
        mode = cfg.get("interactionMode", "dom")
        win_cfg = cfg.get("window") or {}
        if mode == "system":
            rect = None
            try:
                rect = await clients.vision("/window/rect", {"title": win_cfg.get("title"), "handle": win_cfg.get("handle")})
            except Exception:
                pass
            if rect and int((rect or {}).get("width", 0) or 0) > 0:
                left = int(rect.get("left", 0))
                top = int(rect.get("top", 0))
                w = int(rect.get("width", 0))
                h = int(rect.get("height", 0))
                off_x = int(cfg.get("clickOffsetX", 0))
                off_y = int(cfg.get("clickOffsetY", 0))
                # 显式 scrollAtX/scrollAtY 优先级最高
                if isinstance(cfg.get("scrollAtX"), int) and isinstance(cfg.get("scrollAtY"), int):
                    sx, sy = int(cfg["scrollAtX"]), int(cfg["scrollAtY"])
                    desc_ex = f" 显式坐标 scrollAt=({sx},{sy})"
                else:
                    sx, sy = left + w // 2 + off_x, top + h // 2 + off_y
                    desc_ex = f" 自动定位窗口中心 + 偏移({off_x},{off_y})"
                warnings = []
                if not win_cfg.get("handle"):
                    warnings.append("ℹ️scroll节点缺少窗口句柄：多显示器下可能定位到其他屏幕的Chrome，建议从带ROI的节点复制窗口配置。")
                desc = f"[滚动系统滚轮] win=({left},{top}){w}x{h}，wheelDelta=({cfg.get('wheelDeltaX',0)},{cfg.get('wheelDeltaY',3)}){desc_ex}"
                # 注意：warnings 不再拼进 desc，由前端单独打印，避免日志重复显示
                return {
                    "kind": ntype, "x": sx, "y": sy, "w": 0, "h": 0,
                    "rect": {"x": sx, "y": sy, "width": 1, "height": 1},
                    "window": {"left": left, "top": top, "width": w, "height": h},
                    "windowMoved": bool(warnings),
                    "warnings": warnings,
                    "desc": desc,
                    "error": False,
                }
        # DOM scroll 或 window 查找失败
        if mode == "system":
            return {"kind": ntype, "desc": "[滚动] 未找到目标窗口配置，请先在节点中配置 window.title/handle", "skip": True, "error": True}
        return {"kind": ntype, "desc": "[滚动 DOM] 无固定屏幕坐标（在浏览器内部执行）", "skip": True}

    return None


async def _move_and_hold(clients, info: dict, x: int, y: int, hold_ms: int) -> None:
    """把鼠标移动到目标坐标并停留 hold_ms（回测用）。窗口模式先置前台。"""
    if info.get("window"):
        try:
            await clients.vision("/window/foreground")
        except Exception:
            pass
    await clients.vision("/input/hover", {"x": x, "y": y, "curve": False, "durationMs": 200})
    await asyncio.sleep(max(0.5, hold_ms / 1000.0))


@app.post("/api/workflow/probe_coords")
async def probe_coords(payload: dict[str, Any]):
    """
    坐标回测：
    遍历传入工作流里的节点，逐个把鼠标移动到该节点实际作用的屏幕坐标停留 3 秒，
    让用户直观看到坐标是否正确。
    返回：每一步的诊断信息。
    """
    raw_workflow = payload.get("workflow")
    if not raw_workflow:
        raise ValueError("workflow 不能为空")
    # 1) 加载并迁移
    workflow, _ = parse_workflow(raw_workflow)
    hold_ms = int(payload.get("holdMs", 3000))

    # 2) 按节点顺序排列（根据 connections 从 start 开始 BFS）
    nodes = {n.id: n for n in workflow.nodes}
    from .models import Workflow as WF
    order: list[str] = []
    visited: set[str] = set()
    edges_out: dict[str, list[str]] = {}
    for e in workflow.connections:
        edges_out.setdefault(e.source, []).append(e.target)
    start_ids = [n.id for n in workflow.nodes if n.type == "start"]
    queue = list(start_ids)
    while queue:
        cur = queue.pop(0)
        if cur in visited or cur not in nodes:
            continue
        visited.add(cur)
        order.append(cur)
        for nxt in edges_out.get(cur, []):
            if nxt not in visited:
                queue.append(nxt)
    # 剩余未访问的节点也加进去
    for n in workflow.nodes:
        if n.id not in visited:
            order.append(n.id)

    results: list[dict[str, Any]] = []
    first_attach_done = False
    # 单个节点坐标计算/鼠标移动的超时上限：防止后端某个调用挂起导致整个回测"卡住"
    NODE_PROBE_TIMEOUT = 45.0
    NODE_MOVE_TIMEOUT = 40.0
    for nid in order:
        node = nodes[nid]
        # 如果是浏览器 start（连接已有浏览器），先执行让会话建立
        if node.type == "browser_action" and node.config.get("action") == "start":
            try:
                resp = await asyncio.wait_for(clients.browser("/browser/start", node.config), timeout=30)
                first_attach_done = True
                attach_desc = "已初始化浏览器会话（坐标回测会从后续节点开始）"
                if resp and isinstance(resp, dict):
                    if resp.get("autoDetected"):
                        attach_desc += f"【已自动探测并连接 9222 端口的调试 Chrome】 cdpEndpoint={resp.get('cdpEndpoint')}, 打开了 {resp.get('pages', '?')} 个页面, 当前={resp.get('currentPageUrl', '')[:80]}"
                    elif resp.get("attached"):
                        attach_desc += f" cdpEndpoint={resp.get('cdpEndpoint')}, 打开了 {resp.get('pages', '?')} 个页面, 当前={resp.get('currentPageUrl', '')[:80]}"
                    else:
                        attach_desc += f"（新开浏览器） {resp.get('sessionId') or ''}"
                results.append({
                    "nodeId": node.id,
                    "nodeName": node.name or node.type,
                    "nodeType": node.type,
                    "info": {"kind": "browser_action", "desc": attach_desc}
                })
            except Exception as e:
                err_text = str(e)
                # ⚠️ OCR/系统鼠标路径不依赖 browser-service！说明给用户看让他不慌
                hint = ""
                if "connection attempts failed" in err_text.lower() or "network_timeout" in err_text.lower() or "connect" in err_text.lower():
                    hint = ("【注意：OCR定位/系统鼠标流程不依赖 browser-service，不影响后续节点坐标回测！】"
                            "原因：workflow-service 连不上 browser-service(127.0.0.1:8767)，请检查："
                            "1. 是否运行了 .\\scripts\\dev.ps1 启动三个服务？"
                            "2. 或者单独启动 browser-service：cd browser-service ; npm run dev"
                            "3. 如果仅使用 OCR/视觉/桌面节点，完全不需要 browser-service，可忽略此报错。")
                else:
                    hint = ("【注意：OCR定位/系统鼠标路径不依赖 browser-service，不影响后续节点坐标回测！】"
                            "如果需要连接已有Chrome：请先运行 scripts\\启动Chrome调试模式.bat 打开Chrome（9222调试端口），"
                            "或在浏览器节点里显式配置 cdpEndpoint=http://127.0.0.1:9222")
                results.append({
                    "nodeId": node.id,
                    "nodeName": node.name or node.type,
                    "nodeType": node.type,
                    "info": {
                        "kind": "browser_action",
                        "desc": f"连接浏览器失败: {err_text} {hint}",
                        "error": True,
                        "warnings": [hint],
                    }
                })
            continue
        # 只处理与坐标有关的节点
        probe_payload = {"type": node.type, "config": node.config}
        try:
            info = await asyncio.wait_for(_probe_screen_rect_for_node(probe_payload, clients), timeout=NODE_PROBE_TIMEOUT)
        except asyncio.TimeoutError:
            results.append({
                "nodeId": node.id,
                "nodeName": node.name or node.type,
                "nodeType": node.type,
                "info": {"kind": node.type, "desc": f"坐标计算超时(>{NODE_PROBE_TIMEOUT}s)，已跳过", "error": True}
            })
            continue
        except Exception as exc:
            results.append({
                "nodeId": node.id,
                "nodeName": node.name or node.type,
                "nodeType": node.type,
                "info": {"kind": node.type, "desc": f"坐标计算失败: {exc}", "error": True}
            })
            continue
        if info is None:
            continue
        step = {
            "nodeId": node.id,
            "nodeName": node.name or node.type,
            "nodeType": node.type,
            "info": info,
        }
        if info.get("skip"):
            results.append(step)
            continue
        # 若可计算坐标：把鼠标移过去并停留 hold_ms
        if not info.get("error") and "x" in info and "y" in info:
            x, y = int(info["x"]), int(info["y"])
            try:
                await asyncio.wait_for(_move_and_hold(clients, info, x, y, hold_ms), timeout=NODE_MOVE_TIMEOUT)
                step["moved"] = True
                step["holdMs"] = hold_ms
            except asyncio.TimeoutError:
                step["moveError"] = f"鼠标移动超时(>{NODE_MOVE_TIMEOUT}s)"
                info["desc"] = info.get("desc", "") + f"（移动鼠标超时）"
                info["error"] = True
            except Exception as e:
                step["moveError"] = str(e)
                info["desc"] = info.get("desc", "") + f"（移动鼠标失败: {e}）"
                info["error"] = True
        results.append(step)
    return Response(data={"count": len(results), "steps": results})


@app.get("/api/assets")
async def list_assets(): return Response(data=assets.list())


@app.post("/api/assets")
async def create_asset(request: AssetCreateRequest):
    return Response(data=assets.create(request.name, request.imageBase64, request.category, request.tags, request.metadata))


@app.post("/api/assets/import")
async def import_assets(payload: dict[str, Any]):
    result = [assets.create(item.get("name", str(uuid.uuid4())), item["imageBase64"], payload.get("category", "default"), item.get("tags", []), item.get("metadata", {})) for item in payload.get("files", [])]
    return Response(data=result)


@app.get("/api/assets/{asset_id}")
async def get_asset(asset_id: str, includeData: bool = False): return Response(data=assets.get(asset_id, includeData))


@app.patch("/api/assets/{asset_id}")
async def update_asset(asset_id: str, changes: dict[str, Any]): return Response(data=assets.update(asset_id, **changes))


@app.delete("/api/assets/{asset_id}")
async def delete_asset(asset_id: str): assets.delete(asset_id); return Response(data={"deleted": asset_id})


@app.post("/api/assets/cleanup")
async def cleanup_assets(payload: dict[str, Any]): return Response(data={"removed": assets.cleanup(set(payload.get("referencedIds", [])))})


@app.post("/api/versions")
async def create_version(request: VersionCreateRequest): return Response(data=versions.create(request.workflow, request.name, request.description))


@app.get("/api/versions/{workflow_id}")
async def list_versions(workflow_id: str): return Response(data=versions.list(workflow_id))


@app.get("/api/versions/{workflow_id}/{version_id}")
async def get_version(workflow_id: str, version_id: str): return Response(data=versions.get(workflow_id, version_id))


@app.post("/api/versions/{workflow_id}/{version_id}/rollback")
async def rollback_version(workflow_id: str, version_id: str): return Response(data=versions.get(workflow_id, version_id)["workflow"])


@app.post("/api/versions/diff")
async def diff_versions(payload: dict[str, Any]): return Response(data=versions.diff(payload["left"], payload["right"]))


@app.post("/api/security/encrypt")
async def encrypt(request: EncryptRequest):
    workflow = assets.embed_workflow(request.workflow) if request.embedAssets else request.workflow
    return Response(data={"payload": encrypt_workflow(workflow, request.password, readonly=request.readonly, run_password=request.runPassword, embed_assets=request.embedAssets)})


@app.post("/api/security/decrypt")
async def decrypt(request: DecryptRequest):
    result = decrypt_workflow(request.payload, request.password, request.runPassword)
    if result.get("policy", {}).get("embedAssets"):
        result["workflow"], result["assetMapping"] = assets.import_manifest(result["workflow"])
    return Response(data=result)


@app.get("/api/schedules")
async def list_schedules(): return Response(data=scheduler.list())


@app.post("/api/schedules")
async def put_schedule(request: ScheduleRequest): return Response(data=scheduler.put(request.model_dump(mode="json")))


@app.delete("/api/schedules/{schedule_id}")
async def delete_schedule(schedule_id: str): scheduler.delete(schedule_id); return Response(data={"deleted": schedule_id})


@app.get("/api/plugins")
async def list_plugins(): return Response(data=plugin_manager.list())


@app.post("/api/plugins/install")
async def install_plugin(payload: dict[str, Any]):
    import base64
    content = base64.b64decode(payload["contentBase64"]) if payload.get("contentBase64") else str(payload.get("content", "")).encode("utf-8")
    return Response(data=plugin_manager.install(payload.get("filename", "plugin.py"), content))


@app.post("/api/plugins/toggle")
async def toggle_plugin(request: PluginToggleRequest): plugin_manager.set_enabled(request.name, request.enabled); return Response(data={"name": request.name, "enabled": request.enabled})


@app.delete("/api/plugins/{name}")
async def uninstall_plugin(name: str): plugin_manager.uninstall(name); return Response(data={"deleted": name})


@app.post("/api/ai/optimize")
async def ai_optimize(payload: dict[str, Any]): return Response(data=await optimize_workflow(payload))


@app.post("/api/ai/diagnose")
async def ai_diagnose(payload: dict[str, Any] | None = None): return Response(data=diagnose(payload or runtime.metrics.report()))


@app.post("/api/ai/generate")
async def ai_generate(request: AiGenerateRequest): return Response(data=await generate_workflow(request.prompt, request.workflowName))


@app.get("/api/ai/config")
async def ai_config_get(): return Response(data=get_ai_config())


@app.post("/api/ai/config")
async def ai_config_save(payload: dict[str, Any]): return Response(data=save_ai_config(payload))


@app.post("/api/ai/test")
async def ai_test(): return Response(data=await test_connection())


@app.get("/api/agents")
async def list_agents(): return Response(data=list(agents.agents.values()))


@app.post("/api/agents/register")
async def register_agent(request: DistributedAgentRequest): return Response(data=agents.register(request.model_dump(mode="json")))


@app.post("/api/agents/{agent_id}/heartbeat")
async def agent_heartbeat(agent_id: str, payload: dict[str, Any]): return Response(data=agents.heartbeat(agent_id, payload))


@app.post("/api/agents/jobs")
async def enqueue_job(payload: dict[str, Any]): payload.setdefault("id", str(uuid.uuid4())); return Response(data=agents.enqueue(payload))


@app.get("/api/agents/{agent_id}/jobs/next")
async def pull_job(agent_id: str): return Response(data=agents.pull(agent_id))


@app.websocket("/ws/runtime")
async def ws(socket: WebSocket):
    await socket.accept(); queue = bus.subscribe()
    try:
        await socket.send_json({"event": "runtime.snapshot", "data": runtime.snapshot()})
        while True: await socket.send_json(await queue.get())
    except WebSocketDisconnect: pass
    finally: bus.unsubscribe(queue)
