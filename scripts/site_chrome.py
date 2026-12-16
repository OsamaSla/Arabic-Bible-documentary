"""Build-time shared interface for generated pages; studies keep their design."""
import re
from pathlib import Path


def render_chrome(text, relative_path, partials):
    relative = Path(relative_path)
    if relative.parts[0] == 'studies':
        return text
    prefix = '../' * (len(relative.parts) - 1)
    header = partials['header'].strip().replace('{{PREFIX}}', prefix)
    current = {
        'HOME': relative.as_posix() == 'index.html',
        'BIBLE': relative.as_posix() == 'bibles.html' or relative.parts[0] == 'bible',
        'AUTHORS': relative.as_posix() == 'authors.html' or relative.parts[0] == 'authors',
        'SEARCH': relative.as_posix() == 'search.html',
    }
    for key, active in current.items():
        header = header.replace('{{' + key + '_CURRENT}}', ' aria-current="page"' if active else '')
    footer = partials['footer'].strip().replace('{{PREFIX}}', prefix)
    text = re.sub(r'<header\b[^>]*class="(?:site-header|rx-header)[^"]*"[^>]*>.*?</header>',
                  lambda _: header, text, count=1, flags=re.S)
    text = re.sub(r'<footer\b[^>]*class="(?:site-footer|rx-footbar)[^"]*"[^>]*>.*?</footer>',
                  lambda _: footer, text, count=1, flags=re.S)
    if 'css/interface.css' not in text:
        text = text.replace('</head>', f'<link rel="stylesheet" href="{prefix}css/interface.css">\n</head>', 1)
    for asset in ('nav.js', 'interface.js'):
        if f'js/{asset}' not in text:
            text = text.replace('</body>', f'<script src="{prefix}js/{asset}"></script>\n</body>', 1)
    return text


def apply_site_chrome(base_dir, docs_dir):
    partial_dir = base_dir / 'templates' / 'partials'
    partials = {name: (partial_dir / f'{name}.html').read_text(encoding='utf-8')
                for name in ('header', 'footer')}
    changed = []
    for path in docs_dir.rglob('*.html'):
        if path.relative_to(docs_dir).parts[0] == 'studies':
            continue
        original = path.read_text(encoding='utf-8')
        rendered = render_chrome(original, path.relative_to(docs_dir), partials)
        if rendered != original:
            path.write_text(rendered, encoding='utf-8')
            changed.append(path)
    return changed
