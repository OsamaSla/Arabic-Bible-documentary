"""Regression checks for shared navigation across generated page depths."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from site_chrome import render_chrome


def partials():
    return {name: (ROOT / 'templates' / 'partials' / (name + '.html')).read_text(encoding='utf-8')
            for name in ('header', 'footer')}


def test_nested_article_keeps_content_and_relative_navigation():
    article = '<article class="document-content"><h2 id="reading">Original content</h2></article>'
    source = '<html><head></head><body><header class="site-header">old</header>' + article + '<footer class="site-footer">old</footer></body></html>'
    result = render_chrome(source, 'documents/author/article.html', partials())
    assert article in result
    assert 'action="../../search.html"' in result
    assert 'href="../../authors.html"' in result
    assert 'src="../../js/nav.js"' in result
    assert result.count('id="searchInput"') == 1
    assert '{{' not in result
    assert render_chrome(result, 'documents/author/article.html', partials()) == result


def test_home_marks_current_page_and_does_not_duplicate_assets():
    source = '<html><head></head><body><header class="rx-header"></header><footer class="rx-footbar"></footer><script src="js/nav.js?v=123"></script></body></html>'
    result = render_chrome(source, 'index.html', partials())
    assert 'href="index.html" class="nav-link" aria-current="page"' in result
    assert result.count('js/nav.js') == 1
    assert 'href="css/interface.css"' in result


def test_custom_study_retains_its_own_layout():
    source = '<html><header class="site-header">Custom design</header></html>'
    assert render_chrome(source, 'studies/hand-authored.html', partials()) == source
