with open(r'D:\PROJECTS\Arabic-Bible-documentary\docs\js\data-visible.js', 'r', encoding='utf-8', errors='replace') as f:
    content = f.read()
# Find doc_0429 and doc_0430 in the visible list
print('doc_0429 in data-visible.js:', 'doc_0429' in content)
print('doc_0430 in data-visible.js:', 'doc_0430' in content)

# Look for specific patterns
import re
# Find all doc references
docs = re.findall(r'doc_\d+', content)
unique_docs = list(set(docs))
print('Unique doc IDs found:', len(unique_docs))
# Check if doc_0429 and doc_0430 are in the unique list
print('doc_0429 in unique:', 'doc_0429' in unique_docs)
print('doc_0430 in unique:', 'doc_0430' in unique_docs)