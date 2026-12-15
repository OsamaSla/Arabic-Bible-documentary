# Hand-designed studies (`static-pages/`)

Pages in this folder are **not** produced from `.docx` files: they are
hand-authored HTML with their own CSS (the Psalm 23 article/deck and the
Luke 11/12 booklets). They are published under `docs/studies/` by
`scripts/build.py` and appear on the site like any other document: author page,
Bible chapter index, homepage, full-text search.

> Never edit anything in `docs/` by hand — it is build output and is
> overwritten. Edit the sources here (or re-import them), then rebuild.

## Add a new study — one command

```bat
python scripts/import_study.py "C:\path\to\raw-export.html" ^
    --author "محرر الموقع" --book luqa --chapter 12 ^
    --description "كتيّب في ثمانية فصول يقرأ لوقا 12: ..."
```

Then publish:

```bat
python scripts/watch.py --push        REM build + commit + push + firebase deploy
```

(or the admin panel: `python scripts/serve.py` → http://localhost:8000/admin-panel.html →
**Deploy to GitHub**).

If `watch.py --push` is already running, the import alone triggers the
rebuild and deploy — nothing else to click.

## Publish from the admin panel (one button)

For a page you keep next to the `.docx` files (author name and status come from
the folder), the local panel wraps the command above:

1. Put the file in the author folder of the corpus, preferably `تم/`:
   `D:\MegaDrive\ترجمات\<Author>\تم\my-page.html`
2. Run `python scripts/serve.py` and open
   <http://localhost:8000/admin-panel.html>.
3. Section **نشر صفحة HTML من مجلد المؤلف** → press **نشر** on that file.

The panel then runs `scripts/import_study.py` with `--author` taken from the
folder and `--slug` from the file name (same cleaning as the CLI), and starts a
build. Open the published page with **فتح**; deploy with **Deploy to GitHub**.
"خيارات" exposes title / description / slug / categories for one row before
publishing. Files already imported show **منشورة** — pressing **تحديث**
re-imports them in place.

Only the importer writes anything: the panel never edits `docs/`, and the
source file stays where it was. The same list is available from the CLI:

```bat
python scripts/publish_html.py --list
```

## Replace a study

Same command, with the file name of the study you are replacing:

```bat
python scripts/import_study.py "C:\path\to\new-export.html" ^
    --author "محرر الموقع" --book luqa --chapter 11 ^
    --slug luke-11-devotional --description "..."
```

`--slug` is the published file name without `.html` (`luke-11-devotional`
→ `static-pages/luke-11-devotional.html` → `docs/studies/luke-11-devotional.html`).
The matching entry in `static_pages.json` is updated in place; omitted fields
(e.g. no `--description`) keep their current value.

## What the importer does

1. Inline `base64` fonts / images / audio → shared files in
   `static-pages/assets/{fonts,img,audio}/` (byte-identical blobs are reused,
   so the 1.5 MB of embedded fonts in a booklet becomes ~45 KB of HTML).
2. Removes the Cloudflare beacon / challenge `<script>` blocks.
3. Adds the site bits: `<meta viewport>` (if missing), the data-URI ✝ favicon,
   and `<article class="document-content">` (this is what search reads).
4. Adds the fixed back-link chips: `← العودة إلى المؤلف` to
   `../authors/<author-slug>/index.html` and the book chip
   `../bible/<book>/#book-<book>-ch-<n>`.
5. Applies the known mobile fixes for the booklet layout (cover not clipped on
   short screens, chips not covering the cover kicker at ≤620 px).
6. Adds/updates the `static_pages.json` entry, then runs `scripts/build.py`
   (`--no-build` to skip).

Options worth knowing: `--category` (repeatable, defaults to `--book`),
`--title`, `--slug`, `--no-build`. `python scripts/import_study.py -h`.

## Manual route (no importer)

1. Put the page in this folder and reference shared assets as
   `assets/fonts/…`, `assets/img/…`, `assets/audio/…`.
2. Add an entry to `static_pages.json` (`id`, `title`, `description`, `author`,
   `categories`, `completed`, `source`, `html_path: studies/<file>.html`).
3. `python scripts/build.py`.

`static_pages.json` holds the same metadata the importer writes; the build
reads `pages[]` and needs `html_path` to start with `studies/`. The optional
`origin` field is the corpus-relative source path written by the panel
(`<Author>/تم/page.html`) — it lets a re-publish find the entry again even when
`--slug` differs from the file name. Omitted `--category` / `--description`
keep the previous values on update.

## Gotchas

- **Favicon quotes**: keep single quotes inside the `href="…"`
  (`viewBox='0 0 100 100'`). A double quote there ends the attribute and the
  SVG text leaks into the page as a stray `✝` before the content.
- **Chapter links**: the Bible chapter list is built from references found in
  the title/description, so write the reference with ASCII digits
  (`لوقا 12`, not `١٢`) in the description.
- **Author slug**: taken from the author name exactly as `build.py` does
  (`محرر الموقع` → `محرر-الموقع`); the author page is generated automatically.
- **Assets are shared** between studies — do not rename or delete files in
  `assets/` that another page references.
- Only pages registered in `static_pages.json` (or imported with the command
  above) are published; dropping a random `.html` here does nothing.

## Agent checklist — add a page with an author (copy this)

Follow in order. Do not skip the checks in step 4.

1. **Import (never hand-edit `docs/`):**
   ```bat
   python scripts/import_study.py "C:\path\to\page.html" ^
       --author "John Nelson Darby" --description "وصف فيه إشارة كتابية مثل يوحنا 1" ^
       --book yuanna --chapter 1 --category faith-life --slug faith-help-52weeks
   ```
   - `--slug` → `static-pages/faith-help-52weeks.html` → published as
     `docs/studies/faith-help-52weeks.html`.
   - The importer assigns `id = "study_" + slug_with_underscores` — always
     unique, never a `doc_####`.
   - `--author` is the display name. The author page
     `docs/authors/<author-slug>/index.html` is generated by the build
     (`scripts/build.py:1630`): lowercase, spaces → `-`, dots removed, any
     remaining non-alphanumeric except `-` dropped, max 50 chars — Arabic is
     kept (`John Nelson Darby` → `john-nelson-darby`). Do not create it yourself.
   - The importer runs `scripts/build.py` at the end (`--no-build` to skip).

2. **If you wrote the page by hand** (no importer), you must still:
   - put it in `static-pages/`, reference shared assets as `assets/...`;
   - wrap the readable body in `<article class="document-content">…</article>`
     — that is what full-text search reads. The build falls back to
     `<main>`, then `<article>`, then `<body>` (`_ArticleText`), so a page
     with a proper `<main>` is still indexed; without any of them it is only
     searchable by title/author;
   - register it in `static_pages.json` with a unique `id`, `author`,
     `source`, and `html_path: "studies/<file>.html"`;
   - provide the back links as `../index.html` and
     `../authors/<slugify(author)>/index.html` (relative, from `studies/`).

3. **Build once, alone** (never two builds at the same time):
   ```bat
   python scripts/build.py --full
   ```
   Use `--full` when the search index or a static page changed; the
   incremental build reuses cached term lists.

4. **Verify (all four must pass):**
   ```bat
   python -c "import json;d=json.load(open('docs/search-index.json',encoding='utf-8'));print([x for x in d['docs'] if x['id']=='study_faith_help_52weeks'])"
   python -c "print('study_faith_help_52weeks' in open('docs/js/data-visible.js',encoding='utf-8').read())"
   dir docs\authors\john-nelson-darby\index.html
   ```
   Plus open `docs/studies/faith-help-52weeks.html` in a browser: styles
   load, the home/authors links work, and the article shows in search
   (`(exact phrase)` returns the page; unquoted words return broader hits).

5. **Deploy once, then stop the watcher.** `python scripts/watch.py --push`
   runs a permanent watcher that auto-commits every change — do not leave it
   running unattended while you edit, and never run two of them.

## Common mistakes (encountered in real sessions — do not repeat)

| Mistake | Why it breaks | Correct move |
|---|---|---|
| Editing `docs/js/*.js`, `docs/404.html`, `docs/documents/index.json` | Build overwrites `docs/` from `js/`, `templates/`, sources | Edit `js/`, `templates/`, `static-pages/` + `static_pages.json` |
| Reusing an existing id (e.g. `doc_0427`) for a new page | Two docs share an id; search/cache point at the wrong one | Let the importer create `study_<slug>` |
| Copying the page into `docs/documents/...` by hand | Not in the index; build may leave it orphaned | Only `static-pages/` + manifest |
| `href="/index.html"` / `href="/css/style.css"` | GitHub Pages serves the site at `/Arabic-Bible-documentary/`, so root-absolute paths hit the domain root → 404 | Use `../index.html` from `studies/`; 404.html computes root with `<base>` |
| No `<article class="document-content">` | Full-text index/search cannot see the body (title-only matches) | Wrap body (importer does it; build falls back to `<main>` but article is correct) |
| Running `build.py` twice concurrently / leaving `watch.py --push` running | `OSError: directory not empty: docs\js`, mixed asset stamps, interleaved commits | One build at a time; stop the watcher before manual edits |
| Registering the page but running only an incremental build | Search cache keeps stale/empty terms | `python scripts/build.py --full` |
| Hand-writing Arabic numerals in `--description` scripture refs | Bible chapter indexing expects ASCII digits | Write `يوحنا 1`, not `يوحنا ١` |

