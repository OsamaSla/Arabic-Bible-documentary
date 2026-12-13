import json, re

with open(r'D:\PROJECTS\Arabic-Bible-documentary\docs\search-index.json', 'r', encoding='utf-8') as f:
    content = f.read()

ids = re.findall(r'"id": "([^"]+)"', content)
print('doc_0429 in search-index:', 'doc_0429' in ids)
print('doc_0430 in search-index:', 'doc_0430' in ids)
print('Total ID matches:', len(ids))