import requests
import json
import time

print("=" * 60)
print("Workflow 端到端测试")
print("=" * 60)

# 1. 检查 workflow-service 状态
print("\n[1] 检查 workflow-service 状态")
try:
    resp = requests.get('http://127.0.0.1:8765/health')
    data = resp.json()
    print(f"  状态: {json.dumps(data, indent=2)}")
except Exception as e:
    print(f"  错误: {e}")

# 2. 检查 vision-service 状态
print("\n[2] 检查 vision-service 状态")
try:
    resp = requests.get('http://127.0.0.1:8766/health')
    data = resp.json()
    print(f"  状态: {json.dumps(data, indent=2)}")
except Exception as e:
    print(f"  错误: {e}")

# 3. 检查 browser-service 状态
print("\n[3] 检查 browser-service 状态")
try:
    resp = requests.get('http://127.0.0.1:8767/health')
    data = resp.json()
    print(f"  状态: {json.dumps(data, indent=2)}")
except Exception as e:
    print(f"  错误: {e}")

# 4. 导入并执行测试例程
print("\n[4] 执行测试例程")

# 简化版工作流：只执行 3 个节点
workflow = {
    "schemaVersion": "2.0",
    "workflowName": "抖音自动化_测试",
    "workflowId": "test-001",
    "createTime": "2026-08-05T00:00:00.000Z",
    "updateTime": "2026-08-05T00:00:00.000Z",
    "nodes": [
        {
            "id": "start-1",
            "type": "start",
            "name": "开始",
            "config": {},
            "position": {"x": 100, "y": 100}
        },
        {
            "id": "n2",
            "type": "browser_action",
            "name": "连接浏览器",
            "config": {
                "action": "start",
                "attachMode": True,
                "cdpEndpoint": "http://127.0.0.1:9222"
            },
            "position": {"x": 320, "y": 100}
        },
        {
            "id": "n3",
            "type": "delay",
            "name": "等待",
            "config": {
                "mode": "fixed",
                "milliseconds": 1000
            },
            "position": {"x": 540, "y": 100}
        },
        {
            "id": "n4",
            "type": "dom_locate",
            "name": "点击推荐",
            "config": {
                "action": "click",
                "dom": {
                    "selector": "div.tab-recommend",
                    "timeoutMs": 5000
                },
                "outputVariable": "recommendResult",
                "preActionDelay": {
                    "enabled": True,
                    "minMs": 300,
                    "maxMs": 500
                }
            },
            "position": {"x": 760, "y": 100}
        }
    ],
    "connections": [
        {"id": "e1", "source": "start-1", "target": "n2"},
        {"id": "e2", "source": "n2", "target": "n3"},
        {"id": "e3", "source": "n3", "target": "n4"}
    ],
    "globalVars": {},
    "config": {
        "defaultVisionOrder": ["dom", "ocr"],
        "browserHeadless": False,
        "maxSteps": 100
    }
}

print(f"  工作流节点数: {len(workflow['nodes'])}")
print(f"  工作流连接数: {len(workflow['connections'])}")

# 执行工作流
try:
    start = time.time()
    resp = requests.post('http://127.0.0.1:8765/workflow/run', json=workflow, timeout=60)
    data = resp.json()
    elapsed = time.time() - start
    print(f"\n  执行耗时: {elapsed:.2f}s")
    print(f"  执行结果: {json.dumps(data, indent=2, ensure_ascii=False)}")
    
    if data.get('code') == 0:
        print("\n  ✅ 工作流执行成功!")
    else:
        print(f"\n  ⚠️ 工作流执行状态: {data.get('msg')}")
        
except Exception as e:
    print(f"\n  ❌ 错误: {e}")
    import traceback
    traceback.print_exc()

print("\n" + "=" * 60)
print("测试完成！")
print("=" * 60)
