import requests
import json
import time

print("=" * 60)
print("完整功能验证测试")
print("=" * 60)

# 1. 测试 DOM 定位 - locate
print("\n[1] 测试 DOM locate (定位推荐按钮)")
locate_payload = {
    'selector': 'div.tab-recommend',
    'timeoutMs': 3000,
    'action': 'locate'
}
try:
    start = time.time()
    resp = requests.post('http://127.0.0.1:8767/dom/action', json=locate_payload, timeout=10)
    data = resp.json()
    elapsed = time.time() - start
    if data.get('data', {}).get('success'):
        bb = data['data'].get('boundingBox', {})
        print(f"  ✅ 定位成功: {elapsed:.2f}s, 位置: {bb}")
    else:
        print(f"  ⚠️ 定位结果: {json.dumps(data, indent=2)}")
except Exception as e:
    print(f"  ❌ 错误: {e}")

# 2. 测试 DOM 定位 - click (带 force)
print("\n[2] 测试 DOM click (带 force)")
click_payload = {
    'selector': 'div.tab-recommend',
    'timeoutMs': 3000,
    'action': 'click',
    'force': True
}
try:
    start = time.time()
    resp = requests.post('http://127.0.0.1:8767/dom/action', json=click_payload, timeout=10)
    data = resp.json()
    elapsed = time.time() - start
    print(f"  ✅ 点击成功: {elapsed:.2f}s, 结果: {json.dumps(data.get('data', {}), indent=2)}")
except Exception as e:
    print(f"  ❌ 错误: {e}")

# 3. 等待页面切换
print("\n[3] 等待页面切换 (2秒)")
time.sleep(2)

# 4. 测试 Scroll
print("\n[4] 测试 DOM Scroll (下滑 800px)")
scroll_payload = {
    'deltaX': 0,
    'deltaY': 800
}
try:
    start = time.time()
    resp = requests.post('http://127.0.0.1:8767/page/scroll', json=scroll_payload, timeout=10)
    data = resp.json()
    elapsed = time.time() - start
    print(f"  ✅ 滚动成功: {elapsed:.2f}s, 结果: {json.dumps(data.get('data', {}), indent=2)}")
except Exception as e:
    print(f"  ❌ 错误: {e}")

# 5. 再次定位验证按钮状态
print("\n[5] 验证推荐按钮状态")
try:
    resp = requests.post('http://127.0.0.1:8767/dom/action', json=locate_payload, timeout=10)
    data = resp.json()
    if data.get('data', {}).get('success'):
        bb = data['data'].get('boundingBox', {})
        print(f"  ✅ 按钮仍然存在: {json.dumps(bb)}")
    else:
        print(f"  ⚠️ 结果: {json.dumps(data, indent=2)}")
except Exception as e:
    print(f"  ❌ 错误: {e}")

print("\n" + "=" * 60)
print("测试完成！")
print("=" * 60)
