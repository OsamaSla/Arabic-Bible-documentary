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
reads `pages[]` and needs `html_path` to start with `studies/`.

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
