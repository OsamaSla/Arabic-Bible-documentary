import json
import sys
sys.stdout.reconfigure(encoding='utf-8')

with open('docs/search-index.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

for doc in data['docs']:
    if doc['id'] == 'doc_0427':
        with open('verify_log.txt', 'w', encoding='utf-8') as log:
            log.write(f"doc_0427 title: {doc['title']}\n")
            log.write(f"doc_0427 path: {doc.get('path', 'N/A')}\n")
        break

# Also check data-visible.js
import re
with open('docs/js/data-visible.js', 'r', encoding='utf-8') as f:
    content = f.read()
    
match = re.search(r'"id"\s*:\s*"doc_0427"[^}]*"title"\s*:\s*"([^"]+)"', content)
if match:
    with open('verify_log.txt', 'a', encoding='utf-8') as log:
        log.write(f"data-visible.js doc_0427 title: {match.group(1)}\n")
else:
    with open('verify_log.txt', 'a', encoding='utf-8') as log:
        log.write("data-visible.js doc_0427 NOT FOUND\n")