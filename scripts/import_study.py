#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Import a hand-designed HTML study into static-pages/ (one command).

The raw export (the kind the design tool produces) is turned into a site page:

  1. inline base64 fonts / images / audio -> static-pages/assets/...  (shared files)
  2. Cloudflare beacon / challenge scripts -> removed
  3. <meta viewport>, data-URI favicon, <article class="document-content"> -> added
     (the article wrapper is what full-text search reads)
  4. the fixed back-link chips (.study-back) -> added from --author/--book
  5. the known mobile layout fixes for the booklet family (cover centring at
     short viewports, chip clearance at <=620px) -> applied
  6. an entry in static-pages/static_pages.json -> added or updated

Usage:
    python scripts/import_study.py FILE.html --author "محرر الموقع" \
        --book luqa --chapter 12 --category luqa \
        --description "..."

Run it from anywhere; paths are resolved against the repo root. The script
prints what it changed and then runs scripts/build.py (skip with --no-build).
Deploy with the usual `python scripts/watch.py --push` or the admin panel.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / 'static-pages'
ASSETS_DIR = STATIC_DIR / 'assets'
MANIFEST = STATIC_DIR / 'static_pages.json'

FAVICON = ("<link rel=\"icon\" href=\"data:image/svg+xml,<svg "
           "xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'>"
           "<text y='.9em' font-size='90'>✝</text></svg>\">")

VIEWPORT = '<meta name="viewport" content="width=device-width, initial-scale=1">'

STUDY_BACK_CSS = """<style>
.study-back{position:fixed;top:calc(14px + env(safe-area-inset-top));inset-inline-start:14px;z-index:9999;display:flex;flex-wrap:wrap;justify-content:flex-end;gap:6px;max-width:calc(100vw - 28px)}
.study-back a{display:inline-flex;align-items:center;gap:6px;min-height:38px;padding:0 14px;border-radius:999px;background:rgba(8,21,28,.9);color:#f7efe0 !important;border:1px solid rgba(211,162,84,.55);font-family:'TajB','Tajawal',system-ui,sans-serif;font-size:13px;line-height:1;text-decoration:none !important;white-space:nowrap;box-shadow:0 4px 14px rgba(0,0,0,.28);-webkit-backdrop-filter:blur(6px);backdrop-filter:blur(6px);transition:background .2s ease,border-color .2s ease,transform .2s ease}
.study-back a:hover,.study-back a:focus-visible{background:#0f2a36;border-color:#d3a254;transform:translateY(-1px)}
.study-back a:focus-visible{outline:2px solid #f2d69f;outline-offset:2px}
@media print{.study-back{display:none}}
</style>
</head>"""

# data:<kind>/<subtype>;base64,<payload>   (inside url(...) or as a bare href)
DATA_URI = re.compile(
    r'data:(?P<kind>font|image|audio)/(?P<sub>[a-zA-Z0-9.+-]+);base64,'
    r'(?P<data>[A-Za-z0-9+/=\s]+?)(?=[\'")\s]|$)'
)

KIND_DIR = {'font': 'fonts', 'image': 'img', 'audio': 'audio'}
KIND_EXT = {
    'font': {'ttf': 'ttf', 'otf': 'otf', 'woff': 'woff', 'woff2': 'woff2'},
    'image': {'jpeg': 'jpg', 'jpg': 'jpg', 'png': 'png', 'gif': 'gif',
              'webp': 'webp', 'svg+xml': 'svg', 'avif': 'avif'},
    'audio': {'mpeg': 'mp3', 'mp3': 'mp3', 'mp4': 'm4a', 'ogg': 'ogg',
              'wav': 'wav', 'webm': 'webm'},
}


def slugify(text: str) -> str:
    """Same rule as scripts/build.py (used for author folders)."""
    text = text.lower().strip()
    text = re.sub(r'[^\w\s-]', '', text)
    text = re.sub(r'[-\s]+', '-', text)
    return text[:50]


def asset_index() -> dict[str, str]:
    """sha256 -> path relative to static-pages/ (for every asset already there)."""
    index = {}
    if not ASSETS_DIR.exists():
        return index
    for f in ASSETS_DIR.rglob('*'):
        if f.is_file():
            index.setdefault(hashlib.sha256(f.read_bytes()).hexdigest(),
                             f.relative_to(STATIC_DIR).as_posix())
    return index


def externalize_data_uris(html: str, report: list[str]) -> str:
    """Write every inline base64 blob to static-pages/assets and repoint the URL."""
    known = asset_index()

    def repl(m: re.Match) -> str:
        kind, sub = m.group('kind'), m.group('sub').lower()
        try:
            raw = base64.b64decode(re.sub(r'\s+', '', m.group('data')), validate=True)
        except Exception:
            return m.group(0)                      # not really base64: leave as is
        digest = hashlib.sha256(raw).hexdigest()
        if digest in known:
            rel = known[digest]
        else:
            ext = KIND_EXT[kind].get(sub, sub.replace('+xml', ''))
            out_dir = ASSETS_DIR / KIND_DIR[kind]
            out_dir.mkdir(parents=True, exist_ok=True)
            name = f'{kind}-{digest[:10]}.{ext}'
            path = out_dir / name
            path.write_bytes(raw)
            rel = path.relative_to(STATIC_DIR).as_posix()
            report.append(f'  + {rel}  ({len(raw):,} bytes)')
        return rel

    return DATA_URI.sub(repl, html)


def strip_cloudflare(html: str) -> str:
    """Remove the Cloudflare beacon / challenge <script> blocks only.

    Works per script block (not per line) so that markup sharing the line -
    e.g. the closing </body></html> - survives.
    """
    block = re.compile(r'<script\b[^>]*>.*?</script>', re.S | re.I)
    removed = []

    def drop(m: re.Match) -> str:
        chunk = m.group(0)
        if 'cloudflareinsights' in chunk or '__CF$cv$params' in chunk:
            removed.append(len(chunk))
            return ''
        return chunk

    html = block.sub(drop, html)
    if removed:
        print(f'  - removed {len(removed)} Cloudflare script block(s)')
    if 'cloudflareinsights' in html or '__CF$cv$params' in html:
        raise SystemExit('import: Cloudflare script could not be removed cleanly')
    return html


def ensure_head_bits(html: str) -> str:
    if 'name="viewport"' not in html and "name='viewport'" not in html:
        m = re.search(r'<meta charset[^>]*>', html)
        anchor = m.group(0) if m else '<head>'
        html = html.replace(anchor, anchor + '\n' + VIEWPORT, 1)
        print('  + added viewport meta')
    if 'rel="icon"' not in html and "rel='icon'" not in html:
        # after the viewport meta, or after <head>
        m = re.search(r'<meta name="viewport"[^>]*>', html)
        anchor = m.group(0) if m else '<head>'
        html = html.replace(anchor, anchor + '\n' + FAVICON, 1)
        print('  + added favicon')
    return html


def ensure_article(html: str) -> str:
    if 'class="document-content"' in html:
        return html
    m = re.search(r'<body[^>]*>', html, re.I)
    if not m:
        raise SystemExit('import: no <body> found')
    html = html[:m.end()] + '\n<article class="document-content">' + html[m.end():]
    i = html.lower().rfind('</body>')
    if i < 0:
        raise SystemExit('import: no </body> found')
    html = html[:i] + '</article>\n' + html[i:]
    print('  + wrapped the page in <article class="document-content">')
    return html


def ensure_study_back(html: str, author: str, book: str | None, chapter: int | None) -> str:
    if 'class="study-back"' in html:
        return html
    if '</head>' not in html:
        raise SystemExit('import: no </head> found')
    html = html.replace('</head>', STUDY_BACK_CSS, 1)

    links = [f'<a href="../authors/{slugify(author)}/index.html">&#8592; العودة إلى المؤلف</a>']
    if book and chapter:
        links.append(f'<a href="../bible/{book}/#book-{book}-ch-{chapter}">'
                     f'{BOOK_NAMES.get(book, book)} {chapter}</a>')
    nav = ('<nav class="study-back" aria-label="روابط الموقع">\n'
           + '\n'.join(links) + '\n</nav>\n</body>')
    i = html.lower().rfind('</body>')
    html = html[:i] + nav + html[i + len('</body>'):]
    print('  + added the back-link chips')
    return html


BOOK_NAMES = {
    'mazamir': 'مزمور', 'luqa': 'لوقا', 'matta': 'متى', 'marqus': 'مرقس',
    'yuanna': 'يوحنا', 'takwin': 'التكوين', 'kharuj': 'الخروج',
}


def apply_booklet_fixes(html: str) -> str:
    """Cover centring + chip clearance for the flipping-booklet layout."""
    before = html
    html = html.replace(
        '.page.cover .inner{display:flex;flex-direction:column;justify-content:center;}',
        '/* center the cover when it fits; top-align it when it must scroll (phones) */\n'
        '.page.cover .inner{display:flex;flex-direction:column;}\n'
        '.page.cover .inner>:first-child{margin-top:auto;}\n'
        '.page.cover .inner>:last-child{margin-bottom:auto;}')
    html = html.replace('#book{padding:8px 8px 86px;}',
                        '#book{padding:52px 8px 86px;}')
    if html != before:
        print('  + applied the booklet mobile fixes (cover centring, chip clearance)')
    return html


def load_manifest() -> dict:
    return json.loads(MANIFEST.read_text(encoding='utf-8'))


def save_manifest(data: dict) -> None:
    text = json.dumps(data, ensure_ascii=False, indent=2)

    # keep short string arrays on one line, like the hand-written file
    def inline(m: re.Match) -> str:
        items = re.findall(r'"([^"]*)"', m.group(2))
        return '"' + m.group('key') + '": [' + ', '.join(f'"{i}"' for i in items) + ']'

    text = re.sub(r'"(?P<key>categories)": \[(.*?)\]', inline, text, flags=re.S)
    MANIFEST.write_text(text + '\n', encoding='utf-8')


def register(entry_id: str, fields: dict) -> str:
    data = load_manifest()
    pages = data['pages']
    order = ['id', 'title', 'description', 'author', 'categories', 'completed',
             'source', 'origin', 'html_path']
    for page in pages:
        if page.get('id') == entry_id or page.get('source') == fields['source']:
            page.update(fields)
            pages[pages.index(page)] = {k: page[k] for k in order if k in page}
            save_manifest(data)
            return f'updated {entry_id}'
    entry = dict({'id': entry_id}, **fields)
    pages.append({k: entry[k] for k in order if k in entry})
    save_manifest(data)
    return f'added {entry_id}'


def text_title(html: str) -> str:
    m = re.search(r'<title>(.*?)</title>', html, re.S | re.I)
    return re.sub(r'\s+', ' ', m.group(1)).strip() if m else 'بدون عنوان'


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('file', help='raw HTML export')
    ap.add_argument('--author', required=True, help='author name shown on the site')
    ap.add_argument('--book', help='Bible book slug from categories.json (e.g. luqa)')
    ap.add_argument('--chapter', type=int, help='chapter number for the back-link chip')
    ap.add_argument('--category', action='append', default=[],
                    help='category slug, repeatable (defaults to --book)')
    ap.add_argument('--slug', help='output file name without .html '
                                   '(default: luke-11-devotional style from --file)')
    ap.add_argument('--title', help='override <title>')
    ap.add_argument('--description', help='card / search description')
    ap.add_argument('--origin', help='corpus-relative source path (set by the '
                                     'admin panel so re-publishing updates the '
                                     'same entry)')
    ap.add_argument('--no-build', action='store_true', help='skip scripts/build.py')
    args = ap.parse_args()

    src = Path(args.file).expanduser()
    if not src.is_file():
        raise SystemExit(f'import: file not found: {src}')

    slug = args.slug or re.sub(r'[^a-z0-9]+', '-', src.stem.lower()).strip('-')
    out = STATIC_DIR / f'{slug}.html'
    print(f'[IMPORT] {src.name}  ->  static-pages/{slug}.html')

    html = src.read_text(encoding='utf-8')
    print(f'[IMPORT] {len(html):,} chars in')

    report: list[str] = []
    html = externalize_data_uris(html, report)
    if report:
        print('  + externalized assets:')
        print('\n'.join(report))
    html = strip_cloudflare(html)
    html = ensure_head_bits(html)
    html = ensure_article(html)
    html = ensure_study_back(html, args.author, args.book, args.chapter)
    html = apply_booklet_fixes(html)
    out.write_text(html, encoding='utf-8')
    print(f'[IMPORT] wrote static-pages/{out.name}  ({len(html):,} chars, '
          f'{len(html.splitlines())} lines)')

    title = args.title or text_title(html)
    # Omitted --category/--book keeps the existing value on update (same rule as
    # --description); a new page simply has no categories.
    categories = args.category or ([args.book] if args.book else None)
    fields = {
        'title': title,
        'author': args.author,
        'completed': True,
        'source': out.name,
        'html_path': f'studies/{out.name}',
    }
    if categories is not None:
        fields['categories'] = categories
    if args.description:
        fields['description'] = args.description
    if args.origin:
        fields['origin'] = args.origin.replace('\\', '/')
    entry_id = 'study_' + re.sub(r'[^0-9A-Za-z]+', '_', slug).strip('_')
    print(f'[IMPORT] {register(entry_id, fields)} in static_pages.json')

    if args.no_build:
        print('[IMPORT] build skipped (--no-build)')
        return 0
    print('\n[IMPORT] Running scripts/build.py ...')
    result = subprocess.run([sys.executable, str(BASE_DIR / 'scripts' / 'build.py')],
                            cwd=str(BASE_DIR))
    return result.returncode


if __name__ == '__main__':
    sys.exit(main())
