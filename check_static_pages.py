import json
import os

# Check static-pages directory
static_dir = os.path.join(os.path.dirname(__file__), 'static-pages')
manifest_path = os.path.join(static_dir, 'static_pages.json')

if os.path.exists(manifest_path):
    with open(manifest_path, 'r', encoding='utf-8') as f:
        manifest = json.load(f)
    pages = manifest.get('pages', [])
    for page in pages:
        if page.get('id') == 'doc_0427' or 'معونة' in page.get('title', ''):
            print(f"Found static page: {page.get('id', 'N/A')} - {page.get('title', '')}")
            print(f"  Source: {page.get('source', 'N/A')}")
            print(f"  html_path: {page.get('html_path', 'N/A')}")
            print(f"  description: {page.get('description', 'N/A')}")
            print(f"  author: {page.get('author', 'N/A')}")
            print()
else:
    print("No static_pages.json found")