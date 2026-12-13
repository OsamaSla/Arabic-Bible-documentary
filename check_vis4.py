with open(r'D:\PROJECTS\Arabic-Bible-documentary\docs\js\data-visible.js', 'r', encoding='utf-8', errors='replace') as f:
    content = f.read()

# Find doc_0429 and doc_0430
print('doc_0429 in content:', 'doc_0429' in content)
print('doc_0430 in content:', 'doc_0430' in content)

# Use regex to find hidden status
import re
# Find all doc IDs
ids = re.findall(r'"id": "([^"]+)"', content)
print('doc_0429 in IDs:', 'doc_0429' in ids)
print('doc_0430 in IDs:', 'doc_0430' in ids)
print('Total IDs found:', len(ids))