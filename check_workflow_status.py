import requests
import json

print("检查工作流执行详情")
print("=" * 60)

# 获取完整状态
resp = requests.get('http://127.0.0.1:8765/api/workflow/status')
data = resp.json()
print(f"完整状态:")
print(json.dumps(data, indent=2, ensure_ascii=False))

# 检查快照
print("\n" + "=" * 60)
print("最近快照:")
resp = requests.get('http://127.0.0.1:8765/api/runtime/snapshots')
data = resp.json()
print(json.dumps(data, indent=2, ensure_ascii=False)[:2000])

# 检查指标
print("\n" + "=" * 60)
print("运行指标:")
resp = requests.get('http://127.0.0.1:8765/api/runtime/metrics')
data = resp.json()
print(json.dumps(data, indent=2, ensure_ascii=False)[:1000])
