import requests, base64, json

# 截图当前屏幕
payload = {
    "roiMode": "window",
    "window": {"title": "抖音"},
    "roi": {"relative_rx": 0, "relative_ry": 0, "width": 400, "height": 100}
}
r = requests.post("http://127.0.0.1:8766/capture_roi", json=payload, timeout=10)
data = r.json()["data"]
w = data["width"]
h = data["height"]
img_bytes = base64.b64decode(data["imageBase64"])
with open("E:/User_project/za/Mixed-RPA-2.0.0/test_roi2.png", "wb") as f:
    f.write(img_bytes)
print(f"Saved test_roi2.png, Size: {w}x{h}")

# 获取窗口位置
r2 = requests.post("http://127.0.0.1:8766/window/rect", json={"title": "抖音"}, timeout=5)
d = r2.json()["data"]
print(f"Window: left={d['left']}, top={d['top']}, w={d['width']}, h={d['height']}")

# 前台窗口
try:
    r3 = requests.post("http://127.0.0.1:8766/window/foreground", timeout=5)
    fg = r3.json()["data"]
    print(f"Foreground: {fg['title']}")
except Exception as e:
    print(f"Foreground check failed: {e}")

# OCR 测试整个窗口
print("\n=== OCR full window ===")
payload2 = {
    "roiMode": "window",
    "window": {"title": "抖音"},
    "roi": {"relative_rx": 0, "relative_ry": 0, "width": d["width"], "height": d["height"]},
    "targetText": "推荐",
    "matchMode": "contains",
    "language": "ch",
    "minConfidence": 0.3,
    "sortStrategy": "top_down",
    "annotate": False,
    "adaptive": True
}
r4 = requests.post("http://127.0.0.1:8766/ocr/scan", json=payload2, timeout=60)
result = r4.json()["data"]
print(f"matched: {result['matched']}")
print(f"reason: {result.get('reason', '')}")
print(f"candidates: {len(result.get('candidates', []))}")
if result.get("matched"):
    print(f"screenX: {result['screenX']}, screenY: {result['screenY']}")
elif len(result.get("candidates", [])) > 0:
    print(f"first candidate: {json.dumps(result['candidates'][0], ensure_ascii=False)}")
