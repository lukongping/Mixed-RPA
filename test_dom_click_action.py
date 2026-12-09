import requests
import json
import time

# 测试 browser-service 的 DOM click 功能
# 点击 "推荐" 按钮

payload = {
    'selector': 'div.tab-recommend',
    'timeoutMs': 5000,
    'action': 'click'
}

try:
    start = time.time()
    response = requests.post('http://127.0.0.1:8767/dom/action', json=payload, timeout=30)
    elapsed = time.time() - start
    data = response.json()
    print(f"Time: {elapsed:.2f}s")
    print(f"Response: {json.dumps(data, indent=2, ensure_ascii=False)}")
    print("SUCCESS: 点击已执行")
except Exception as e:
    print(f"Error: {e}")
    print("FAILED: 点击执行失败")
