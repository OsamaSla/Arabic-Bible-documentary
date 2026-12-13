with open(r'D:\PROJECTS\Arabic-Bible-documentary\docs\js\data-visible.js', 'r', encoding='utf-8', errors='replace') as f:
    content = f.read()

# Find doc_0429 context
import re
# Find all doc entries with their hidden status
entries = re.findall(r'"id": "([^"]+)"[^}]*\"hidden\": (\d+)[^}]*}', content)
print(f'Total entries with hidden field: {len(entries)}')

# Check doc_0429 and doc_0430
for entry_id, hidden in entries:
    if entry_id in ('doc_0429', 'doc_0430'):
        print(f'{entry_id}: hidden={hidden}')

# Also check if they appear in the list
print(f'doc_0429 in content: {\"doc_0429\" in content}')
print(f'doc_0430 in content: {\"doc_0430\" in content}')