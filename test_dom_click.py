import requests
import json

# 测试 browser-service 的 DOM action 功能
# 尝试点击 "推荐" 按钮

payload = {
    'selector': 'div.tab-recommend, [class*="tab-recommend"]',
    'timeoutMs': 5000,
    'waitForVisible': True,
    'action': 'click'
}

try:
    response = requests.post('http://127.0.0.1:8767/dom/action', json=payload, timeout=30)
    print(f"Status: {response.status_code}")
    print(f"Response: {response.json()}")
except Exception as e:
    print(f"Error: {e}")
