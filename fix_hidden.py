#!/usr/bin/env python3
import json
import os

index_path = r"D:\PROJECTS\Arabic-Bible-documentary\docs\documents\index.json"

with open(index_path, 'r', encoding='utf-8') as f:
    data = json.load(f)

changed = False
# Fix doc_0429
for doc in data['documents']:
    if doc['id'] == 'doc_0429':
        if doc.get('hidden') != True:
            doc['hidden'] = True
            changed = True
            print(f"Set doc_0429 hidden=True")
    if doc['id'] == 'doc_0430':
        if doc.get('hidden') != True:
            doc['hidden'] = True
            changed = True
            print(f"Set doc_0430 hidden=True")

if changed:
    with open(index_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print("Index updated successfully")
else:
    print("No changes needed - already hidden")