#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for scripts/publish_html.py — the admin panel's HTML-page publisher.

The publishing test runs in a throwaway repo so the real static-pages/ and
docs/ are never touched.
"""

import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
SCRIPTS = ROOT / 'scripts'
sys.path.insert(0, str(SCRIPTS))

import publish_html


PAGE = """<!DOCTYPE html>
<html lang="ar" dir="rtl"><head>
<title>صفحة تجريبية</title>
<meta name="description" content="وصف تجريبي للصفحة.">
<script>window.__CF$cv$params={r:'x'};</script>
</head><body>
<h1>عنوان الصفحة</h1>
<p>نص الصفحة التجريبية.</p>
</body></html>
"""


@pytest.fixture()
def corpus(tmp_path):
    author = tmp_path / 'corpus' / 'Test Author'
    (author / 'تم').mkdir(parents=True)
    (author / 'تم' / 'my-page.html').write_text(PAGE, encoding='utf-8')
    (author / 'draft.htm').write_text(
        '<h1>مسودة</h1><p>غير مكتملة.</p>', encoding='utf-8')
    (author / 'مخفي').mkdir()
    (author / 'مخفي' / 'secret.html').write_text(PAGE, encoding='utf-8')
    (tmp_path / 'corpus' / 'stray.html').write_text(PAGE, encoding='utf-8')
    return tmp_path / 'corpus'


def test_slug_fallback_is_stable_and_ascii():
    assert publish_html.slugify_name('My Page v2') == 'my-page-v2'
    first = publish_html.slugify_name('صفحة عربية')
    assert first == publish_html.slugify_name('صفحة عربية')
    assert first.startswith('page-') and first.isascii()


def test_page_meta_prefers_title_and_description():
    title, description = publish_html.page_meta(PAGE, fallback_title='x')
    assert title == 'صفحة تجريبية'
    assert description == 'وصف تجريبي للصفحة.'


def test_list_skips_root_files_and_flags_folders(corpus):
    items = {i['rel']: i for i in publish_html.list_html_sources(corpus)}
    assert 'Test Author/تم/my-page.html' in items
    assert 'Test Author/draft.htm' in items
    assert 'Test Author/مخفي/secret.html' in items
    assert 'stray.html' not in items            # not inside an author folder

    done = items['Test Author/تم/my-page.html']
    assert done['completed'] is True
    assert done['hidden'] is False
    assert done['published'] is False
    assert done['author'] == 'Test Author'
    assert done['slug'] == 'my-page'
    assert done['standalone'] is True

    hidden = items['Test Author/مخفي/secret.html']
    assert hidden['hidden'] is True
    assert hidden['published'] is False


def test_publish_rejects_paths_outside_the_corpus(corpus):
    assert not publish_html.publish_html(corpus, '../outside.html')['ok']
    assert not publish_html.publish_html(corpus, '')['ok']
    assert not publish_html.publish_html(corpus, 'Test Author/nope.html')['ok']


@pytest.fixture()
def fake_repo(tmp_path, monkeypatch):
    """A throwaway repo with import_study.py, so publishing is isolated."""
    repo = tmp_path / 'repo'
    (repo / 'scripts').mkdir(parents=True)
    (repo / 'static-pages').mkdir(parents=True)
    shutil.copy2(SCRIPTS / 'import_study.py', repo / 'scripts' / 'import_study.py')
    (repo / 'static-pages' / 'static_pages.json').write_text(
        json.dumps({'_comment': 'test', 'pages': []}), encoding='utf-8')

    monkeypatch.setattr(publish_html, 'BASE_DIR', repo)
    monkeypatch.setattr(publish_html, 'SCRIPT_DIR', repo / 'scripts')
    monkeypatch.setattr(publish_html, 'STATIC_DIR', repo / 'static-pages')
    monkeypatch.setattr(publish_html, 'MANIFEST',
                        repo / 'static-pages' / 'static_pages.json')
    return repo


def test_publish_runs_import_study_and_registers_page(corpus, fake_repo):
    result = publish_html.publish_html(
        corpus, 'Test Author/تم/my-page.html',
        description='وصف من اللوحة', build=False)

    assert result['ok'], result
    assert result['slug'] == 'my-page'
    assert result['html_path'] == 'studies/my-page.html'

    page = (fake_repo / 'static-pages' / 'my-page.html').read_text(encoding='utf-8')
    assert '__CF$cv$params' not in page              # Cloudflare script stripped
    assert 'class="document-content"' in page       # full-text search wrapper
    assert 'class="study-back"' in page             # back-link chips
    assert 'name="viewport"' in page

    manifest = json.loads(
        (fake_repo / 'static-pages' / 'static_pages.json').read_text(encoding='utf-8'))
    entry = [p for p in manifest['pages'] if p.get('source') == 'my-page.html']
    assert len(entry) == 1
    entry = entry[0]
    assert entry['id'] == 'study_my_page'
    assert entry['author'] == 'Test Author'
    assert entry['title'] == 'صفحة تجريبية'
    assert entry['description'] == 'وصف من اللوحة'
    assert entry['completed'] is True
    assert entry['html_path'] == 'studies/my-page.html'

    # Scanning again reports it as already published, with its curated data.
    items = {i['rel']: i for i in publish_html.list_html_sources(corpus)}
    published = items['Test Author/تم/my-page.html']
    assert published['published'] is True
    assert published['published_url'] == 'studies/my-page.html'
    assert published['description'] == 'وصف من اللوحة'
    assert published['published_categories'] == []
    # No build was requested, so docs/ must not exist.
    assert not (fake_repo / 'docs').exists()


def test_republishing_custom_slug_updates_the_same_entry(corpus, fake_repo):
    first = publish_html.publish_html(
        corpus, 'Test Author/تم/my-page.html', slug='custom-slug', build=False)
    assert first['ok'], first

    # The scan finds the entry through its recorded origin, not the file name.
    item = [i for i in publish_html.list_html_sources(corpus)
            if i['rel'] == 'Test Author/تم/my-page.html'][0]
    assert item['published'] is True
    assert item['slug'] == 'custom-slug'

    again = publish_html.publish_html(
        corpus, 'Test Author/تم/my-page.html', slug='custom-slug',
        description='وصف محدّث', build=False)
    assert again['ok'], again
    manifest = json.loads(
        (fake_repo / 'static-pages' / 'static_pages.json').read_text(encoding='utf-8'))
    entries = [p for p in manifest['pages'] if p.get('source') == 'custom-slug.html']
    assert len(entries) == 1                       # updated, not duplicated
    assert entries[0]['description'] == 'وصف محدّث'
    assert entries[0]['origin'] == 'Test Author/تم/my-page.html'


def test_publish_honours_slug_title_and_categories(corpus, fake_repo):
    result = publish_html.publish_html(
        corpus, 'Test Author/تم/my-page.html',
        title='عنوان مخصص', slug='custom-slug',
        categories=['mazamir', 'faith-life'], build=False)

    assert result['ok'], result
    assert (fake_repo / 'static-pages' / 'custom-slug.html').is_file()
    manifest = json.loads(
        (fake_repo / 'static-pages' / 'static_pages.json').read_text(encoding='utf-8'))
    entry = [p for p in manifest['pages'] if p.get('source') == 'custom-slug.html'][0]
    assert entry['title'] == 'عنوان مخصص'
    assert entry['categories'] == ['mazamir', 'faith-life']
