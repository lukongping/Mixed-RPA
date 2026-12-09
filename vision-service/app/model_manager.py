from __future__ import annotations

import hashlib
import io
import os
import shutil
import sys
import zipfile
from pathlib import Path


def _resolve_model_root() -> Path:
    """
    解析 OCR 模型根目录, 优先级:
      1) 环境变量 MIXED_RPA_OCR_MODEL_DIR  (用户/启动器显式设置, 最高优先级)
      2) 如果是 PyInstaller 冻结模式 (sys.frozen == True):
          - 先尝试: 可执行文件.exe 所在目录 / models
          - 再尝试: sys._MEIPASS (PyInstaller 解压临时目录) / models
      3) 源码相对路径: vision-service/models (即 Path(__file__).parents[1] / "models")
    这样:
      - 本地调试跑: 用源码目录下的 models (原行为)
      - 打包后运行: models/ 目录在 MixedRpaVision.exe 旁边, 被 Electron main.ts
        通过 MIXED_RPA_OCR_MODEL_DIR 指到 resources/services/models/, 不依赖
        临时 _MEIPASS 里的只读数据, 也支持用户后续在设置里更新模型.
    """
    env_dir = os.getenv("MIXED_RPA_OCR_MODEL_DIR")
    if env_dir:
        p = Path(env_dir).expanduser().resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    frozen = getattr(sys, "frozen", False)
    if frozen:
        exe_models = Path(sys.executable).resolve().parent / "models"
        try:
            exe_models.mkdir(parents=True, exist_ok=True)
            return exe_models
        except Exception:
            pass
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            meipass_models = Path(meipass) / "models"
            if meipass_models.exists():
                return meipass_models

    default = Path(__file__).resolve().parents[1] / "models"
    default.mkdir(parents=True, exist_ok=True)
    return default


MODEL_ROOT = _resolve_model_root()


def status() -> dict:
    languages = {}
    for folder in MODEL_ROOT.iterdir():
        if folder.is_dir():
            languages[folder.name] = {
                name: str(folder / name)
                for name in ("det", "rec", "cls")
                if (folder / name).exists()
            }
    return {"root": str(MODEL_ROOT), "languages": languages}


def model_kwargs(language: str) -> dict:
    folder = MODEL_ROOT / language
    mapping = {
        "det_model_dir": folder / "det",
        "rec_model_dir": folder / "rec",
        "cls_model_dir": folder / "cls",
    }
    return {key: str(value) for key, value in mapping.items() if value.exists()}


def install_zip(raw: bytes, language: str, sha256: str | None = None) -> dict:
    if sha256 and hashlib.sha256(raw).hexdigest().lower() != sha256.lower():
        raise ValueError("OCR model package SHA-256 mismatch")
    target = MODEL_ROOT / language
    temp = MODEL_ROOT / f".{language}.tmp"
    shutil.rmtree(temp, ignore_errors=True)
    temp.mkdir(parents=True)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        for item in archive.infolist():
            destination = (temp / item.filename).resolve()
            if temp.resolve() not in destination.parents and destination != temp.resolve():
                raise ValueError("Unsafe path in model archive")
        archive.extractall(temp)
    shutil.rmtree(target, ignore_errors=True)
    temp.replace(target)
    return {"language": language, "path": str(target), "sha256": hashlib.sha256(raw).hexdigest()}
