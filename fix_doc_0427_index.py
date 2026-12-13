import json
import sys
sys.stdout.reconfigure(encoding='utf-8')

# Fix doc_0427 entry in index.json
index_path = 'docs/documents/index.json'
with open(index_path, 'r', encoding='utf-8') as f:
    index = json.load(f)

for doc in index.get('documents', []):
    if doc.get('id') == 'doc_0427':
        with open('fix_log.txt', 'w', encoding='utf-8') as log:
            log.write(f"BEFORE: title='{doc.get('title')}', html_path='{doc.get('html_path')}'\n")
        doc['title'] = 'معونة لطريق الإيمان — ٥٢ أسبوعًا'
        doc['description'] = 'معونة لطريق الإيمان — 52 أسبوعًا من دراسة الفصل الأول من رسالة يوحنا، مع 52 أسبوعًا من التفاسير، والشرح، والتمارين، والشرح اليومي.'
        doc['html_path'] = 'documents/john-nelson-darby/معونة-لطريق-الإيمان/doc_0427.html'
        doc['download_path'] = 'downloads/john-nelson-darby/معونة-لطريق-الإيمان/doc_0427.docx'
        doc['completed'] = True
        doc['categories'] = ['faith-life']
        doc['category'] = 'faith-life'
        doc['filename'] = 'معونة لطريق الإيمان - 52 أسبوع.docx'
        doc['chapters'] = [
            {"n": 1, "title": "المقدّمة التوضيحية", "anchor": "intro"},
            *[{"n": i, "title": f"الأسبوع {i}", "anchor": f"w{i}"} for i in range(1, 53)]
        ]
        with open('fix_log.txt', 'a', encoding='utf-8') as log:
            log.write(f"AFTER:  title='{doc.get('title')}', html_path='{doc.get('html_path')}'\n")
        break

with open(index_path, 'w', encoding='utf-8') as f:
    json.dump(index, f, ensure_ascii=False, indent=2)

with open('fix_log.txt', 'a', encoding='utf-8') as log:
    log.write("index.json updated successfully\n")