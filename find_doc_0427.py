import os
import json

# Find where doc_0427 is located
with open('docs/search-index.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

for doc in data['docs']:
    if doc['id'] == 'doc_0427':
        print(f'doc_0427 is in: {doc["html_path"]}')
        print(f'title: {repr(doc["title"])}')
        break