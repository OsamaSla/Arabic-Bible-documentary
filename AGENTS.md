Read `PROJECT_NOTES.md` before exploring; update it after non-trivial changes.

# Adding a hand-authored HTML page (with an author) — fixed procedure

**Never improvise this task.** A hand-designed HTML page is published only
through `static-pages/` + `static_pages.json`; `docs/` is build output.

**The only supported command** (run from the repo root):

```bat
python scripts/import_study.py "C:\path\to\page.html" ^
    --author "John Nelson Darby" --description "..." ^
    [--book yuanna --chapter 1] [--category faith-life] [--slug my-page]
```

It externalizes inline assets, adds `<article class="document-content">` (what
full-text search reads), adds depth-correct back-link chips, and registers a
unique `study_<slug>` entry. Then deploy once:

```bat
python scripts/watch.py --push
```

**Equivalent one-click route** (same importer, no command line): put the file in
`<corpus>\<Author>\تم\page.html`, run `python scripts/serve.py`, open
`http://localhost:8000/admin-panel.html`, and press **نشر** in the
«نشر صفحة HTML من مجلد المؤلف» section (`--author` from the folder, `--slug`
from the file name). This is the only allowed shortcut — it still calls
`scripts/import_study.py`, never the `.docx` pipeline.

Hard rules:

- **Do not hand-edit `docs/`** (HTML, `docs/documents/index.json`,
  `docs/js/data-visible.js`, `docs/search-index.json`) — all are regenerated.
- **Do not reuse a `.docx` document id** (`doc_0427`, …) for a hand-authored
  page. IDs must be unique; the importer creates `study_<slug>`.
- **Never link with root-absolute paths** (`/index.html`, `/css/…`). The
  canonical site is a GitHub Pages project page under `/<repo>/`, so these 404.
  From `studies/` pages use `../index.html`, `../authors/<slug>/index.html`.
- **Author pages are automatic**: the build's author slug is lowercase,
  spaces → `-`, dots removed, other non-alphanumerics dropped, max 50 chars
  (Arabic kept): `John Nelson Darby` → `john-nelson-darby`. Do not create
  author folders by hand.
- **One build at a time**: never run two `build.py` or `watch.py --push`
  processes concurrently (Windows `docs/js` rmtree errors + mixed output).
- **Verify before deploying**: the id+title appear in `docs/search-index.json`
  and `docs/js/data-visible.js`, the author page exists, and the page opens
  with its styles. Details: `static-pages/README.md`.

# UI/UX Quality Guidelines for this Project
- Every interactive component MUST support visible focus-visible states.
- Component previews must include state toggles (default, hover, loading, disabled).
- Avoid layout shift (CLS); use explicit min-height/widths on dynamic panels.

# Agent Execution Guidelines (Speed & Focus)
To prevent long-running loops, timeouts, or hanging behavior, follow these constraints on every task:

- **Targeted Scope:** Do not scan, grep, or read directories outside of the immediate feature area unless explicitly requested.
- **Step-by-Step Execution:** For complex tasks, outline a brief 3-step bulleted plan first and wait for confirmation (or proceed step-by-step) rather than executing a massive monolithic block of changes.
- **Minimal Boilerplate:** Do not rewrite or output unmodified template files. Keep code patches concise and localized to what needs to change.