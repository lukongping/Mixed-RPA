# -*- mode: python ; coding: utf-8 -*-
import os
from pathlib import Path
from PyInstaller.utils.hooks import collect_all
root = Path(SPEC).resolve().parent
edition = os.getenv('MIXED_RPA_EDITION', 'Lite').lower()
hidden = ['uvicorn.logging','uvicorn.loops.auto','uvicorn.protocols.http.auto','uvicorn.protocols.websockets.auto','uvicorn.lifespan.on','cv2','mss','pynput']
datas, binaries = [], []
excludes = []
if edition == 'full':
    try:
        p_datas, p_bins, p_hidden = collect_all('paddleocr')
        datas += p_datas; binaries += p_bins; hidden += p_hidden
    except Exception:
        hidden += ['paddleocr']
else:
    excludes += ['paddleocr','paddle','paddlepaddle']
models = root / 'models'
if models.exists(): datas.append((str(models), 'models'))
a = Analysis([str(root/'run.py')], pathex=[str(root)], hiddenimports=hidden, excludes=excludes, datas=datas, binaries=binaries)
pyz = PYZ(a.pure)
exe = EXE(pyz,a.scripts,a.binaries,a.datas,[],name='MixedRpaVision',console=False,upx=True)
