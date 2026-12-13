import json
with open('docs/search-index.json', 'r', encoding='utf-8') as f:
    data = json.load(f)
for doc in data['docs']:
    if doc['id'] == 'doc_0427':
        with open('doc_0427_title.txt', 'w', encoding='utf-8') as out:
            out.write(doc['title'])
        break