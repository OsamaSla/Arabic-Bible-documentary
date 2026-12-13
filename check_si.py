with open(r'D:\PROJECTS\Arabic-Bible-documentary\docs\search-index.json', 'r', encoding='utf-8', errors='replace') as f:
    content = f.read()

print('doc_0429 in content:', 'doc_0429' in content)
print('doc_0430 in content:', 'doc_0430' in content)

import re
ids = re.findall(r'"id": "([^"]+)"', content)
print('doc_0429 in IDs:', 'doc_0429' in ids)
print('doc_0430 in IDs:', 'doc_0430' in ids)
print('Total IDs:', len(ids))