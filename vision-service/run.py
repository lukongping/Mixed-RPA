import os, sys

os.environ.setdefault("MPLBACKEND", "Agg")

# ---- PyInstaller 冻结下的 DLL / 运行时资源路径修复 ----
# 解决 3 类打包后启动/初始化失败的根因问题:
#   1) PaddlePaddle DLL (mklml, mkldnn, libiomp5md, libopenblas 等):
#      必须放在 PATH 靠前, 否则 import paddle -> paddle.fluid 加载原生 DLL 失败.
#      (PyInstaller 6.x 下, paddle/libs 不会自动进 PATH)
#   2) NumPy / OpenBLAS / MKL DLL: 同理 numpy/.libs 必须在 PATH
#   3) _MEIPASS 自身: collect_all 打进的其他 DLL (cv2 插件) 都在根目录,
#      需要在 PATH 最前以便 LoadLibrary 优先从这里加载.
if getattr(sys, 'frozen', False):
    _meipass = getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
    _dll_dirs = []
    for _rel in (
        os.path.join('paddle', 'libs'),
        os.path.join('paddle', 'fluid'),
        os.path.join('numpy', '.libs'),
        os.path.join('numpy', 'libs'),
        os.path.join('cv2'),
    ):
        _d = os.path.join(_meipass, _rel)
        if os.path.isdir(_d):
            _dll_dirs.append(_d)
    _dll_dirs.append(_meipass)
    os.environ['PATH'] = os.pathsep.join(_dll_dirs) + os.pathsep + os.environ.get('PATH', '')

    # PaddleOCR 顶层 `tools` 包路径注入:
    # paddleocr 安装时通过 sys.path/egg-info 机制让 site-packages/paddleocr/
    # 出现在搜索路径上, 因此内部写 `from tools.infer import ...` (不带 paddleocr.
    # 前缀) 可以解析到 paddleocr/tools/__init__.py. 但整目录 datas 复制到
    # _MEIPASS/paddleocr 后 sys.path 不会自动注入该目录, 导致:
    #   ModuleNotFoundError: No module named 'tools'
    # 修复: 把 _MEIPASS/paddleocr 加入 sys.path 头部.
    _pocr_sys_path = os.path.join(_meipass, 'paddleocr')
    if os.path.isdir(_pocr_sys_path) and _pocr_sys_path not in sys.path:
        sys.path.insert(0, _pocr_sys_path)

    # PaddlePaddle 另一个经典坑: 运行时会读取
    #   Cython/Utility/CppSupport.cpp (纯文本, 非编译产物)
    # collect_all('Cython') 通常只打 .py / .pyd, 漏掉 .cpp, 导致
    #   PaddleOCR unavailable: ...\Cython\Utility\CppSupport.cpp
    # 这里在启动时动态探测, 如果 _MEIPASS 下缺失就临时从 site-packages
    # 复制一份到 _MEIPASS (一劳永逸, 不需要用户做任何操作).
    _cpp_rel = os.path.join('Cython', 'Utility', 'CppSupport.cpp')
    _cpp_target = os.path.join(_meipass, _cpp_rel)
    if not os.path.isfile(_cpp_target):
        try:
            import Cython as _cy
            _cy_root = os.path.dirname(os.path.abspath(_cy.__file__))
            _cpp_src = os.path.join(_cy_root, 'Utility', 'CppSupport.cpp')
            if os.path.isfile(_cpp_src):
                os.makedirs(os.path.dirname(_cpp_target), exist_ok=True)
                with open(_cpp_src, 'rb') as _src_f, open(_cpp_target, 'wb') as _dst_f:
                    _dst_f.write(_src_f.read())
        except Exception as _e:
            print(f"[vision-service] WARNING: CppSupport.cpp copy failed: {_e}", file=sys.stderr)
            print(f"[vision-service] FATAL: Cython/Utility/CppSupport.cpp missing, PaddleOCR will FAIL", file=sys.stderr)

# ---- 脚本转发模式 ----
# 当 PyInstaller 打包后的 exe 被调用时携带额外参数, 视为脚本转发:
#   MixedRpaVision.exe roi_picker_subprocess.py roi
# 此时不启动 uvicorn, 而是直接执行指定脚本.
# 开发模式 (python run.py script.py args) 下同样支持.
if len(sys.argv) > 1:
    _forward_script = sys.argv[1]
    _forward_args = sys.argv[2:]

    # 构造候选路径列表, 从多个位置搜索脚本文件
    _script_dir = os.path.dirname(os.path.abspath(__file__))  # run.py 所在目录
    _candidates = [
        os.path.join(_script_dir, 'app', _forward_script),
        os.path.join(_script_dir, _forward_script),
    ]
    if getattr(sys, 'frozen', False):
        _base = sys._MEIPASS
        _candidates += [
            os.path.join(_base, 'app', _forward_script),
            os.path.join(_base, _forward_script),
        ]
    # 也尝试原始路径 (如果传入的是绝对/相对路径)
    _candidates.append(_forward_script)

    _found = next((p for p in _candidates if os.path.exists(p)), None)
    if _found is None:
        print(f"Script not found: {_forward_script}", file=sys.stderr)
        print(f"  searched: {_candidates}", file=sys.stderr)
        sys.exit(1)
    _forward_script = _found

    # 设置子脚本运行所需的 sys.argv 和 sys.path
    sys.argv = [_forward_script] + _forward_args
    _sub_dir = os.path.dirname(os.path.abspath(_forward_script))
    if _sub_dir not in sys.path:
        sys.path.insert(0, _sub_dir)

    # 执行脚本
    with open(_forward_script, 'r', encoding='utf-8') as _f:
        _code = compile(_f.read(), _forward_script, 'exec')
    _globals = {'__name__': '__main__', '__file__': _forward_script}
    _builtins = __builtins__
    if isinstance(_builtins, dict):
        _globals.update(_builtins)
    else:
        for _k in dir(_builtins):
            _globals[_k] = getattr(_builtins, _k)
    exec(_code, _globals)
    sys.exit(0)

# ---- 正常模式: 启动 uvicorn ----
# 双保险设计:
#   1) 运行期: 用字符串 'app.main:app' 让 uvicorn 延迟导入应用模块，
#      避免在 uvicorn 自身初始化完成前同步触发 cv2/numpy/fastapi 等重型 import
#      (PyInstaller onedir 下可节省 3-5s 首启时间)。
#   2) 打包期: 在 `if 0:` 死代码块中写真实 import 语句。PyInstaller 做字节码依赖
#      扫描时不判断控制流可达性，只要发现 IMPORT_NAME/IMPORT_FROM 指令就会
#      递归收集 app 包及所有传递依赖。这比在 spec 中维护 hiddenimports
#      列表可靠得多，且永远不会遗漏新加入的子模块。
if 0:
    import app
    import app.main
    import app.ocr
    import app.orb
    import app.capture
    import app.input
    import app.platform
    import app.recorder
    import app.roi_picker
    import app.roi_picker_subprocess
    import app.model_manager
    import app.models
    import cv2
    import numpy
    import fastapi
    import pydantic
    import mss
    import pynput
    import PIL
    import win32gui

import uvicorn
if __name__ == '__main__':
    print("[vision-service] starting uvicorn (lazy app import) ...")
    uvicorn.run('app.main:app', host=os.getenv('VISION_HOST','127.0.0.1'), port=int(os.getenv('VISION_PORT','8766')))
