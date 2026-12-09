import requests
import json
import time

# 测试不同的点击方式

# 方法 1: 使用 /dom/click 端点
def test_click_endpoint():
    payload = {
        'selector': 'div.tab-recommend',
        'timeoutMs': 3000,
        'force': True
    }
    try:
        start = time.time()
        response = requests.post('http://127.0.0.1:8767/dom/click', json=payload, timeout=10)
        elapsed = time.time() - start
        data = response.json()
        print(f"Method /dom/click (force=True): Time={elapsed:.2f}s, Response: {json.dumps(data, indent=2)}")
        return True
    except Exception as e:
        print(f"Method /dom/click (force=True): Error: {e}")
        return False

# 方法 2: 使用 /dom/action 端点
def test_action_endpoint():
    payload = {
        'selector': 'div.tab-recommend',
        'timeoutMs': 3000,
        'action': 'click'
    }
    try:
        start = time.time()
        response = requests.post('http://127.0.0.1:8767/dom/action', json=payload, timeout=10)
        elapsed = time.time() - start
        data = response.json()
        print(f"Method /dom/action: Time={elapsed:.2f}s, Response: {json.dumps(data, indent=2)}")
        return True
    except Exception as e:
        print(f"Method /dom/action: Error: {e}")
        return False

# 方法 3: 先获取元素位置，再用 JS 点击
def test_js_click():
    payload = {
        'code': '''
        (function() {
            const el = document.querySelector('div.tab-recommend');
            if (!el) return {success: false, error: 'Element not found'};
            const rect = el.getBoundingClientRect();
            el.click();
            return {success: true, rect: {x: rect.x, y: rect.y, w: rect.width, h: rect.height}};
        })();
        ''',
        'timeoutMs': 5000
    }
    try:
        start = time.time()
        response = requests.post('http://127.0.0.1:8767/page/evaluate', json=payload, timeout=10)
        elapsed = time.time() - start
        data = response.json()
        print(f"Method /page/evaluate (JS click): Time={elapsed:.2f}s, Response: {json.dumps(data, indent=2)}")
        return True
    except Exception as e:
        print(f"Method /page/evaluate (JS click): Error: {e}")
        return False

print("Testing DOM click methods...")
print("=" * 60)
test_click_endpoint()
print()
test_action_endpoint()
print()
test_js_click()
