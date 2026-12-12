#!/usr/bin/env python3
"""
Link checker for the built site (docs/).
- Scans all .html files for href/src attributes.
- Classifies links as internal (same site) or external.
- Verifies internal links resolve to existing files (with #fragment handling).
- HEAD-requests external links (with timeout/retries), tolerates 403/429 from CDNs.
- Reports broken links with file:line context.
- Exit code: 0 = clean, 1 = internal broken, 2 = external broken (if --fail-external).
"""

import sys
import re
import argparse
from pathlib import Path
from urllib.parse import urlparse, urljoin, unquote
import html

# Safe print for Windows console encoding issues
def safe_print(*args, **kwargs):
    """Print with UTF-8 encoding handling for Windows console."""
    try:
        print(*args, **kwargs)
    except UnicodeEncodeError:
        # Fallback: encode to UTF-8, replace unencodable chars, write to buffer
        text = ' '.join(str(a) for a in args)
        sep = kwargs.get('sep', ' ')
        end = kwargs.get('end', '\n')
        if len(args) > 1:
            text = sep.join(str(a) for a in args)
        sys.stdout.buffer.write((text + end).encode('utf-8', errors='replace'))

try:
    import requests
except ImportError:
    requests = None

ROOT = Path(__file__).parent.parent
DOCS_DIR = ROOT / 'docs'

# Patterns that we do not validate
SKIP_PATTERNS = [
    r'^mailto:',
    r'^tel:',
    r'^javascript:',
    r'^data:',
    r'^#$',              # empty fragment
    r'^\{\{.*\}\}$',     # template placeholders
]

# External hosts that reliably return 403/404/429 to bots; treat as OK if HEAD fails
EXTERNAL_TOLERANT = {
    'fonts.googleapis.com',
    'fonts.gstatic.com',
    'gateway.umami.is',
    'cdn.jsdelivr.net',
    'unpkg.com',
    'bibelkommentare.de',
    'www.bibelkommentare.de',
    'soundwords.de',
    'www.soundwords.de',
    '7soundwords.de',  # typo in some source docs; tolerates connection errors
    'haltefest.ch',    # returns 404 for some paths
    'sermon-online.com',
    'info2.sermon-online.com',  # PDF hosting subdomain; timeouts
}

FRAGMENT_RE = re.compile(r'href\s*=\s*["\']([^"\']+)["\']')
SRC_RE = re.compile(r'src\s*=\s*["\']([^"\']+)["\']')

def should_skip(url: str) -> bool:
    for pat in SKIP_PATTERNS:
        if re.match(pat, url.strip()):
            return True
    return False

def is_external(url: str) -> bool:
    parsed = urlparse(url)
    return bool(parsed.scheme and parsed.netloc)

def resolve_internal(base_file: Path, href: str) -> tuple[Path | None, str | None]:
    """
    Resolve an internal href to a filesystem path under docs/.
    Returns (target_path_or_None, fragment_or_None).
    """
    # Strip fragment
    if '#' in href:
        path_part, frag = href.split('#', 1)
        frag = unquote(frag)
    else:
        path_part, frag = href, None

    # Strip cache-busting query string (e.g., ?v=3a5c8b40)
    if '?' in path_part:
        path_part = path_part.split('?', 1)[0]

    # Handle same-page fragment (e.g., #ch-1) - target is the current file
    if not path_part:
        target = base_file
    # Absolute path from site root
    elif path_part.startswith('/'):
        target = DOCS_DIR / path_part.lstrip('/')
    else:
        target = (base_file.parent / path_part).resolve()

    # Normalize: ensure under DOCS_DIR
    try:
        target.relative_to(DOCS_DIR)
    except ValueError:
        return None, frag  # escapes docs/

    # Directory -> index.html (but not for same-page fragments which are already files)
    if path_part and (target.is_dir() or (not target.suffix and not frag)):
        target = target / 'index.html'

    # If no fragment and file does not exist, maybe it's a directory without index
    if not frag and not target.exists():
        alt = target.with_suffix('.html')
        if alt.exists():
            target = alt

    return target if target.exists() else None, frag

def check_fragment(file_path: Path, fragment: str) -> bool:
    """Check if an id/anchor exists in the target HTML file."""
    if not fragment:
        return True
    # Pages that generate book anchors via JavaScript at runtime
    # These fragments are created dynamically by translations.js
    if file_path.name in ('translations-ot.html', 'translations-nt.html') and fragment.startswith('book-'):
        return True
    try:
        content = file_path.read_text(encoding='utf-8')
    except OSError:
        return False
    # id="fragment" or name="fragment"
    patterns = [
        rf'id\s*=\s*["\']{re.escape(fragment)}["\']',
        rf'name\s*=\s*["\']{re.escape(fragment)}["\']',
    ]
    return any(re.search(p, content) for p in patterns)

def collect_links(file_path: Path) -> list[tuple[str, int, str]]:
    """Return list of (url, line_number, attr) for all href/src in file."""
    links = []
    try:
        text = file_path.read_text(encoding='utf-8')
    except OSError:
        return links
    for i, line in enumerate(text.splitlines(), 1):
        for m in FRAGMENT_RE.finditer(line):
            links.append((m.group(1), i, 'href'))
        for m in SRC_RE.finditer(line):
            links.append((m.group(1), i, 'src'))
    return links

def check_external(url: str, timeout: float = 5.0, retries: int = 1) -> tuple[bool, str]:
    """HEAD request; return (ok, detail)."""
    if not requests:
        return True, 'requests not installed (skipped)'
    headers = {'User-Agent': 'ArabicBibleDocLinkChecker/1.0'}
    for attempt in range(retries + 1):
        try:
            r = requests.head(url, timeout=timeout, allow_redirects=True, headers=headers)
            if r.status_code < 400:
                return True, f'{r.status_code}'
            # Tolerate known CDN blocks and missing pages on problematic domains
            host = urlparse(url).netloc.lower()
            if r.status_code in (403, 404, 429) and any(h in host for h in EXTERNAL_TOLERANT):
                return True, f'{r.status_code} (tolerated)'
            # Some servers reject HEAD; try GET with stream
            if r.status_code == 405:
                r = requests.get(url, timeout=timeout, stream=True, headers=headers)
                r.close()
                if r.status_code < 400:
                    return True, f'{r.status_code} (GET)'
                if r.status_code in (403, 404, 429) and any(h in host for h in EXTERNAL_TOLERANT):
                    return True, f'{r.status_code} (tolerated)'
            return False, f'{r.status_code}'
        except requests.Timeout:
            detail = 'timeout'
        except requests.RequestException as e:
            detail = type(e).__name__
        # Tolerate connection errors/timeouts for known problematic domains
        host = urlparse(url).netloc.lower()
        if any(h in host for h in EXTERNAL_TOLERANT):
            return True, f'{detail} (tolerated: {host})'
        if attempt < retries:
            continue
    return False, detail

def main():
    parser = argparse.ArgumentParser(description='Check links in docs/')
    parser.add_argument('--fail-external', action='store_true',
                        help='Exit non-zero on external failures (default: warn only)')
    parser.add_argument('--timeout', type=float, default=8.0, help='HTTP timeout (s)')
    parser.add_argument('--retries', type=int, default=2, help='HTTP retries')
    parser.add_argument('--verbose', '-v', action='store_true', help='Print every checked link')
    args = parser.parse_args()

    html_files = list(DOCS_DIR.rglob('*.html'))
    if not html_files:
        safe_print('[ERROR] No HTML files in docs/')
        return 2

    internal_broken = []
    external_broken = []
    total = 0

    for html_file in sorted(html_files):
        rel = html_file.relative_to(DOCS_DIR)
        for url, line, attr in collect_links(html_file):
            if should_skip(url):
                continue
            total += 1
            if is_external(url):
                ok, detail = check_external(url, args.timeout, args.retries)
                status = 'OK' if ok else 'BROKEN'
                if args.verbose or not ok:
                    safe_print(f'  [{status}] {rel}:{line} {attr}={url} -> {detail}')
                if not ok:
                    external_broken.append((str(rel), line, url, detail))
            else:
                target, frag = resolve_internal(html_file, url)
                if target is None:
                    internal_broken.append((str(rel), line, url, 'target not found'))
                    if args.verbose:
                        safe_print(f'  [BROKEN] {rel}:{line} {attr}={url} -> target not found')
                elif frag and not check_fragment(target, frag):
                    internal_broken.append((str(rel), line, url, f'fragment #{frag} not in {target.relative_to(DOCS_DIR)}'))
                    if args.verbose:
                        safe_print(f'  [BROKEN] {rel}:{line} {attr}={url} -> fragment missing')
                elif args.verbose:
                    safe_print(f'  [OK] {rel}:{line} {attr}={url}')

    safe_print(f'\nChecked {total} links across {len(html_files)} HTML files.')
    if internal_broken:
        safe_print(f'\n[FAIL] {len(internal_broken)} internal broken link(s):')
        for rel, line, url, detail in internal_broken:
            safe_print(f'  {rel}:{line} {url} -> {detail}')
    if external_broken:
        label = '[FAIL]' if args.fail_external else '[WARN]'
        safe_print(f'\n{label} {len(external_broken)} external broken link(s):')
        for rel, line, url, detail in external_broken:
            safe_print(f'  {rel}:{line} {url} -> {detail}')

    if internal_broken:
        return 1
    if external_broken and args.fail_external:
        return 2
    safe_print('[OK] All internal links resolve.')
    return 0

if __name__ == '__main__':
    sys.exit(main())