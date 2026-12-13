#!/usr/bin/env python3
import json

# Read the file
with open('D:\\PROJECTS\\Arabic-Bible-documentary\\docs\\documents\\index.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

# Find and update doc_0429 and doc_0430
docs = data['documents']
for doc in docs:
    if doc.get('id') == 'doc_0429':
        doc['hidden'] = True
        print(f"Updated doc_0429: hidden={doc['hidden']}")
    if doc.get('id') == 'doc_0430':
        doc['hidden'] = True
        print(f"Updated doc_0430: hidden={doc['hidden']}")

# Write back
with open('D:\\PROJECTS\\Arabic-Bible-documentary\\docs\\documents\\index.json', 'w', encoding='utf-8') as f:
    json.dump(data, f, ensure_ascii=False, indent=2)

print("Done! Index.json updated.")