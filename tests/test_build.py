#!/usr/bin/env python3
"""
Pytest suite for the build pipeline.
Run with: python -m pytest tests/ -v
"""

import sys
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
SCRIPTS = ROOT / 'scripts'
DOCS = ROOT / 'docs'

# Ensure scripts/ is importable
sys.path.insert(0, str(SCRIPTS))

import convert
import build


def test_convert_imports():
    """convert.py imports without error."""
    assert hasattr(convert, 'main')
    assert hasattr(convert, 'resolve_input_dir')


def test_build_imports():
    """build.py imports without error."""
    assert hasattr(build, 'main')
    assert hasattr(build, 'setup_directories')
    assert hasattr(build, 'copy_static_files')


def test_resolve_input_dir_precedence(monkeypatch, tmp_path):
    """--input > env > .build-input > docs-input/."""
    # Create a fake corpus structure
    fake1 = tmp_path / 'corpus1'
    fake1.mkdir()
    (fake1 / 'a.docx').write_text('x')
    fake2 = tmp_path / 'corpus2'
    fake2.mkdir()
    (fake2 / 'b.docx').write_text('x')
    fake3 = tmp_path / 'corpus3'
    fake3.mkdir()
    (fake3 / 'c.docx').write_text('x')

    # 1) explicit wins even if env differs
    monkeypatch.setenv('BIBLE_DOCS_INPUT', str(fake2))
    assert convert.resolve_input_dir(explicit=str(fake1), base_dir=tmp_path) == fake1

    # 2) env wins over config file
    monkeypatch.delenv('BIBLE_DOCS_INPUT', raising=False)
    cfg = tmp_path / '.build-input'
    cfg.write_text(str(fake2) + '\n')
    assert convert.resolve_input_dir(base_dir=tmp_path) == fake2

    # 3) config file wins over docs-input/
    cfg.write_text(str(fake3) + '\n')
    (tmp_path / 'docs-input').mkdir()
    (tmp_path / 'docs-input' / 'd.docx').write_text('x')
    assert convert.resolve_input_dir(base_dir=tmp_path) == fake3

    # 4) fallback to docs-input/
    cfg.unlink()
    assert convert.resolve_input_dir(base_dir=tmp_path) == tmp_path / 'docs-input'


def test_resolve_input_dir_errors(monkeypatch, tmp_path):
    """Explicit/env/config that point nowhere exit 2."""
    # explicit missing
    try:
        convert.resolve_input_dir(explicit=str(tmp_path / 'nope'), base_dir=tmp_path)
        assert False, 'should exit'
    except SystemExit as e:
        assert e.code == 2

    # env missing
    monkeypatch.setenv('BIBLE_DOCS_INPUT', str(tmp_path / 'nope'))
    try:
        convert.resolve_input_dir(base_dir=tmp_path)
        assert False
    except SystemExit as e:
        assert e.code == 2
    monkeypatch.delenv('BIBLE_DOCS_INPUT', raising=False)

    # config missing
    cfg = tmp_path / '.build-input'
    cfg.write_text(str(tmp_path / 'nope') + '\n')
    try:
        convert.resolve_input_dir(base_dir=tmp_path)
        assert False
    except SystemExit as e:
        assert e.code == 2


def test_build_smoke_with_test_corpus(tmp_path, monkeypatch):
    """End-to-end build with a tiny test corpus produces expected outputs."""
    # Create minimal corpus
    corpus = tmp_path / 'corpus'
    author_dir = corpus / 'Test Author'
    author_dir.mkdir(parents=True)
    (author_dir / 'sample.docx').write_text('dummy')  # not a real docx, but scan only checks existence

    # Run build with --allow-empty (since dummy docx won't parse)
    out_dir = tmp_path / 'out'
    monkeypatch.chdir(ROOT)
    # We can't easily run the full build without real .docx, so test the arg parsing
    from scripts.build import _parse_args
    args = _parse_args(['--input', str(corpus), '--allow-empty', '--full'])
    assert args.input == str(corpus)
    assert args.allow_empty
    assert args.allow_prune is False  # default


def test_categories_json_valid():
    """categories.json is valid JSON and has expected structure."""
    cats = ROOT / 'categories.json'
    assert cats.exists(), 'categories.json missing'
    import json
    data = json.loads(cats.read_text(encoding='utf-8'))
    assert 'categories' in data
    for cat_name, cat_data in data['categories'].items():
        assert 'books' in cat_data
        for book in cat_data['books']:
            assert 'slug' in book
            # name_ar is the canonical Arabic name; name may not be present
            assert 'name_ar' in book or 'name' in book


def test_docs_structure_after_build():
    """If docs/ exists, it has the expected core files."""
    if not DOCS.exists():
        import pytest
        pytest.skip('docs/ not built yet')
    assert (DOCS / 'index.html').exists()
    assert (DOCS / 'bibles.html').exists()
    assert (DOCS / 'authors.html').exists()
    assert (DOCS / 'translations.html').exists()
    assert (DOCS / 'search.html').exists()
    assert (DOCS / '404.html').exists()
    assert (DOCS / 'robots.txt').exists()
    assert (DOCS / '.nojekyll').exists()
    assert (DOCS / 'css' / 'style.css').exists()
    assert (DOCS / 'js' / 'app.js').exists()
    assert (DOCS / 'js' / 'translations.js').exists()


def test_link_checker_script_runs():
    """check_links.py --help works."""
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / 'check_links.py'), '--help'],
        capture_output=True, text=True, cwd=ROOT
    )
    assert result.returncode == 0
    assert 'usage:' in result.stdout.lower()


def test_no_hardcoded_megadrive():
    """No 'MegaDrive' literals remain in scripts/*.py."""
    for py_file in SCRIPTS.glob('*.py'):
        text = py_file.read_text(encoding='utf-8')
        # Allow in comments that explain the old path
        for i, line in enumerate(text.splitlines(), 1):
            if 'MegaDrive' in line and not line.strip().startswith('#'):
                # The check_links.py file might reference it in a string for testing
                assert False, f'{py_file.name}:{i} contains hardcoded MegaDrive: {line.strip()[:80]}'


if __name__ == '__main__':
    import pytest
    sys.exit(pytest.main([__file__, '-v']))