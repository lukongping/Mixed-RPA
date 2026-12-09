# -*- mode: python ; coding: utf-8 -*-
# run.py 使用 uvicorn.run('app.main:app') 字符串延迟导入, PyInstaller 静态分析
# 无法发现 app 包及其传递依赖, 需在下方手动 collect_submodules('app') + collect_all('fastapi') 等.
import os
import sys as _sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_submodules, collect_data_files
root = Path(SPEC).resolve().parent
edition = os.getenv('MIXED_RPA_EDITION', 'Full').lower()

hidden, datas, binaries, excludes = [], [], [], []

# 排除测试 / 开发工具模块, 减小体积和启动加载时间
excludes += ['pytest', '_pytest', 'pytest_asyncio', 'IPython', 'jupyter',
             'notebook', 'jupyter_client', 'jupyter_core', 'nbformat']

# ============ Full 版: PaddleOCR + PaddlePaddle ============
# paddleocr 是纯 Python 包, collect_all('paddleocr') 内部的 collect_submodules
# 会尝试 import 每个子包, 但 pse_postprocess/pse 等 C++ 扩展目录导入失败,
# 导致生成大量无效 hidden import 名字 -> 批量 "Hidden import not found" ERROR.
# 修复: 直接把 paddleocr 整个目录作为 datas 复制, 不枚举子模块.
# 运行时 Python 从目录结构中自动发现子模块, 无需 hidden import 逐条声明.
if edition == 'full':
    # ---- paddleocr (纯 Python, 整目录复制, 不用 collect_submodules) ----
    try:
        import paddleocr as _pocr
        _pocr_dir = Path(_pocr.__file__).resolve().parent
        datas.append((str(_pocr_dir), 'paddleocr'))
        hidden += ['paddleocr']  # 只声明顶层, 子模块由目录结构保证
    except Exception:
        hidden += ['paddleocr']

    # ---- paddle 核心库 (含编译扩展 .pyd/.dll, 必须 collect_all) ----
    try:
        d, b, h = collect_all('paddle')
        datas += d; binaries += b; hidden += h
    except Exception:
        hidden += ['paddle', 'paddlepaddle']
    # ---- paddle/libs/*.dll (collect_all 可能漏) ----
    try:
        import paddle as _pd
        _pd_root = Path(_pd.__file__).resolve().parent
        _pd_libs = _pd_root / 'libs'
        if _pd_libs.exists():
            for _dll in _pd_libs.glob('*.dll'):
                binaries.append((str(_dll), 'paddle/libs'))
        # paddle/fluid (纯数据资源和 .so/.pyd)
        _pd_fluid = _pd_root / 'fluid'
        if _pd_fluid.exists():
            datas.append((str(_pd_fluid), 'paddle/fluid'))
    except Exception:
        pass

    # ---- PaddlePaddle 经典坑: Cython/Utility/CppSupport.cpp ----
    # Paddle 运行时读取 Cython/Utility/CppSupport.cpp 纯文本内容,
    # collect_all('Cython') 只会打 .py/.pyd, 漏掉 .cpp, 导致:
    #   "PaddleOCR unavailable: ...\Cython\Utility\CppSupport.cpp"
    # 同时在 run.py 里做了运行时兜底复制, 这里直接打包避免第一次启动的复制开销.
    try:
        import Cython as _cy
        _cy_root = Path(_cy.__file__).resolve().parent
        _cy_util = _cy_root / 'Utility'
        if _cy_util.exists():
            for _cpp in _cy_util.glob('*.cpp'):
                datas.append((str(_cpp), 'Cython/Utility'))
            # Cython 自身的 Utility 子目录其他文件 (如 .h, .pxd) 也一起带上
            for _other in _cy_util.glob('*'):
                if _other.is_file() and _other.suffix.lower() != '.cpp':
                    datas.append((str(_other), 'Cython/Utility'))
            hidden += collect_submodules('Cython')
    except Exception:
        hidden += ['Cython', 'Cython.Utility', 'Cython.Build']

    # ---- 模型目录 ----
    models = root / 'models'
    if models.exists():
        datas.append((str(models), 'models'))
else:
    excludes += ['paddleocr', 'paddle', 'paddlepaddle']

# ============ OpenCV / cv2 (ORB + 图像预处理) ============
# ORB 定位打包后识别率骤降的根因:
#   1) cv2/opencv_world*.dll 未完整打包 / 被 UPX 压缩导致 SSE 指令异常
#   2) cv2 子模块 (features2d / imgproc / calib3d) 未被 hidden import
#   3) numpy 的 openblas DLL 缺失
# 本次修复: UPX 直接关闭 (下面 EXE(upx=False)), 避免任何 SSE 代码被压缩损坏.
try:
    d, b, h = collect_all('cv2')
    datas += d; binaries += b; hidden += h
except Exception:
    hidden += ['cv2', 'cv2.imgproc', 'cv2.features2d', 'cv2.calib3d']
try:
    datas += collect_data_files('cv2')
except Exception:
    pass
try:
    hidden += collect_submodules('cv2')
except Exception:
    pass

# ============ numpy ============
try:
    d, b, h = collect_all('numpy')
    datas += d; binaries += b; hidden += h
except Exception:
    hidden += ['numpy']
# numpy/.libs (openblas / lapack DLL)
try:
    import numpy as _np
    _np_root = Path(_np.__file__).resolve().parent
    for _lib_dir_name in ('.libs', 'libs', 'core'):
        _lib_dir = _np_root / _lib_dir_name
        if _lib_dir.exists():
            for _dll in _lib_dir.glob('*.dll'):
                binaries.append((str(_dll), f'numpy/{_lib_dir_name}'))
except Exception:
    pass

# cryptography 依赖加密库, 显式收集确保签名/解密可用
try:
    d, b, h = collect_all('cryptography')
    datas += d; binaries += b; hidden += h
except Exception:
    pass

# ================== Tkinter (ROI框选/坐标拾取) ==================
# roi_picker_subprocess.py 是动态加载的, PyInstaller 静态分析看不到它 import tkinter,
# 因此必须手动 collect_all tkinter 并强制打包 Tcl/Tk 运行时.
# 没有这一块 -> 打包后 import tkinter 直接 ImportError, 所有框选功能失败.
try:
    d, b, h = collect_all('tkinter')
    datas += d; binaries += b; hidden += h
except Exception:
    hidden += ['tkinter', '_tkinter', 'tkinter.constants', 'tkinter.ttk',
               'tkinter.messagebox', 'tkinter.filedialog', 'tkinter.scrolledtext']
try:
    datas += collect_data_files('tkinter')
except Exception:
    pass
try:
    hidden += collect_submodules('tkinter')
except Exception:
    pass

# setuptools: PaddleOCR() 实例化时内部调用 pkg_resources, 需 setuptools
try:
    d, b, h = collect_all('setuptools')
    datas += d; binaries += b; hidden += h
except Exception:
    hidden += ['setuptools', 'pkg_resources', 'setuptools._vendor']
try:
    d, b, h = collect_all('pkg_resources')
    datas += d; binaries += b; hidden += h
except Exception:
    pass

# ROI 框选子进程脚本: 作为数据文件打包, 确保 run.py 的脚本转发模式能找到它
_roi_script = root / 'app' / 'roi_picker_subprocess.py'
if _roi_script.exists():
    datas.append((str(_roi_script), 'app'))

# ============ app 包 + fastapi/uvicorn (run.py 用字符串延迟导入, 需手动收集) ============
# run.py 使用 uvicorn.run('app.main:app') 字符串延迟导入, PyInstaller 静态分析
# 无法发现 app 包及其传递依赖 (fastapi/pydantic 等), 必须手动 collect.
try:
    hidden += collect_submodules('app')
except Exception:
    hidden += ['app', 'app.main', 'app.ocr', 'app.orb', 'app.capture',
               'app.input', 'app.platform', 'app.recorder', 'app.roi_picker',
               'app.model_manager', 'app.models', 'app.roi_picker_subprocess']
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

# ============ mss (屏幕截图) ============
# capture.py 在函数内 import mss, PyInstaller 可能漏掉其子模块.
try:
    _d, _b, _h = collect_all('mss')
    datas += _d; binaries += _b; hidden += _h
except Exception:
    hidden += ['mss', 'mss.windows']

# ============ pynput (键鼠输入模拟 + 录制) ============
# input.py / recorder.py 依赖 pynput, Windows 下需收集 pynput._util.win32.
try:
    _d, _b, _h = collect_all('pynput')
    datas += _d; binaries += _b; hidden += _h
except Exception:
    hidden += ['pynput', 'pynput.keyboard', 'pynput.mouse',
               'pynput._util', 'pynput._util.win32', 'pynput._util.darwin']

# ============ Pillow (PIL) ============
# cv2 / paddleocr 传递依赖, 显式收集确保 Image 模块可用.
try:
    _d, _b, _h = collect_all('PIL')
    datas += _d; binaries += _b; hidden += _h
except Exception:
    hidden += ['PIL', 'PIL.Image', 'PIL.ImageDraw', 'PIL.ImageFont']

# ============ pywin32 (win32gui / win32con / win32api / win32com) ============
# win32gui 是 pywin32 的扩展模块而非包, collect_all 对它无效且产生警告.
# pywin32 的依赖收集由 run.py 的 `if 0:` 字节码扫描 + 下方 hiddenimports 列表保证.
# pythoncom.dll / pywintypes.dll 由 PyInstaller 内置 pywin32 hook 自动处理.
hidden += ['win32gui', 'win32con', 'win32api', 'win32process', 'win32com',
           'win32com.client', 'pywintypes', 'pythoncom']

# ============ starlette (FastAPI 底层, collect_all('fastapi') 通常已包含) ============
try:
    hidden += collect_submodules('starlette')
except Exception:
    hidden += ['starlette', 'starlette.routing', 'starlette.responses',
               'starlette.middleware', 'starlette.requests']

# ============ apted (PaddleOCR 表格识别依赖) ============
# apted 是独立小包, collect_all 安全可靠.
try:
    _d, _b, _h = collect_all('apted')
    datas += _d; binaries += _b; hidden += _h
except Exception:
    hidden += ['apted']

# ============ tzdata (IANA 时区数据库, paddleocr 传递依赖) ============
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
# upx=False: 彻底避免 UPX 压缩破坏 OpenCV / MKL / OpenBLAS 的 SSE/AVX 代码段.
# ORB 打包后 0 matches 的根因就是 UPX 压缩 opencv_world*.dll 时页面对齐问题,
# 直接关闭 UPX 增加体积 ~40MB, 但可换来 100% 的数值计算稳定性, 值得.
# onedir 模式 (exclude_binaries=True + COLLECT): 启动时不再解压 259MB 临时目录,
# 直接运行目录内文件, 大幅缩短每次启动耗时 (由 ~40s 降到 ~10s 内).
exe = EXE(pyz, a.scripts, [], exclude_binaries=True,
          name='MixedRpaVision', console=False,
          upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name='MixedRpaVision')
