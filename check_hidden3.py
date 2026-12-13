import json

with open(r'D:\PROJECTS\Arabic-Bible-documentary\docs\documents\index.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

docs = data['documents']
hidden = [d for d in docs if d.get('hidden')]
print(f'Total hidden docs: {len(hidden)}')
for d in hidden:
    hid = d["id"]
    title = d.get("title", "")[:60]
    # Avoid Unicode encode issue by using repr or just printing id
    print(f'  {hid}: {len(title)} chars')