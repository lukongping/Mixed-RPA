import os, sys
# 强制 matplotlib 使用 Agg 后端, 避免与 roi_picker 的 Tkinter 冲突
os.environ.setdefault("MPLBACKEND", "Agg")

# ---- PyInstaller 冻结下的 DLL PATH 修复 ----
# 确保 numpy / cryptography 等原生依赖的 DLL 位于 PATH 靠前,
# 避免 "ImportError: DLL load failed" 静默崩溃.
if getattr(sys, 'frozen', False):
    _meipass = getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
    _dll_dirs = []
    for _rel in (
        os.path.join('numpy', '.libs'),
        os.path.join('numpy', 'libs'),
        os.path.join('cryptography'),
    ):
        _d = os.path.join(_meipass, _rel)
        if os.path.isdir(_d):
            _dll_dirs.append(_d)
    _dll_dirs.append(_meipass)
    os.environ['PATH'] = os.pathsep.join(_dll_dirs) + os.pathsep + os.environ.get('PATH', '')

# ---- 正常模式: 启动 uvicorn ----
# 双保险设计 (与 vision-service/run.py 保持一致):
#   1) 运行期: 字符串 'app.main:app' → uvicorn 延迟导入, 首启更快.
#   2) 打包期: `if 0:` 死代码块中的真实 import 语句被 PyInstaller 字节码扫描捕获,
#      保证 app 包 + httpx/pyperclip/win32gui 等所有传递依赖一定被打进 PKG,
#      不再依赖 workflow.spec 中维护脆弱的 hiddenimports 列表.
if 0:
    import app
    import app.main
    import app.nodes
    import app.runtime
    import app.models
    import app.config
    import app.clients
    import app.events
    import app.security
    import app.snapshots
    import app.logging_store
    import app.expression
    import app.sandbox_runner
    import app.scheduler
    import app.migrations
    import app.metrics
    import app.plugins
    import app.errors
    import app.assets
    import app.ai_assistant
    import app.ai_provider
    import app.distributed
    import app.versioning
    import fastapi
    import pydantic
    import httpx
    import pyperclip
    import win32gui

import uvicorn
if __name__ == '__main__':
    uvicorn.run('app.main:app', host=os.getenv('WORKFLOW_HOST','127.0.0.1'), port=int(os.getenv('WORKFLOW_PORT','8765')))
