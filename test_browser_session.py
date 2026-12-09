import requests
import json
import time

print("=" * 60)
print("浏览器会话管理测试")
print("=" * 60)

# 1. 检查当前会话状态
print("\n[1] 检查当前会话状态")
try:
    resp = requests.get('http://127.0.0.1:8767/health')
    data = resp.json()
    print(f"  状态: {json.dumps(data, indent=2)}")
except Exception as e:
    print(f"  错误: {e}")

# 2. 连接已有的 Chrome 浏览器 (CDP)
print("\n[2] 连接已有的 Chrome 浏览器 (CDP)")
start_payload = {
    'attachMode': True,
    'cdpEndpoint': 'http://127.0.0.1:9222'
}
print(f"  请求体: {json.dumps(start_payload, indent=2)}")
try:
    resp = requests.post('http://127.0.0.1:8767/browser/start', json=start_payload, timeout=30)
    data = resp.json()
    print(f"  响应: {json.dumps(data, indent=2)}")
    if data.get('code') == 0:
        print("  ✅ 浏览器连接成功!")
    else:
        print(f"  ❌ 连接失败: {data.get('msg')}")
except Exception as e:
    print(f"  ❌ 错误: {e}")

# 3. 再次检查会话状态
print("\n[3] 再次检查会话状态")
try:
    resp = requests.get('http://127.0.0.1:8767/health')
    data = resp.json()
    print(f"  状态: {json.dumps(data, indent=2)}")
except Exception as e:
    print(f"  错误: {e}")

# 4. 测试 DOM 定位
print("\n[4] 测试 DOM 定位 (定位推荐按钮)")
locate_payload = {
    'selector': 'div.tab-recommend',
    'timeoutMs': 5000,
    'action': 'locate'
}
try:
    start = time.time()
    resp = requests.post('http://127.0.0.1:8767/dom/action', json=locate_payload, timeout=15)
    data = resp.json()
    elapsed = time.time() - start
    print(f"  耗时: {elapsed:.2f}s")
    if data.get('code') == 0:
        print(f"  ✅ 定位成功: {json.dumps(data.get('data', {}), indent=2)}")
    else:
        print(f"  ❌ 定位失败: {data.get('msg')}")
except Exception as e:
    print(f"  ❌ 错误: {e}")

# 5. 测试 DOM 点击
print("\n[5] 测试 DOM 点击 (推荐按钮)")
click_payload = {
    'selector': 'div.tab-recommend',
    'timeoutMs': 5000,
    'action': 'click',
    'force': True
}
try:
    start = time.time()
    resp = requests.post('http://127.0.0.1:8767/dom/action', json=click_payload, timeout=15)
    data = resp.json()
    elapsed = time.time() - start
    if data.get('code') == 0:
        print(f"  ✅ 点击成功: {elapsed:.2f}s")
    else:
        print(f"  ❌ 点击失败: {data.get('msg')}")
except Exception as e:
    print(f"  ❌ 错误: {e}")

print("\n" + "=" * 60)
print("测试完成！")
print("=" * 60)
