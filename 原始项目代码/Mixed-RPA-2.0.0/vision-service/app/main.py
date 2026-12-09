from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .capture import annotate_ocr, annotate_orb, capture, decode, encode, preprocess
from .input import click, drag, hover, key_input
from .models import Capture, Click, Drag, Hover, KeyInput, Ocr, Orb, Response, Window
from .model_manager import install_zip, status as model_status
from .ocr import Engine
from .orb import match
from .platform import dpi, window_rect

dpi(); engine = Engine()


async def unload_loop():
    while True:
        await asyncio.sleep(30); engine.unload()


@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(unload_loop())
    yield
    task.cancel()
    with suppress(asyncio.CancelledError): await task


app = FastAPI(title="Mixed-RPA Vision Service", version="2.0.0", lifespan=lifespan)


@app.exception_handler(Exception)
async def errors(request: Request, exc: Exception): return JSONResponse(status_code=500, content={"code": 1, "msg": str(exc), "data": None})


@app.get("/health")
async def health(): return Response(data={"service": "vision", "version": "2.0.0", "ocrLoadedLanguages": engine.loaded_languages})


@app.get("/models/status")
async def models_status(): return Response(data=model_status())


@app.post("/models/install")
async def models_install(payload: dict):
    import base64
    engine.unload(True)
    return Response(data=install_zip(base64.b64decode(payload["archiveBase64"]), payload.get("language", "ch"), payload.get("sha256")))


@app.post("/capture_roi")
async def cap(request: Capture):
    image, origin = capture(request)
    return Response(data={"imageBase64": encode(image), "origin": origin, "width": image.shape[1], "height": image.shape[0]})


@app.post("/ocr/scan")
async def ocr(request: Ocr):
    image, origin = capture(request)
    processed = preprocess(image, request.preprocess, request.colorMode)
    data = engine.scan(processed, request.targetText, request.matchMode, request.resultIndex, request.language, request.customDictionary, request.dictionaryThreshold, request.sortStrategy, request.minConfidence)
    if data.get("matched"):
        data["screenX"] = origin["x"] + data["centerX"]; data["screenY"] = origin["y"] + data["centerY"]
        data["boundingRect"] = {"x": origin["x"] + data["centerX"] - data["width"] // 2, "y": origin["y"] + data["centerY"] - data["height"] // 2, "width": data["width"], "height": data["height"]}
    data["origin"] = origin
    if request.annotate: data["annotatedBase64"] = encode(annotate_ocr(image, data.get("candidates", []), data.get("selectedIndex")))
    return Response(data=data)


@app.post("/ocr/unload")
async def unload_ocr(): return Response(data={"unloaded": engine.unload(True)})


@app.post("/orb/match")
async def orb(request: Orb):
    image, origin = capture(request)
    data = match(preprocess(image, request.preprocess), decode(request.templateBase64), request.maxFeature, request.threshold, request.minMatches, request.adaptive, request.scales, request.resultIndex, request.sortStrategy, request.maxResults)
    if data.get("matched"):
        data["screenX"] = origin["x"] + data["centerX"]; data["screenY"] = origin["y"] + data["centerY"]
        rect = data.get("boundingRect")
        if rect: data["boundingRect"] = {"x": origin["x"] + rect["x"], "y": origin["y"] + rect["y"], "width": rect["width"], "height": rect["height"]}
    data["origin"] = origin
    if request.annotate: data["annotatedBase64"] = encode(annotate_orb(image, [x.get("polygon") for x in data.get("candidates", [])] or ([data.get("polygon")] if data.get("polygon") else [])))
    return Response(data=data)


@app.post("/input/click")
async def inp(request: Click):
    click(request.x, request.y, request.button, request.curve, request.randomDelay, request.pressDurationMinMs, request.pressDurationMaxMs)
    return Response(data={"x": request.x, "y": request.y})


@app.post("/input/hover")
async def inp_hover(request: Hover): hover(request.x, request.y, request.curve, request.durationMs); return Response(data={"x": request.x, "y": request.y})


@app.post("/input/drag")
async def inp_drag(request: Drag): drag(request.x, request.y, request.endX, request.endY, request.curve, request.durationMs, request.steps); return Response(data={"x": request.x, "y": request.y, "endX": request.endX, "endY": request.endY})


@app.post("/input/key")
async def key(request: KeyInput): key_input(request.key, request.text, request.intervalMinMs, request.intervalMaxMs); return Response(data={"key": request.key, "typed": request.text is not None})


@app.post("/window/rect")
async def rect(request: Window):
    window = window_rect(request.title, request.handle)
    return Response(data={"left": window.left, "top": window.top, "right": window.right, "bottom": window.bottom, "width": window.width, "height": window.height})
