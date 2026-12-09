import requests
import json
import time

print("=" * 60)
print("Workflow 端到端测试 (正确API)")
print("=" * 60)

# 1. 加载工作流
print("\n[1] 加载工作流")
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

try:
    resp = requests.post('http://127.0.0.1:8765/api/workflow/load', json={"workflow": workflow}, timeout=10)
    data = resp.json()
    print(f"  加载结果: code={data.get('code')}")
except Exception as e:
    print(f"  错误: {e}")

# 2. 启动工作流
print("\n[2] 启动工作流")
start_payload = {
    "workflow": workflow,
    "variables": {}
}

try:
    start_time = time.time()
    resp = requests.post('http://127.0.0.1:8765/api/workflow/start', json=start_payload, timeout=10)
    data = resp.json()
    print(f"  启动结果: {json.dumps(data, indent=2)}")
    
    run_id = data.get('data', {}).get('runId')
    print(f"  Run ID: {run_id}")
except Exception as e:
    print(f"  错误: {e}")
    import traceback
    traceback.print_exc()
    run_id = None

# 3. 等待执行完成
if run_id:
    print("\n[3] 等待工作流执行...")
    for i in range(10):
        time.sleep(2)
        try:
            resp = requests.get('http://127.0.0.1:8765/api/workflow/status')
            data = resp.json()
            status = data.get('data', {}).get('status', 'unknown')
            current_node = data.get('data', {}).get('currentNodeId', 'N/A')
            print(f"  [{i+1}] 状态: {status}, 当前节点: {current_node}")
            
            if status in ['idle', 'completed', 'error']:
                print(f"\n  工作流执行完成!")
                print(f"  最终状态: {status}")
                print(f"  详情: {json.dumps(data.get('data', {}), indent=2, ensure_ascii=False)[:500]}")
                break
        except Exception as e:
            print(f"  [{i+1}] 检查状态时出错: {e}")

print("\n" + "=" * 60)
print("测试完成！")
print("=" * 60)
