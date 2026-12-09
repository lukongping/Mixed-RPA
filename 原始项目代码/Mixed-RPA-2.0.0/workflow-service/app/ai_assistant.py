from __future__ import annotations

import re
import uuid
from typing import Any


def optimize_workflow(workflow: dict[str, Any]) -> dict[str, Any]:
    suggestions = []
    nodes = workflow.get("nodes", [])
    for i, node in enumerate(nodes):
        cfg = node.get("config", {})
        if node.get("type") == "delay" and i + 1 < len(nodes) and nodes[i + 1].get("type") == "delay":
            suggestions.append({"severity": "warning", "nodeId": node.get("id"), "code": "CONSECUTIVE_DELAY", "message": "连续延时可合并或改为高级等待。"})
        if node.get("type") == "vision_action":
            roi = cfg.get("roi") or {}
            area = int(roi.get("width", 0)) * int(roi.get("height", 0))
            if cfg.get("globalSearch"):
                suggestions.append({"severity": "warning", "nodeId": node.get("id"), "code": "GLOBAL_SEARCH_COST", "message": "全屏识别开销较高，建议优先限定 ROI。"})
            if area and area > 2_000_000:
                suggestions.append({"severity": "info", "nodeId": node.get("id"), "code": "LARGE_ROI", "message": "ROI 面积较大，可缩小以提升识别速度和准确率。"})
            if not cfg.get("excludeRois"):
                suggestions.append({"severity": "info", "nodeId": node.get("id"), "code": "NO_EXCLUSION", "message": "页面含悬浮广告时可配置屏蔽 ROI。"})
    return {"suggestions": suggestions, "score": max(0, 100 - len(suggestions) * 5)}


def diagnose(metrics: dict[str, Any]) -> dict[str, Any]:
    findings = []
    for node_id, item in metrics.get("nodes", {}).items():
        count = item.get("count", 0)
        failures = item.get("failure", 0)
        if count >= 3 and failures / count > 0.3:
            findings.append({"nodeId": node_id, "message": "节点失败率超过 30%，建议检查超时、重试类型和定位参数。"})
        if item.get("averageMs", 0) > 3000:
            findings.append({"nodeId": node_id, "message": "节点平均耗时超过 3 秒，建议缩小 ROI 或使用事件等待替代固定延时。"})
    for strategy, item in metrics.get("vision", {}).items():
        if item.get("count", 0) >= 3 and item.get("success", 0) / item.get("count", 1) < 0.7:
            findings.append({"strategy": strategy, "message": f"{strategy} 成功率偏低，建议调整阈值、词典或预处理。"})
    return {"findings": findings}


def generate_workflow(prompt: str, name: str) -> dict[str, Any]:
    nodes = []
    edges = []
    def add(node_type: str, label: str, config: dict[str, Any]):
        node_id = str(uuid.uuid4())
        nodes.append({"id": node_id, "type": node_type, "name": label, "config": config, "position": {"x": 160 + len(nodes) * 230, "y": 180}})
        if len(nodes) > 1:
            edges.append({"id": str(uuid.uuid4()), "source": nodes[-2]["id"], "target": node_id, "sourceHandle": "success"})
    add("start", "开始", {})
    url = re.search(r"https?://[^\s，。]+", prompt)
    if "浏览器" in prompt or url:
        add("browser_action", "启动浏览器", {"action": "start"})
        if url:
            add("browser_action", "打开网页", {"action": "navigate", "url": url.group(0)})
    click = re.search(r"点击[“\"]?([^，。\"”]+)", prompt)
    if click:
        add("vision_action", f"点击 {click.group(1)}", {"action": "click", "strategies": [{"type": "dom", "enabled": True}, {"type": "ocr", "enabled": True}], "ocrParam": {"targetText": click.group(1), "matchMode": "contains"}, "globalSearch": True})
    wait = re.search(r"等待\s*(\d+)\s*(毫秒|秒)", prompt)
    if wait:
        ms = int(wait.group(1)) * (1000 if wait.group(2) == "秒" else 1)
        add("delay", "等待", {"mode": "fixed", "milliseconds": ms})
    add("log", "完成", {"message": "流程执行完成"})
    return {"schemaVersion": "2.0", "workflowName": name, "nodes": nodes, "connections": edges, "globalVars": {}, "variableTypes": {}, "config": {"defaultVisionOrder": ["ocr", "orb"], "maxSteps": 10000}}
