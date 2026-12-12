# PROJECT NOTES — Arabic Bible documentary
Last verified: 2026-12-13, commit 30cc12a0 (CI passes: python-docx installed, docs-input skip)

## 1. What this is
Static site (docs/) of Arabic Christian translations + Bible indexes.
Source docs under D:\MegaDrive\ترجمات (.docx) (resolved via .build-input or env);
public site at docs/.

...

## 17. Link Checker & CI (2026-12-13)
- `scripts/check_links.py`: Classifies links as internal/external. Internal must
  resolve (with #fragment validation). External checked with HEAD requests; 
  403/429 and connection errors/timeouts from tolerated hosts
  (`bibelkommentare.de`, `soundwords.de`, `7soundwords.de`, `haltefest.ch`,
  `sermon-online.com`) are treated as OK.
- Fixed `resolve_internal()` to handle fragment-only URLs (e.g., `#ch-1`,
  `#main-content`, `#fn-doc_*`) by targeting the current file (`base_file`)
  instead of `base_file.parent`. This fixed 4,169 false-positive broken links
  in the documents/ folder from table-of-contents anchors.
- Added JS-fragment tolerance for `#book-<slug>` on `translations-ot.html` and
  `translations-nt.html` (anchors generated at runtime by translations.js).
- `tests/test_build.py`: 9 pytest tests covering build output, 404 generation,
  robots.txt content, and internal link integrity.
- `.github/workflows/ci.yml`: Runs on push/PR to main.
  - Jobs: `lint-and-test` (py_compile, pytest 9/9, dry-run build), `link-check`.
  - `python-docx` MUST be installed in CI (convert.py imports `docx` at module
    level; commit 17575938 fixed a total collection failure). Build step skips
    gracefully when the gitignored `docs-input/` corpus is absent (30cc12a0);
    link-check always skips on shared runners (no corpus).
  - Verified green 2026-12-13: run #8 (30cc12a0) — pytest 9/9 on Linux.
- Verified: Internal broken links = 1 (source data issue: footnote back-link
  `#fnref-doc_0105-6` in `doc_0105.html` lacks a matching anchor). External
  failures from source sites blocked by bot-detection are tolerated (timeouts
  on bibelkommentare.de, 7soundwords.de, sermon-online.com; 404 on haltefest.ch).

## 18. README & Documentation (2026-12-13)
- Updated README with folder map, new commands (pytest, check_links), and
  build input resolution details.
- Added "Testing & Quality" section to README.
- Added deep link usage to README.

## 2. Stack & versions
Python 3.12 (Windows); static build (build.py → docs/); no runtime backend.
Hosting: **Firebase Hosting** project `arabic-bible-documentary`
(`firebase.json` → public `docs`; live https://arabic-bible-documentary.web.app)
and still GitHub Pages from `docs/` on `main`.
Firebase CLI `firebase` is on PATH (v15.x, logged in as osama.sla@gmail.com).
local dev: scripts/serve.py (port 8000, 127.0.0.1, X-Serve-Token auth).
Admin files served from repo root (never published): admin-panel.html, js/admin-ui.js.

## 3. Repo map
scripts/  convert.py (cache + stable IDs) | build.py (search index + manifest)
         serve.py (dev server + /api routes)
docs/    built site (published to GitHub Pages from docs/ folder)
local-hidden/ hidden docs index (admin only)

## 4. Commands that work
python scripts/build.py        # full/rebuild (cached when possible)
python scripts/serve.py        # dev server (auto-rebuild not yet non-blocking)
python scripts/convert.py      # stage 1 conversion

## 5. Data model, deploy
- Source: .docx (author folder + rel_path); stable doc IDs (max+1, never reused).
- Build manifest: .build-cache/manifest.json (asset_stamp, nav_sig, finished_at).
- Search index: .build-cache/search-cache.json (schema=1), rebuilt incrementally.
- Firebase: `firebase deploy --only hosting --project arabic-bible-documentary`
  (3,416 files / 127 MB; re-deploys upload only changed files).
- `scripts/git_ops.py` `git_add_commit_push()` now runs `firebase_deploy()` after a
  successful push, so the admin Deploy button and weekly job publish both targets.
- Weekly deploy handled by user (weekly_deploy.py) — out of scope for this stage.
- GitHub Pages published from docs/ folder; build restamp (?v=) applied.

## 6. Verified gotchas (with evidence)
- `finalize_paths` must be initialized before `inject_related_sidebars` call
  (fixed: init `finalize_paths = None` at top of main(), computed after generators).
- Copy steps (`copy_search_page`, `copy_translations_page`) pass `finalize_paths`
  to register themselves for the finalization merge.
- Search index no-op on cached rebuild: `search-index.json unchanged (763 docs, cached)`.
- Build times: 11.5 s first cached, 4.9 s second cached (full pass); no-op faster.
- `docs/` dirty from stage 2 restamp transition: 3 files changed (doc_0172 + index + search-index).
- Build manifest `.build-cache/manifest.json` tracks asset_stamp + nav_sig + finished_at.

## 7. Stage 3 (serve.py) — IMPLEMENTED
- Non-blocking build thread (`_run_build_async_start`) + `_BUILD_LOCK`.
- `/api/update-doc`: POST {docId} triggers async build, returns 202.
- `/api/build-status`: GET returns `_BUILD_STATUS` (running, last_result, messages, timestamps).
- Auto-deploy watcher (`_watcher_loop`): 2 s poll, 10 s stability debounce, ignores `~$*.docx`; starts in `main()`.
- `_clear_doc_lookup()` called in build `finally` block; `Cache-Control: no-store` on all static (`cache=False`) and API responses.
- `_run_build_sync()` preserved for deploy path (needs result before push).
Verified: syntax ok; import ok; module-level functions and endpoints present.

## 8. Stage 4 (admin UI) — IMPLEMENTED & PUSHED (commit 9b47e50a)
- Toggle (`liveLogToggle`): shows/hides `liveLogPanel`; starts 3 s poll of `/api/build-status`.
- Live log (`pollLiveLog`): displays `running`, `last_result` (OK/Failed/None), timestamps, `last_message`.
- Per-row button (`data-update-doc`): calls `POST /api/update-doc` with doc `id`; shows "Started" / "Failed".
Verified: admin-ui.js syntax/intact; build passes (11.5 s first, incremental faster); commit pushed to origin/main (docs/ rebuilt + 14 files, 539 insertions).

## 9. Font & banner fixes (verified 2026-10-29, commit 44a6ac6b)
- Global font-size 150% (`html { font-size: 150%; }` in `css/style.css`).
- Arabic font picker in ruler (`js/ruler.js`): نسخ (default/Naskh), أميري (Amiri), Tajawal (loaded via Google Fonts import in `css/fonts.css`), مبسط (Simplified Arabic).
- Banner resize/alignment: `.logo` 1.1rem, `.logo .cross` 1.8rem, `.main-nav a` 0.9rem, `.main-nav` `align-items: center`.
- Build passes (`python scripts/build.py`); `node --check js/ruler.js` clean; docs rebuilt and pushed.

## 9. Mobile fixes (verified 2026-10-29)
- Header: `.site-header` `min-height` 56px → 64px; `.logo` 0.95rem; `.main-nav a` 0.8rem; `align-items: center` preserved for banner alignment (`الترجمات` aligned).
- Document/article: `.document-viewer` padding 0.75rem 0; `.document-title` 1.2rem / line-height 1.5.
- Ruler toolbar (`css/ruler.css`): `.ruler-base` height 34px → 44px; chip/label/switch/input scaled to `0.75rem`; mobile media query updated (`min-height: 36px`, `max-height: 75vh`).
- Font picker (`rpanel-view`): `traditional` value maps to `'Tajawal', serif` in CSS; chip label stays readable at 150% scale.
- Build passes (`python scripts/build.py`); docs rebuilt (`?v=66149845`); `node --check js/ruler.js` clean.

## 8. Context budget
Checkpoint done after stage 2 (writes to `PROJECT_NOTES.md`, `git log` confirmed
3 commits: 6aa323db, e93f79cc, abfa21df + 9e87b789/ cdd8e5b3 notes).
Before stage 3: /compact then continue.
Next: /compact required before continuing stage 3.

## 10. Firebase Hosting (2026-10-31)
- Project created from CLI: `firebase projects:create arabic-bible-documentary`
  (the `--display-name "..."` form fails here — the shell drops the quoting and
  the CLI reports "Too many arguments"; create without it).
- `firebase.json`: public `docs`, ignore dotfiles/node_modules, headers:
  `/` + `**/*.html` no-store, css/js no-cache (site uses `?v=`), images 7 d,
  fonts 30 d. **No `**` rewrite** (unlike the German site) so broken links 404
  instead of silently serving the homepage.
- Gotcha (verified with `curl -sI`): a `**/*.html` header does NOT match `/`
  — Firebase matches the request path, so `/` needs its own entry, else the
  homepage keeps the default `Cache-Control: max-age=3600`.
- `.firebase/` and `firebase-debug.log` are gitignored.
- Deploy is not CI: build locally, then `firebase deploy`.

## 11. Mobile app pass (2026-10-31)
- Both header systems share `#navToggle` / `#navBar` (legacy `.nav-bar` on
  bible/author pages, redesigned `.rx-nav` on the homepage). `js/nav.js` now
  creates one `.nav-backdrop` + `.nav-drawer-head` and turns either nav into an
  off-canvas drawer at ≤768 px: fixed right panel `min(88vw, 380px)`, `100dvh`,
  `html.nav-open` scroll lock, backdrop / × / Escape / link-click close, focus
  restore, `aria-expanded` + mobile-only `aria-hidden`.
- Drawer markup is injected by JS, so no template/build changes were needed.
- Note: `nav.js` runs on every page (build injects it), and elements are only
  created when `#navToggle` exists.
- Legacy header was 104 px tall on phones because the long logo wrapped; now
  single-line with ellipsis (`.logo-text` 0.8rem) → **68 px** measured with
  mobile media rules forced on.
- Mobile scale: fluid `clamp()` h1–h4 (root stays 127.5 %); 44 px icon buttons
  and nav rows; ruler base 48 px `min-height` + `env(safe-area-inset-bottom)`;
  fmt inputs 16 px (stops iOS focus zoom); quick-lookup stacks at ≤480 px.
- Verification without a mobile viewport: open the page, walk `document.styleSheets`,
  set `mediaText = 'all'` on every `max-width` media rule, then read computed
  styles (`browser.evaluate`). Confirmed: nav closed `display:none` → open
  `position:fixed` 380 px, drawer head `flex`, icons 44 px, inputs 16 px,
  `.rx-lookup-fields` column, no horizontal overflow.
- Screenshots are unavailable in this environment ("needs a visible tab");
  real-device check is still owed by the user.

## 12. Hand-authored static pages (2026-12-11)
- `static-pages/` holds design-heavy HTML that must NOT go through the .docx
  pipeline. `static_pages.json` entries: id, title, description, author,
  categories, source, html_path.- `build.py: load_static_pages()` copies each source to `docs/<html_path>`
  (+ `static-pages/assets/` → `docs/studies/assets/`) and appends a normal
  index entry. Author pages, `authors.html`, `bible/<book>/` chapter lists,
  the home page and `search-index.json` all pick it up automatically.
- Static entries have `download_path: ''`, and `generate_author_pages` now
  omits the "تحميل" button when that is empty (only two places build a
  download link; both check it).
- `inject_ruler_assets` skips anything under `docs/studies/`: these pages keep
  their own design and must not receive site chrome. Mega-nav injection is a
  no-op (no `MEGA_*` markers).
- `_article_terms` skips `<script>/<style>/<template>` inside
  `<article class="document-content">`. Static pages are wrapped in that article
  tag at import time so full-text search can read them (verified: مزمور,
  الراعي, الخروف all post to both studies).
- Psalm 23 import: `psalm-23-article.html` + `psalm-23-presentation.html`,
  author **Roland Garburg** (slug `roland-garburg`), category `mazamir`.
- The originals were 34 KB (article) and 11.3 MB (deck) of inline base64.
  Import externalized 5 TTFs (1.1 MB), 2 JPEGs (0.55 MB) and a 6.6 MB MP3:
  deck HTML 11.3 MB → 41 KB. The article's `__AMIRI__`-style font placeholders
  had never been filled in; it now references the same TTF files.
- Both exports had **no viewport meta** (rendered at 980 px on phones) and a
  Cloudflare beacon script. Import adds `<meta name="viewport">`, the site's
  data-URI favicon, and strips the beacon.
- Verified with local `http.server` + Playwright 390×844: `scrollWidth ==
  clientWidth == 390`, all five fonts `document.fonts.check() == true`,
  images 1080×1350, audio `readyState 4` and `#goNo`/`#next` slide nav works.
- Files: sources in `static-pages/`, published at `docs/studies/`.
- Each study carries a fixed top-right link cluster (dark pill + gold border,
  38 px tall, `z-index:9999`, focus-visible ring, hidden in print):
  `← العودة إلى المؤلف` → `../authors/roland-garburg/index.html` and
  `مزمور 23` → `../bible/mazamir/#book-mazamir-ch-23` (no homepage link).
  Markup/CSS at the end of each source file (`<nav class="study-back">`).
- Reader font-size control (2026-12-11): both studies now ship an A−/A+ pill.
  Article: `.fzbar` fixed bottom-left, `--fz` zooms `.sheet`, steps
  `[0.85…1.5]`, stored in `localStorage.psalm23_tr_fz`, `+`/`-` keys, and wide
  word tables are wrapped in `.tscroll` at runtime. Deck: `#fsgroup` in the
  control bar, `--fz` zooms `#stage .pad` (fallback `transform:scale` at
  `1080px / var(--fz)`), steps `[0.88…1.19]`, `psalm23_show_fz`, `+`/`-` keys,
  and `updScrollCue()` toggles `.slide.hasscroll` → `.morecue` chevron when a
  zoomed slide overflows.
- Luke 11 booklet: `luke-11-devotional.html` (title «اسألوا تُعطَوا — كتيّب في
  لوقا ١١», author **محرر الموقع** → slug `محرر-الموقع`, category `luqa`,
  published at `docs/studies/luke-11-devotional.html`). 8-chapter page-flip
  reader with its own `--fs` control (`localStorage.luke11_fs`), 11 sections.
- Its 4 inline base64 TTFs were byte-identical to the shared Amiri/Tajawal
  files already in `static-pages/assets/fonts/` (SHA-256 match), so import just
  repointed the `@font-face` URLs: 1.5 MB → 45 KB HTML.
- Two author-layout bugs were fixed during import (present in the raw export,
  proven with the unmodified file served at 390×844):
  `.page.cover .inner{justify-content:center}` clipped the cover title above the
  viewport when the content is taller than the card (banner y = −64). Replaced
  with flex column + `margin-block:auto` on first/last child, which centers
  when it fits and top-aligns (scrollable) when it doesn't.
  `#book` padding at ≤620 px also had to grow to `52px 8px 86px` so the fixed
  `.study-back` chips clear the cover kicker.
- Favicon gotcha: the data-URI favicon must keep **single** quotes inside
  `href="…"` (`viewBox='0 0 100 100'`). A double quote there ends the attribute
  and the rest of the SVG (`<text>✝</text>`) leaks into `<body>` as text.
  Evidence: imported page rendered `✝">` before the cover title and
  `document.body.innerText` started with it; after the fix `stray=false`.
- Verification (local `http.server` + Playwright, 390×844 and 1280×900): all
  three pages `scrollWidth == clientWidth`, fonts loaded (`document.fonts`
  errors = 0), A+/A− changes `--fz` and `100% → 110/112/119%`, deck cue appears
  at max zoom and clears after scrolling, `psalm23_tr_fz` / `psalm23_show_fz` /
  `luke11_fs` persist across reloads, no console errors, back-links resolve to
  `../authors/محرر-الموقع/index.html` and `../bible/luqa/#book-luqa-ch-11`;
  `docs/bible/luqa/` lists the booklet under الإصحاح 11.
- Adding a study is now **one command** (2026-12-12):
  `python scripts/import_study.py FILE --author "محرر الموقع" --book luqa
  --chapter 12 --description "..."` externalizes the embedded fonts/media,
  strips Cloudflare, adds viewport + favicon + article wrapper + chips, applies
  the booklet mobile fixes, updates `static_pages.json` and runs the build.
  `--slug` replaces an existing study; `--no-build` skips the build. Guide:
  `static-pages/README.md`, pointers in `DEPLOY_COMMANDS.md`.
- `scripts/watch.py` now also hashes `static-pages/` (`get_tree_hash`), so a
  running `python scripts/watch.py --push` rebuilds + pushes + deploys as soon
  as an import lands — same one-command flow as dropping a .docx.
- Cloudflare stripping gotcha: in these exports the beacon/`__CF$cv$params`
  `<script>` blocks share the **last line** with `</body></html>`, so removing
  whole lines deletes the closing body tag (`import: no </body> found`). The
  importer removes the `<script>…</script>` blocks only.
- Luke 12 (2026-12-12): `luke-12-devotional.html`, title «لا تخف أيُّها القطيع
  الصغير — كتيّب في لوقا ١٢», same author/category, 12 sections, chip
  `لوقا 12` → `#book-luqa-ch-12` (listed next to Christian Briem's article).
- Luke 11 was re-imported from the newer export on 2026-12-12 (content edits:
  e.g. TOC «الإلحاح: أن تبقى على الباب», reworded cover lead, `.call .src`
  styles); same slug and `static_pages.json` entry, so the URL is unchanged.
- Updated exports landed again later on 2026-12-12: both booklets changed the
  Arabic reference style to `١١: ١-٤` (space after the colon); Luke 11 also
  reworded the lamp/eye and key-of-knowledge paragraphs and added a
  `fitPage()` autoshrink (`applyFS`/`render`) that steps a page's `.inner`
  font-size down 1.5 % (max 10 steps) while `scrollHeight > clientHeight + 4`,
  so a zoomed page never overflows its frame. Re-import with
  `scripts/import_study.py --slug <existing>`; the build only touches
  `docs/studies/*` + `docs/js/data-visible.js`.



## 13. Per-book sticky header fix (2026-12-11)
- Bug: `.book-sticky-head` (book title + full chapter strip) was always
  `position: sticky` with `z-index: 500`. On `/bible/mazamir/` the strip is
  150 chapters → **1761 px tall** at 390 px wide (577 px at 1280), taller than
  the viewport, so when scrolling it pinned at the top and covered every
  chapter block behind it. Link `#book-mazamir-ch-23` landed under it too.
- Fix: `js/bibles.js: syncStickyHead()` measures the head; if it exceeds
  `max(200px, 50% of the viewport below the site header)` it adds
  `.is-static` (`position: static`). Runs from `pinFilterOffset()` on load,
  resize and `document.fonts.ready`, before `openHashTarget()` so deep links
  are positioned with the final layout.
- CSS fallback in `css/bibles.css`: `.book-sticky-head` is `position: static`
  at ≤768 px (no-JS safe), and `.book-sticky-head.is-static` forces it above
  that. Short books (Ruth 4, John 21) keep the sticky behaviour on desktop.
- Anchor offset: `.chapter-block` now uses
  `scroll-margin-top: var(--book-anchor-offset)`; JS sets it to
  `header height + stuck head height + 12px` (84 px on phones, 416–526 px on
  desktop). Deep link `#book-mazamir-ch-23` verified visible at both widths.
- Verified with Playwright 390×844 and 1280×900: mazamir head computes
  `static`, scrolls away (headTop −1083 at scrollY 1200), the first chapter
  block is hit-testable; takwin/rauth/yuanna keep `sticky` on desktop with
  the hit test clear of the head.

## 14. Translations book deep links (2026-12-12)
- `js/translations.js` gives every rendered `.book-item` a real
  `id="book-<slug>"` and `focusBookFromHash()` opens the book named by
  `location.hash` on load and on `hashchange` (open-only, scroll + focus).
- Correction to the earlier audit: these links were **not** dead before this.
  `js/ui.js` already handled `translations-*.html#book-<slug>` on load with
  `toggleBook` after the list rendered. Missing pieces were the real anchor
  (no-JS / static link checks), focus, and in-page hash navigation (clicking
  another book in the mega nav while already on the page did nothing).
- `js/ui.js` now calls `window.openBook` when present (fallback: `toggleBook`).
  Without that, both handlers ran and the second one closed the book the first
  had just opened.
- Verified with Playwright at 390x844 and 1280x900: direct deep link, manual
  `hashchange`, in-page tile click and mega-nav click from a document page all
  leave the row `.active`, `aria-expanded="true"`, `#docs-<slug>` display
  `block`, focus on the row, no horizontal overflow.

## 15. Build input + failure handling (2026-12-12)
- The corpus path is no longer hardcoded. `scripts/convert.py`
  `resolve_input_dir()` checks, in order: `--input`, `BIBLE_DOCS_INPUT`,
  `<repo>/.build-input` (machine-local, gitignored, one path per line), then
  `<repo>/docs-input/`. An explicit flag or env var that points nowhere exits
  2 instead of falling back, so a typo cannot silently build the wrong site.
- `scripts/build.py` no longer wraps `convert_documents()` in
  `try/except Exception`. A conversion error used to leave `documents = []`
  and the rest of the build went on with the stale `index.json`, printing
  success. `SystemExit` from the old hardcoded-path check always escaped that
  handler, which is why a missing corpus looked like it worked correctly.
- Guards before any write: zero `.docx` files exits 2 unless `--allow-empty`;
  a drop to under half the previous count (>=20 before) exits 2 unless
  `--allow-prune`. `--allow-empty` also implies "do not prune-check".
- `serve.py`, `watch.py`, `weekly_deploy.py` now resolve `SOURCE_DIR` through
  the same helper; 0 `MegaDrive` literals remain in `scripts/*.py`.
- Verified: missing `--input` / bad `BIBLE_DOCS_INPUT` / empty folder /
  2-vs-779 shrink all exit 2 with `docs/` untouched; a normal build via
  `.build-input` exits 0. Note a routine rebuild still rewrites `mtime` for
  the 4 hand-authored static pages in `docs/documents/index.json` and
  `docs/js/data-visible.js`; revert those when they are the only diff.

## 16. Hygiene: 404 / .nojekyll / robots.txt (2026-12-12)
- `templates/404.html` ? full site chrome (rx-header, rx-nav, site-footer),
  RTL Arabic, `noindex` meta, friendly 404 message with links to home,
  Bibles, Authors, Translations, and search. Not a static-page: excluded
  from index, nav, and search.
- `robots.txt` ? allows all, disallows `/admin-panel.html`,
  `/local-hidden/`, `/docs-input/`. Sitemap line commented until a
  canonical host is chosen (GitHub Pages + Firebase both serve the same
  content; pick one before generating).
- `.nojekyll` ? empty file created in `docs/` so GitHub Pages does not
  strip dotfiles (e.g., future `.well-known/`).
- `copy_static_files()` in `build.py` copies all three; rebuild verified
  at 390x844 and 1280x900: no horizontal overflow, header/footer present,
  no console errors beyond pre-existing CSP font block.
