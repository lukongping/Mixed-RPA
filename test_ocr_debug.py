import requests
import json

# 调用 OCR API 并检查原始响应
payload = {
    'roiMode': 'window',
    'globalSearch': False,
    'window': {'title': '抖音', 'className': 'Chrome_WidgetWin_1'},
    'roi': {'relative_rx': 0, 'relative_ry': 0, 'width': 1440, 'height': 824},
    'targetText': '',
    'matchMode': 'contains',
    'language': 'ch',
    'resultIndex': 0,
    'minConfidence': 0.1,
    'sortStrategy': 'top_down',
    'annotate': False
}

response = requests.post('http://127.0.0.1:8766/ocr/scan', json=payload, timeout=180)
data = response.json()

# 检查前几个候选的原始文本
for i, c in enumerate(data['data']['candidates'][:10]):
    text = c['text']
    score = c['score']
    print(f'Candidate {i}: text={repr(text)}, score={score:.3f}')
    # 检查文本是否包含中文
    has_chinese = any('\u4e00' <= ch <= '\u9fff' for ch in text)
    print(f'  Has Chinese: {has_chinese}')
    if not has_chinese:
        print(f'  Bytes (utf-8): {text.encode("utf-8")}')
        print(f'  Hex: {text.encode("utf-8").hex()}')
    print()
