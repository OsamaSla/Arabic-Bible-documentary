import json
import sys
with open('local-hidden/documents-index.json', 'r', encoding='utf-8') as f:
    data = json.load(f)
print(f"Total: {data.get('total_count')}")
print(f"Hidden: {data.get('hidden_count')}")
count = 0
for doc in data.get('documents', []):
    if doc['id'] in ['doc_0429', 'doc_0430']:
        title = doc.get('title', '').encode('ascii', 'replace').decode('ascii')
        print(f"{doc['id']}: hidden={doc.get('hidden')}, title={title}")
        count += 1
print(f'Found: {count}')