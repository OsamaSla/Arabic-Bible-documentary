#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Publish a hand-designed HTML page that sits in an author folder.

Hand-written pages have exactly one publishing route: scripts/import_study.py
(strips Cloudflare scripts, externalises inline base64 assets, adds the
`article.document-content` wrapper and the back-link chips, registers the page
in static-pages/static_pages.json). This module is the thin layer that lets
the local admin panel do that from a file the user dropped in

    <corpus>/<Author>/[تم]/<page>.html

so nobody has to type the import command by hand. Nothing is written to
docs/ from here; build.py owns that.

CLI:
    python scripts/publish_html.py --list
    python scripts/publish_html.py --publish "John Nelson Darby/تم/page.html" \
        --description "..." [--title "..."] [--slug page] [--no-build]
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SCRIPT_DIR = BASE_DIR / 'scripts'
STATIC_DIR = BASE_DIR / 'static-pages'
MANIFEST = STATIC_DIR / 'static_pages.json'
HTML_EXTENSIONS = ('.html', '.htm')
HIDDEN_FOLDERS = {'hidden', 'مخفي'}
DONE_FOLDERS = {'تم'}
HEAD_BYTES = 400_000
DESCRIPTION_LIMIT = 200


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def slugify_name(stem):
    """ASCII slug like import_study's default, with a stable fallback.

    An Arabic-only filename would strip down to '' (and collide), so those get
    a short hash instead of an empty or Arabic-only filename.
    """
    slug = re.sub(r'[^a-z0-9]+', '-', (stem or '').lower()).strip('-')
    if slug:
        return slug[:60]
    import hashlib
    return 'page-' + hashlib.sha1((stem or '').encode('utf-8')).hexdigest()[:10]


def read_text(path, limit=HEAD_BYTES):
    """Read a source file as text, tolerating UTF-8 / Windows Arabic exports."""
    raw = Path(path).read_bytes()[:limit]
    for enc in ('utf-8-sig', 'utf-8', 'cp1256', 'cp1252'):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode('utf-8', errors='replace')


def _plain(fragment):
    text = re.sub(r'<[^>]+>', ' ', fragment or '')
    import html as _html
    return re.sub(r'\s+', ' ', _html.unescape(text)).strip()


def page_meta(text, fallback_title=''):
    """Title and short description, without a parser dependency."""
    title = ''
    for pattern in (r'<title[^>]*>(.*?)</title>', r'<h1[^>]*>(.*?)</h1>'):
        m = re.search(pattern, text or '', re.S | re.I)
        if m:
            title = _plain(m.group(1))
            if title:
                break
    title = title or fallback_title

    description = ''
    m = re.search(
        r'<meta[^>]+(?:name|property)\s*=\s*["\'](?:description|og:description)["\']'
        r'[^>]*content\s*=\s*["\']([^"\']*)["\']', text or '', re.I)
    if m:
        import html as _html
        description = _html.unescape(m.group(1)).strip()
    if not description:
        body = re.sub(r'<(script|style|template)\b.*?</\1>', ' ', text or '',
                      flags=re.S | re.I)
        m = re.search(r'<p[^>]*>(.*?)</p>', body, re.S | re.I)
        if m:
            description = _plain(m.group(1))
    return title, description[:DESCRIPTION_LIMIT].strip()


def load_manifest():
    try:
        data = json.loads(MANIFEST.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {'pages': []}
    if not isinstance(data, dict):
        return {'pages': []}
    data.setdefault('pages', [])
    return data


def _published_maps():
    """(by source filename) and (by corpus origin) manifest lookups."""
    by_source, by_origin = {}, {}
    for page in load_manifest().get('pages', []):
        source = page.get('source') or ''
        if source:
            by_source[source] = page
        origin = page.get('origin') or ''
        if origin:
            by_origin[origin.replace('\\', '/')] = page
    return by_source, by_origin


# ---------------------------------------------------------------------------
# Scanning
# ---------------------------------------------------------------------------

def list_html_sources(source_dir):
    """Every .html/.htm under the corpus author folders, newest first."""
    root = Path(source_dir)
    if not root.is_dir():
        return []
    published = _published_maps()
    by_source, by_origin = published
    items = []
    for path in root.rglob('*'):
        if not path.is_file() or path.suffix.lower() not in HTML_EXTENSIONS:
            continue
        if path.name.startswith('~'):
            continue
        try:
            rel_parts = path.relative_to(root).parts
        except ValueError:
            continue
        if len(rel_parts) < 2:
            continue                      # author folders only
        author = rel_parts[0]
        folders = rel_parts[1:-1]
        filename = rel_parts[-1]
        rel_posix = '/'.join(rel_parts)
        slug = slugify_name(path.stem)
        page = by_origin.get(rel_posix) or by_source.get(f'{slug}.html')
        published_slug = None
        if page:
            html_path = page.get('html_path') or ''
            published_slug = html_path.rsplit('/', 1)[-1].rsplit('.', 1)[0]
            if published_slug:
                slug = published_slug          # keep updating the same file
        try:
            stat = path.stat()
        except OSError:
            continue
        text = read_text(path)
        title, description = page_meta(text, fallback_title=path.stem)
        if page:
            # curated metadata wins over the raw export
            title = page.get('title') or title
            description = page.get('description') or description
        items.append({
            'rel': rel_posix,
            'author': author,
            'folders': '/'.join(folders),
            'filename': filename,
            'title': title,
            'description': description,
            'slug': slug,
            'size': stat.st_size,
            'mtime': int(stat.st_mtime),
            'completed': any(f in DONE_FOLDERS for f in folders),
            'hidden': any(f in HIDDEN_FOLDERS for f in folders),
            'published': bool(page),
            'published_url': (f'studies/{published_slug}.html'
                              if published_slug else ''),
            'published_categories': list(page.get('categories') or []) if page else [],
            'standalone': bool(re.search(r'<html[\s>]|<body[\s>]', text, re.I)),
        })
    items.sort(key=lambda i: (-i['mtime'], i['rel'].lower()))
    return items


# ---------------------------------------------------------------------------
# Publishing
# ---------------------------------------------------------------------------

def _safe_source(source_dir, rel):
    """Resolve rel inside the corpus, or raise ValueError."""
    rel = (rel or '').strip().replace('\\', '/')
    if not rel or rel.startswith('/') or '..' in rel.split('/'):
        raise ValueError('مسار غير صالح.')
    root = Path(source_dir).resolve()
    path = (root / rel).resolve()
    try:
        path.relative_to(root)
    except ValueError:
        raise ValueError('المسار خارج مجلد المصادر.')
    if path.suffix.lower() not in HTML_EXTENSIONS:
        raise ValueError('ليس ملف HTML.')
    if not path.is_file():
        raise ValueError('الملف غير موجود.')
    return path


def publish_html(source_dir, rel, author=None, title=None, description=None,
                 slug=None, categories=None, build=False, timeout=900):
    """Run import_study.py on one author-folder page. Returns a result dict."""
    try:
        path = _safe_source(source_dir, rel)
    except ValueError as exc:
        return {'ok': False, 'message': str(exc)}

    rel_parts = path.relative_to(Path(source_dir).resolve()).parts
    rel_posix = '/'.join(rel_parts)
    author = (author or rel_parts[0]).strip()
    slug = (slug or slugify_name(path.stem)).strip()
    slug = re.sub(r'[^0-9A-Za-z_-]+', '-', slug).strip('-') or slugify_name(path.stem)

    cmd = [sys.executable, str(SCRIPT_DIR / 'import_study.py'), str(path),
           '--author', author, '--slug', slug, '--origin', rel_posix]
    for category in categories or []:
        category = str(category).strip()
        if category:
            cmd += ['--category', category]
    if title:
        cmd += ['--title', str(title).strip()]
    if description:
        cmd += ['--description', str(description).strip()]
    if not build:
        cmd.append('--no-build')

    env = dict(os.environ)
    env['PYTHONIOENCODING'] = 'utf-8'
    try:
        proc = subprocess.run(cmd, cwd=str(BASE_DIR), capture_output=True,
                              text=True, encoding='utf-8', errors='replace',
                              env=env, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {'ok': False, 'message': 'انتهت مهلة الاستيراد.'}
    output = ((proc.stdout or '') + (proc.stderr or '')).strip()
    if proc.returncode != 0:
        tail = '\n'.join(output.splitlines()[-8:])
        return {'ok': False, 'message': tail or 'فشل الاستيراد.',
                'output': output, 'returncode': proc.returncode}

    out_page = STATIC_DIR / f'{slug}.html'
    if not out_page.is_file():
        return {'ok': False, 'message': 'لم يُنشأ ملف الصفحة.',
                'output': output, 'returncode': proc.returncode}
    return {
        'ok': True,
        'slug': slug,
        'html_path': f'studies/{out_page.name}',
        'author': author,
        'output': output,
        'returncode': proc.returncode,
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _resolve_source_dir(explicit=None):
    if explicit:
        return Path(explicit)
    sys.path.insert(0, str(SCRIPT_DIR))
    from convert import resolve_input_dir
    return resolve_input_dir(base_dir=BASE_DIR)


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--list', action='store_true', help='list HTML files in author folders')
    ap.add_argument('--json', action='store_true', help='machine-readable output')
    ap.add_argument('--publish', metavar='REL', help='author-relative file to publish')
    ap.add_argument('--author', help='author name (default: top folder)')
    ap.add_argument('--title')
    ap.add_argument('--description')
    ap.add_argument('--slug')
    ap.add_argument('--category', action='append', default=[])
    ap.add_argument('--source', help='corpus folder (default: .build-input)')
    ap.add_argument('--no-build', action='store_true', help='skip scripts/build.py')
    args = ap.parse_args(argv)

    source_dir = _resolve_source_dir(args.source)
    if args.list or not args.publish:
        items = list_html_sources(source_dir)
        if args.json:
            print(json.dumps({'ok': True, 'items': items}, ensure_ascii=False, indent=2))
        else:
            print(f'[HTML] {len(items)} file(s) under {source_dir}')
            for item in items:
                state = 'منشورة' if item['published'] else 'جديدة'
                title = item['title'].replace('\n', ' ')
                print(f"  [{state}] {item['rel']}  —  {title}")
        return 0

    result = publish_html(source_dir, args.publish, author=args.author,
                          title=args.title, description=args.description,
                          slug=args.slug, categories=args.category,
                          build=not args.no_build)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(result.get('output') or result.get('message'))
        if result.get('ok'):
            print(f"[HTML] published at /{result['html_path']}")
    return 0 if result.get('ok') else 1


if __name__ == '__main__':
    sys.exit(main())
