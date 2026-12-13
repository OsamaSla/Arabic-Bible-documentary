import json, re

with open(r'D:\PROJECTS\Arabic-Bible-documentary\docs\js\data-visible.js', 'r', encoding='utf-8') as f:
    content = f.read()

# Look for doc_0429 and doc_0430 in the visible list
print('doc_0429 in data-visible.js:', 'doc_0429' in content)
print('doc_0430 in data-visible.js:', 'doc_0430' in content)

# Count visible docs
visible_count = len(re.findall(r'doc_\d+', content))
print('Total visible doc references:', visible_count)