"""
ROI 框选 / 坐标拾取 主入口.

调用策略 (按优先级, 失败则 fallback):
  1. 优先: 同进程调用 roi_picker_subprocess._pick_main(mode)
     - 无 Paddle 依赖冲突风险 (Lite build 无 Paddle)
     - 无需处理 stdout 管道, 直接返回 dict
  2. 兜底: 子进程调用 roi_picker_subprocess.py
     - 通过 MIXED_RPA_OUTPUT 临时文件传递结果 (避免 PyInstaller console
       =False 时 sys.stdout=None 问题)
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading

_lock = threading.Lock()

_last_error: str | None = None


def _run_inprocess(mode: str = "roi") -> dict | None:
    """
    同进程调用: 直接 import roi_picker_subprocess 并调用其核心逻辑.
    Lite build 不包含 Paddle, 所以不存在 Paddle-Tk 冲突.
    返回: 与 _run_subprocess 相同格式的 dict
    """
    try:
        import importlib.util
        script_dir = os.path.dirname(os.path.abspath(__file__))
        mod_path = os.path.join(script_dir, "roi_picker_subprocess.py")
        # PyInstaller 模式: 脚本可能被提取到 sys._MEIPASS/app/
        frozen = getattr(sys, 'frozen', False)
        if frozen and not os.path.exists(mod_path):
            _base = getattr(sys, '_MEIPASS', '')
            if _base:
                mod_path = os.path.join(_base, 'app', 'roi_picker_subprocess.py')
            if not os.path.exists(mod_path):
                return None

        if not os.path.exists(mod_path):
            return None

        spec = importlib.util.spec_from_file_location(
            "_roi_picker_subprocess_inproc", mod_path
        )
        if spec is None or spec.loader is None:
            return None
        mod = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(mod)
        except Exception:
            return None

        if not hasattr(mod, '_pick_main'):
            return None

        return mod._pick_main(mode)
    except Exception:
        return None


def _run_subprocess(mode: str = "roi") -> dict | None:
    """
    子进程模式. 开发模式用 python.exe 直接跑脚本.
    PyInstaller 模式用 MixedRpaVision.exe + 脚本转发 (run.py 中实现).
    通过 MIXED_RPA_OUTPUT 临时文件传递结果 (console=False 时 stdout 为 None).
    """
    global _last_error
    import tempfile
    script_dir = os.path.dirname(os.path.abspath(__file__))
    python_exe = sys.executable
    frozen = getattr(sys, 'frozen', False)

    if frozen:
        subprocess_script = "roi_picker_subprocess.py"
        _cwd = tempfile.gettempdir()
    else:
        subprocess_script = os.path.join(script_dir, "roi_picker_subprocess.py")
        _cwd = script_dir

    if not frozen and not os.path.exists(subprocess_script):
        _last_error = f"[DIAG] 子进程脚本不存在: {subprocess_script}"
        return None

    _tmp = tempfile.NamedTemporaryFile(mode='w+b', suffix='.json', delete=False)
    _tmp.close()
    _out_file = _tmp.name
    # 预先写一个 "STARTED" 标记, 用来判断子进程是否实际启动过
    try:
        with open(_out_file, 'wb') as _f:
            _f.write(b'__STARTED__\n')
    except Exception:
        pass

    try:
        _env = {
            k: v for k, v in os.environ.items()
            if k not in ("PYTHONWARNINGS",)
        }
        _env['MIXED_RPA_OUTPUT'] = _out_file

        # Windows: 在 PyInstaller console=False 模式下显式创建新控制台
        # 保证 Tkinter 能拿到窗口句柄/消息循环
        _extra_kwargs = {}
        if os.name == 'nt':
            try:
                _extra_kwargs['creationflags'] = (
                    subprocess.CREATE_NEW_CONSOLE  # type: ignore[attr-defined]
                )
            except Exception:
                pass

        try:
            proc = subprocess.run(
                [python_exe, subprocess_script, mode],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=180,
                cwd=_cwd,
                env=_env,
                **_extra_kwargs,
            )
        except subprocess.TimeoutExpired:
            _last_error = (
                f"[DIAG] 子进程超时(180s). tempfile={_out_file} "
                f"exists={os.path.exists(_out_file)}"
            )
            return None
        except Exception as _exc:
            _last_error = (
                f"[DIAG] 启动子进程异常: {type(_exc).__name__}: {_exc} | "
                f"exe={python_exe} script={subprocess_script} cwd={_cwd}"
            )
            return None

        # 诊断: 检查临时文件状态
        _file_exists = os.path.exists(_out_file)
        _file_size = os.path.getsize(_out_file) if _file_exists else -1
        _file_text = ""
        _raw = b""
        if _file_exists:
            try:
                with open(_out_file, 'rb') as _f:
                    _raw = _f.read()
                _file_text = _raw.decode('utf-8', errors='replace').strip()
            except Exception as _ef:
                _file_text = f"<read error: {_ef}>"

        stdout = proc.stdout.strip() if proc.stdout else ""
        stderr = proc.stderr.strip() if proc.stderr else ""
        output_text = _file_text if _file_text else stdout
        # 去掉 STARTED 标记
        if output_text.startswith('__STARTED__'):
            output_text = output_text[len('__STARTED__'):].strip()

        if proc.returncode != 0:
            _last_error = (
                f"[DIAG] 子进程退出码={proc.returncode} | "
                f"out_file={_out_file} exists={_file_exists} size={_file_size} | "
                f"tempfile_content={_file_text[:500]!r} | "
                f"stdout={stdout[:300]!r} | stderr={stderr[:500]!r}"
            )
            return None

        if not output_text:
            _last_error = (
                f"[DIAG] 子进程无输出 | returncode={proc.returncode} | "
                f"out_file={_out_file} exists={_file_exists} size={_file_size} | "
                f"raw_bytes={len(_raw)} raw_head={_raw[:64]!r} | "
                f"stdout={stdout[:300]!r} | stderr={stderr[:500]!r}"
            )
            return None

        try:
            data = json.loads(output_text)
        except json.JSONDecodeError as e:
            _last_error = (
                f"[DIAG] JSON解析失败: {e} | output={output_text[:300]!r} | "
                f"stderr={stderr[:300]!r}"
            )
            return None
    finally:
        try:
            os.unlink(_out_file)
        except Exception:
            pass

    if data.get("status") == "cancelled":
        _last_error = None
        return None
    if data.get("status") != "ok":
        _last_error = f"status={data.get('status')}, msg={data.get('message', '')}"
        return None

    _last_error = None
    return data


def _pick_dispatch(mode: str = "roi") -> dict | None:
    """
    两级 fallback:
      1. 同进程 (无IPC开销, 无 stdout/console 问题)
      2. 子进程 (保留隔离性)
    """
    global _last_error
    acquired = _lock.acquire(blocking=False)
    if not acquired:
        _last_error = "另一个 屏幕操作（ROI框选/坐标拾取）正在进行中"
        return None
    try:
        # 1) 先尝试同进程
        result = _run_inprocess(mode)
        if result is not None:
            _status = result.get('status')
            if _status == 'ok':
                _last_error = None
                return result
            if _status == 'cancelled':
                _last_error = None
                return None
            # status == 'error' 或其他异常值: 把 message 存进 _last_error 让用户看见真因
            if _status == 'error':
                _inproc_err = result.get('message', '(inprocess error without message)')
                _last_error = f"inprocess 失败: {_inproc_err[:800]}"
            else:
                _last_error = f"inprocess 返回异常 status={_status!r}, data={str(result)[:300]}"
        else:
            # result is None: import 模块 / 探测路径 等前置步骤失败
            if not _last_error:
                _last_error = "inprocess: 加载 roi_picker_subprocess 模块失败 (模块路径不存在?)"

        # 2) inprocess 失败, fallback 到子进程
        #    保留 inprocess 的错误信息作为前缀, 方便从日志里回看
        _prefix = _last_error or "(inprocess returned None or invalid)"
        _last_error = None
        result2 = _run_subprocess(mode)
        if result2 is not None:
            return result2
        if _last_error:
            _last_error = f"(inprocess: {_prefix}) | {_last_error}"
        else:
            _last_error = f"(inprocess: {_prefix}) | subprocess fallback 失败 (无额外信息)"
        return None
    finally:
        try:
            _lock.release()
        except Exception:
            pass


def pick_roi() -> dict | None:
    """返回: {x, y, width, height, [window]} 或 None"""
    data = _pick_dispatch("roi")
    if data is None:
        return None
    result = {
        "x": data["x"],
        "y": data["y"],
        "width": data["width"],
        "height": data["height"],
    }
    if "window" in data:
        result["window"] = data["window"]
    return result


def pick_coords() -> dict | None:
    """返回: {x, y, [window]} 或 None"""
    data = _pick_dispatch("coords")
    if data is None:
        return None
    result = {"x": data["x"], "y": data["y"]}
    if "window" in data:
        result["window"] = data["window"]
    return result


def get_last_error() -> str | None:
    return _last_error
