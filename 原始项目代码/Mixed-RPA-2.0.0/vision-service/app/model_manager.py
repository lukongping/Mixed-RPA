from __future__ import annotations

import hashlib
import io
import os
import shutil
import zipfile
from pathlib import Path

MODEL_ROOT = Path(os.getenv("MIXED_RPA_OCR_MODEL_DIR", Path(__file__).parents[1] / "models"))
MODEL_ROOT.mkdir(parents=True, exist_ok=True)


def status() -> dict:
    languages = {}
    for folder in MODEL_ROOT.iterdir():
        if folder.is_dir():
            languages[folder.name] = {name: str(folder / name) for name in ("det", "rec", "cls") if (folder / name).exists()}
    return {"root": str(MODEL_ROOT), "languages": languages}


def model_kwargs(language: str) -> dict:
    folder = MODEL_ROOT / language
    mapping = {"det_model_dir": folder / "det", "rec_model_dir": folder / "rec", "cls_model_dir": folder / "cls"}
    return {key: str(value) for key, value in mapping.items() if value.exists()}


def install_zip(raw: bytes, language: str, sha256: str | None = None) -> dict:
    if sha256 and hashlib.sha256(raw).hexdigest().lower() != sha256.lower():
        raise ValueError("OCR model package SHA-256 mismatch")
    target = MODEL_ROOT / language
    temp = MODEL_ROOT / f".{language}.tmp"
    shutil.rmtree(temp, ignore_errors=True); temp.mkdir(parents=True)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        for item in archive.infolist():
            destination = (temp / item.filename).resolve()
            if temp.resolve() not in destination.parents and destination != temp.resolve():
                raise ValueError("Unsafe path in model archive")
        archive.extractall(temp)
    shutil.rmtree(target, ignore_errors=True); temp.replace(target)
    return {"language": language, "path": str(target), "sha256": hashlib.sha256(raw).hexdigest()}
