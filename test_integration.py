import requests
import json
import time

print("=" * 60)
print("综合验证测试 - DOM 定位 + Scroll")
print("=" * 60)

# 1. 测试 DOM 定位（点击推荐按钮）
print("\n[1] 测试 DOM 定位 - 点击推荐按钮")
locate_payload = {
    'selector': 'div.tab-recommend',
    'timeoutMs': 5000,
    'action': 'click'
}
try:
    start = time.time()
    resp = requests.post('http://127.0.0.1:8767/dom/action', json=locate_payload, timeout=15)
    data = resp.json()
    elapsed = time.time() - start
    print(f"  耗时: {elapsed:.2f}s")
    print(f"  结果: {json.dumps(data, indent=2)}")
    if data.get('data', {}).get('success'):
        print("  ✅ 点击成功")
    else:
        print("  ⚠️ 点击可能失败")
except Exception as e:
    print(f"  ❌ 错误: {e}")

# 2. 等待页面切换
print("\n[2] 等待页面切换 (2秒)")
time.sleep(2)

# 3. 测试 Scroll（下滑视频）
print("\n[3] 测试 DOM Scroll - 下滑视频")
scroll_payload = {
    'deltaX': 0,
    'deltaY': 800
}
try:
    start = time.time()
    resp = requests.post('http://127.0.0.1:8767/page/scroll', json=scroll_payload, timeout=10)
    data = resp.json()
    elapsed = time.time() - start
    print(f"  耗时: {elapsed:.2f}s")
    print(f"  结果: {json.dumps(data, indent=2)}")
    if data.get('data', {}).get('scrolled'):
        print("  ✅ 滚动成功")
    else:
        print("  ⚠️ 滚动可能失败")
except Exception as e:
    print(f"  ❌ 错误: {e}")

print("\n" + "=" * 60)
print("测试完成！")
print("=" * 60)
