import json
import sys
with open('docs/search-index.json', 'r', encoding='utf-8') as f:
    data = json.load(f)
# Check for specific IDs
for d in data['docs']:
    if d['id'] in ['doc_0427', 'doc_0429', 'doc_0430']:
        title = d['title'].encode('ascii', 'replace').decode('ascii')
        print(f"  {d['id']}: {title}")