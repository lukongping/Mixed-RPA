import requests
import json

# 检查 browser-service 的 DOM 选择器信息
# 首先连接到浏览器并获取页面信息
try:
    # 先检查 browser-service 是否运行
    health = requests.get('http://127.0.0.1:8767/health', timeout=5)
    print(f"Browser service health: {health.json()}")
except Exception as e:
    print(f"Browser service error: {e}")

# 获取当前标签页信息
try:
    tabs = requests.get('http://127.0.0.1:9222/json/list', timeout=5)
    if tabs.status_code == 200:
        pages = tabs.json()
        for page in pages:
            print(f"Page: {page.get('title', 'N/A')}")
            print(f"  URL: {page.get('url', 'N/A')}")
            print(f"  WebSocket: {page.get('webSocketDebuggerUrl', 'N/A')[:80]}...")
            print()
except Exception as e:
    print(f"CDP error: {e}")
