import requests
import json

# 调用 OCR API 并检查所有结果
payload = {
    'roiMode': 'window',
    'globalSearch': False,
    'window': {'title': '抖音', 'className': 'Chrome_WidgetWin_1'},
    'roi': {'relative_rx': 0, 'relative_ry': 0, 'width': 1440, 'height': 824},
    'targetText': '',
    'matchMode': 'contains',
    'language': 'ch',
    'resultIndex': 0,
    'minConfidence': 0.5,
    'sortStrategy': 'top_down',
    'annotate': False
}

response = requests.post('http://127.0.0.1:8766/ocr/scan', json=payload, timeout=180)
data = response.json()

# 打印所有候选
print(f"Total candidates: {len(data['data']['candidates'])}")
print("=" * 50)
for i, c in enumerate(data['data']['candidates']):
    text = c['text']
    score = c['score']
    center_x = c['centerX']
    center_y = c['centerY']
    print(f'{i:3d}: [{center_x:4d},{center_y:4d}] score={score:.3f} | {text}')

# 搜索包含"推荐"的文本
print("\n" + "=" * 50)
print("Searching for '推荐':")
for i, c in enumerate(data['data']['candidates']):
    if '推荐' in c['text']:
        print(f'  FOUND at index {i}: {c["text"]} (score: {c["score"]:.3f}, center: {c["centerX"]},{c["centerY"]})')
