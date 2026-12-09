import requests
import json
import time

# 测试 browser-service 的 DOM action 功能
# 使用简单选择器

# 先测试简单的 locator
def test_dom_action(selector, timeout=10):
    payload = {
        'selector': selector,
        'timeoutMs': timeout * 1000,
        'action': 'locate'  # 先用 locate 测试，不会触发点击
    }
    try:
        start = time.time()
        response = requests.post('http://127.0.0.1:8767/dom/action', json=payload, timeout=timeout + 5)
        elapsed = time.time() - start
        data = response.json()
        print(f"Selector: {selector}")
        print(f"Time: {elapsed:.2f}s")
        print(f"Response: {json.dumps(data, indent=2, ensure_ascii=False)}")
        return data
    except Exception as e:
        print(f"Selector: {selector}")
        print(f"Error: {e}")
        return None

# 测试不同的选择器
print("=" * 60)
print("Test 1: div.tab-recommend")
test_dom_action("div.tab-recommend", timeout=5)

print("\n" + "=" * 60)
print("Test 2: [class*='tab-recommend']")
test_dom_action("[class*='tab-recommend']", timeout=5)

print("\n" + "=" * 60)
print("Test 3: div[class*='tab-recommend']")
test_dom_action("div[class*='tab-recommend']", timeout=5)

print("\n" + "=" * 60)
print("Test 4: 推荐 text")
test_dom_action("text=推荐", timeout=5)

print("\n" + "=" * 60)
print("Test 5: getByText 推荐")
test_dom_action("span:has-text('推荐')", timeout=5)
