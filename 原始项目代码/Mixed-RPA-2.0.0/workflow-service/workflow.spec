# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
root = Path(SPEC).resolve().parent
hidden = ['uvicorn.logging','uvicorn.loops.auto','uvicorn.protocols.http.auto','uvicorn.protocols.websockets.auto','uvicorn.lifespan.on','cryptography']
a = Analysis([str(root/'run.py')], pathex=[str(root)], hiddenimports=hidden)
pyz = PYZ(a.pure)
exe = EXE(pyz,a.scripts,a.binaries,a.datas,[],name='MixedRpaWorkflow',console=False,upx=True)
