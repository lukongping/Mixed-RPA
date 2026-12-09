"""AI 助手：自然语言生成流程 / 流程智能优化。

- 配置了大模型 API 时优先调用 LLM（ai_provider.chat），更智能；
- 未配置或调用失败时自动回退到本地规则模板，保证功能可用。
"""
from __future__ import annotations

import json
import re
import uuid
from typing import Any

from .ai_provider import chat, is_configured

# LLM 输出允许的节点类型与关键配置（与前端 palette / workflow-service nodes 注册保持一致）
NODE_SCHEMA_HINT = (
    "可用节点类型与配置：\n"
    "- start 开始节点 {}；\n"
    "- browser_action 浏览器操作 {\"action\":\"start|navigate|close\",\"url\":\"https://...\"}；\n"
    "- vision_action 混合定位（点击/输入等）{\"action\":\"click|input\",\"strategies\":[{\"type\":\"dom\",\"enabled\":true},{\"type\":\"ocr\",\"enabled\":true}],\"ocrParam\":{\"targetText\":\"文本\",\"matchMode\":\"contains\"},\"globalSearch\":true}；\n"
    "- dom_locate / ocr_locate / orb_locate 定位节点；\n"
    "- mouse_action 鼠标操作 {\"action\":\"click\",\"x\":0,\"y\":0}；\n"
    "- keyboard_action 键盘输入 {\"text\":\"...\"}；\n"
    "- window_action 窗口管理 {\"action\":\"...\"}；\n"
    "- delay 延时 {\"mode\":\"fixed\",\"milliseconds\":1000}；\n"
    "- loop 循环、condition 条件分支、set_variable 变量赋值、log 日志 {\"message\":\"...\"} 等。\n"
    "⚠️ 浏览器流程铁律（必须严格遵守）：\n"
    "1. 任何网页操作之前，必须先有一个 browser_action {\"action\":\"start\"} 节点用于启动/连接浏览器；\n"
    "2. 打开网页用 browser_action {\"action\":\"navigate\",\"url\":\"https://完整地址\"}，且必须连接在 start 节点的 success 输出之后；\n"
    "3. 因此「打开XX网页版」至少是三步：start(开始) → browser_action start(启动浏览器) → browser_action navigate(打开网页)，之后才是点击/输入等操作。\n"
)

WORKFLOW_JSON_HINT = (
    "只输出一个 JSON 对象（不要 Markdown 代码块、不要任何解释），格式：\n"
    '{"nodes":[{"id":"唯一id","type":"节点类型","name":"节点名称","config":{...},"position":{"x":100,"y":100}}],'
    '"connections":[{"id":"唯一id","source":"源节点id","target":"目标节点id"}]}\n'
    "节点 id 用简短唯一字符串；节点按执行顺序连接；为浏览器/键盘操作之间合理插入 delay 延时节点。\n"
    '正确示例（用户说“打开抖音网页版”）：nodes=[{"id":"n1","type":"start","name":"开始","config":{},"position":{"x":100,"y":180}},'
    '{"id":"n2","type":"browser_action","name":"启动浏览器","config":{"action":"start"},"position":{"x":330,"y":180}},'
    '{"id":"n3","type":"browser_action","name":"打开抖音","config":{"action":"navigate","url":"https://www.douyin.com"},"position":{"x":560,"y":180}}],'
    'connections=[{"id":"c1","source":"n1","target":"n2"},{"id":"c2","source":"n2","target":"n3"}]'
)


def _extract_json(text: str) -> Any:
    """从模型输出中提取 JSON（容忍 ```json 代码块与前后杂讯）。"""
    text = text.strip()
    m = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if m:
        text = m.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        text = text[start : end + 1]
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


# --------------------------------------------------------------------------- #
# 智能优化
# --------------------------------------------------------------------------- #
def _local_optimize(workflow: dict[str, Any]) -> dict[str, Any]:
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


async def optimize_workflow(workflow: dict[str, Any]) -> dict[str, Any]:
    """返回 {suggestions, score}。已配置 LLM 时优先调用大模型分析。"""
    if is_configured():
        try:
            content = await chat([
                {"role": "system", "content": "你是 RPA 流程优化专家，精通自动化流程设计与性能调优。只输出 JSON。"},
                {"role": "user", "content": f"分析以下工作流并给出可执行的优化建议。\n只输出 JSON 数组，每项形如 {{\"severity\":\"warning|info\",\"nodeId\":\"节点id或null\",\"code\":\"简短英文码\",\"message\":\"中文建议\"}}：\n{json.dumps(workflow, ensure_ascii=False)}"},
            ], temperature=0.1)
            parsed = _extract_json(content)
            if isinstance(parsed, dict):
                parsed = parsed.get("suggestions", parsed.get("items", []))
            suggestions = parsed if isinstance(parsed, list) else []
            suggestions = [
                {"severity": s.get("severity") if s.get("severity") in ("warning", "info", "error") else "info",
                 "nodeId": s.get("nodeId"), "code": str(s.get("code") or "AI_SUGGEST")[:40],
                 "message": str(s.get("message") or "")[:300]}
                for s in suggestions if isinstance(s, dict) and s.get("message")
            ]
            return {"suggestions": suggestions, "score": max(0, 100 - len(suggestions) * 5), "source": "llm"}
        except Exception:
            pass  # 调用失败回退本地规则
    return _local_optimize(workflow)


# --------------------------------------------------------------------------- #
# 自然语言生成流程
# --------------------------------------------------------------------------- #
# 本地规则常用站点别名 → 默认地址（无显式 http 链接时兜底使用）
SITE_ALIASES = {
    "抖音": "https://www.douyin.com", "douyin": "https://www.douyin.com",
    "淘宝": "https://www.taobao.com", "taobao": "https://www.taobao.com",
    "京东": "https://www.jd.com", "jd": "https://www.jd.com",
    "百度": "https://www.baidu.com", "baidu": "https://www.baidu.com",
    "哔哩哔哩": "https://www.bilibili.com", "bilibili": "https://www.bilibili.com", "b站": "https://www.bilibili.com",
    "小红书": "https://www.xiaohongshu.com", "xiaohongshu": "https://www.xiaohongshu.com",
    "微博": "https://weibo.com", "weibo": "https://weibo.com",
}


def _local_generate(prompt: str, name: str) -> dict[str, Any]:
    nodes = []
    edges = []

    def add(node_type: str, label: str, config: dict[str, Any]):
        node_id = str(uuid.uuid4())
        nodes.append({"id": node_id, "type": node_type, "name": label, "config": config, "position": {"x": 160 + len(nodes) * 230, "y": 180}})
        if len(nodes) > 1:
            edges.append({"id": str(uuid.uuid4()), "source": nodes[-2]["id"], "target": node_id, "sourceHandle": "success"})

    add("start", "开始", {})
    url = re.search(r"https?://[^\s，。]+", prompt)
    site = next((v for k, v in SITE_ALIASES.items() if k in prompt), None)
    # 触发浏览器流程：显式提到浏览器 / 网页 / 打开 / 访问 / 进入，或命中站点/链接
    if "浏览器" in prompt or url or site or re.search(r"网页|网站|打开|访问|进入|搜索", prompt):
        add("browser_action", "启动浏览器", {"action": "start"})
        if url:
            add("browser_action", "打开网页", {"action": "navigate", "url": url.group(0)})
        elif site:
            add("browser_action", "打开网页", {"action": "navigate", "url": site})
    click = re.search(r"点击[“\"]?([^，。\"”]+)", prompt)
    if click:
        add("vision_action", f"点击 {click.group(1)}", {"action": "click", "strategies": [{"type": "dom", "enabled": True}, {"type": "ocr", "enabled": True}], "ocrParam": {"targetText": click.group(1), "matchMode": "contains"}, "globalSearch": True})
    wait = re.search(r"等待\s*(\d+)\s*(毫秒|秒)", prompt)
    if wait:
        ms = int(wait.group(1)) * (1000 if wait.group(2) == "秒" else 1)
        add("delay", "等待", {"mode": "fixed", "milliseconds": ms})
    add("log", "完成", {"message": "流程执行完成"})
    return {"schemaVersion": "2.0", "workflowName": name, "nodes": nodes, "connections": edges, "globalVars": {}, "variableTypes": {}, "config": {"defaultVisionOrder": ["ocr", "orb"], "maxSteps": 10000}}


# 需要浏览器会话才能执行的动作（与 nodes.BrowserAction._NEEDS_SESSION 保持一致）
_NEEDS_BROWSER_START = {"navigate", "click", "double_click", "middle_click", "input", "extract_text", "wait", "js", "scroll", "scroll_wheel", "screenshot", "hover", "drag", "wait_response", "auto_close_popups", "load_environment"}


def _ensure_browser_start(nodes: list[dict[str, Any]], edges: list[dict[str, Any]]) -> None:
    """LLM 兜底：存在页面操作但缺少 browser_action start 节点时，自动在第一个页面操作前插入 start 节点。"""
    def act(n: dict[str, Any]) -> Any:
        cfg = n.get("config")
        return cfg.get("action") if isinstance(cfg, dict) else None
    needs = [n for n in nodes if n.get("type") == "browser_action" and act(n) in _NEEDS_BROWSER_START]
    if not needs:
        return
    if any(n.get("type") == "browser_action" and act(n) == "start" for n in nodes):
        return
    first = needs[0]
    idx = nodes.index(first)
    pos = first.get("position") if isinstance(first.get("position"), dict) else {"x": 160, "y": 180}
    start_node = {
        "id": str(uuid.uuid4()), "type": "browser_action", "name": "启动浏览器",
        "config": {"action": "start"},
        "position": {"x": int(pos.get("x", 160)) - 240, "y": int(pos.get("y", 180))},
    }
    nodes.insert(idx, start_node)
    for e in edges:
        if e.get("target") == first["id"]:
            e["target"] = start_node["id"]
    edges.append({"id": str(uuid.uuid4()), "source": start_node["id"], "target": first["id"]})


def _sanitize_llm_workflow(data: Any, name: str) -> dict[str, Any] | None:
    """校验并规整 LLM 返回的工作流；不合法返回 None（由调用方回退本地规则）。"""
    if not isinstance(data, dict) or not isinstance(data.get("nodes"), list):
        return None
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    for n in data["nodes"]:
        if not isinstance(n, dict) or not n.get("type") or not n.get("name"):
            continue
        nodes.append({
            "id": str(n.get("id") or uuid.uuid4()),
            "type": str(n["type"])[:40],
            "name": str(n["name"])[:60],
            "config": n.get("config") if isinstance(n.get("config"), dict) else {},
            "position": n.get("position") if isinstance(n.get("position"), dict) else {"x": 160 + len(nodes) * 230, "y": 180},
        })
    seen = {n["id"] for n in nodes}
    for e in data.get("connections", []) if isinstance(data.get("connections"), list) else []:
        if not isinstance(e, dict):
            continue
        src, tgt = e.get("source"), e.get("target")
        if src in seen and tgt in seen:
            edges.append({"id": str(e.get("id") or uuid.uuid4()), "source": src, "target": tgt, "sourceHandle": e.get("sourceHandle")})
    if not nodes:
        return None
    # 首节点自动补 start，避免孤立流程
    if not any(n["type"] == "start" for n in nodes):
        nodes.insert(0, {"id": str(uuid.uuid4()), "type": "start", "name": "开始", "config": {}, "position": {"x": 100, "y": 180}})
    # LLM 兜底：有页面操作但漏了浏览器 start 节点时自动补上
    _ensure_browser_start(nodes, edges)
    return {"schemaVersion": "2.0", "workflowName": name, "nodes": nodes, "connections": edges, "globalVars": {}, "variableTypes": {}, "config": {"defaultVisionOrder": ["ocr", "orb"], "maxSteps": 10000}}


async def generate_workflow(prompt: str, name: str) -> dict[str, Any]:
    """根据自然语言描述生成工作流。已配置 LLM 时优先调用大模型，失败回退本地规则。"""
    if is_configured():
        try:
            content = await chat([
                {"role": "system", "content": "你是 RPA 流程设计器，把用户的中文需求转换成结构化工作流 JSON。" + NODE_SCHEMA_HINT + WORKFLOW_JSON_HINT},
                {"role": "user", "content": prompt},
            ], temperature=0.4)
            data = _extract_json(content)
            result = _sanitize_llm_workflow(data, name)
            if result is not None:
                result["source"] = "llm"
                return result
        except Exception:
            pass  # 解析或调用失败回退本地规则
    return _local_generate(prompt, name)


# --------------------------------------------------------------------------- #
# 故障诊断（本地指标分析，保持同步）
# --------------------------------------------------------------------------- #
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
