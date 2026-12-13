import json
import os

# Load static-pages manifest
static_dir = os.path.join(os.path.dirname(__file__), 'static-pages')
manifest_path = os.path.join(static_dir, 'static_pages.json')
with open(manifest_path, 'r', encoding='utf-8') as f:
    manifest = json.load(f)
pages = manifest['pages']

# Check if doc_0427 already exists
for page in pages:
    if page.get('id') == 'doc_0427':
        print(f"Existing doc_0427: {page.get('title', 'N/A')}")
        break
else:
    # Register new doc_0427
    new_page = {
        "id": "doc_0427",
        "title": "معونة لطريق الإيمان — ٥٢ أسبوعًا",
        "description": "معونة لطريق الإيمان — 52 أسبوعًا من دراسة الفصل الأول من رسالة يوحنا، مع 52 أسبوعًا من التفاسير، والشرح، والتمارين، والشرح اليومي.",
        "author": "John Nelson Darby",
        "categories": ["faith-life"],
        "completed": True,
        "source": "معونة-لطريق-الإيمان.docx",
        "html_path": "studies/معونة-لطريق-الإيمان/doc_0427.html"
    }
    pages.append(new_page)
    print("Added new doc_0427 registration")
    
    # Save updated manifest
    with open(manifest_path, 'w', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print("Updated static-pages.json")