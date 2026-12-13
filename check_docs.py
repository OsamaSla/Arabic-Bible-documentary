import json

with open(r'D:\PROJECTS\Arabic-Bible-documentary\docs\documents\index.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

docs = data['documents']
hidden = [d for d in docs if d.get('hidden')]
visible = [d for d in docs if not d.get('hidden')]
print(f'Total: {len(docs)}')
print(f'Hidden: {len(hidden)}')
print(f'Visible: {len(visible)}')
for d in hidden:
    print(f'  Hidden: {d["id"]}')