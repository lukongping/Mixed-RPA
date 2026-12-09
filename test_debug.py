import requests, base64, json

# 截图抖音窗口 ROI
payload = {
    "roiMode": "window",
    "window": {"title": "抖音"},
    "roi": {"relative_rx": 0, "relative_ry": 0, "width": 400, "height": 100}
}
r = requests.post("http://127.0.0.1:8766/capture_roi", json=payload, timeout=10)
data = r.json()["data"]
w = data["width"]
h = data["height"]
print(f"截图: {w}x{h}")

# 保存截图
img_bytes = base64.b64decode(data["imageBase64"])
path = r"E:\User_project\za\Mixed-RPA-2.0.0\test_roi.png"
with open(path, "wb") as f:
    f.write(img_bytes)
print(f"已保存到: {path}")

# 获取当前前台窗口
try:
    r2 = requests.post("http://127.0.0.1:8766/window/foreground", timeout=5)
    print(f"前台窗口: {r2.json()}")
except Exception as e:
    print(f"前台窗口查询失败: {e}")

# 对整个窗口做 OCR
print("\n=== 全窗口 OCR ===")
payload2 = {
    "roiMode": "window",
    "window": {"title": "抖音"},
    "roi": {"relative_rx": 0, "relative_ry": 0, "width": 1800, "height": 1030},
    "targetText": "推荐",
    "matchMode": "contains",
    "language": "ch",
    "minConfidence": 0.3,
    "sortStrategy": "top_down",
    "annotate": False,
    "adaptive": True
}
r3 = requests.post("http://127.0.0.1:8766/ocr/scan", json=payload2, timeout=60)
result = r3.json()["data"]
print(f"matched: {result['matched']}")
print(f"reason: {result.get('reason', '')}")
print(f"candidates: {len(result.get('candidates', []))}")
if result.get("matched"):
    print(f"screenX: {result['screenX']}, screenY: {result['screenY']}")
