import requests
import json

# 通过 browser-service 获取页面 DOM 信息
# 尝试获取抖音页面的导航栏按钮信息

# 方法 1: 通过 CDP 获取页面 HTML 元素
try:
    payload = {
        'code': '''
        (function() {
            const elements = [];
            
            // 查找所有包含"推荐"文本且在页面顶部的元素
            const allElements = document.querySelectorAll('*');
            for (let el of allElements) {
                if (el.children.length === 0 && el.textContent.trim().includes('推荐') && el.textContent.trim().length < 20) {
                    const rect = el.getBoundingClientRect();
                    if (rect.width > 0 && rect.height > 0 && rect.top < 500) {
                        elements.push({
                            tag: el.tagName,
                            text: el.textContent.trim(),
                            class: el.className.substring(0, 80),
                            rect: {x: Math.round(rect.x), y: Math.round(rect.y), w: Math.round(rect.width), h: Math.round(rect.height)}
                        });
                    }
                }
            }
            
            // 也查找导航栏/侧边栏结构
            const selectors = [
                '[class*="recommend"]',
                '[class*="nav"] a',
                '[class*="side"] [class*="item"]',
                '[data-e2e*="recommend"]',
                'nav a',
                'button [class*="recommend"]',
            ];
            
            for (let sel of selectors) {
                try {
                    const found = document.querySelectorAll(sel);
                    found.forEach(el => {
                        const rect = el.getBoundingClientRect();
                        if (rect.width > 0 && rect.height > 0) {
                            elements.push({
                                tag: el.tagName,
                                text: el.textContent.trim().substring(0, 30),
                                selector: sel,
                                class: el.className.substring(0, 80),
                                rect: {x: Math.round(rect.x), y: Math.round(rect.y), w: Math.round(rect.width), h: Math.round(rect.height)}
                            });
                        }
                    });
                } catch(e) {}
            }
            
            return elements;
        })();
        '''
    }
    response = requests.post('http://127.0.0.1:8767/page/evaluate', json=payload, timeout=30)
    if response.status_code == 200:
        data = response.json()
        result = data.get('data', {}).get('result', [])
        print(f"Found {len(result)} elements")
        for elem in result[:20]:
            print(f"Tag: {elem.get('tag')}, Text: {elem.get('text')}")
            print(f"Class: {elem.get('class', '')[:80]}")
            if 'rect' in elem:
                print(f"Rect: {elem['rect']}")
            if 'selector' in elem:
                print(f"Selector: {elem['selector']}")
            print("---")
    else:
        print(f"Error: {response.status_code} - {response.text[:300]}")
except Exception as e:
    print(f"Exception: {e}")
    import traceback
    traceback.print_exc()
