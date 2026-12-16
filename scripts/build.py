#!/usr/bin/env python3
"""
Master Build Script for Arabic Christian Translations Website
Runs the conversion and generates the complete site in docs/
"""

import os
import sys
import argparse
import json
import re
import shutil
import time
import hashlib
from datetime import datetime
from pathlib import Path

# Add scripts directory to path
sys.path.insert(0, str(Path(__file__).parent))

from convert import main as convert_documents
from convert import (escape_html, csp_meta, umami_tag, fonts_tag,
                     cut_at_sentence, slugify)
from scripture_index import (
    attach_refs,
    book_membership,
    build_book_catalog,
    build_scripture_index,
    load_categories,
    ref_label,
)
from mega_nav import compute_counts, inject_mega_nav_in_files

UMAMI_SNIPPET = umami_tag()

# Arabic-aware tokenization for the search index (mirrored in
# js/search.js:ArSearch: strip diacritics/tatweel, normalize alef/hamza,
# keep words of 2+ letters).
WORD_RE = re.compile(r'[^\W\d_]{2,}', re.UNICODE)
STRIP_RE = re.compile(r'[\u064b-\u0652\u0670\u0640]')
ALEF_MAP = str.maketrans({'أ': 'ا', 'إ': 'ا', 'آ': 'ا',
                          'ٱ': 'ا', 'ؤ': 'و', 'ئ': 'ي'})


def setup_directories(base_dir):
    """Create necessary output directories"""
    docs_dir = base_dir / 'docs'
    
    directories = [
        docs_dir,
        docs_dir / 'css',
        docs_dir / 'js',
        docs_dir / 'assets',
        docs_dir / 'assets' / 'images',
        docs_dir / 'documents',
        docs_dir / 'downloads',
    ]
    
    for dir_path in directories:
        dir_path.mkdir(parents=True, exist_ok=True)
    
    return docs_dir


def copy_static_files(base_dir, docs_dir):
    """Copy CSS, JS, fonts, and assets to docs/ (never admin-only files)."""
    # Copy CSS
    css_src = base_dir / 'css'
    css_dst = docs_dir / 'css'
    if css_src.exists():
        if css_dst.exists():
            shutil.rmtree(css_dst)
        shutil.copytree(css_src, css_dst)
        print(f'  [OK] CSS copied')

    # Copy JS (exclude local-only admin scripts)
    js_src = base_dir / 'js'
    js_dst = docs_dir / 'js'
    if js_src.exists():
        if js_dst.exists():
            shutil.rmtree(js_dst)
        shutil.copytree(js_src, js_dst, ignore=shutil.ignore_patterns('admin-*'))
        print(f'  [OK] JS copied (admin scripts excluded)')

    # Copy self-hosted fonts
    fonts_src = base_dir / 'fonts'
    fonts_dst = docs_dir / 'fonts'
    if fonts_src.exists():
        if fonts_dst.exists():
            shutil.rmtree(fonts_dst)
        shutil.copytree(fonts_src, fonts_dst)
        print(f'  [OK] Fonts copied')

    # Copy assets
    assets_src = base_dir / 'assets'
    assets_dst = docs_dir / 'assets'
    if assets_src.exists():
        if assets_dst.exists():
            shutil.rmtree(assets_dst)
        shutil.copytree(assets_src, assets_dst)
        print(f'  [OK] Assets copied')
    
    # Copy categories.json to docs root
    cat_src = base_dir / 'categories.json'
    if cat_src.exists():
        shutil.copy2(cat_src, docs_dir / 'categories.json')
        print(f'  [OK] categories.json copied')

    # Copy 404.html from templates (not a static-page: no index entry, no nav)
    err_src = base_dir / 'templates' / '404.html'
    if err_src.exists():
        shutil.copy2(err_src, docs_dir / '404.html')
        print(f'  [OK] 404.html copied')

    # Create .nojekyll so GitHub Pages does not ignore dotfiles
    nojekyll = docs_dir / '.nojekyll'
    if not nojekyll.exists():
        nojekyll.write_text('', encoding='utf-8')
        print(f'  [OK] .nojekyll created')

    # Copy robots.txt
    robots_src = base_dir / 'robots.txt'
    if robots_src.exists():
        shutil.copy2(robots_src, docs_dir / 'robots.txt')
        print(f'  [OK] robots.txt copied')


def load_static_pages(base_dir, docs_dir):
    """Publish hand-authored HTML pages kept in static-pages/.

    The .docx pipeline owns generated articles; these pages are written by
    hand (design-heavy studies) and must still show up in the author pages,
    Bible indexes and full-text search. Each entry in static-pages/
    static_pages.json is copied to docs/<html_path> and turned into a normal
    index entry. Returns the list of entries (empty when no manifest).
    """
    src_dir = base_dir / 'static-pages'
    manifest = src_dir / 'static_pages.json'
    if not manifest.exists():
        return []
    try:
        data = json.loads(manifest.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        print(f'  [WARNING] static_pages.json unreadable: {exc}')
        return []

    pages = data.get('pages') or []
    if not pages:
        return []

    now = int(time.time())
    entries = []
    for page in pages:
        source = src_dir / (page.get('source') or '')
        if not source.is_file():
            print(f'  [WARNING] static page source missing: {source.name}')
            continue
        rel = page.get('html_path') or f'studies/{source.name}'
        target = docs_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = source.read_bytes()
        try:
            current = target.read_bytes()
        except OSError:
            current = b''
        if current != payload:
            target.write_bytes(payload)

        cats = [c for c in (page.get('categories') or []) if c]
        entries.append({
            'id': page.get('id') or f'static_{source.stem}',
            'title': page.get('title') or source.stem,
            'description': page.get('description') or '',
            'author': page.get('author') or 'غير معروف',
            'author_slug': slugify(page.get('author') or ''),
            'completed': bool(page.get('completed', True)),
            'hidden': False,
            'categories': cats,
            'category': cats[0] if cats else 'uncategorized',
            'filename': source.name,
            'rel_path': '',
            'html_path': rel,
            'download_path': '',
            'chapters': [],
            'page_count': None,
            'mtime': now,
            'mtime_ns': now * 10 ** 9,
            'size': len(payload),
            'file_hash': '',
            'static_page': True,
        })

    assets_src = src_dir / 'assets'
    if assets_src.is_dir():
        assets_dst = docs_dir / 'studies' / 'assets'
        for path in assets_src.rglob('*'):
            if not path.is_file():
                continue
            dest = assets_dst / path.relative_to(assets_src)
            dest.parent.mkdir(parents=True, exist_ok=True)
            try:
                if dest.exists() and dest.stat().st_size == path.stat().st_size:
                    continue
            except OSError:
                pass
            shutil.copy2(path, dest)

    if entries:
        print(f'  [OK] {len(entries)} static page(s) registered under docs/studies/')
    return entries


def generate_random_articles(index_data):
    """Generate random 10 completed articles section for home page"""
    import random
    
    documents = index_data.get('documents', [])
    if not documents:
        return ''
    
    # Only completed articles
    completed = [d for d in documents if d.get('completed') is True]
    if not completed:
        return ''
    
    shuffled = list(completed)
    random.shuffle(shuffled)
    selected = shuffled[:10]
    
    html_parts = []
    html_parts.append('<div class="articles-grid">')
    
    for doc in selected:
        title = escape_html(doc.get('title', 'بدون عنوان'))
        author = escape_html(doc.get('author', 'غير معروف'))
        path = escape_html(doc.get('html_path', '#'))
        desc = doc.get('ai_summary') or doc.get('description', '')
        if desc and len(desc) > 150:
            desc = desc[:150] + '...'
        desc = escape_html(desc)
        
        html_parts.append(f'<a href="{path}" class="article-card">')
        html_parts.append(f'    <div class="article-title">{title}</div>')
        html_parts.append(f'    <div class="article-author">{author}</div>')
        if desc:
            html_parts.append(f'    <div class="article-desc">{desc}</div>')
        html_parts.append('</a>')
    
    html_parts.append('</div>')
    return '\n'.join(html_parts)


def generate_authors_section(index_data):
    """Generate HTML for authors section on the main page"""
    authors = index_data.get('authors', {})
    documents = index_data.get('documents', [])
    total_count = index_data.get('total_count', 0)
    completed_count = index_data.get('completed_count', 0)

    html_parts = []

    html_parts.append('<div class="stats-bar">')
    html_parts.append(f'    <span class="stat">\u0625\u062c\u0645\u0627\u0644\u064a \u0627\u0644\u0645\u0633\u062a\u0646\u062f\u0627\u062a: {total_count}</span>')
    html_parts.append(f'    <span class="stat completed">\u0645\u0643\u062a\u0645\u0644: {completed_count}</span>')
    html_parts.append(f'    <span class="stat in-progress">\u0642\u064a\u062f \u0627\u0644\u062a\u0631\u062c\u0645\u0629: {total_count - completed_count}</span>')
    html_parts.append('</div>')

    html_parts.append('<div class="authors-grid" id="authors">')

    for author_name in sorted(authors.keys()):
        author_info = authors[author_name]
        slug = author_info['slug']
        total = author_info['total']
        completed = author_info['completed']

        author_docs = [d for d in documents if d['author'] == author_name][:5]

        if completed == total and total > 0:
            status_class = 'completed'
            status_text = f'\u2713 {completed} \u0645\u0643\u062a\u0645\u0644'
        elif completed > 0:
            status_class = 'partial'
            status_text = f'{completed}/{total} \u0645\u0643\u062a\u0645\u0644'
        else:
            status_class = 'in-progress'
            status_text = f'{total} \u0642\u064a\u062f \u0627\u0644\u062a\u0631\u062c\u0645\u0629'

        html_parts.append(f'<a href="authors/{escape_html(slug)}/index.html" class="author-card">')
        html_parts.append(f'    <h3 class="author-name">{escape_html(author_name)}</h3>')
        html_parts.append(f'    <span class="author-count">{total} مستند</span>')
        html_parts.append(f'    <span class="author-status {status_class}">{escape_html(status_text)}</span>')
        html_parts.append('    <div class="author-docs">')

        for doc in author_docs:
            completed_class = 'completed' if doc.get('completed') else 'in-progress'
            doc_title = escape_html(doc.get('title', 'بدون عنوان'))
            html_parts.append(f'        <span class="doc-link {completed_class}">{doc_title}</span>')

        if total > 5:
            html_parts.append(f'        <span class="more-docs">\u0648 {total - 5} \u0645\u0633\u062a\u0646\u062f \u0622\u062e\u0631...</span>')

        html_parts.append('    </div>')
        html_parts.append('</a>')

    html_parts.append('</div>')

    return '\n'.join(html_parts)

def generate_index_html(base_dir, docs_dir, index_data):
    """Generate the main index.html from template (redesign homepage)."""
    template_path = base_dir / 'templates' / 'index.html'
    output_path = docs_dir / 'index.html'

    if not template_path.exists():
        print('  [WARNING] Template not found, generating minimal index.html')
        generate_minimal_index(output_path, index_data)
        return

    with open(template_path, 'r', encoding='utf-8') as f:
        html = f.read()

    html = html.replace('<!-- RANDOM_ARTICLES_PLACEHOLDER -->', generate_random_articles_v2(index_data))
    html = html.replace('<!-- LATEST_PLACEHOLDER -->', generate_latest_html(index_data))

    total_count = index_data.get('total_count', 0)
    completed_count = index_data.get('completed_count', 0)
    author_count = len(index_data.get('authors', {}))
    html = html.replace('id="totalDocs">0</strong>', f'id="totalDocs">{total_count}</strong>')
    html = html.replace('id="rxCompletedDocs">0</strong>', f'id="rxCompletedDocs">{completed_count}</strong>')
    html = html.replace('id="rxAuthorCount">0</strong>', f'id="rxAuthorCount">{author_count}</strong>')
    # Legacy span form (kept for parity with the original template contract)
    html = html.replace('id="totalDocs">0</span>', f'id="totalDocs">{total_count}</span>')

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(html)

    print(f'  [OK] index.html generated (redesign homepage)')




def render_rx_card_meta(doc, path, title):
    """Middle action line for preview cards: page count (only when known),
    PDF (article print view) and share. Shared by server + JS renderers."""
    parts = ['<div class="rx-card-meta">']
    page_count = doc.get('page_count') if isinstance(doc, dict) else None
    try:
        page_count = int(page_count) if page_count is not None else 0
    except (TypeError, ValueError):
        page_count = 0
    if page_count > 0:
        parts.append(
            f'<span class="rx-meta-pages">عدد الصفحات: {page_count}</span>')
    parts.append(
        f'<a class="rx-meta-btn" href="{path}?print=1" target="_blank" rel="noopener"'
        f' aria-label="عرض المقال كملف PDF">'
        f'<span aria-hidden="true">🖨</span>'
        f'<span class="rx-meta-label">PDF</span></a>')
    parts.append(
        f'<button type="button" class="rx-meta-btn" data-action="share"'
        f' data-share-title="{title}" data-share-url="{path}"'
        f' aria-label="مشاركة المقال">'
        f'<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M18 16.08c-.76 0-1.44.3-1.96.77L8.91 12.7c.05-.23.09-.46.09-.7s-.04-.47.09-.7l7.05-4.11c.54.5 1.25.81 2.04.81 1.66 0 3-1.34 3-3s-1.34-3-3-3-3 1.34-3 3c0 .24.04.47.09.7L8.04 9.81C7.5 9.31 6.79 9 6 9c-1.66 0-3 1.34-3 3s1.34 3 3 3c.79 0 1.5-.31 2.04-.81l7.12 4.16c-.05.21-.08.43-.08.65 0 1.61 1.31 2.92 2.92 2.92 1.61 0 2.92-1.31 2.92-2.92s-1.31-2.92-2.92-2.92z"/></svg>'
        f'<span class="rx-meta-label">مشاركة</span></button>')
    parts.append('</div>')
    return ''.join(parts)

def generate_random_articles_v2(index_data):
    """Redesign cards (rx-card schema) for the homepage — build-time fallback."""
    import random

    documents = index_data.get('documents', [])
    completed = [d for d in documents if d.get('completed') is True]
    if not completed:
        return '<div class="rx-card-empty">لا توجد مقالات مكتملة حالياً.</div>'

    shuffled = list(completed)
    # Deterministic per day: stable across rebuilds (no git churn on index.html)
    # while still rotating the selection daily.
    random.Random(datetime.now().strftime('%Y-%m-%d')).shuffle(shuffled)
    selected = shuffled[:10]

    html_parts = []
    for doc in selected:
        title = escape_html(doc.get('title', 'بدون عنوان'))
        author = escape_html(doc.get('author', 'غير معروف'))
        path = escape_html(doc.get('html_path', '#'))
        desc = doc.get('ai_summary') or doc.get('description', '') or ''
        desc_full = escape_html(desc)
        desc = escape_html(cut_at_sentence(desc, 150))
        is_done = doc.get('completed') is True
        badge_cls = 'rx-badge' if is_done else 'rx-badge rx-badge-progress'
        status = '\u2713 مكتمل' if is_done else '\u25cf قيد الترجمة'

        html_parts.append('<article class="rx-card" data-title="' + title + '">')
        html_parts.append('    <div class="rx-card-top">')
        html_parts.append(f'        <span class="{badge_cls}">{status}</span>')
        html_parts.append(f'        <span class="rx-card-status">{author}</span>')
        html_parts.append('    </div>')
        html_parts.append(f'    <h3 class="rx-card-title"><a href="{path}">{title}</a></h3>')
        html_parts.append(f'    <p class="rx-card-desc rx-clamp-3">{desc}</p>')
        html_parts.append('    <div class="rx-card-foot">')
        html_parts.append(
            '        <button type="button" class="rx-preview-btn" data-rx-preview'
            f' data-rx-title="{title}" data-rx-author="{author}"'
            f' data-rx-desc="{desc_full}" data-rx-path="{path}">معاينة سريعة</button>'
        )
        html_parts.append('        ' + render_rx_card_meta(doc, path, title))
        html_parts.append(f'        <a href="{path}" class="rx-read-link">اقرأ المزيد \u2190</a>')
        html_parts.append('    </div>')
        html_parts.append('</article>')

    return '\n'.join(html_parts)


def generate_latest_html(index_data, limit=14):
    """'الأحدث على الموقع' list for the homepage (NEUES section, no dates).

    Sorted by source-file modification time (mtime recorded by convert.py),
    so re-edited documents resurface as latest. Falls back to numeric id
    order when mtime is absent (old index.json).
    """
    documents = index_data.get('documents', [])

    def id_num(doc):
        digits = ''.join(c for c in str(doc.get('id', '')) if c.isdigit())
        return int(digits) if digits else -1

    def sort_key(doc):
        try:
            mtime = float(doc.get('mtime') or 0)
        except (TypeError, ValueError):
            mtime = 0
        return (mtime, id_num(doc))

    latest = sorted(documents, key=sort_key, reverse=True)[:limit]
    html_parts = []
    for doc in latest:
        title = escape_html(doc.get('title', 'بدون عنوان'))
        author = escape_html(doc.get('author', ''))
        path = escape_html(doc.get('html_path', '#'))
        html_parts.append(
            f'<li><a href="{path}" class="rx-latest-link">{title}</a>'
            f'<span class="rx-latest-author">{author}</span></li>'
        )
    return '\n'.join(html_parts)


# ------------------------------------------------------------------
# Scripture indexing + Bible navigator (bibles.html)
# ------------------------------------------------------------------

def _load_bible_chapter_totals(base_dir):
    """{slug: chapter_count} from bible-data/*.json (Van Dyck canon)."""
    data_dir = base_dir / 'bible-data'
    totals = {}
    if not data_dir.exists():
        return totals
    for path in data_dir.glob('*.json'):
        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue
        slug = data.get('slug') or path.stem
        if data.get('chapters'):
            totals[slug] = int(data['chapters'])
    return totals


def prepare_scripture_data(base_dir, docs_dir, visible_index_data):
    """Extract Book/Chapter/Verse refs from metadata, persist the enriched
    public index, and build the Book -> Chapter -> Documents index."""
    categories = load_categories(base_dir)
    catalog = build_book_catalog(categories)
    for slug, n in _load_bible_chapter_totals(base_dir).items():
        if slug in catalog:
            catalog[slug]['chapters'] = n
    documents = visible_index_data.get('documents', [])

    stats = attach_refs(documents, catalog)
    scripture = build_scripture_index(documents, catalog)

    # Persist enriched index (refs included) for /api and data consumers
    index_path = docs_dir / 'documents' / 'index.json'
    try:
        with open(index_path, 'w', encoding='utf-8') as f:
            json.dump(visible_index_data, f, ensure_ascii=False, indent=2)
    except OSError as e:
        print(f'  [WARNING] Could not rewrite index.json: {e}')

    print(f"  [OK] {stats['docs_with_refs']} docs carry scripture refs "
          f"({stats['total_refs']} references)")
    print(f"  [OK] navigator: {scripture['stats']['books_with_docs']}/"
          f"{scripture['stats']['books_total']} books, "
          f"{scripture['stats']['chapters_indexed']} chapters, "
          f"{scripture['stats']['docs_indexed']} docs indexed")
    return categories, catalog, scripture


def _relative_prefix(html_path):
    """Relative prefix from a document page back to the site root."""
    parts = [p for p in (html_path or '').split('/') if p]
    return '../' * max(len(parts) - 1, 0)


def _related_list(documents, prefix, limit):
    items = []
    for other in documents[:limit]:
        title = escape_html(other.get('title', 'بدون عنوان'))
        author = escape_html(other.get('author', ''))
        path = escape_html(prefix + (other.get('html_path') or '#'))
        items.append(
            f'<li><a href="{path}">{title}'
            f'<span class="related-meta">{author}</span></a></li>'
        )
    return ''.join(items)


def build_related_sidebar(doc, documents, catalog, categories, limit=6):
    """Static sidebar: scripture chips + same-book + same-author commentaries."""
    prefix = _relative_prefix(doc.get('html_path', ''))
    my_id = doc.get('id', '')
    my_books = book_membership(doc, catalog)
    my_categories = [c for c in doc.get('categories') or [] if c != 'uncategorized']
    my_topics = [c for c in my_categories if c not in catalog]
    my_author = doc.get('author', '')

    def sort_key(other):
        share = 0
        if my_books and not (book_membership(other, catalog) & my_books):
            share = 1
        return (share, 0 if other.get('completed') else 1,
                other.get('title', ''))

    sections = []

    # 1) Scripture reference chips -> static chapter text pages (bible/<b>/<c>.html)
    if doc.get('refs'):
        chips = []
        for ref in doc['refs'][:8]:
            label = escape_html(ref_label(ref, catalog))
            anchor = escape_html(f"bible/{ref['b']}/{ref['c']}.html")
            chips.append(f'<a class="ref-chip" href="{prefix}{anchor}">{label}</a>')
        if chips:
            sections.append(
                '<section class="doc-aside-section"><h3>المرجعيات</h3>'
                '<div class="doc-aside-refs">' + ''.join(chips) + '</div></section>'
            )

    # 2) Same Bible book (or same topic when no book applies)
    book_candidates = []
    more_html = ''
    section_title = ''
    if my_books:
        primary = sorted(
            my_books,
            key=lambda s: (0 if catalog[s]['group'] == 'old_testament' else 1,
                           catalog[s]['order'])
        )[0]
        section_title = f"تعليقات على {catalog[primary]['name_ar']}"
        book_candidates = [
            other for other in documents
            if other.get('id') != my_id and primary in book_membership(other, catalog)
        ]
        book_candidates.sort(key=sort_key)
        more_label = escape_html(f"كل ترجمات {catalog[primary]['name_ar']}")
        more_html = (f'<a class="related-more" href="{prefix}bible/{primary}/"'
                     f'>{more_label} &larr;</a>')
    elif my_topics:
        primary_topic = my_topics[0]
        topic_name = primary_topic
        for group in (categories.get('topics') or {}).get('books', []):
            if group.get('slug') == primary_topic:
                topic_name = group.get('name_ar', primary_topic)
                break
        section_title = f'مواضيع مشابهة: {topic_name}'
        book_candidates = [
            other for other in documents
            if other.get('id') != my_id and primary_topic in (other.get('categories') or [])
        ]
        book_candidates.sort(key=sort_key)
        more_html = (f'<a class="related-more" href="{prefix}translations.html">'
                     f'كل الترجمات &larr;</a>')

    if book_candidates:
        sections.append(
            '<section class="doc-aside-section">'
            f'<h3>{escape_html(section_title)}</h3>'
            '<ul class="related-list">'
            + _related_list(book_candidates, prefix, limit)
            + '</ul>' + more_html + '</section>'
        )

    # 3) More from the same author
    author_candidates = [
        other for other in documents
        if other.get('id') != my_id and other.get('author') == my_author
    ]
    author_candidates.sort(key=sort_key)
    if author_candidates:
        sections.append(
            '<section class="doc-aside-section">'
            '<h3>من نفس المؤلف</h3>'
            '<ul class="related-list">'
            + _related_list(author_candidates, prefix, limit)
            + '</ul>'
            + (f'<a class="related-more" href="{prefix}authors/'
               f'{escape_html(doc.get("author_slug", ""))}/index.html">'
               f'كل أعمال المؤلف &larr;</a>')
            + '</section>'
        )

    if not sections:
        return ''
    return (
        '<details class="doc-aside" aria-label="تعليقات ذات صلة">'
        '<summary class="doc-aside-title">مواضيع ذات صلة</summary>'
        '<div class="doc-aside-inner">'
        + ''.join(sections) +
        '</div></details>'
    )


def inject_related_sidebars(docs_dir, documents, catalog, categories, page_paths=None):
    """Replace <!-- RELATED_SIDEBAR --> in every visible document page.

    *page_paths* scopes the pass (a build's touched pages); when None every
    visible document page is a candidate (full pass / --full).
    """
    ok = 0
    skipped = 0
    for doc in documents:
        html_path = doc.get('html_path', '')
        if not html_path.startswith('documents/'):
            continue
        if page_paths is not None and (docs_dir / html_path) not in page_paths:
            skipped += 1
            continue
        path = docs_dir / html_path
        if not path.exists():
            skipped += 1
            continue
        html = path.read_text(encoding='utf-8')
        marker = '<!-- RELATED_SIDEBAR -->'
        if marker not in html:
            skipped += 1
            continue
        widget = build_related_sidebar(doc, documents, catalog, categories)
        for _attempt in range(5):
            try:
                path.write_text(html.replace(marker, widget), encoding='utf-8')
                break
            except OSError:
                if _attempt == 4:
                    raise
                time.sleep(0.5)
        ok += 1
    print(f'  [OK] sidebars injected into {ok} document pages'
          + (f' ({skipped} skipped)' if skipped else ''))


def build_chapters_nav(doc):
    """Chapter index for multi-chapter articles (Word Next-Page breaks).

    Returns '' for single-chapter docs so no empty nav is rendered.
    """
    chapters = doc.get('chapters') or []
    if len(chapters) < 2:
        return ''
    items = []
    for ch in chapters:
        anchor = escape_html(ch.get('anchor', ''))
        title = escape_html(ch.get('title') or '')
        items.append(f'<li><a href="#{anchor}">{title}</a></li>')
    return (
        '<aside class="doc-toc" aria-label="فهرس الفصول">'
        '<details class="doc-toc-box" open>'
        '<summary class="doc-toc-title">فهرس الفصول'
        f'<span class="toc-count">{len(chapters)}</span></summary>'
        '<nav aria-label="فصول المقال"><ol class="toc-list">'
        + ''.join(items) +
        '</ol></nav>'
        '</details></aside>'
    )


def inject_chapters_nav(docs_dir, documents, page_paths=None):
    """Replace <!-- CHAPTERS_NAV --> in every visible document page."""
    ok = 0
    skipped = 0
    for doc in documents:
        html_path = doc.get('html_path', '')
        if not html_path.startswith('documents/'):
            continue
        if page_paths is not None and (docs_dir / html_path) not in page_paths:
            skipped += 1
            continue
        path = docs_dir / html_path
        if not path.exists():
            skipped += 1
            continue
        html = path.read_text(encoding='utf-8')
        marker = '<!-- CHAPTERS_NAV -->'
        if marker not in html:
            skipped += 1
            continue
        widget = build_chapters_nav(doc)
        html = html.replace(marker, widget)
        if widget:
            # Explicit grid class (no :has() dependency for side-by-side flow)
            html = html.replace('<div class="document-layout">',
                                '<div class="document-layout with-toc">', 1)
        for _attempt in range(5):
            try:
                path.write_text(html, encoding='utf-8')
                break
            except OSError:
                if _attempt == 4:
                    raise
                time.sleep(0.5)
        ok += 1
    print(f'  [OK] chapter indexes injected into {ok} document pages'
          + (f' ({skipped} skipped)' if skipped else ''))


def _testament_key(catalog, slug):
    info = catalog[slug]
    return (0 if info['group'] == 'old_testament' else 1, info['order'])


def _bible_book_card(slug, info, bucket, testament):
    docs = bucket['docs']
    chapters = len(bucket['chapters'])
    cls = 'bible-book has-docs' if docs else 'bible-book no-docs'
    name = escape_html(info['name_ar'])
    name_de = escape_html(info['name_de'])
    if docs:
        meta = f'{docs} مستند &middot; {chapters} فصل'
    else:
        meta = 'لا توجد ترجمات'
    data_name = escape_html(
        f"{info['name_ar']} {info['name_de']} {slug}".lower()
    )
    return (
        f'<a class="{cls}" href="bible/{slug}/" data-testament="{testament}" '
        f'data-name="{data_name}">'
        f'<span class="bb-name">{name}</span>'
        f'<span class="bb-name-de">{name_de}</span>'
        f'<span class="bb-meta">{meta}</span>'
        f'</a>'
    )


def _chapter_doc_row(entry, verses, prefix=''):
    title = escape_html(entry.get('title', 'بدون عنوان'))
    author = escape_html(entry.get('author', ''))
    raw_path = entry.get('html_path', '#')
    if raw_path and raw_path != '#' and not raw_path.startswith(('http://', 'https://', '/')):
        raw_path = f'{prefix}{raw_path}'
    path = escape_html(raw_path)
    badge = ('<span class="cd-status done" aria-label="مكتمل" title="مكتمل">&#10003;</span>'
             if entry.get('completed') else
             '<span class="cd-status prog" aria-label="قيد الترجمة" title="قيد الترجمة">&#9679;</span>')
    verses_html = ''
    if verses:
        joined = escape_html('، '.join(verses[:6]))
        verses_html = f'<span class="cd-verses">آيات {joined}</span>'
    return (
        '<li class="chapter-doc">'
        f'<a class="cd-title" href="{path}">{title} {badge}</a>'
        f'<span class="cd-author">{author}</span>'
        f'{verses_html}'
        '</li>'
    )

def _bible_book_panel(slug, info, bucket, testament):
    name = escape_html(info['name_ar'])
    name_de = escape_html(info['name_de'])
    docs = bucket['docs']
    chapters = bucket['chapters']
    loose = bucket['loose']
    meta = (f'{docs} مستند &middot; {len(chapters)} فصل' if docs
            else 'لا توجد ترجمات لهذا الكتاب بعد')
    parts = [
        f'<details class="book-panel" id="book-{slug}" data-testament="{testament}">',
        '<summary>'
        f'<a class="bp-name-link" href="bible/{slug}/"><span class="bp-name">{name}</span></a>'
        f'<span class="bp-name-de">{name_de}</span>'
        f'<span class="bp-meta">{meta}</span>'
        '</summary>',
        '<div class="bp-body">',
    ]


    if chapters:
        for ch in sorted(chapters):
            entries = chapters[ch]
            parts.append(
                f'<section class="chapter-block" id="book-{slug}-ch-{ch}">'
                f'<h3 class="chapter-title">الإصحاح {ch}'
                f'<span class="chapter-count">{len(entries)} تعليق</span>'
                f'<a class="ch-text-link" href="bible/{slug}/{ch}.html">'
                'نص الإصحاح</a></h3>'
                '<ul class="chapter-docs">'
            )
            for entry in entries:
                parts.append(_chapter_doc_row(entry, entry.get('chapters', {}).get(ch, [])))
            parts.append('</ul></section>')

    if loose:
        parts.append(
            '<section class="chapter-block loose">'
            '<h3 class="chapter-title">أعمال عامة ومقدمات'
            f'<span class="chapter-count">{len(loose)} تعليق</span></h3>'
            '<ul class="chapter-docs">'
        )
        for entry in loose:
            parts.append(_chapter_doc_row(entry, []))
        parts.append('</ul></section>')

    if not chapters and not loose:
        parts.append('<p class="bp-empty">لا توجد ترجمات لهذا الكتاب بعد.</p>')

    parts.append('</div></details>')
    return ''.join(parts)


def _bibles_stats_html(stats):
    stats_html = (
        f'<p class="bibles-stats">'
        f'<strong>{stats["books_with_docs"]}</strong> من '
        f'<strong>{stats["books_total"]}</strong> كتاباً عليها ترجمات'
        f' <span aria-hidden="true">&middot;</span> '
        f'<strong>{stats["chapters_indexed"]}</strong> فصلاً مفهرساً'
        f' <span aria-hidden="true">&middot;</span> '
        f'<strong>{stats["docs_indexed"]}</strong> مستنداً مرتبطاً بكتاب'
        f'</p>'
    )
    return stats_html


def generate_bibles_html(base_dir, docs_dir, catalog, categories, scripture):
    """Bible book & chapter navigator: templates/bibles.html -> docs/bibles.html"""
    template_path = base_dir / 'templates' / 'bibles.html'
    if not template_path.exists():
        print('  [WARNING] templates/bibles.html not found, skipping')
        return
    with open(template_path, 'r', encoding='utf-8') as f:
        html = f.read()

    books = scripture['books']
    ot_cards = []
    nt_cards = []
    ordered_slugs = sorted(catalog.keys(), key=lambda s: _testament_key(catalog, s))
    for slug in ordered_slugs:
        info = catalog[slug]
        bucket = books.get(slug) or {'chapters': {}, 'loose': [], 'docs': 0}
        testament = 'ot' if info['group'] == 'old_testament' else 'nt'
        card = _bible_book_card(slug, info, bucket, testament)
        (ot_cards if testament == 'ot' else nt_cards).append(card)

    stats_html = _bibles_stats_html(scripture['stats'])

    html = html.replace('<!-- BIBLES_OT_GRID -->', '\n'.join(ot_cards))
    html = html.replace('<!-- BIBLES_NT_GRID -->', '\n'.join(nt_cards))
    html = html.replace('<!-- BIBLES_STATS -->', stats_html)

    with open(docs_dir / 'bibles.html', 'w', encoding='utf-8') as f:
        f.write(html)
    print(f'  [OK] bibles.html generated ({len(ot_cards)} OT, {len(nt_cards)} NT books)')


def generate_bible_index_html(base_dir, docs_dir, catalog, scripture):
    # Detailed index: templates/bible-index.html -> docs/bible-index.html
    template_path = base_dir / 'templates' / 'bible-index.html'
    if not template_path.exists():
        print('  [WARNING] templates/bible-index.html not found, skipping')
        return
    with open(template_path, 'r', encoding='utf-8') as f:
        html = f.read()
    books = scripture['books']
    sections = []
    ordered_slugs = sorted(catalog.keys(), key=lambda s: _testament_key(catalog, s))
    for slug in ordered_slugs:
        info = catalog[slug]
        bucket = books.get(slug) or {'chapters': {}, 'loose': [], 'docs': 0}
        testament = 'ot' if info['group'] == 'old_testament' else 'nt'
        sections.append(_bible_book_panel(slug, info, bucket, testament))
    html = html.replace('<!-- BIBLES_BOOK_SECTIONS -->', '\n'.join(sections))
    html = html.replace('<!-- BIBLES_STATS -->', _bibles_stats_html(scripture['stats']))
    with open(docs_dir / 'bible-index.html', 'w', encoding='utf-8') as f:
        f.write(html)
    print(f'  [OK] bible-index.html generated ({len(sections)} book panels)')


def _bible_book_page_html(info, slug, bucket, total_chapters, prev_slug, next_slug, catalog):
    # Standalone per-book detail page: docs/bible/<slug>/index.html, prefix ../../
    prefix = '../../'
    name = escape_html(info['name_ar'])
    name_de = escape_html(info.get('name_de', ''))
    testament = ('العهد القديم'
                 if info['group'] == 'old_testament' else
                 'العهد الجديد')
    chapters = bucket['chapters']
    loose = bucket['loose']
    title = f'{name} - الكتاب المقدس'

    def entries_for(ch):
        e = chapters.get(ch)
        if e is None:
            e = chapters.get(str(ch), [])
        return e

    strip = ''.join(
        (
            f'<a href="#book-{slug}-ch-{ch}">{ch}</a>'
            if entries_for(ch) else
            f'<a class="is-empty" href="{ch}.html" title="نص الإصحاح">{ch}</a>'
        )
        for ch in range(1, total_chapters + 1)
    )
    head_html = (
        f'<div class="book-sticky-head">'
        f'<h1>{name}</h1>'
        f'<p class="ch-sub">{name_de} &middot; {testament} &middot; {total_chapters} إصحاح &middot; {bucket["docs"]} تعليقات</p>'
        f'<nav class="book-chapters-strip" aria-label="الإصحاحات">{strip}</nav>'
        f'</div>'
    )
    parts = []
    for ch in range(1, total_chapters + 1):
        entries = entries_for(ch)
        if not entries:
            continue
        rows = ''.join(
            _chapter_doc_row(e, (e.get('chapters') or {}).get(ch, []) or (e.get('chapters') or {}).get(str(ch), []), prefix)
            for e in entries
        )
        docs_html = f'<ul class="chapter-docs">{rows}</ul>'
        count = f'<span class="chapter-count">{len(entries)} تعليقات</span>'
        parts.append(
            f'<section class="chapter-block" id="book-{slug}-ch-{ch}">'
            f'<h3 class="chapter-title">الإصحاح {ch}'
            f'{count}'
            f'<a class="ch-text-link" href="{ch}.html">نص الإصحاح</a></h3>'
            f'{docs_html}</section>'
        )
    if loose:
        rows = ''.join(_chapter_doc_row(e, [], prefix) for e in loose)
        parts.append(
            '<section class="chapter-block loose">'
            '<h3 class="chapter-title">تعليقات عامة على السفر'
            f'<span class="chapter-count">{len(loose)} تعليقات</span></h3>'
            f'<ul class="chapter-docs">{rows}</ul></section>'
        )
    if prev_slug:
        prev_html = (f'<a href="../{prev_slug}/">{escape_html(catalog[prev_slug]["name_ar"])} &#8594;</a>')
    else:
        prev_html = '<span class="ch-nav-fill" aria-hidden="true"></span>'
    if next_slug:
        next_html = (f'<a href="../{next_slug}/">{escape_html(catalog[next_slug]["name_ar"])} &#8592;</a>')
    else:
        next_html = '<span class="ch-nav-fill" aria-hidden="true"></span>'

    body = '\n'.join(parts) if parts else '<p class="bp-empty">لا توجد تعليقات على هذا السفر بعد.</p>'
    return f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self' https://gateway.umami.is; object-src 'none'; base-uri 'self'; form-action 'self'">
    <title>{title}</title>
    <link rel="stylesheet" href="{prefix}css/fonts.css">
    <link rel="stylesheet" href="{prefix}css/style.css">
    <link rel="stylesheet" href="{prefix}css/bibles.css">
    <link rel="stylesheet" href="{prefix}css/chapter.css">
    <link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><text y='.9em' font-size='90'>📖</text></svg>">
    <script src="{prefix}js/theme-init.js"></script>
</head>
<body>
    <a class="skip-link" href="#main-content">تخطى إلى المحتوى الرئيسي</a>
    <header class="site-header">
        <div class="header-top">
            <div class="container">
                <a href="{prefix}index.html" class="logo">
                    <span class="cross">&#10013;</span>
                    <span class="logo-text">مكتبة التفاسير العربية للكتاب المقدس</span>
                </a>
                <div class="header-search">
                    <input type="text" id="searchInput" placeholder="ابحث..." autocomplete="off">
                    <span class="search-icon-btn">&#128269;</span>
                    <div class="search-results" id="searchResults"></div>
                </div>
                <div class="header-actions">
                    <button type="button" class="theme-toggle" id="themeToggle" aria-pressed="false" aria-label="تبديل المظهر">
                        <span class="theme-icon-moon" aria-hidden="true">&#9790;</span>
                        <span class="theme-icon-sun" aria-hidden="true">&#9728;</span>
                    </button>
                </div>
                <div class="nav-toggle" id="navToggle">
                    <span class="nav-toggle-open">&#9776;</span>
                    <span class="nav-toggle-close">&times;</span>
                </div>
            </div>
        </div>
        <nav class="nav-bar" id="navBar">
            <div class="container">
                <div class="nav-item">
                    <a href="{prefix}index.html" class="nav-link">الرئيسية</a>
                </div>
                <div class="nav-item">
                    <a href="{prefix}bibles.html" class="nav-link active" aria-current="page">الكتاب المقدس</a>
                </div>
                <!-- MEGA_BAR prefix="../../" -->
                <div class="nav-item">
                    <a href="{prefix}authors.html" class="nav-link">المؤلفون</a>
                </div>
            </div>
        </nav>
    </header>

    <main id="main-content" class="bibles-page book-page">
        <div class="container">
            <nav class="ch-crumbs" aria-label="مسار التنقل">
                <a href="{prefix}bibles.html">الكتاب المقدس</a>
                <span aria-hidden="true">/</span>
                <a href="{prefix}bible-index.html">الفهرس التفصيلي</a>
                <span aria-hidden="true">/</span>
                <span aria-current="page">{name}</span>
            </nav>
            {head_html}
            {body}
            <nav class="ch-nav" aria-label="التنقل بين الأسفار">
                {prev_html}
                <a href="{prefix}bible-index.html">الفهرس التفصيلي</a>
                {next_html}
            </nav>
        </div>
    </main>

    <footer class="site-footer">
        <div class="container footer-grid">
            <div class="footer-brand">
                <p>مكتبة التفاسير العربية للكتاب المقدس</p>
            </div>
            <div>
                <h3>روابط</h3>
                <button type="button" data-href="{prefix}index.html">الرئيسية</button>
                <button type="button" data-href="{prefix}bibles.html">الكتاب المقدس</button>
                <button type="button" data-href="{prefix}bible-index.html">الفهرس التفصيلي</button>
                <button type="button" data-href="{prefix}authors.html">المؤلفون</button>
            </div>
        </div>
        <div class="footer-bottom container">
            <span>2024 - 2026 مكتبة التفاسير العربية للكتاب المقدس</span>
        </div>
    </footer>

    <script defer src="{prefix}js/vendor/umami.js" data-website-id="4bf9e517-428f-466b-a83e-5873974e1e8f"></script>
    <script src="{prefix}js/dom.js"></script>
    <script src="{prefix}js/theme.js"></script>
    <script src="{prefix}js/ui.js"></script>
    <script src="{prefix}js/search.js"></script>
    <script src="{prefix}js/nav.js"></script>
    <script src="{prefix}js/bibles.js"></script>
</body>
</html>
"""


def generate_bible_book_pages(base_dir, docs_dir, catalog, scripture):
    # Per-book detail pages: docs/bible/<slug>/index.html, one per book
    totals = _load_bible_chapter_totals(base_dir)
    books = scripture['books']
    ordered = sorted(catalog.keys(), key=lambda s: _testament_key(catalog, s))
    count = 0
    for i, slug in enumerate(ordered):
        info = catalog[slug]
        bucket = books.get(slug) or {'chapters': {}, 'loose': [], 'docs': 0}
        total = info.get('chapters') or totals.get(slug) or 0
        if not total and bucket['chapters']:
            try:
                total = max(int(k) for k in bucket['chapters'])
            except (TypeError, ValueError):
                total = 0
        prev_slug = ordered[i - 1] if i > 0 else None
        next_slug = ordered[i + 1] if i + 1 < len(ordered) else None
        html = _bible_book_page_html(info, slug, bucket, total, prev_slug, next_slug, catalog)
        out_dir = docs_dir / 'bible' / slug
        out_dir.mkdir(parents=True, exist_ok=True)
        with open(out_dir / 'index.html', 'w', encoding='utf-8') as f:
            f.write(html)
        count += 1
    print(f'  [OK] {count} per-book Bible pages generated')


def _bible_chapter_page(name, slug, ch, total, verses, has_docs):
    """One static Van Dyck chapter page (site chrome, no client fetch)."""
    prefix = '../../'
    name_e = escape_html(name)
    title = (f'{name_e} {ch} - الكتاب المقدس (فان دايك) '
             '- ترجمات تعليقات الكتاب المقدس')

    verses_html = ''.join(
        f'<p class="ch-verse"><span class="ch-n">{i}</span> {escape_html(text)}</p>'
        for i, text in enumerate(verses, 1)
    )

    if ch > 1:
        prev_html = (f'<a href="{ch - 1}.html">'
                     '&#8594; الإصحاح السابق</a>')
    else:
        prev_html = '<span class="ch-nav-fill" aria-hidden="true"></span>'
    if ch < total:
        next_html = (f'<a href="{ch + 1}.html">'
                     'الإصحاح التالي &#8592;</a>')
    else:
        next_html = '<span class="ch-nav-fill" aria-hidden="true"></span>'

    comments_html = ''
    if has_docs:
        comments_html = (
            f'<p class="ch-comments"><a href="index.html'
            f'#book-{slug}-ch-{ch}">تعليقات ومرجعيات على هذا الإصحاح '
            '&larr;</a></p>'
        )

    return f'''<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self' https://gateway.umami.is; object-src 'none'; base-uri 'self'; form-action 'self'">
    <title>{title}</title>
    <link rel="stylesheet" href="{prefix}css/fonts.css">
    <link rel="stylesheet" href="{prefix}css/style.css">
    <link rel="stylesheet" href="{prefix}css/chapter.css">
    <link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><text y='.9em' font-size='90'>✝</text></svg>">
    <script src="{prefix}js/theme-init.js"></script>
</head>
<body>
    <a class="skip-link" href="#main-content">تخطي إلى المحتوى الرئيسي</a>
    <header class="site-header">
        <div class="header-top">
            <div class="container">
                <a href="{prefix}index.html" class="logo">
                    <span class="cross">&#10013;</span>
                    <span class="logo-text">ترجمات تعليقات الكتاب المقدس</span>
                </a>
                <div class="header-search">
                    <input type="text" id="searchInput" placeholder="ابحث..." autocomplete="off">
                    <span class="search-icon-btn">&#128269;</span>
                    <div class="search-results" id="searchResults"></div>
                </div>
                <div class="header-actions">
                    <button type="button" class="theme-toggle" id="themeToggle" aria-pressed="false" aria-label="تبديل المظهر">
                        <span class="theme-icon-moon" aria-hidden="true">&#9790;</span>
                        <span class="theme-icon-sun" aria-hidden="true">&#9728;</span>
                    </button>
                </div>
                <div class="nav-toggle" id="navToggle">
                    <span class="nav-toggle-open">&#9776;</span>
                    <span class="nav-toggle-close">&times;</span>
                </div>
            </div>
        </div>
        <nav class="nav-bar" id="navBar">
            <div class="container">
                <div class="nav-item">
                    <a href="{prefix}index.html" class="nav-link">الرئيسية</a>
                </div>
                <div class="nav-item">
                    <a href="{prefix}bibles.html" class="nav-link active" aria-current="page">الكتاب المقدس</a>
                </div>
                <!-- MEGA_BAR prefix="../../" -->
                <div class="nav-item">
                    <a href="{prefix}authors.html" class="nav-link">المؤلفون</a>
                </div>
            </div>
        </nav>
    </header>

    <main id="main-content" class="chapter-page">
        <div class="container">
            <nav class="ch-crumbs" aria-label="مسار التصفح">
                <a href="{prefix}bibles.html">الكتاب المقدس</a>
                <span aria-hidden="true">/</span>
                <a href="index.html">{name_e}</a>
                <span aria-hidden="true">/</span>
                <span aria-current="page">الإصحاح {ch}</span>
            </nav>
            <h1>{name_e} — الإصحاح {ch}</h1>
            <p class="ch-sub">نص الكتاب المقدس — ترجمة فان دايك</p>
            <article class="ch-text">
                {verses_html}
            </article>
            {comments_html}
            <nav class="ch-nav" aria-label="تنقل بين الإصحاحات">
                {prev_html}
                <a href="index.html">فهرس الكتاب</a>
                {next_html}
            </nav>
        </div>
    </main>

    <footer class="site-footer">
        <div class="container footer-grid">
            <div class="footer-brand">
                <p>تعليقات ومقالات الكتاب المقدس - للقراءة والدراسة والتنزيل مجاناً.</p>
            </div>
            <div>
                <h3>المحتوى</h3>
                <button type="button" data-href="{prefix}index.html">الرئيسية</button>
                <button type="button" data-href="{prefix}bibles.html">الكتاب المقدس</button>
                <button type="button" data-href="{prefix}translations.html">الترجمات</button>
                <button type="button" data-href="{prefix}authors.html">المؤلفون</button>
            </div>
            <div>
                <h3>الخدمات</h3>
                <button type="button" data-href="{prefix}index.html#latestSection">آخر التحديثات</button>
                <button type="button" data-href="{prefix}index.html#newsletterForm">النشرة البريدية</button>
            </div>
            <div>
                <h3>حول</h3>
                <button type="button">ملاحظات</button>
                <button type="button">الشروط</button>
                <button type="button">الخصوصية</button>
            </div>
        </div>
        <div class="footer-bottom container">
            <span>© 2024 - 2026 ترجمات تعليقات الكتاب المقدس</span>
            <span>العربية</span>
        </div>
    </footer>

    <script defer src="{prefix}js/vendor/umami.js" data-website-id="4bf9e517-428f-466b-a83e-5873974e1e8f"></script>
    <script src="{prefix}js/dom.js"></script>
    <script src="{prefix}js/theme.js"></script>
    <script src="{prefix}js/ui.js"></script>
    <script src="{prefix}js/search.js"></script>
    <script src="{prefix}js/nav.js"></script>
</body>
</html>
'''


def _cache_dir(base_dir):
    path = Path(base_dir) / '.build-cache'
    path.mkdir(parents=True, exist_ok=True)
    return path


# Bump when the tokenization or the cache layout changes: it silently
# invalidates the cached term lists and forces a clean rebuild.
SEARCH_CACHE_SCHEMA = 1


def _load_search_cache(base_dir):
    path = _cache_dir(base_dir) / 'search-cache.json'
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if data.get('schema') != SEARCH_CACHE_SCHEMA:
        return None
    if not isinstance(data.get('terms'), dict):
        return None
    data.setdefault('docs', [])
    return data


def _save_search_cache(base_dir, docs, terms):
    path = _cache_dir(base_dir) / 'search-cache.json'
    payload = {'schema': SEARCH_CACHE_SCHEMA, 'docs': docs, 'terms': terms}
    try:
        tmp = path.with_name(path.name + '.tmp')
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding='utf-8')
        tmp.replace(path)
    except OSError as exc:
        print(f'  [WARNING] could not write search cache: {exc}')


def _article_terms(page):
    """Unique normalized words of one article page, in first-seen order.

    Returns None when the page cannot be read or parsed.
    """
    from html.parser import HTMLParser

    class _ArticleText(HTMLParser):
        def __init__(self):
            super().__init__()
            self.in_article = False
            self.in_main = False
            self.skip_depth = 0
            self.article_parts = []
            self.main_parts = []

        def handle_starttag(self, tag, attrs):
            if tag == 'article':
                for k, v in attrs:
                    if k == 'class' and 'document-content' in v:
                        self.in_article = True
            elif tag == 'main':
                self.in_main = True
            elif tag in ('script', 'style', 'template'):
                self.skip_depth += 1

        def handle_endtag(self, tag):
            if tag == 'article' and self.in_article:
                self.in_article = False
            elif tag == 'main' and self.in_main:
                self.in_main = False
            elif tag in ('script', 'style', 'template') and self.skip_depth:
                self.skip_depth -= 1

        def handle_data(self, data):
            if self.skip_depth:
                return
            if self.in_article:
                self.article_parts.append(data)
            elif self.in_main:
                self.main_parts.append(data)

    try:
        html = page.read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError):
        return None
    parser = _ArticleText()
    try:
        parser.feed(html)
    except Exception:
        return None
    parts = parser.article_parts or parser.main_parts
    text = STRIP_RE.sub('', re.sub(r'\s+', ' ', ''.join(parts)))
    text = text.translate(ALEF_MAP)
    seen = []
    known = set()
    for m in WORD_RE.finditer(text):
        word = m.group(0)
        if word in known:
            continue
        known.add(word)
        seen.append(word)
    return seen


def generate_search_index(base_dir, docs_dir, visible_documents):
    """Full-text search index: docs/search-index.json {docs:[{id,title,author,html_path}], index:{token:[docIdx]}}.

    Arabic-aware tokenization (mirrored in js/search.js:ArSearch): strip
    diacritics/tatweel, normalize alef/hamza forms, words of 2+ letters.
    One posting entry per (token, doc) — no positions (snippets are extracted
    client-side by fetching the matched page).

    Incremental: the per-document term lists are cached in
    .build-cache/search-cache.json so a build only re-parses pages that
    actually changed. Parsing every article page was ~6.5 s of an 11 s build.
    """
    out = docs_dir / 'search-index.json'

    # Cheap fingerprint of each generated page: no reads, just stat().
    entries = []
    signature = []
    for doc in visible_documents:
        rel = doc.get('html_path') or ''
        if not rel:
            continue
        page = docs_dir / rel
        try:
            stat = page.stat()
        except OSError:
            continue
        row = [doc.get('id', ''), doc.get('title', ''), doc.get('author', ''),
               rel, stat.st_size, stat.st_mtime_ns]
        entries.append(row)
        signature.append(row)

    cached = _load_search_cache(base_dir)
    if cached and cached.get('docs') == signature and out.exists():
        print(f'  [OK] search-index.json unchanged ({len(entries)} docs, cached)')
        return

    docs_meta = [{'id': r[0], 'title': r[1], 'author': r[2], 'html_path': r[3]}
                 for r in entries]
    previous = cached or {'docs': [], 'terms': {}}
    previous_rows = {r[0]: r for r in previous.get('docs', []) if r}
    old_terms = previous.get('terms', {})

    changed = [r[0] for r in entries if previous_rows.get(r[0]) != r]
    index_of = {r[0]: i for i, r in enumerate(entries)}

    # Can we patch the published postings in place? Only when the document
    # list is identical, so every stored index still points at the same doc.
    patched = False
    postings = None
    if out.exists() and changed:
        try:
            current = json.loads(out.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            current = None
        if current and current.get('docs') == docs_meta \
                and isinstance(current.get('index'), dict) \
                and all(doc_id in old_terms for doc_id in changed):
            from bisect import insort
            postings = current['index']
            for doc_id in changed:
                idx = index_of[doc_id]
                for term in old_terms[doc_id].split():
                    bucket = postings.get(term)
                    if not bucket or idx not in bucket:
                        continue
                    bucket.remove(idx)
                    if not bucket:
                        del postings[term]
                terms = _article_terms(docs_dir / entries[idx][3])
                if terms is None:
                    postings = None
                    break
                for term in terms:
                    bucket = postings.get(term)
                    if bucket is None:
                        postings[term] = [idx]
                    elif idx not in bucket:
                        insort(bucket, idx)
            patched = postings is not None

    terms_out = {}
    if patched:
        for row in entries:
            doc_id = row[0]
            if doc_id in changed:
                terms_out[doc_id] = ' '.join(
                    _article_terms(docs_dir / row[3]) or [])
            else:
                terms_out[doc_id] = old_terms[doc_id]
        _write_if_changed(out, json.dumps(
            {'docs': docs_meta, 'index': postings}, ensure_ascii=False).encode('utf-8'))
        action = f'patched {len(changed)} doc(s)'
    else:
        postings = {}
        reparsed = 0
        for i, row in enumerate(entries):
            doc_id = row[0]
            terms = None
            if doc_id in old_terms and doc_id not in changed:
                terms = old_terms[doc_id].split()
            else:
                terms = _article_terms(docs_dir / row[3])
                reparsed += 1
                if terms is None:
                    terms = []
            terms_out[doc_id] = ' '.join(terms)
            for term in terms:
                bucket = postings.get(term)
                if bucket is None:
                    postings[term] = [i]
                else:
                    bucket.append(i)
        _write_if_changed(out, json.dumps(
            {'docs': docs_meta, 'index': postings}, ensure_ascii=False).encode('utf-8'))
        action = f'rebuilt, parsed {reparsed} page(s)'

    _save_search_cache(base_dir, signature, terms_out)

    size_kb = out.stat().st_size // 1024 if out.exists() else 0
    print(f'  [OK] search-index.json: {len(docs_meta)} docs, '
          f'{len(postings)} terms, {size_kb} KB ({action})')
    if os.environ.get('BUILD_GZIP_STATS'):
        try:
            import gzip as _gzip
            raw = out.read_bytes()
            print(f'  [OK] gzip size: {len(_gzip.compress(raw, 9)) // 1024} KB')
        except OSError:
            pass


def copy_search_page(base_dir, docs_dir, touched=None):
    """Static results shell: templates/search.html -> docs/search.html."""
    src = base_dir / 'templates' / 'search.html'
    dst = docs_dir / 'search.html'
    if not src.exists():
        print('  [WARNING] templates/search.html not found, skipping')
        return
    shutil.copy2(src, dst)
    if touched is not None:
        touched.add(dst)
    print('  [OK] search.html copied')



def _write_if_changed(path, text):
    """Write text to path, skipping identical files and retrying once.

    Bulk rewrites of 1000+ unchanged files churn cloud-sync clients
    into locking the next file mid-build (Errno 22); skipping
    identical content avoids both the churn and the crash.
    """
    try:
        if path.is_file():
            try:
                if path.read_text(encoding='utf-8') == text:
                    return False
            except (OSError, UnicodeDecodeError):
                pass
    except OSError:
        pass
    import time
    data = text.encode('utf-8') if isinstance(text, str) else text
    for attempt in (0, 1, 2):
        try:
            if path.is_file():
                try:
                    if path.read_bytes() == data:
                        return False
                except OSError:
                    pass
            path.write_bytes(data)
            return True
        except OSError:
            if attempt >= 2:
                raise
            time.sleep(1.0)
    return True


def generate_bible_chapter_pages(base_dir, docs_dir, scripture):
    """Static Van Dyck chapter pages: bible-data/*.json -> docs/bible/."""
    data_dir = base_dir / 'bible-data'
    if not data_dir.exists():
        print('  [WARNING] bible-data/ not found, skipping chapter pages')
        return
    books = scripture.get('books', {})
    written = 0
    for path in sorted(data_dir.glob('*.json')):
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        slug = data.get('slug') or path.stem
        name = data.get('name') or slug
        total = int(data.get('chapters') or 0)
        verses_map = data.get('verses') or {}
        book_docs = (books.get(slug) or {}).get('chapters') or {}
        out_dir = docs_dir / 'bible' / slug
        out_dir.mkdir(parents=True, exist_ok=True)
        for ch_str in sorted(verses_map, key=int):
            ch = int(ch_str)
            has_docs = (ch in book_docs) or (str(ch) in book_docs)
            html = _bible_chapter_page(
                name, slug, ch, total, verses_map[ch_str], has_docs
            )
            if _write_if_changed(out_dir / f'{ch}.html', html):
                written += 1
    print(f'  [OK] {written} chapter text pages generated under bible/')


def generate_category_html(categories, index_data):
    """Generate HTML for all categories"""
    html_parts = []
    
    for cat_key, cat_data in categories['categories'].items():
        cat_slug = cat_data['slug']
        cat_name = cat_data['name_ar']
        
        # Get document count for this category
        cat_info = index_data.get('categories', {}).get(cat_key, {})
        doc_count = cat_info.get('count', 0)
        
        html_parts.append(f'''
        <section class="category-section" id="{cat_slug}">
            <h2 class="category-title">{cat_name}</h2>
            <div class="books-grid">
        ''')
        
        for book in cat_data['books']:
            book_slug = book['slug']
            book_name = book['name_ar']
            book_de = book['name_de']
            
            # Count documents for this book
            book_docs = [d for d in index_data.get('documents', []) 
                        if d.get('book') == book_slug or d.get('category') == book_slug]
            book_count = len(book_docs)
            
            if book_count > 0:
                html_parts.append(f'''
                <a href="documents/{book_slug}/" class="book-card has-docs" data-book="{book_slug}">
                    <span class="book-name-ar">{book_name}</span>
                    <span class="book-name-de">{book_de}</span>
                    <span class="book-count">{book_count} مستند</span>
                </a>
                ''')
            else:
                html_parts.append(f'''
                <div class="book-card" data-book="{book_slug}">
                    <span class="book-name-ar">{book_name}</span>
                    <span class="book-name-de">{book_de}</span>
                    <span class="book-count empty">قريباً</span>
                </div>
                ''')
        
        html_parts.append('''
            </div>
        </section>
        ''')
    
    # Add "other documents" section for all docs not in old_testament/new_testament/topics
    known_cats = set(categories['categories'].keys())
    other_docs = [d for d in index_data.get('documents', []) 
                         if d.get('category') not in known_cats]
    if other_docs:
        # Group by author/folder
        authors = {}
        for doc in other_docs:
            cat = doc.get('category', 'أخرى')
            if cat not in authors:
                authors[cat] = []
            authors[cat].append(doc)
        
        html_parts.append('''
        <section class="category-section" id="other_docs">
            <h2 class="category-title">المؤلفون والمواضيع الأخرى</h2>
            <p style="text-align:center;margin-bottom:2rem;color:var(--text-secondary);">
                ''' + f'{len(other_docs)} مستند من {len(authors)} مؤلف' + '''
            </p>
            <div class="authors-grid">
        ''')
        
        for author_name in sorted(authors.keys()):
            docs = authors[author_name]
            slug = author_name.replace(' ', '-').replace('.', '').lower()[:50]
            slug = ''.join(c for c in slug if c.isalnum() or c == '-')
            html_parts.append(f'''
            <a href="authors/{slug}/index.html" class="author-card">
                <h3 class="author-name">{author_name}</h3>
                <span class="author-count">{len(docs)} مستند</span>
                <div class="author-docs">
            ''')
            for doc in docs[:5]:  # Show first 5
                html_parts.append(f'''
                <span class="doc-link">{doc.get('title', 'بدون عنوان')}</span>
                ''')
            if len(docs) > 5:
                html_parts.append(f'<span class="more-docs">و {len(docs) - 5} مستند آخر...</span>')
            html_parts.append('''
                </div>
            </a>
            ''')
        
        html_parts.append('''
            </div>
        </section>
        ''')
    
    return '\n'.join(html_parts)


def generate_minimal_index(output_path, index_data):
    """Generate a minimal index.html if template is missing"""
    total_count = index_data.get('total_count', 0)
    
    html = f'''<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    {csp_meta()}
    <title>ترجمات تعليقات الكتاب المقدس</title>
    {fonts_tag()}
    <link rel="stylesheet" href="css/style.css">
    {UMAMI_SNIPPET}
</head>
<body>
    <header>
        <h1>✝ ترجمات تعليقات الكتاب المقدس</h1>
        <p>ترجمات عربية لتعليقات الكتاب المقدس من bibelkommentare.de</p>
    </header>
    <main>
        <p>تم العثور على {total_count} مستند.</p>
        <div id="documents-list"></div>
    </main>
    <script src="js/dom.js"></script>
    <script src="js/app.js"></script>
</body>
</html>'''
    
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(html)


def generate_document_index_pages(base_dir, docs_dir, index_data):
    """Generate index pages for each category/book directory"""
    documents = index_data.get('documents', [])
    
    # Group by category
    categories = {}
    for doc in documents:
        cat = doc.get('category', 'uncategorized')
        if cat not in categories:
            categories[cat] = []
        categories[cat].append(doc)
    
    # Generate category index pages
    for cat, cat_docs in categories.items():
        cat_dir = docs_dir / 'documents' / cat
        cat_dir.mkdir(parents=True, exist_ok=True)
        
        # Group by book within category
        books = {}
        for doc in cat_docs:
            book = doc.get('book', 'uncategorized')
            if book not in books:
                books[book] = []
            books[book].append(doc)
        
        # Generate book index pages
        for book, book_docs in books.items():
            book_dir = cat_dir / book
            book_dir.mkdir(parents=True, exist_ok=True)
            
            index_html = f'''<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    {csp_meta()}
    <title>{escape_html(book)} - ترجمات تعليقات الكتاب المقدس</title>
    {fonts_tag('../../')}
    <link rel="stylesheet" href="../../css/style.css">
    {umami_tag('../../')}
</head>
<body>
    <a class="skip-link" href="#main-content">تخطي إلى المحتوى الرئيسي</a>
    <header class="site-header">
        <div class="container">
            <a href="../../index.html" class="logo">
                <span class="cross">✝</span>
                <span class="logo-text">ترجمات تعليقات الكتاب المقدس</span>
            </a>
        </div>
    </header>
    <main id="main-content" class="container">
        <h1>{book}</h1>
        <div class="documents-list">
'''
            for doc in book_docs:
                index_html += f'''
            <div class="document-item">
                <a href="{escape_html(doc['id'])}.html">{escape_html(doc['title'])}</a>
                <p>{escape_html((doc.get('ai_summary') or doc.get('description', ''))[:100])}...</p>
            </div>
'''
            
            index_html += '''
        </div>
        <div class="back-link">
            <a href="../../index.html">← العودة إلى الرئيسية</a>
        </div>
    </main>
</body>
</html>'''
            
            index_path = book_dir / 'index.html'
            with open(index_path, 'w', encoding='utf-8') as f:
                f.write(index_html)
    
    print(f'  [OK] Document index pages generated')


def generate_author_pages(docs_dir, index_data, catalog=None, categories=None):
    """Generate author profile pages with articles grouped by Bible book."""
    from collections import defaultdict
    if categories is None:
        categories = load_categories(Path(__file__).parent.parent)
    if catalog is None:
        catalog = build_book_catalog(categories)
    topic_names = {
        b['slug']: b.get('name_ar', b['slug'])
        for b in (categories.get('topics') or {}).get('books', [])
    }
    documents = index_data.get('documents', [])
    authors = index_data.get('authors', {})

    print(f'  [INFO] Generating pages for {len(authors)} authors')

    authors_dir = docs_dir / 'authors'
    authors_dir.mkdir(parents=True, exist_ok=True)

    def author_doc_item(doc):
        title = escape_html(doc.get('title', 'بدون عنوان'))
        desc = escape_html(cut_at_sentence(doc.get('ai_summary') or doc.get('description') or '', 150))
        html_path = escape_html(doc.get('html_path', '#'))
        download_path = escape_html(doc.get('download_path') or '')
        download_link = (f'<a href="../../{download_path}" class="doc-download" '
                         'download>تحميل</a>' if download_path else '')
        if doc.get('completed'):
            badge = '<span class="badge completed">✓ مكتمل</span>'
        else:
            badge = '<span class="badge in-progress">قيد الترجمة</span>'
        chips = ''
        refs = doc.get('refs') or []
        if refs:
            labels = [escape_html(ref_label(r, catalog)) for r in refs[:4]]
            more = (f'<span class="doc-ref-more">+{len(refs) - 4}</span>'
                    if len(refs) > 4 else '')
            chips = ('<span class="doc-ref-chips">'
                     + ''.join(f'<span class="doc-ref-chip">{l}</span>'
                               for l in labels)
                     + more + '</span>')
        return (
            '<div class="document-item">'
            f'<a href="../../{html_path}" class="doc-title">{title} {badge}</a>'
            f'<p class="doc-desc">{desc}</p>'
            f'{chips}'
            f'{download_link}'
            '</div>\n'
        )

    def bucket_section(key, docs_list, is_book):
        if is_book:
            sec_name = catalog[key]['name_ar']
            sec_link = (f'<a class="sec-link" href="../../bible/{key}/">'
                        f'الفهرس في الكتاب المقدس &larr;</a>')
        else:
            sec_name = topic_names.get(key, key)
            sec_link = ''
        rows = ''.join(author_doc_item(d)
                       for d in sorted(docs_list, key=lambda d: d.get('title', '')))
        return (
            '<div class="subfolder-section">'
            f'<h3 class="subfolder-title">{escape_html(sec_name)}'
            f'<span class="sec-count">{len(docs_list)}</span></h3>'
            f'{sec_link}{rows}</div>'
        )

    for author_name, author_info in authors.items():
        slug = author_info.get('slug', '')
        total = author_info.get('total', 0)
        completed = author_info.get('completed', 0)

        author_docs = [d for d in documents if d.get('author') == author_name]

        author_dir = authors_dir / slug
        author_dir.mkdir(parents=True, exist_ok=True)

        # Group documents by Bible book, then topics, then uncategorized
        book_buckets = defaultdict(list)
        topic_buckets = defaultdict(list)
        misc_docs = []
        for doc in author_docs:
            books = book_membership(doc, catalog)
            if books:
                primary = sorted(
                    books,
                    key=lambda s: (0 if catalog[s]['group'] == 'old_testament' else 1,
                                   catalog[s]['order'])
                )[0]
                book_buckets[primary].append(doc)
            else:
                topics = [c for c in (doc.get('categories') or [])
                          if c in topic_names]
                if topics:
                    topic_buckets[topics[0]].append(doc)
                else:
                    misc_docs.append(doc)

        docs_html = ''
        book_order = sorted(
            book_buckets.items(),
            key=lambda kv: (-len(kv[1]), catalog[kv[0]]['name_ar'])
        )
        for sec_slug, sec_docs in book_order:
            docs_html += bucket_section(sec_slug, sec_docs, True)
        topic_order = sorted(
            topic_buckets.items(),
            key=lambda kv: (-len(kv[1]), topic_names.get(kv[0], ''))
        )
        for sec_slug, sec_docs in topic_order:
            docs_html += bucket_section(sec_slug, sec_docs, False)
        if misc_docs:
            rows = ''.join(author_doc_item(d)
                           for d in sorted(misc_docs, key=lambda d: d.get('title', '')))
            docs_html += (
                '<div class="subfolder-section">'
                '<h3 class="subfolder-title">أعمال أخرى'
                f'<span class="sec-count">{len(misc_docs)}</span></h3>{rows}</div>'
            )

        # Profile-header chips: books this author writes on
        book_chips = ''
        if book_order:
            chips = []
            for sec_slug, sec_docs in book_order[:8]:
                chips.append(
                    f'<span class="author-book-chip">'
                    f'{escape_html(catalog[sec_slug]["name_ar"])}'
                    f'<em>{len(sec_docs)}</em></span>'
                )
            book_chips = ('<div class="author-book-chips" '
                          'aria-label="كتب المؤلف">' + ''.join(chips) + '</div>')

        if completed == total and total > 0:
            status_class = 'completed'
            status_text = f'\u2713 \u062c\u0645\u064a\u0639 \u0627\u0644\u0645\u0633\u062a\u0646\u062f\u0627\u062a \u0645\u0643\u062a\u0645\u0644\u0629 ({completed})'
        elif completed > 0:
            status_class = 'partial'
            status_text = f'{completed} \u0645\u0643\u062a\u0645\u0644 \u0645\u0646 {total}'
        else:
            status_class = 'in-progress'
            status_text = f'\u062c\u0645\u064a\u0639 \u0627\u0644\u0645\u0633\u062a\u0646\u062f\u0627\u062a \u0642\u064a\u062f \u0627\u0644\u062a\u0631\u062c\u0645\u0629 ({total})'

        page = []
        page.append('<!DOCTYPE html>')
        page.append('<html lang="ar" dir="rtl">')
        page.append('<head>')
        page.append('    <meta charset="UTF-8">')
        page.append('    <meta name="viewport" content="width=device-width, initial-scale=1.0">')
        page.append(f'    {csp_meta()}')
        page.append(f'    <title>{escape_html(author_name)} - ترجمات تعليقات الكتاب المقدس</title>')
        page.append(f'    {fonts_tag("../../")}')
        page.append('    <link rel="stylesheet" href="../../css/style.css">')
        page.append('    <link rel="stylesheet" href="../../css/fonts.css">')
        page.append('    <script src="../../js/theme-init.js"></script>')
        page.append('    <style>')
        page.append('        .subfolder-section { margin: 1.5rem 0; padding: 1rem; background: var(--bg-light); border-radius: var(--radius-md); }')
        page.append('        .subfolder-title { color: var(--color-primary); font-size: 1.1rem; margin-bottom: 0.75rem; padding-bottom: 0.5rem; border-bottom: 2px solid var(--color-secondary); }')
        page.append('        .sec-count { display: inline-block; margin-right: 0.5rem; padding: 0 0.55rem; background: var(--color-secondary); color: var(--text-light); border-radius: 999px; font-size: 0.8rem; font-weight: 600; vertical-align: middle; }')
        page.append('        .sec-link { display: inline-block; font-size: 0.85rem; color: var(--color-primary); text-decoration: underline; text-underline-offset: 3px; margin-bottom: 0.75rem; }')
        page.append('        .sec-link:focus-visible, .main-nav a:focus-visible, .doc-title:focus-visible, .doc-download:focus-visible { outline: 2px solid var(--color-primary); outline-offset: 2px; }')
        page.append('        .doc-ref-chips { display: flex; flex-wrap: wrap; gap: 0.35rem; margin: 0.4rem 0 0.6rem; }')
        page.append('        .doc-ref-chip { display: inline-block; padding: 0.1rem 0.5rem; background: var(--bg-light); border: 1px solid var(--border-light); border-radius: 999px; font-size: 0.78rem; color: var(--color-primary); }')
        page.append('        .doc-ref-more { font-size: 0.78rem; color: var(--text-muted); align-self: center; }')
        page.append('        .author-book-chips { display: flex; flex-wrap: wrap; gap: 0.5rem; margin: 0.75rem 0 0; }')
        page.append('        .author-book-chip { display: inline-flex; align-items: center; gap: 0.4rem; padding: 0.3rem 0.75rem; background: var(--bg-light); border: 1px solid var(--border-light); border-radius: 999px; font-size: 0.88rem; color: var(--text-secondary); }')
        page.append('        .author-book-chip em { font-style: normal; background: var(--color-secondary); color: var(--text-light); border-radius: 999px; padding: 0 0.45rem; font-size: 0.78rem; font-weight: 700; }')
        page.append('        .author-main-nav { margin-left: auto; }')
        page.append('    </style>')
        page.append(f'    {umami_tag("../../")}')
        page.append('</head>')
        page.append('<body>')
        page.append('    <a class="skip-link" href="#main-content">تخطي إلى المحتوى الرئيسي</a>')
        page.append('    <header class="site-header">')
        page.append('        <div class="header-top"><div class="container">')
        page.append('            <a href="../../index.html" class="logo">')
        page.append('                <span class="cross">✝</span>')
        page.append('                <span class="logo-text">ترجمات تعليقات الكتاب المقدس</span>')
        page.append('            </a>')
        page.append('            <nav class="main-nav author-main-nav">')
        page.append('                <a href="../../index.html">الرئيسية</a>')
        page.append('                <a href="../../bibles.html">الكتاب المقدس</a>')
        page.append('                <!-- MEGA_MAIN prefix="../../" -->')
        page.append('                <a href="../../authors.html">المؤلفون</a>')
        page.append('            </nav>')
        page.append('            <div class="header-actions">')
        page.append('                <button type="button" class="theme-toggle" id="themeToggle" aria-pressed="false" aria-label="تبديل المظهر">')
        page.append('                    <span class="theme-icon-moon" aria-hidden="true">&#9790;</span>')
        page.append('                    <span class="theme-icon-sun" aria-hidden="true">&#9728;</span>')
        page.append('                </button>')
        page.append('            </div>')
        page.append('        </div></div>')
        page.append('    </header>')
        page.append('    <main id="main-content" class="author-page">')
        page.append('        <div class="container">')
        page.append('            <div class="breadcrumb">')
        page.append('                <a href="../../index.html">\u0627\u0644\u0631\u0626\u064a\u0633\u064a\u0629</a>')
        page.append('                <span class="separator">&larr;</span>')
        page.append(f'                <span class="current">{escape_html(author_name)}</span>')
        page.append('            </div>')
        page.append(f'            <h1 class="author-title">{escape_html(author_name)}</h1>')
        page.append(f'            <p class="author-count">{total} \u0645\u0633\u062a\u0646\u062f</p>')
        page.append(f'            <p class="author-status {status_class}">{status_text}</p>')
        if book_chips:
            page.append(f'            {book_chips}')
        page.append('            <div class="documents-list">')
        page.append(docs_html)
        page.append('            </div>')
        page.append('            <div class="back-link">')
        page.append('                <a href="../../index.html">\u0627\u0644\u0639\u0648\u062f\u0629 \u0625\u0644\u0649 \u0627\u0644\u0631\u0626\u064a\u0633\u064a\u0629</a>')
        page.append('            </div>')
        page.append('        </div>')
        page.append('    </main>')
        page.append('    <footer class="site-footer">')
        page.append('        <div class="container">')
        page.append('            <p>\u062a\u0631\u062c\u0645\u0627\u062a \u062a\u0639\u0644\u064a\u0642\u0627\u062a \u0627\u0644\u0643\u062a\u0627\u0628 \u0627\u0644\u0645\u0642\u062f\u0633</p>')
        page.append('            <p class="footer-cross">\u271d</p>')
        page.append('        </div>')
        page.append('    </footer>')
        page.append('    <script src="../../js/dom.js"></script>')
        page.append('    <script src="../../js/theme.js"></script>')
        page.append('    <script src="../../js/ui.js"></script>')
        page.append('    <script src="../../js/nav.js"></script>')
        page.append('</body>')
        page.append('</html>')

        page_path = author_dir / 'index.html'
        with open(page_path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(page))

    current_slugs = {a.get('slug', '') for a in authors.values()}
    for child in authors_dir.iterdir():
        if child.is_dir() and child.name not in current_slugs:
            import shutil
            shutil.rmtree(child)
            print(f'  [OK] removed stale author dir authors/{child.name.encode("ascii", "replace").decode()}/')

    print(f'  [OK] Generated {len(authors)} author pages')

def generate_authors_page(docs_dir, index_data, catalog=None, categories=None):
    """Generate a separate authors.html page"""
    if categories is None:
        categories = load_categories(Path(__file__).parent.parent)
    if catalog is None:
        catalog = build_book_catalog(categories)
    authors = index_data.get('authors', {})
    documents = index_data.get('documents', [])

    # Per-author Bible book counts (drives the profile chips)
    author_book_counts = {}
    for doc in documents:
        counts = author_book_counts.setdefault(doc.get('author', ''), {})
        for book_slug in book_membership(doc, catalog):
            counts[book_slug] = counts.get(book_slug, 0) + 1
    
    html_parts = []
    html_parts.append('<!DOCTYPE html>')
    html_parts.append('<html lang="ar" dir="rtl">')
    html_parts.append('<head>')
    html_parts.append('    <meta charset="UTF-8">')
    html_parts.append('    <meta name="viewport" content="width=device-width, initial-scale=1.0">')
    html_parts.append(f'    {csp_meta()}')
    html_parts.append('    <title>المؤلفون - ترجمات تعليقات الكتاب المقدس</title>')
    html_parts.append(f'    {fonts_tag()}')
    html_parts.append('    <link rel="stylesheet" href="css/fonts.css">')
    html_parts.append('    <link rel="stylesheet" href="css/style.css">')
    html_parts.append('    <link rel="icon" href="data:image/svg+xml,<svg xmlns=\'http://www.w3.org/2000/svg\' viewBox=\'0 0 100 100\'><text y=\'.9em\' font-size=\'90\'>✝</text></svg>">')
    html_parts.append('    <script src="js/theme-init.js"></script>')
    html_parts.append(f'    {UMAMI_SNIPPET}')
    html_parts.append('</head>')
    html_parts.append('<body>')
    html_parts.append('    <a class="skip-link" href="#main-content">تخطي إلى المحتوى الرئيسي</a>')
    html_parts.append('    <header class="site-header">')
    html_parts.append('        <div class="header-top">')
    html_parts.append('            <div class="container">')
    html_parts.append('                <a href="index.html" class="logo">')
    html_parts.append('                    <span class="cross">&#10013;</span>')
    html_parts.append('                    <span class="logo-text">\u062a\u0631\u062c\u0645\u0627\u062a \u062a\u0639\u0644\u064a\u0642\u0627\u062a \u0627\u0644\u0643\u062a\u0627\u0628 \u0627\u0644\u0645\u0642\u062f\u0633</span>')
    html_parts.append('                </a>')
    html_parts.append('                <div class="header-search">')
    html_parts.append('                    <input type="text" id="searchInput" placeholder="\u0627\u0628\u062d\u062b..." autocomplete="off">')
    html_parts.append('                    <span class="search-icon-btn">&#128269;</span>')
    html_parts.append('                    <div class="search-results" id="searchResults"></div>')
    html_parts.append('                </div>')
    html_parts.append('                <div class="header-actions">')
    html_parts.append('                    <button type="button" class="theme-toggle" id="themeToggle" aria-pressed="false" aria-label="تبديل المظهر">')
    html_parts.append('                        <span class="theme-icon-moon" aria-hidden="true">&#9790;</span>')
    html_parts.append('                        <span class="theme-icon-sun" aria-hidden="true">&#9728;</span>')
    html_parts.append('                    </button>')
    html_parts.append('                </div>')
    html_parts.append('                <div class="nav-toggle" id="navToggle">')
    html_parts.append('                    <span class="nav-toggle-open">&#9776;</span>')
    html_parts.append('                    <span class="nav-toggle-close">&times;</span>')
    html_parts.append('                </div>')
    html_parts.append('            </div>')
    html_parts.append('        </div>')
    html_parts.append('        <nav class="nav-bar" id="navBar">')
    html_parts.append('            <div class="container">')
    html_parts.append('                <div class="nav-item">')
    html_parts.append('                    <a href="index.html" class="nav-link">\u0627\u0644\u0631\u0626\u064a\u0633\u064a\u0629</a>')
    html_parts.append('                </div>')
    html_parts.append('                <div class="nav-item">')
    html_parts.append('                    <a href="bibles.html" class="nav-link">الكتاب المقدس</a>')
    html_parts.append('                </div>')
    html_parts.append('                <!-- MEGA_BAR prefix="" -->')
    html_parts.append('                <div class="nav-item">')
    html_parts.append('                    <a href="authors.html" class="nav-link active">\u0627\u0644\u0645\u0624\u0644\u0641\u0648\u0646</a>')
    html_parts.append('                </div>')
    html_parts.append('            </div>')
    html_parts.append('        </nav>')
    html_parts.append('    </header>')
    html_parts.append('    <main id="main-content" class="author-page">')
    html_parts.append('        <div class="container">')
    html_parts.append('            <h1 class="author-title">\u0627\u0644\u0645\u0624\u0644\u0641\u0648\u0646</h1>')
    html_parts.append(f'            <p class="author-count">{len(authors)} \u0645\u0624\u0644\u0641</p>')
    html_parts.append('            <div class="filter-section">')
    html_parts.append('                <div class="filter-container">')
    html_parts.append('                    <button class="filter-btn active" data-filter="all">\u0627\u0644\u0643\u0644</button>')
    html_parts.append('                    <button class="filter-btn" data-filter="completed">\u2713 \u0645\u0643\u062a\u0645\u0644</button>')
    html_parts.append('                    <button class="filter-btn" data-filter="in-progress">\u0642\u064a\u062f \u0627\u0644\u062a\u0631\u062c\u0645\u0629</button>')
    html_parts.append('                </div>')
    html_parts.append('            </div>')
    html_parts.append('            <div class="authors-grid">')
    
    for author_name in sorted(authors.keys()):
        author_info = authors[author_name]
        slug = author_info['slug']
        total = author_info['total']
        completed = author_info['completed']
        
        if completed == total and total > 0:
            status_class = 'completed'
            status_text = f'\u2713 {completed} \u0645\u0643\u062a\u0645\u0644'
        elif completed > 0:
            status_class = 'partial'
            status_text = f'{completed}/{total} \u0645\u0643\u062a\u0645\u0644'
        else:
            status_class = 'in-progress'
            status_text = f'{total} \u0642\u064a\u062f \u0627\u0644\u062a\u0631\u062c\u0645\u0629'
        
        # Get first 3 doc titles for this author
        author_docs = [d for d in documents if d.get('author') == author_name][:3]
        docs_preview = ''
        if author_docs:
            docs_preview = '<div class="author-docs-preview">'
            for d in author_docs:
                doc_title = escape_html(d.get('title', 'بدون عنوان'))
                is_done = d.get('completed', False)
                icon = '&#10003;' if is_done else '&#9679;'
                cls = 'completed' if is_done else 'in-progress'
                docs_preview += f'<span class="doc-preview-title {cls}"><span class="doc-icon">{icon}</span> {doc_title}</span>'
            if total > 3:
                docs_preview += f'<span class="doc-preview-more">و {total - 3} مستندات أخرى...</span>'
            docs_preview += '</div>'
        
        html_parts.append(f'            <a href="authors/{escape_html(slug)}/index.html" class="author-card" data-status="{status_class}">')
        html_parts.append(f'                <h3 class="author-name">{escape_html(author_name)}</h3>')
        html_parts.append(f'                <span class="author-count">{total} مستند</span>')
        html_parts.append(f'                <span class="author-status {status_class}">{escape_html(status_text)}</span>')
        # Bible books this author writes on (top 4 by count)
        book_counts = author_book_counts.get(author_name) or {}
        if book_counts:
            top_books = sorted(
                book_counts.items(),
                key=lambda kv: (-kv[1], catalog[kv[0]]['name_ar'])
            )[:4]
            chips = ''.join(
                f'<span class="ab-chip">{escape_html(catalog[b]["name_ar"])}'
                f'<em>{n}</em></span>'
                for b, n in top_books
            )
            html_parts.append(f'                <span class="author-book-chips">{chips}</span>')
        html_parts.append(f'                {docs_preview}')
        html_parts.append('            </a>')
    
    html_parts.append('            </div>')
    html_parts.append('        </div>')
    html_parts.append('    </main>')
    html_parts.append('    <footer class="site-footer">')
    html_parts.append('        <div class="container footer-grid">')
    html_parts.append('            <div class="footer-brand">')
    html_parts.append('                <p>\u062a\u0631\u062c\u0645\u0627\u062a \u062a\u0639\u0644\u064a\u0642\u0627\u062a \u0627\u0644\u0643\u062a\u0627\u0628 \u0627\u0644\u0645\u0642\u062f\u0633</p>')
    html_parts.append('            </div>')
    html_parts.append('            <div>')
    html_parts.append('                <h3>المحتوى</h3>')
    html_parts.append('                <button type="button" data-href="index.html">الرئيسية</button>')
    html_parts.append('                <button type="button" data-href="translations.html">الترجمات</button>')
    html_parts.append('                <button type="button" data-href="authors.html">المؤلفون</button>')
    html_parts.append('                <button type="button" data-href="index.html#newsletterForm">النشرة البريدية</button>')
    html_parts.append('            </div>')
    html_parts.append('        </div>')
    html_parts.append('        <div class="footer-bottom container">')
    html_parts.append('            <span>© 2024 - 2026 ترجمات تعليقات الكتاب المقدس</span>')
    html_parts.append('        </div>')
    html_parts.append('    </footer>')
    html_parts.append('    <script src="js/data-visible.js"></script>')
    html_parts.append('    <script src="js/dom.js"></script>')
    html_parts.append('    <script src="js/theme.js"></script>')
    html_parts.append('    <script src="js/nav.js"></script>')
    html_parts.append('    <script src="js/ui.js"></script>')
    html_parts.append('    <script src="js/app.js"></script>')
    html_parts.append('    <script src="js/search.js"></script>')
    html_parts.append('</body>')
    html_parts.append('</html>')
    
    output_path = docs_dir / 'authors.html'
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(html_parts))
    
    print(f'  [OK] authors.html generated')


def copy_translations_page(base_dir, docs_dir, index_data=None, categories_data=None, touched=None):
    """Copy translations landing + category pages from templates to docs.

    The landing page ships server-rendered counts ({{DOCS_*}} / {{BOOKS_*}})
    so the three cards have no client-side render gap (no CLS).
    """
    pages = ('translations.html', 'translations-ot.html', 'translations-nt.html',
             'translations-subjects.html')
    copied = 0
    for name in pages:
        src = base_dir / 'templates' / name
        dst = docs_dir / name
        if src.exists():
            shutil.copy2(src, dst)
            copied += 1
            if touched is not None:
                touched.add(dst)
        else:
            print(f'  [WARNING] {name} not found in templates')
    landing = docs_dir / 'translations.html'
    if landing.exists() and categories_data is not None and index_data is not None:
        counts = compute_counts(index_data.get('documents', []), categories_data)
        text = landing.read_text(encoding='utf-8')
        for group_key, token in (('old_testament', 'OT'), ('new_testament', 'NT'),
                                 ('topics', 'TOPICS')):
            books = (categories_data.get(group_key) or {}).get('books', [])
            docs_n = sum(counts.get(b.get('slug'), 0) for b in books)
            text = text.replace('{{DOCS_' + token + '}}', str(docs_n))
            text = text.replace('{{BOOKS_' + token + '}}', str(len(books)))
        landing.write_text(text, encoding='utf-8')
        if touched is not None:
            touched.add(landing)
    for name in pages:
        if inject_data_script_tag(docs_dir / name):
            print(f'  [OK] data script tag added to {name}')
    print(f'  [OK] translations pages copied ({copied}/{len(pages)})')


def write_site_data(docs_dir, index_data):
    """Write external data file (CSP-safe replacement for inline <script> JSON)."""
    base_dir = Path(__file__).parent.parent
    cats_path = base_dir / 'categories.json'
    categories = {}
    if cats_path.exists():
        with open(cats_path, 'r', encoding='utf-8') as f:
            categories = json.load(f)

    docs_json = json.dumps(index_data.get('documents', []), ensure_ascii=False)
    cats_json = json.dumps(categories, ensure_ascii=False)
    # Escape JS line separators for maximum compatibility
    docs_json = docs_json.replace('\u2028', '\\u2028').replace('\u2029', '\\u2029')
    cats_json = cats_json.replace('\u2028', '\\u2028').replace('\u2029', '\\u2029')

    content = (
        '/* Generated by build.py - do not edit */\n'
        f'window.__DOCUMENTS_DATA__ = {docs_json};\n'
        f'window.__CATEGORIES_DATA__ = {cats_json};\n'
    )
    out = docs_dir / 'js' / 'data-visible.js'
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, 'w', encoding='utf-8') as f:
        f.write(content)
    print(f'  [OK] js/data-visible.js written ({len(content)} bytes)')
    return out


def inject_data_script_tag(html_path):
    """Ensure the page loads js/data-visible.js before other scripts."""
    if not html_path.exists():
        return False
    with open(html_path, 'r', encoding='utf-8') as f:
        content = f.read()
    if 'js/data-visible.js' in content:
        return False
    if '<script src="js/' not in content:
        return False
    content = content.replace(
        '<script src="js/',
        '<script src="js/data-visible.js"></script>\n    <script src="js/',
        1,
    )
    with open(html_path, 'w', encoding='utf-8') as f:
        f.write(content)
    return True


_ASSET_URL_RE = re.compile(r'((?:href|src)=")((?:\.\./)*(?:css|js)/[^"]*?\.(?:css|js))(")')


# Bump when the meaning of any manifest field changes: stale manifests are
# ignored, which only costs one full pass.
MANIFEST_SCHEMA = 1


def _manifest_path(base_dir):
    return _cache_dir(base_dir) / 'manifest.json'


def _load_manifest(base_dir):
    try:
        data = json.loads(_manifest_path(base_dir).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return data if data.get('schema') == MANIFEST_SCHEMA else {}


def _save_manifest(base_dir, data):
    payload = dict(data)
    payload['schema'] = MANIFEST_SCHEMA
    try:
        path = _manifest_path(base_dir)
        tmp = path.with_name(path.name + '.tmp')
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1),
                       encoding='utf-8')
        tmp.replace(path)
    except OSError as exc:
        print(f'  [WARNING] could not write build manifest: {exc}')


def _pages_touched(docs_dir, since):
    """HTML pages written since *since* (a previous build's finish time).

    Walking the tree is ~20 ms; reading the pages is the expensive part, so
    this is how an incremental build avoids re-reading ~2,100 unchanged files.
    Returns None when *since* is unknown, meaning "every page".
    """
    if not since:
        return None
    page_paths = []
    for path in docs_dir.rglob('*.html'):
        try:
            if path.stat().st_mtime >= since - 2:
                page_paths.append(path)
        except OSError:
            continue
    return page_paths


def _asset_stamp(docs_dir):
    """Content hash over published CSS/JS (stable while assets are unchanged).

    Build-generated data files are excluded: docs/js/data-visible.js changes on
    every content edit, and including it would restamp all ~2,100 pages and push
    a full-site diff for a one-article change.
    """
    import hashlib
    h = hashlib.sha256()
    for path in sorted(docs_dir.rglob('*')):
        if path.suffix not in ('.css', '.js') or not path.is_file():
            continue
        if path.name.startswith('data-'):
            continue
        h.update(path.name.encode())
        h.update(path.read_bytes())
    return h.hexdigest()[:8]



def inject_ruler_assets(docs_dir, page_paths=None):
    """Ensure every generated page loads the study ruler (css/ruler.css +
    js/ruler.js). Document pages get the tags from convert.py; this covers
    all other generated pages (home, authors, bible, translations...).
    Idempotent: skips pages that already reference ruler.js.

    *page_paths* limits the pass (a build's touched pages); when None the
    pass covers every generated page (full pass / --full).
    Writes only when the injected content actually differs.
    """
    files = 0
    candidates = page_paths if page_paths is not None else docs_dir.rglob('*.html')
    for path in candidates:
        try:
            rel_parts = path.relative_to(docs_dir).parts
        except ValueError:
            continue
        # Hand-authored studies keep their own design: no site ruler.
        if rel_parts and rel_parts[0] == 'studies':
            continue
        try:
            text = path.read_text(encoding='utf-8')
        except (OSError, UnicodeDecodeError):
            continue
        if 'ruler.js' in text:
            continue
        depth = max(len(rel_parts) - 1, 0)
        prefix = '../' * depth
        if '</head>' in text:
            text = text.replace(
                '</head>',
                f'    <link rel="stylesheet" href="{prefix}css/ruler.css">\n</head>',
                1)
        else:
            continue
        if '</body>' in text:
            text = text.replace(
                '</body>',
                f'    <script src="{prefix}js/ruler.js"></script>\n</body>',
                1)
        else:
            continue
        try:
            if path.read_text(encoding='utf-8') != text:
                path.write_text(text, encoding='utf-8')
                files += 1
        except OSError:
            continue
    print(f'  [OK] ruler assets injected into {files} pages')
    return files


def bust_asset_cache(docs_dir, page_paths=None, previous_stamp=None):
    """Append ?v=<hash> to local CSS/JS URLs in every generated page.

    Idempotent (skips URLs that already carry a query string), so reruns
    and stale-file sweeps never stack versions.

    A full pass is only needed when the stamp itself changed; otherwise pages
    written earlier already carry the current value, so *page_paths* (pages
    written by this build) is enough.
    """
    stamp = _asset_stamp(docs_dir)
    full_pass = previous_stamp != stamp
    if full_pass:
        candidates = docs_dir.rglob('*.html')
        label = 'full pass'
    elif page_paths is not None:
        candidates = page_paths
        label = f'{len(page_paths)} touched page(s)'
    else:
        candidates = docs_dir.rglob('*.html')
        label = 'full pass'
    files = 0
    for path in candidates:
        try:
            text = path.read_text(encoding='utf-8')
        except (OSError, UnicodeDecodeError):
            continue

        def _sub(match):
            url = match.group(2)
            if '?' in url:
                return match.group(0)
            return match.group(1) + url + '?v=' + stamp + match.group(3)

        new_text, n = _ASSET_URL_RE.subn(_sub, text)
        if n and new_text != text:
            try:
                path.write_text(new_text, encoding='utf-8')
                files += 1
            except OSError:
                continue
    print(f'  [OK] asset stamp ?v={stamp} applied to {files} page(s), {label}')
    return stamp


def main(force=False, input_dir=None, allow_empty=False, allow_prune=False):
    base_dir = Path(__file__).parent.parent
    manifest = {} if force else _load_manifest(base_dir)
    since = manifest.get('finished_at')
    previous_stamp = manifest.get('asset_stamp')

    print('[BUILD] Starting site build...\n')
    if force:
        print('[BUILD] --full: ignoring caches, doing a complete pass\n')
    elif since:
        print(f'[BUILD] Incremental since previous build '
              f'({datetime.fromtimestamp(since).strftime("%Y-%m-%d %H:%M:%S")})\n')
    
    # Setup directories
    print('[BUILD] Creating directories...')
    docs_dir = setup_directories(base_dir)
    
    # Run conversion. Do not catch: continuing after a failure would rebuild
    # the site from the previous index.json and report success on stale content.
    print('\n[BUILD] Converting Word documents...')
    convert_documents(force=force, input_dir=input_dir,
                      allow_empty=allow_empty, allow_prune=allow_prune)
    
    # Load index data
    index_path = docs_dir / 'documents' / 'index.json'
    if index_path.exists():
        with open(index_path, 'r', encoding='utf-8') as f:
            index_data = json.load(f)
    else:
        index_data = {'documents': [], 'categories': {}, 'total_count': 0}

    # Hand-authored pages (static-pages/) join the index so authors, Bible
    # indexes and search list them like generated documents.
    static_docs = load_static_pages(base_dir, docs_dir)
    if static_docs:
        index_data.setdefault('documents', []).extend(static_docs)
    
    # Create visible-only version for main site pages (excludes hidden docs)
    all_documents = index_data.get('documents', [])
    visible_documents = [d for d in all_documents if not d.get('hidden', False)]
    visible_index_data = dict(index_data)
    visible_index_data['documents'] = visible_documents
    visible_index_data['total_count'] = len(visible_documents)
    visible_index_data['completed_count'] = sum(1 for d in visible_documents if d.get('completed'))
    # Rebuild authors dict from visible docs only
    visible_authors = {}
    for doc in visible_documents:
        author = doc.get('author', '')
        if author not in visible_authors:
            visible_authors[author] = {
                'slug': doc.get('author_slug', ''),
                'total': 0,
                'completed': 0
            }
        visible_authors[author]['total'] += 1
        if doc.get('completed'):
            visible_authors[author]['completed'] += 1
    visible_index_data['authors'] = visible_authors
    hidden_count = len(all_documents) - len(visible_documents)
    if hidden_count > 0:
        print(f'[BUILD] {hidden_count} hidden documents excluded from main site')

    # Finalization scope (nav/stamp/ruler): None = full pass.
    # Computed after all generators, once the template copies are registered.
    finalize_paths = None

    # Scripture indexing: extract Book/Chapter/Verse refs from metadata and
    # build the Book -> Chapter -> Documents index (powers bibles.html)
    print('\n[BUILD] Indexing scripture references...')
    categories_data, book_catalog, scripture = prepare_scripture_data(
        base_dir, docs_dir, visible_index_data)

    # Related-commentaries sidebar on every visible document page (scoped
    # to this build's changed pages when running incrementally).
    print('\n[BUILD] Injecting related-commentaries sidebars...')
    inject_related_sidebars(docs_dir, visible_documents, book_catalog, categories_data,
                             finalize_paths)

    # Chapter index beside multi-chapter articles (Word Next-Page breaks)
    print('\n[BUILD] Injecting chapter indexes...')
    inject_chapters_nav(docs_dir, visible_documents, finalize_paths)

    # Copy static files
    print('\n[BUILD] Copying static files...')
    copy_static_files(base_dir, docs_dir)

    # Write external data file (visible docs only) for CSP-safe loading
    print('\n[BUILD] Writing site data file...')
    write_site_data(docs_dir, visible_index_data)
    
    # Generate index.html (uses visible docs only)
    print('\n[BUILD] Generating index.html...')
    generate_index_html(base_dir, docs_dir, visible_index_data)
    
    # Ensure index.html loads data file
    if inject_data_script_tag(docs_dir / 'index.html'):
        print(f'  [OK] data script tag added to index.html')

    # Bible book & chapter navigator (bibles.html)
    print('\n[BUILD] Generating bibles.html (book & chapter navigator)...')
    generate_bibles_html(base_dir, docs_dir, book_catalog, categories_data, scripture)

    print('\n[BUILD] Generating bible-index.html (detailed index)...')
    generate_bible_index_html(base_dir, docs_dir, book_catalog, scripture)

    print('\n[BUILD] Generating per-book Bible pages...')
    generate_bible_book_pages(base_dir, docs_dir, book_catalog, scripture)

    # Van Dyck Bible chapter text (public domain, scripts/build_bible_data.py)
    print('\n[BUILD] Generating Bible chapter text pages...')
    generate_bible_chapter_pages(base_dir, docs_dir, scripture)

    # Full-text search index (powers search.html content search)
    print('\n[BUILD] Generating full-text search index...')
    generate_search_index(base_dir, docs_dir, visible_documents)

    # Finalization scope (nav/stamp/ruler): None = full pass; computed
    # below from mtime-touched pages + copy-registered pages.

    # Search results page (static shell; results rendered client-side)
    print('\n[BUILD] Copying search page...')
    copy_search_page(base_dir, docs_dir, finalize_paths)
    
    # Generate document index pages
    print('\n[BUILD] Generating document index pages...')
    # generate_document_index_pages(base_dir, docs_dir, index_data)  # Not needed with flat structure
    
    # Generate author pages (visible docs only)
    print('\n[BUILD] Generating author pages...')
    generate_author_pages(docs_dir, visible_index_data, book_catalog, categories_data)
    
    # Generate separate authors page (visible docs only)
    print('\n[BUILD] Generating authors.html...')
    generate_authors_page(docs_dir, visible_index_data, book_catalog, categories_data)
    
    # Copy translations landing + category pages (with server-rendered counts)
    print('\n[BUILD] Copying translations pages...')
    copy_translations_page(base_dir, docs_dir, visible_index_data, categories_data,
                            finalize_paths)

    # Remove any previously-published admin files from docs/
    for stale in ('admin.html', 'admin-panel.html'):
        stale_path = docs_dir / stale
        if stale_path.exists():
            stale_path.unlink()
            print(f'  [OK] removed stale {stale} from docs/')
    for stale_js in ('admin-auth.js', 'admin-panel.js', 'admin-ui.js'):
        stale_path = docs_dir / 'js' / stale_js
        if stale_path.exists():
            stale_path.unlink()
            print(f'  [OK] removed stale js/{stale_js} from docs/')

    # Merge mtime-touched pages (from the generators above) with the template
    # copies registered by the copy steps, then persist for nav / ruler / stamp.
    if finalize_paths is not None:
        touched = _pages_touched(docs_dir, since) if since else []
        finalize_paths = list(dict.fromkeys(touched + finalize_paths))
        print(f'\n[BUILD] {len(finalize_paths)} page(s) in finalization scope')
    else:
        print(f'\n[BUILD] full pass (no incremental scope)')

    # Shared shell also covers cached articles from older generators.
    from site_chrome import apply_site_chrome
    chrome_paths = apply_site_chrome(base_dir, docs_dir)
    if finalize_paths is not None:
        finalize_paths = list(dict.fromkeys(finalize_paths + chrome_paths))

    # Replace MEGA_* nav markers with the full hover mega-menu (last write)
    print('\n[BUILD] Injecting mega navigation...')
    counts = compute_counts(visible_index_data.get('documents', []), categories_data)
    nav_sig = hashlib.sha256(json.dumps(
        [categories_data, counts], sort_keys=True, ensure_ascii=False
    ).encode('utf-8')).hexdigest()[:16]
    # Markers only need rewriting on pages written by this build, unless the
    # counts/categories themselves changed (then every page is stale).
    nav_paths = finalize_paths if manifest.get('nav_sig') == nav_sig else None
    for root in (docs_dir, base_dir / 'local-hidden'):
        scoped = nav_paths if root == docs_dir else None
        n_files, n_markers = inject_mega_nav_in_files(
            root, categories_data, counts, scoped)
        label = 'docs/' if root == docs_dir else 'local-hidden/'
        if n_markers:
            print(f'  [OK] {n_markers} markers in {n_files} files under {label}')
    print(f'  [OK] {len(counts)} book counts computed')

    # Cache-bust local CSS/JS (?v=<content-hash>) so browsers and Pages CDN
    # fetch fresh assets after every deploy; hash only changes when assets do.
    # Study ruler on every page (document pages already carry the tags
    # via convert.py; this covers home/authors/bible/translations pages).
    print('\n[BUILD] Injecting study ruler assets...')
    inject_ruler_assets(docs_dir, finalize_paths)

    print('\n[BUILD] Stamping asset URLs for cache busting...')
    stamp = bust_asset_cache(docs_dir, finalize_paths, previous_stamp)

    print('\n[BUILD] Site build completed successfully!')
    print(f'[BUILD] Site ready at: docs/')
    _save_manifest(base_dir, {
        'asset_stamp': stamp,
        'nav_sig': nav_sig,
        'finished_at': time.time(),
        'documents': len(visible_documents),
        'hidden_documents': len(all_documents) - len(visible_documents),
    })
    stamp_path = base_dir / '.last_build'
    try:
        stamp_path.write_text(datetime.now().isoformat(timespec='seconds'), encoding='utf-8')
        print(f'[BUILD] Stamped {stamp_path.name}')
    except Exception as e:
        print(f'[BUILD] Could not write .last_build: {e}')
    print('\nTo deploy:')
    print('  Firebase: firebase deploy --only hosting --project arabic-bible-documentary')
    print('  GitHub:   git add docs/ && git commit -m "Build site" && git push')
    print('  Live:     https://arabic-bible-documentary.web.app')


def _parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description='Build the static site in docs/.')
    parser.add_argument('--full', action='store_true',
                        help='ignore caches and do a complete pass')
    parser.add_argument('--input', metavar='DIR',
                        help='folder containing the .docx corpus')
    parser.add_argument('--allow-empty', action='store_true',
                        help='allow an input with no .docx files')
    parser.add_argument('--allow-prune', action='store_true',
                        help='allow a large drop in document count')
    return parser.parse_args(argv)


if __name__ == '__main__':
    args = _parse_args()
    main(force=args.full, input_dir=args.input,
         allow_empty=args.allow_empty, allow_prune=args.allow_prune)
