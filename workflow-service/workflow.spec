# -*- mode: python ; coding: utf-8 -*-
# run.py 使用 uvicorn.run('app.main:app') 字符串延迟导入, PyInstaller 静态分析
# 无法发现 app 包及其传递依赖, 需在下方手动 collect_submodules('app') + collect_all('fastapi') 等.
from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_submodules
root = Path(SPEC).resolve().parent

hidden, datas, binaries, excludes = [], [], [], []

# 排除测试 / 开发工具模块, 减小体积和启动加载时间
excludes += ['pytest', '_pytest', 'pytest_asyncio', 'IPython', 'jupyter',
             'notebook', 'jupyter_client', 'jupyter_core', 'nbformat']
try:
    d, b, h = collect_all('cryptography')
    datas += d; binaries += b; hidden += h
except Exception:
    pass

# numpy / cryptography 是传递依赖, 显式收集其 DLL 避免打包后 "DLL load failed"
try:
    d, b, h = collect_all('numpy')
    datas += d; binaries += b; hidden += h
except Exception:
    hidden += ['numpy']
try:
    import numpy as _np
    _np_root = Path(_np.__file__).resolve().parent
    for _lib_dir_name in ('.libs', 'libs'):
        _lib_dir = _np_root / _lib_dir_name
        if _lib_dir.exists():
            for _dll in _lib_dir.glob('*.dll'):
                binaries.append((str(_dll), f'numpy/{_lib_dir_name}'))
except Exception:
    pass

# ============ app 包 + fastapi/uvicorn (run.py 用字符串延迟导入, 需手动收集) ============
try:
    hidden += collect_submodules('app')
except Exception:
    hidden += ['app', 'app.main', 'app.nodes', 'app.runtime', 'app.models',
               'app.config', 'app.clients', 'app.events', 'app.security',
               'app.snapshots', 'app.logging_store', 'app.expression',
               'app.sandbox_runner', 'app.scheduler', 'app.migrations',
               'app.metrics', 'app.plugins', 'app.errors', 'app.assets',
               'app.ai_assistant', 'app.ai_provider', 'app.distributed',
               'app.versioning']
try:
    _d, _b, _h = collect_all('fastapi')
    datas += _d; binaries += _b; hidden += _h
except Exception:
    hidden += ['fastapi', 'fastapi.middleware', 'fastapi.middleware.cors', 'fastapi.responses']
try:
    _d, _b, _h = collect_all('pydantic')
    datas += _d; binaries += _b; hidden += _h
except Exception:
    hidden += ['pydantic']
try:
    hidden += collect_submodules('uvicorn')
except Exception:
    pass

# ============ httpx (HTTP 客户端, ai_provider / clients / nodes 依赖) ============
try:
    _d, _b, _h = collect_all('httpx')
    datas += _d; binaries += _b; hidden += _h
except Exception:
    hidden += ['httpx', 'httpx._client', 'httpx._transports']

# ============ pyperclip (剪贴板, nodes.py 依赖) ============
try:
    _d, _b, _h = collect_all('pyperclip')
    datas += _d; binaries += _b; hidden += _h
except Exception:
    hidden += ['pyperclip']

# ============ pywin32 (win32gui / win32con, nodes.py / main.py 窗口操作) ============
# win32gui 是 pywin32 的扩展模块而非包, collect_all 无效.
# 依赖由 run.py 的 `if 0:` 字节码扫描 + 下方 hiddenimports 列表保证.
hidden += ['win32gui', 'win32con', 'win32api', 'win32process', 'win32com',
           'win32com.client', 'pywintypes', 'pythoncom']

# ============ starlette (FastAPI 底层) ============
try:
    hidden += collect_submodules('starlette')
except Exception:
    hidden += ['starlette', 'starlette.routing', 'starlette.responses',
               'starlette.middleware', 'starlette.requests']

# ============ tzdata (IANA 时区数据库) ============
# workflow-service 大量使用 datetime.now(timezone.utc) 和 astimezone(),
# Windows 无内置 IANA 时区数据库, 打包后缺 tzdata 会导致调度器时区转换失败.
try:
    _d, _b, _h = collect_all('tzdata')
    datas += _d; binaries += _b; hidden += _h
except Exception:
    hidden += ['tzdata', 'tzdata.zoneinfo']

a = Analysis(
    [str(root / 'run.py')],
    pathex=[str(root)],
    hiddenimports=hidden,
    excludes=excludes,
    datas=datas,
    binaries=binaries,
)
pyz = PYZ(a.pure)
# upx=False: 避免数值/加密 DLL 被压缩后异常 (与 vision 打包策略保持一致)
# onedir 模式: 启动时不再解压临时目录, 与 vision 服务保持一致, 缩短启动耗时
exe = EXE(pyz, a.scripts, [], exclude_binaries=True,
          name='MixedRpaWorkflow', console=False, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name='MixedRpaWorkflow')
