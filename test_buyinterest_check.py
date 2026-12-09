import requests
import json

# 检查 "不感兴趣" 按钮是否存在于页面
# 首先触发可能的弹窗，然后检查 DOM

# 方法: 用 JS 查找所有可能的 "不感兴趣" 相关元素
payload = {
    'code': '''
    (function() {
        const results = [];
        
        // 查找包含 "不感兴趣" 文本的元素
        const allElements = document.querySelectorAll('*');
        for (let el of allElements) {
            const text = el.textContent.trim();
            if (text.includes('不感兴趣') && text.length < 20) {
                const rect = el.getBoundingClientRect();
                if (rect.width > 0 && rect.height > 0) {
                    results.push({
                        tag: el.tagName,
                        text: text,
                        class: el.className.substring(0, 100),
                        rect: {x: Math.round(rect.x), y: Math.round(rect.y), w: Math.round(rect.width), h: Math.round(rect.height)},
                        visible: el.offsetParent !== null || el.style.display !== 'none'
                    });
                }
            }
        }
        
        // 也查找可能的 class 名
        const selectors = [
            '[class*="not-interested"]',
            '[class*="notInterested"]',
            '[class*="dislike"]',
            '[class*="uninterested"]',
            '[data-e2e*="not-interested"]',
            '[aria-label*="不感兴趣"]',
            '[title*="不感兴趣"]',
        ];
        
        for (let sel of selectors) {
            try {
                const found = document.querySelectorAll(sel);
                found.forEach((el, i) => {
                    const rect = el.getBoundingClientRect();
                    if (rect.width > 0 && rect.height > 0) {
                        results.push({
                            tag: el.tagName,
                            selector: sel,
                            index: i,
                            text: el.textContent.trim().substring(0, 30),
                            class: el.className.substring(0, 100),
                            rect: {x: Math.round(rect.x), y: Math.round(rect.y), w: Math.round(rect.width), h: Math.round(rect.height)}
                        });
                    }
                });
            } catch(e) {}
        }
        
        return {total: results.length, elements: results.slice(0, 20)};
    })();
    ''',
    'timeoutMs': 5000
}

try:
    response = requests.post('http://127.0.0.1:8767/page/evaluate', json=payload, timeout=15)
    data = response.json()
    result = data.get('data', {}).get('result', {})
    print(f"Found {result.get('total', 0)} elements related to '不感兴趣':")
    for elem in result.get('elements', []):
        print(f"  Tag: {elem.get('tag')}, Text: {elem.get('text')}")
        print(f"  Class: {elem.get('class', '')[:80]}")
        if 'rect' in elem:
            print(f"  Rect: {elem['rect']}")
        if 'selector' in elem:
            print(f"  Selector: {elem['selector']}")
        print("---")
except Exception as e:
    print(f"Error: {e}")
