import json
with open('local-hidden/documents-index.json', 'r', encoding='utf-8') as f:
    data = json.load(f)
print(f'Total: {len(data)}')
for k, v in data.items():
    if k in ['doc_0429', 'doc_0430']:
        print(f'{k}: hidden={v.get("hidden")}, title={v.get("title")}')