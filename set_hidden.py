import json

# Read the index file
with open(r'D:\PROJECTS\Arabic-Bible-documentary\docs\documents\index.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

docs = data['documents']
updated = 0
for doc in docs:
    if doc.get('id') in ('doc_0429', 'doc_0430'):
        doc['hidden'] = True
        updated += 1
        print(f'Set {doc["id"]}.hidden = True')

# Write back
with open(r'D:\PROJECTS\Arabic-Bible-documentary\docs\documents\index.json', 'w', encoding='utf-8') as f:
    json.dump(data, f, ensure_ascii=False, indent=2)

print(f'Updated {updated} documents')