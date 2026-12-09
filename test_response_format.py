import requests
import json

# 检查 browser-service 的实际响应格式
print("检查 browser-service API 响应格式")
print("=" * 60)

# 测试 /dom/action 端点
payload = {
    'selector': 'div.tab-recommend',
    'timeoutMs': 3000,
    'action': 'locate'
}

print(f"\n请求体: {json.dumps(payload, indent=2)}")

try:
    resp = requests.post('http://127.0.0.1:8767/dom/action', json=payload, timeout=10)
    print(f"\n状态码: {resp.status_code}")
    print(f"响应头: {dict(resp.headers)}")
    print(f"\n响应体 (raw):")
    print(resp.text)
    
    data = resp.json()
    print(f"\n响应体 (parsed):")
    print(json.dumps(data, indent=2))
    
    # 检查结构
    print(f"\n结构分析:")
    print(f"  - code: {data.get('code')}")
    print(f"  - msg: {data.get('msg')}")
    print(f"  - data: {data.get('data')}")
    
except Exception as e:
    print(f"\n错误: {e}")
    import traceback
    traceback.print_exc()
