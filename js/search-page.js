/**
 * Search results page (search.html): full-text + metadata search over all
 * documents. Query from ?q=. Snippets are extracted client-side by fetching
 * matched pages (cached). Links carry ?hl= for in-article highlighting.
 * CSP-safe: no inline JS (this external file only).
 */
(function () {
    'use strict';

    var SNIPPET_RADIUS = 70;
    var SNIPPET_FETCH_POOL = 6;
    var PAGE_SIZE = 20;

    function esc(s) {
        return window.escapeHtml ? window.escapeHtml(s) : String(s == null ? '' : s)
            .replace(/[&<>"']/g, function (c) {
                return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
            });
    }

    function root() {
        if (typeof SEARCH_SITE_ROOT !== 'undefined' && SEARCH_SITE_ROOT) return SEARCH_SITE_ROOT;
        return '';
    }

    function docUrl(doc, q) {
        var base = doc.html_path || '#';
        if (!/^(https?:)?\/\//i.test(base)) base = root() + String(base).replace(/^\/+/, '');
        var url = (window.safePath ? window.safePath(base) : base);
        return url + '?hl=' + encodeURIComponent(q);
    }

    function scoreDoc(doc, words, contentHit) {
        var norm = window.ArSearch.normalize;
        var title = norm(doc.title).toLowerCase();
        var author = norm(doc.author).toLowerCase();
        var desc = norm(doc.description).toLowerCase();
        var score = 0;
        if (words.length && words.every(function (w) { return title.indexOf(w) !== -1; })) score += 100;
        else if (words.some(function (w) { return title.indexOf(w) !== -1; })) score += 40;
        if (words.some(function (w) { return author.indexOf(w) !== -1; })) score += 50;
        if (words.some(function (w) { return desc.indexOf(w) !== -1; })) score += 20;
        if (contentHit) score += 10;
        return score;
    }

    var textCache = {};
    function docText(doc) {
        var key = doc.html_path || doc.id;
        if (!textCache[key]) {
            var url = doc.html_path || '#';
            if (!/^(https?:)?\/\//i.test(url)) url = root() + String(url).replace(/^\/+/, '');
            textCache[key] = fetch(url).then(function (r) {
                if (!r.ok) throw new Error('HTTP ' + r.status);
                return r.text();
            }).then(function (html) {
                var d = new DOMParser().parseFromString(html, 'text/html');
                var a = d.querySelector('.document-content') || d.querySelector('main') ||
                        d.querySelector('article') || d.body;
                var t = a ? (a.textContent || '') : '';
                return t.replace(/\s+/g, ' ').trim();
            }).catch(function () { return ''; });
        }
        return textCache[key];
    }

    /* Normalized, whitespace-collapsed text used for exact phrase checks. */
    function phraseText(s) {
        return window.ArSearch.normalize(String(s == null ? '' : s))
            .toLowerCase().replace(/\s+/g, ' ').trim();
    }

    function metaHasPhrases(doc, phrases) {
        var hay = phraseText([doc.title, doc.description, doc.author].join(' '));
        return phrases.every(function (p) { return hay.indexOf(p) !== -1; });
    }

    function snippetHtml(text, words) {
        if (!text) return '';
        var ranges = window.ArSearch.findRanges(text, words);
        if (!ranges.length) return '';
        var r0 = ranges[0];
        var start = Math.max(0, r0[0] - SNIPPET_RADIUS);
        var end = Math.min(text.length, r0[1] + SNIPPET_RADIUS);
        while (start > 0 && !/\s/.test(text[start - 1])) start--;
        while (end < text.length && !/\s/.test(text[end])) end++;
        var slice = text.slice(start, end);
        var inner = window.ArSearch.findRanges(slice, words);
        var out = '', pos = 0;
        inner.forEach(function (r) {
            out += esc(slice.slice(pos, r[0])) + '<mark>' + esc(slice.slice(r[0], r[1])) + '</mark>';
            pos = r[1];
        });
        out += esc(slice.slice(pos));
        return (start > 0 ? '…' : '') + out + (end < text.length ? '…' : '');
    }

    function renderMeta(el, text) {
        el.textContent = text;
    }

    function run() {
        var params = new URLSearchParams(window.location.search);
        var q = (params.get('q') || '').trim();
        var status = params.get('status') || '';
        var author = params.get('author') || '';
        var page = Math.max(1, parseInt(params.get('page'), 10) || 1);
        var input = document.getElementById('pageSearchInput');
        var list = document.getElementById('resultsList');
        var meta = document.getElementById('searchMeta');
        var pagination = document.getElementById('searchPagination');
        var statusInput = document.getElementById('searchStatus');
        var authorInput = document.getElementById('searchAuthor');
        if (!list || !meta) return;
        if (statusInput) statusInput.value = status;
        window.ArSearch.loadMeta().then(function (docs) {
            if (!authorInput) return;
            Array.from(new Set(docs.map(function (doc) { return doc.author; }).filter(Boolean))).sort(function (a, b) { return a.localeCompare(b, 'ar'); }).forEach(function (name) {
                var option = document.createElement('option');
                option.value = name; option.textContent = name;
                authorInput.appendChild(option);
            });
            authorInput.value = author;
        }).catch(function () {});
        if (input && q) input.value = q;
        if (q.length < 2) {
            renderMeta(meta, 'اكتب حرفين على الأقل للبحث.');
            list.innerHTML = '';
            return;
        }
        var parsed = window.ArSearch.parseQuery
            ? window.ArSearch.parseQuery(q)
            : { phrases: [], words: window.ArSearch.tokenize(q) };
        var phrases = parsed.phrases;
        var words = parsed.words;
        var phraseTokens = [];
        phrases.forEach(function (p) {
            window.ArSearch.tokenize(p).forEach(function (t) {
                if (phraseTokens.indexOf(t) === -1) phraseTokens.push(t);
            });
        });
        if (!words.length && !phrases.length) {
            renderMeta(meta, 'تعذر فهم كلمات البحث.');
            return;
        }
        var allTokens = words.slice();
        phraseTokens.forEach(function (t) {
            if (allTokens.indexOf(t) === -1) allTokens.push(t);
        });
        renderMeta(meta, 'جاري البحث…');
        list.setAttribute('aria-busy', 'true');
        list.innerHTML = '';

        Promise.all([window.ArSearch.loadMeta(), window.ArSearch.loadFullIndex().catch(function () { return null; })])
            .then(function (pair) {
                var docs = pair[0] || [];
                var full = pair[1];
                var contentIdx = new Set(full ? window.ArSearch.matchContent(allTokens.join(' '), full) : []);
                var contentIds = new Set(Array.from(contentIdx).map(function (i) { return full.docs[i] && full.docs[i].id; }));
                var scored = [];
                docs.forEach(function (doc, i) {
                    if (status === 'completed' && !doc.completed) return;
                    if (status === 'in-progress' && doc.completed) return;
                    if (author && doc.author !== author) return;
                    var hit = contentIds.has(doc.id);
                    var s = scoreDoc(doc, words, hit);
                    if (phrases.length) {
                        var hay = phraseText([doc.title, doc.description, doc.author].join(' '));
                        var phraseOk = phrases.every(function (p) { return hay.indexOf(p) !== -1; });
                        var wordsOk = words.every(function (w) { return hay.indexOf(w) !== -1; });
                        if (phraseOk && wordsOk) {
                            scored.push({ doc: doc, score: s + 200, idx: i, meta: true });
                        } else if (hit) {
                            // All phrase words appear in the content: verify
                            // the exact phrase by fetching the page below.
                            scored.push({ doc: doc, score: Math.max(s, 1), idx: i, meta: false });
                        }
                        return;
                    }
                    if (s > 0) scored.push({ doc: doc, score: s, idx: i, meta: true });
                });

                // Prefer metadata hits; verify exact phrases in full text only
                // for content candidates (bounded fetch pool).
                var needsCheck = [], pre = [];
                scored.forEach(function (e) { (e.meta ? pre : needsCheck).push(e); });
                scored = pre;

                function finish() {
                    scored.sort(function (a, b) {
                        return (b.score - a.score) || String(a.doc.title).localeCompare(String(b.doc.title));
                    });
                    var total = scored.length;
                    var pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
                    page = Math.min(page, pages);
                    var shown = scored.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);
                    var label = total === 0 ? 'لا توجد نتائج عن: ' + q : total + ' نتيجة عن: ' + q +
                        ' (العناوين والمؤلفون والنصوص الكاملة)';
                    if (phrases.length) {
                        label = total === 0 ? 'لا توجد نتائج عن العبارة: ' + q
                            : total + ' نتيجة عن العبارة: ' + q;
                    }
                    if (!full) label += ' — البحث في العناوين والمؤلفين فقط؛ تعذر تحميل النصوص الكاملة.';
                    renderMeta(meta, label);
                    list.setAttribute('aria-busy', 'false');
                    if (pagination) {
                        pagination.innerHTML = '';
                        function pageLink(number, text) {
                            var url = new URL(window.location.href);
                            url.searchParams.set('page', number);
                            var link = document.createElement('a');
                            link.href = url.href; link.textContent = text;
                            pagination.appendChild(link);
                        }
                        if (page > 1) pageLink(page - 1, 'السابق');
                        if (pages > 1) {
                            var position = document.createElement('span');
                            position.textContent = page + ' / ' + pages;
                            pagination.appendChild(position);
                        }
                        if (page < pages) pageLink(page + 1, 'التالي');
                    }
                    if (!shown.length) {
                        list.innerHTML = '<div class="ui-empty"><h2>جرّب بحثاً أوسع</h2><p>استخدم كلمات أقل، أو أزل تصفية المؤلف وحالة الترجمة.</p><a href="search.html">بدء بحث جديد</a></div>';
                        return;
                    }
                    shown.forEach(function (entry, n) { entry.n = n; });
                    list.innerHTML = shown.map(function (entry) {
                        var doc = entry.doc;
                        var title = esc(doc.title || 'بدون عنوان');
                        var author = esc(doc.author || '');
                        return '<article class="result-item" data-n="' + entry.n + '">' +
                            '<a class="result-title" href="' + esc(docUrl(doc, q)) + '">' + title + '</a>' +
                            (author ? '<div class="result-meta">' + author + '</div>' : '') +
                            '<p class="search-snippet" data-snippet>جاري استخراج المقتطف…</p>' +
                            '</article>';
                    }).join('');
                    // Fill snippets with a small fetch pool, in rank order.
                    var snippetWords = words.concat(phrases);
                    var queue = shown.slice();
                    var active = 0;
                    function pump() {
                        while (active < SNIPPET_FETCH_POOL && queue.length) {
                            (function (entry) {
                                active++;
                                docText(entry.doc).then(function (text) {
                                    active--;
                                    var html = snippetHtml(text, snippetWords);
                                    var sel = '.result-item[data-n="' + entry.n + '"] [data-snippet]';
                                    var p = list.querySelector(sel);
                                    if (p) {
                                        if (html) p.innerHTML = html;
                                        else p.remove();
                                    }
                                    pump();
                                });
                            })(queue.shift());
                        }
                    }
                    pump();
                }

                if (needsCheck.length) {
                    var queue = needsCheck.slice();
                    var active = 0;
                    (function pumpCheck() {
                        while (active < SNIPPET_FETCH_POOL && queue.length) {
                            (function (entry) {
                                active++;
                                docText(entry.doc).then(function (text) {
                                    active--;
                                    var t = phraseText(text);
                                    var ok = phrases.every(function (p) { return t.indexOf(p) !== -1; }) && words.every(function (w) { return t.indexOf(w) !== -1; });
                                    if (ok) {
                                        entry.score += 150;
                                        scored.push(entry);
                                    }
                                    pumpCheck();
                                });
                            })(queue.shift());
                        }
                        if (queue.length === 0 && active === 0) finish();
                    })();
                } else {
                    finish();
                }
            })
            .catch(function () {
                list.setAttribute('aria-busy', 'false');
                renderMeta(meta, 'تعذر تحميل فهرس البحث. تحقق من الاتصال ثم أعد المحاولة.');
                list.innerHTML = '<div class="ui-empty"><button type="button" class="ui-button" id="retrySearch">إعادة المحاولة</button></div>';
                document.getElementById('retrySearch').addEventListener('click', function () { window.location.reload(); });
            });
    }

    if (document.readyState !== 'loading') run();
    else document.addEventListener('DOMContentLoaded', run);
})();
