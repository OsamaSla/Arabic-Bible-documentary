import json
import sys
sys.stdout.reconfigure(encoding='utf-8')
with open('docs/search-index.json', 'r', encoding='utf-8') as f:
    data = json.load(f)
for doc in data['docs']:
    if doc['id'] == 'doc_0427':
        print('doc_0427:', repr(doc['title']))
        print('doc_0427 title contains "معونة":', 'معونة' in doc['title'])
        print('doc_0427 title contains "لطريق":', 'لطريق' in doc['title'])
        print('doc_0427 title contains "الإيمان":', 'الإيمان' in doc['title'])
        break