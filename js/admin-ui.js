/**
 * Local-only admin panel logic.
 * Token is injected by scripts/serve.py as window.__SERVE_TOKEN__.
 */

(function () {
    'use strict';

    var currentSearchQuery = '';
    var currentContentQuery = '';
    var titleRawQuery = '';
    var fullRawQuery = '';
    var filterCompletedActive = false;
    var filterHiddenActive = false;
    var filterUncategorizedActive = false;
    var categoryFilterValue = '';
    var categoryVocabulary = null;
    var categoryAssignments = {};
    var categoryLabelMap = {};
    var categoryGroupOrder = ['old_testament', 'new_testament', 'topics'];
    var categoryGroupLabels = {
        old_testament: 'العهد القديم',
        new_testament: 'العهد الجديد',
        topics: 'المواضيع'
    };

    // Prefer inline token if present; otherwise read CSP-safe meta tag injected by serve.py
    if (!window.__SERVE_TOKEN__) {
        var meta = document.querySelector('meta[name="serve-token"]');
        if (meta && meta.content) window.__SERVE_TOKEN__ = meta.content;
    }

    function apiHeaders() {
        return { 'X-Serve-Token': window.__SERVE_TOKEN__ || '' };
    }

    function setDeployStatus(text, cls) {
        var el = document.getElementById('deployStatus');
        if (!el) return;
        el.textContent = text || '';
        el.className = 'deploy-status' + (cls ? ' ' + cls : '');
    }

    function getLocalApiError() {
        if (location.protocol === 'file:') {
            return 'This page is open as a file (file://). The admin panel needs the local server:\n' +
                '1) python scripts\\serve.py\n' +
                '2) Open http://localhost:8000/admin-panel.html';
        }
        var host = location.hostname || '';
        var isLocal = host === 'localhost' || host === '127.0.0.1' || host === '::1' || host === '[::1]';
        if (!isLocal) {
            return 'You are on ' + location.origin + ' — the admin panel only works on the local server.\n' +
                'Run: python scripts\\serve.py\n' +
                'Then open: http://localhost:8000/admin-panel.html';
        }
        if (!window.__SERVE_TOKEN__) {
            return 'Missing server token. Open this page through scripts/serve.py (not a plain file).';
        }
        return null;
    }

    function postApi(path, body) {
        var opts = { method: 'POST', headers: apiHeaders() };
        if (body !== undefined && body !== null) {
            opts.headers['Content-Type'] = 'application/json';
            opts.body = JSON.stringify(body);
        }
        return fetch(path, opts).then(function (res) {
            return res.json().catch(function () {
                return { ok: false, message: 'Bad server response (HTTP ' + res.status + ').' };
            }).then(function (data) {
                return { status: res.status, data: data };
            });
        });
    }

    function getApi(path) {
        return fetch(path, { method: 'GET', headers: apiHeaders() }).then(function (res) {
            return res.json().catch(function () {
                return { ok: false, message: 'Bad server response (HTTP ' + res.status + ').' };
            }).then(function (data) {
                return { status: res.status, data: data };
            });
        });
    }

    window.__adminApi = { getApi: getApi, postApi: postApi };

    function buildCategoryLabelMap(vocab) {
        categoryLabelMap = { uncategorized: 'بدون فئة' };
        var cats = (vocab && vocab.categories) || {};
        categoryGroupOrder.forEach(function (key) {
            var group = cats[key];
            if (!group || !group.books) return;
            group.books.forEach(function (b) {
                if (b && b.slug) {
                    categoryLabelMap[b.slug] = b.name_ar || b.slug;
                }
            });
        });
    }

    function populateCategoryControls(vocab) {
        var groupsHtml = '';
        var cats = (vocab && vocab.categories) || {};
        categoryGroupOrder.forEach(function (key) {
            var group = cats[key];
            if (!group || !group.books) return;
            groupsHtml += '<optgroup label="' + escapeHtml(categoryGroupLabels[key] || group.name_ar || key) + '">';
            group.books.forEach(function (b) {
                if (!b || !b.slug) return;
                groupsHtml += '<option value="' + escapeHtml(b.slug) + '">' +
                    escapeHtml(b.name_ar || b.slug) + '</option>';
            });
            groupsHtml += '</optgroup>';
        });

        var filter = document.getElementById('categoryFilter');
        if (filter) {
            var prevF = filter.value;
            filter.innerHTML = '<option value="">كل الفئات</option>' +
                '<option value="uncategorized">بدون فئة فقط</option>' + groupsHtml;
            if (prevF) filter.value = prevF;
            if (!filter._listenerAdded) {
                filter._listenerAdded = true;
                filter.addEventListener('change', function () {
                    categoryFilterValue = filter.value || '';
                    applyFiltersAndRender();
                });
            }
        }

        var countsEl = document.getElementById('categoryCounts');
        if (countsEl && window.__categoryCounts) {
            var n = window.__categoryCounts.uncategorized || 0;
            countsEl.textContent = n + ' بدون فئة';
        }
    }

    function categoryOptionGroupsHtml() {
        var html = '';
        var cats = (categoryVocabulary && categoryVocabulary.categories) || {};
        categoryGroupOrder.forEach(function (key) {
            var group = cats[key];
            if (!group || !group.books) return;
            html += '<div class="cat-tray-group">' +
                '<div class="cat-tray-group-title" id="cat-grp-' + escapeHtml(key) + '">' +
                escapeHtml(categoryGroupLabels[key] || group.name_ar || key) + '</div>' +
                '<div class="cat-tray-chips" role="group" aria-labelledby="cat-grp-' + escapeHtml(key) + '">';
            group.books.forEach(function (b) {
                if (!b || !b.slug) return;
                html += '<button type="button" class="cat-opt" data-slug="' + escapeHtml(b.slug) + '" ' +
                    'role="checkbox" aria-checked="false">' +
                    escapeHtml(b.name_ar || b.slug) + '</button>';
            });
            html += '</div></div>';
        });
        return html;
    }

    function currentCategoriesFor(doc) {
        var byId = categoryAssignments[doc.id];
        if (byId && byId.length) return byId.slice();
        if (doc.filename && categoryAssignments[doc.filename] && categoryAssignments[doc.filename].length) {
            return categoryAssignments[doc.filename].slice();
        }
        if (Array.isArray(doc.categories) && doc.categories.length) return doc.categories.slice();
        if (doc.category && doc.category !== 'uncategorized') return [doc.category];
        return [];
    }

    function currentCategoryFor(doc) {
        var cats = currentCategoriesFor(doc);
        return cats.length ? cats[0] : 'uncategorized';
    }

    function setCategorySaveStatus(docId, text, cls) {
        var el = document.querySelector('.cat-save-status[data-doc-id="' + docId + '"]');
        if (!el) return;
        el.textContent = text || '';
        el.className = 'cat-save-status' + (cls ? ' ' + cls : '');
    }

    function updateDocChips(docId, cats) {
        var wrap = document.querySelector('.cat-chips[data-doc-id="' + docId + '"]');
        if (wrap) {
            wrap.innerHTML = chipsInnerHtml(docId, cats);
            wrap.className = 'cat-chips ' + (cats.length ? 'has-cats' : 'none');
        }
        var trigger = document.querySelector('.cat-trigger[data-doc-id="' + docId + '"]');
        if (trigger) {
            var txt = trigger.querySelector('.cat-trigger-text');
            if (txt) txt.textContent = 'الفئات';
        }
        (window.__allDocs || []).forEach(function (d) {
            if (d.id === docId) {
                d.categories = cats.slice();
                d.category = cats.length ? cats[0] : 'uncategorized';
            }
        });
        syncPopoverState(docId, cats);
    }

    function chipsInnerHtml(docId, cats) {
        if (!cats || !cats.length) {
            return '<span class="cat-chip empty" data-slug="uncategorized">بدون فئة</span>';
        }
        return cats.map(function (slug) {
            var label = categoryLabelMap[slug] || slug;
            return '<span class="cat-chip assigned" data-slug="' + escapeHtml(slug) + '">' +
                escapeHtml(label) + '</span>';
        }).join('');
    }

    function closeAllCatPopovers(exceptEl) {
        document.querySelectorAll('.cat-tray.open').forEach(function (p) {
            if (exceptEl && p === exceptEl) return;
            p.classList.remove('open');
            p.hidden = true;
            var owner = p.closest('.cat-multi');
            if (owner) {
                var t = owner.querySelector('.cat-trigger');
                if (t) {
                    t.setAttribute('aria-expanded', 'false');
                    t.classList.remove('is-open');
                }
            }
        });
    }

    function openCatTray(trigger) {
        var multi = trigger.closest('.cat-multi');
        var tray = multi ? multi.querySelector('.cat-tray') : null;
        if (!tray) return;
        closeAllCatPopovers(tray);
        tray.hidden = false;
        tray.classList.add('open');
        trigger.setAttribute('aria-expanded', 'true');
        trigger.classList.add('is-open');
        var docId = trigger.getAttribute('data-doc-id');
        var docT = (window.__allDocs || []).find(function (d) { return d.id === docId; });
        syncPopoverState(docId, docT ? currentCategoriesFor(docT) : []);
    }

    function closeCatTray(trigger) {
        var multi = trigger.closest('.cat-multi');
        var tray = multi ? multi.querySelector('.cat-tray') : null;
        if (!tray) return;
        tray.classList.remove('open');
        tray.hidden = true;
        trigger.setAttribute('aria-expanded', 'false');
        trigger.classList.remove('is-open');
        trigger.focus();
    }

    function saveCategories(docId, cats, trayEl) {
        var cleaned = [];
        var seen = {};
        (cats || []).forEach(function (c) {
            if (!c || c === 'uncategorized' || seen[c]) return;
            seen[c] = true;
            cleaned.push(c);
        });
        var trigger = trayEl && trayEl.closest('.cat-multi')
            ? trayEl.closest('.cat-multi').querySelector('.cat-trigger') : null;
        if (trigger) trigger.disabled = true;
        setCategorySaveStatus(docId, 'جارٍ الحفظ…', '');
        postApi('/api/categories', { docId: docId, categories: cleaned })
            .then(function (result) {
                var data = result.data || {};
                if (result.status === 200 && data.ok) {
                    if (cleaned.length) {
                        categoryAssignments[docId] = cleaned.slice();
                    } else {
                        delete categoryAssignments[docId];
                    }
                    updateDocChips(docId, cleaned);
                    setCategorySaveStatus(docId, '✓ تم الحفظ — أعد البناء للنشر', 'ok');
                    setDeployStatus(data.message || 'Categories saved.', 'is-ok');
                    refreshCategoryCounts();
                } else {
                    setCategorySaveStatus(docId, data.message || ('فشل الحفظ (HTTP ' + result.status + ')'), 'err');
                    setDeployStatus(data.message || ('Save failed (HTTP ' + result.status + ').'), 'is-err');
                }
            })
            .catch(function (err) {
                setCategorySaveStatus(docId, 'خطأ شبكة: ' + (err && err.message ? err.message : 'network'), 'err');
                setDeployStatus('Cannot reach local server. Start: python scripts\\serve.py', 'is-err');
            })
            .then(function () {
                if (trigger) trigger.disabled = false;
            });
    }

    function loadCategories() {
        var originErr = getLocalApiError();
        if (originErr) return Promise.resolve(null);
        return getApi('/api/categories').then(function (result) {
            if (result.status === 200 && result.data && result.data.ok) {
                categoryVocabulary = result.data.vocabulary || null;
                categoryAssignments = result.data.assignments || {};
                window.__categoryCounts = result.data.counts || {};
                buildCategoryLabelMap(categoryVocabulary);
                populateCategoryControls(categoryVocabulary);
                return result.data;
            }
            return null;
        }).catch(function () {
            return null;
        });
    }

    function refreshCategoryCounts() {
        var counts = {};
        (window.__allDocs || []).forEach(function (d) {
            var cats = currentCategoriesFor(d);
            if (!cats.length) {
                counts.uncategorized = (counts.uncategorized || 0) + 1;
            } else {
                cats.forEach(function (c) {
                    counts[c] = (counts[c] || 0) + 1;
                });
            }
        });
        window.__categoryCounts = counts;
        var countsEl = document.getElementById('categoryCounts');
        if (countsEl) {
            countsEl.textContent = (counts.uncategorized || 0) + ' بدون فئة';
        }
    }

    function renderChanges(data) {
        var panel = document.getElementById('changesPanel');
        if (!panel) return;
        var html = '<h3>Changes since last build</h3>';
        html += '<p class="muted">Last build: <code>' + escapeHtml(data.lastBuild || 'never') + '</code>' +
            ' · Checked: <code>' + escapeHtml(data.checkedAt || '') + '</code></p>';

        html += '<p><strong>Source (.docx):</strong> ' + (data.sourceCount || 0) + ' changed</p>';
        if (data.sourceNote) {
            html += '<p class="muted">' + escapeHtml(data.sourceNote) + '</p>';
        }
        if (data.sourceChanges && data.sourceChanges.length) {
            html += '<ul>';
            data.sourceChanges.slice(0, 50).forEach(function (item) {
                html += '<li><code>' + escapeHtml(item.path) + '</code> <span class="muted">(' +
                    escapeHtml(item.modified) + ')</span></li>';
            });
            html += '</ul>';
            if (data.sourceChanges.length > 50) {
                html += '<p class="muted">…and ' + (data.sourceChanges.length - 50) + ' more</p>';
            }
        }

        var git = data.gitChanges || [];
        html += '<p><strong>Git working tree:</strong> ' + git.length + ' path(s)</p>';
        if (git.length) {
            html += '<ul>';
            git.slice(0, 50).forEach(function (line) {
                html += '<li><code>' + escapeHtml(line) + '</code></li>';
            });
            html += '</ul>';
        }

        var commits = data.recentCommits || [];
        if (commits.length) {
            html += '<p><strong>Recent commits:</strong></p><ul>';
            commits.forEach(function (c) {
                html += '<li><code>' + escapeHtml(c.sha) + '</code> ' + escapeHtml(c.date) +
                    ' — ' + escapeHtml(c.subject) + '</li>';
            });
            html += '</ul>';
        }

        if (!git.length && !(data.sourceChanges && data.sourceChanges.length)) {
            html += '<p class="muted">Nothing pending since last build.</p>';
        }

        panel.innerHTML = html;
        panel.hidden = location.hash !== '#changesPanel';
    }

    function setupAdminTasks() {
        var nav = document.querySelector('.admin-task-nav');
        if (!nav) return;
        var intro = document.querySelector('.admin-task-intro');
        var status = document.getElementById('deployStatus');
        status.before(nav, intro);
        var tasks = Array.from(nav.querySelectorAll('a')).map(function (link) {
            var target = document.getElementById(link.hash.slice(1));
            return { link: link, target: target, panel: target.closest('section') || target };
        });
        function showTask(focus) {
            var selected = tasks.find(function (task) { return task.link.hash === location.hash; }) ||
                tasks.find(function (task) { return task.link.hash === '#documentLibrary'; });
            tasks.forEach(function (task) {
                task.panel.hidden = task !== selected;
                if (task === selected) task.link.setAttribute('aria-current', 'page');
                else task.link.removeAttribute('aria-current');
            });
            selected.target.tabIndex = -1;
            if (focus) selected.target.focus({ preventScroll: true });
        }
        window.addEventListener('hashchange', function () { showTask(true); });
        document.getElementById('changesBtn').addEventListener('click', function () {
            location.hash = 'changesPanel';
            showTask(false);
        });
        nav.querySelector('a[href="#changesPanel"]').addEventListener('click', function () {
            document.getElementById('changesBtn').click();
        });
        showTask(false);
    }

    function setupDeployButton() {
        var btn = document.getElementById('deployBtn');
        if (!btn || btn._listenerAdded) return;
        btn._listenerAdded = true;
        btn.addEventListener('click', async function () {
            if (btn.disabled) return;
            if (window.__adminHasUnsavedSummaries && window.__adminHasUnsavedSummaries()) {
                setDeployStatus('Save your summary edits before deploying.', 'is-err');
                location.hash = 'summariesHeading';
                return;
            }

            var originErr = getLocalApiError();
            if (originErr) {
                setDeployStatus(originErr, 'is-err');
                return;
            }

            btn.disabled = true;
            var prevLabel = btn.textContent;
            btn.textContent = 'Reviewing changes…';
            try {
                var review = await getApi('/api/changes');
                if (review.status !== 200 || !review.data || !review.data.ok) throw new Error('Could not load changes.');
                renderChanges(review.data);
                var approved = await new Promise(function (resolve) {
                    var dialog = document.createElement('dialog');
                    dialog.className = 'ui-deploy-review';
                    dialog.setAttribute('aria-labelledby', 'deployReviewTitle');
                    dialog.innerHTML = '<h2 id="deployReviewTitle">Review deployment</h2><p>This will rebuild the site, commit changes and push to GitHub.</p>' +
                        document.getElementById('changesPanel').innerHTML +
                        '<form method="dialog" class="ui-actions"><button class="ui-button ui-button-secondary" value="cancel" autofocus>Cancel</button><button class="ui-button" value="deploy">Confirm deployment</button></form>';
                    document.body.appendChild(dialog);
                    dialog.addEventListener('close', function () {
                        var confirmed = dialog.returnValue === 'deploy';
                        dialog.remove(); resolve(confirmed);
                    }, { once: true });
                    dialog.showModal();
                });
                if (!approved) {
                    btn.disabled = false; btn.textContent = prevLabel;
                    setDeployStatus('Deployment cancelled.', '');
                    btn.focus();
                    return;
                }
            } catch (error) {
                btn.disabled = false; btn.textContent = prevLabel;
                setDeployStatus(error.message || 'Could not review changes.', 'is-err');
                return;
            }
            btn.textContent = 'Deploying…';
            setDeployStatus('Scanning source, rebuilding, then pushing…', 'is-busy');

            postApi('/api/deploy')
                .then(function (result) {
                    var data = result.data || {};
                    if (result.status === 200 && data.ok) {
                        setDeployStatus(data.message || 'Deployed.', 'is-ok');
                    } else {
                        setDeployStatus(data.message || ('Deploy failed (HTTP ' + result.status + ').'), 'is-err');
                    }
                })
                .catch(function (err) {
                    setDeployStatus(
                        'Cannot reach local server at ' + location.origin +
                        '. Start it with: python scripts\\serve.py then open http://localhost:8000/admin-panel.html (' +
                        (err && err.message ? err.message : 'network error') + ')',
                        'is-err'
                    );
                })
                .then(function () {
                    btn.disabled = false;
                    btn.textContent = prevLabel;
                });
        });
    }

    function setupChangesButton() {
        var btn = document.getElementById('changesBtn');
        if (!btn || btn._listenerAdded) return;
        btn._listenerAdded = true;
        btn.addEventListener('click', function () {
            if (btn.disabled) return;

            var originErr = getLocalApiError();
            if (originErr) {
                setDeployStatus(originErr, 'is-err');
                return;
            }

            btn.disabled = true;
            var prevLabel = btn.textContent;
            btn.textContent = 'Checking…';
            setDeployStatus('Checking source and git changes…', 'is-busy');

            getApi('/api/changes')
                .then(function (result) {
                    var data = result.data || {};
                    if (result.status === 200 && data.ok) {
                        renderChanges(data);
                        setDeployStatus(
                            (data.sourceCount || 0) + ' source change(s), ' +
                            ((data.gitChanges || []).length) + ' git path(s) since last build.',
                            'is-ok'
                        );
                    } else {
                        setDeployStatus(data.message || ('Check failed (HTTP ' + result.status + ').'), 'is-err');
                    }
                })
                .catch(function (err) {
                    setDeployStatus(
                        'Cannot reach local server at ' + location.origin +
                        '. Start it with: python scripts\\serve.py then open http://localhost:8000/admin-panel.html (' +
                        (err && err.message ? err.message : 'network error') + ')',
                        'is-err'
                    );
                })
                .then(function () {
                    btn.disabled = false;
                    btn.textContent = prevLabel;
                });
        });
    }

    function loadDocuments() {
        var originErr = getLocalApiError();
        if (originErr) {
            document.getElementById('docsContainer').innerHTML = '<p>' + escapeHtml(originErr) + '</p>';
            return;
        }

        getApi('/api/documents')
            .then(function (result) {
                if (result.status !== 200 || !result.data || !result.data.ok) {
                    var msg = (result.data && (result.data.message || result.data.error)) ||
                        ('HTTP ' + result.status);
                    if (result.status === 403) {
                        msg = 'Forbidden (403): ' + msg +
                            '. Token missing/invalid — reopen the panel via python scripts\\serve.py';
                    }
                    throw new Error(msg);
                }
                var docs = result.data.documents || [];
                if (!docs.length) {
                    document.getElementById('docsContainer').innerHTML =
                        '<p style="min-height:72px;">No documents in index. Source index: ' +
                        escapeHtml(result.data.source || 'unknown') +
                        '. Run a rebuild from the server or scripts/build.py.</p>';
                    return;
                }
                window.__allDocs = docs;
                // Sync categories onto docs from assignments cache
                docs.forEach(function (d) {
                    d.categories = currentCategoriesFor(d);
                    d.category = d.categories.length ? d.categories[0] : 'uncategorized';
                });
                applyFiltersAndRender();
                setupControls();
                refreshCategoryCounts();
            })
            .catch(function (err) {
                document.getElementById('docsContainer').innerHTML =
                    '<p style="min-height:72px;">Error loading documents: ' + escapeHtml(err && err.message) + '</p>';
            });
    }

    function setupControls() {
        var filterBox = document.getElementById('filterBox');
        if (!filterBox._listenerAdded) {
            filterBox._listenerAdded = true;
            filterBox.addEventListener('input', function (e) {
                currentSearchQuery = e.target.value.toLowerCase();
                titleRawQuery = e.target.value || '';
                applyFiltersAndRender();
            });
        }

        var contentBox = document.getElementById('contentBox');
        if (contentBox && !contentBox._listenerAdded) {
            contentBox._listenerAdded = true;
            contentBox.addEventListener('input', function (e) {
                currentContentQuery = e.target.value.toLowerCase();
                fullRawQuery = e.target.value || '';
                window.__contentIds = null;
                var q = (e.target.value || '').trim();
                if (window.ArSearch && q.length >= 2) {
                    window.ArSearch.loadFullIndex().then(function (full) {
                        // Drop stale responses: only the latest query may render.
                        if ((contentBox.value || '').trim() !== q) return;
                        var ids = {};
                        window.ArSearch.matchContent(q, full).forEach(function (i) {
                            var d = full.docs[i];
                            if (d && d.id) ids[d.id] = true;
                        });
                        window.__contentIds = ids;
                        applyFiltersAndRender();
                    }).catch(function () {});
                }
                applyFiltersAndRender();
            });
        }

        var btnAll = document.getElementById('btnAll');
        var btnCompleted = document.getElementById('btnCompleted');
        var btnHidden = document.getElementById('btnHidden');
        var btnUncat = document.getElementById('btnUncat');

        if (!btnAll._listenerAdded) {
            btnAll._listenerAdded = true;
            btnAll.addEventListener('click', function () {
                btnAll.classList.add('active');
                filterCompletedActive = false;
                filterHiddenActive = false;
                filterUncategorizedActive = false;
                btnCompleted.classList.remove('active');
                btnHidden.classList.remove('active');
                if (btnUncat) btnUncat.classList.remove('active');
                applyFiltersAndRender();
            });
        }

        if (!btnCompleted._listenerAdded) {
            btnCompleted._listenerAdded = true;
            btnCompleted.addEventListener('click', function () {
                filterCompletedActive = !filterCompletedActive;
                if (filterCompletedActive) {
                    btnCompleted.classList.add('active');
                    btnAll.classList.remove('active');
                } else {
                    btnCompleted.classList.remove('active');
                }
                applyFiltersAndRender();
            });
        }

        if (!btnHidden._listenerAdded) {
            btnHidden._listenerAdded = true;
            btnHidden.addEventListener('click', function () {
                filterHiddenActive = !filterHiddenActive;
                if (filterHiddenActive) {
                    btnHidden.classList.add('active');
                    btnAll.classList.remove('active');
                } else {
                    btnHidden.classList.remove('active');
                }
                applyFiltersAndRender();
            });
        }

        if (btnUncat && !btnUncat._listenerAdded) {
            btnUncat._listenerAdded = true;
            btnUncat.addEventListener('click', function () {
                filterUncategorizedActive = !filterUncategorizedActive;
                if (filterUncategorizedActive) {
                    btnUncat.classList.add('active');
                    btnAll.classList.remove('active');
                } else {
                    btnUncat.classList.remove('active');
                }
                applyFiltersAndRender();
            });
        }
    }

    function applyFiltersAndRender() {
        var docs = window.__allDocs || [];

        if (currentSearchQuery) {
            docs = docs.filter(function (d) {
                return (d.title && d.title.toLowerCase().includes(currentSearchQuery));
            });
        }

        if (currentContentQuery) {
            docs = docs.filter(function (d) {
                var cats = currentCategoriesFor(d);
                var catLabels = cats.map(function (c) {
                    return (c || '') + ' ' + (categoryLabelMap[c] || '');
                }).join(' ');
                return (d.title && d.title.toLowerCase().includes(currentContentQuery)) ||
                       (d.id && d.id.toLowerCase().includes(currentContentQuery)) ||
                       (d.author && d.author.toLowerCase().includes(currentContentQuery)) ||
                       catLabels.toLowerCase().includes(currentContentQuery) ||
                       (window.__contentIds && d.id && window.__contentIds[d.id]);
            });
        }

        if (categoryFilterValue) {
            docs = docs.filter(function (d) {
                if (categoryFilterValue === 'uncategorized') {
                    return currentCategoriesFor(d).length === 0;
                }
                return currentCategoriesFor(d).indexOf(categoryFilterValue) !== -1;
            });
        }

        var btnAllActive = document.getElementById('btnAll').classList.contains('active');

        docs = docs.filter(function (d) {
            var isCompleted = !!(d.completed || false);
            var isHidden = !!(d.hidden || false);
            var isUncat = currentCategoriesFor(d).length === 0;

            if (filterUncategorizedActive) {
                return isUncat;
            }

            if (btnAllActive) {
                return true;
            }
            if (!filterCompletedActive && !filterHiddenActive) {
                return !isCompleted && !isHidden;
            }
            if (filterCompletedActive && filterHiddenActive) {
                return isCompleted && isHidden;
            }
            if (filterCompletedActive) {
                return isCompleted;
            }
            if (filterHiddenActive) {
                return isHidden;
            }
            return !isCompleted && !isHidden;
        });

        renderDocs(docs);
    }

    function openDoc(htmlPath) {
        var path = safePath(htmlPath);
        if (path && path !== '#') window.open(path, '_blank');
    }

    function uniqueWords(q) {
        if (!window.ArSearch) return [];
        var out = [];
        window.ArSearch.tokenize(q || '').forEach(function (w) {
            if (out.indexOf(w) === -1) out.push(w);
        });
        return out;
    }

    function hlHtml(text, query) {
        var safe = escapeHtml(text == null ? '' : text);
        if (!window.ArSearch) return safe;
        var words = uniqueWords(query);
        if (!words.length) return safe;
        var ranges = window.ArSearch.findRanges(String(text || ''), words);
        if (!ranges.length) return safe;
        var out = '', pos = 0, t = String(text || '');
        ranges.forEach(function (r) {
            out += escapeHtml(t.slice(pos, r[0])) + '<mark>' + escapeHtml(t.slice(r[0], r[1])) + '</mark>';
            pos = r[1];
        });
        return out + escapeHtml(t.slice(pos));
    }

    function activeHlQuery() {
        return ((titleRawQuery || '') + ' ' + (fullRawQuery || '')).trim();
    }

    var __textCache = {};
    function fillContentSnippets() {
        var box = document.getElementById('contentBox');
        var q = (fullRawQuery || '').trim();
        if (!box || !q || q.length < 2 || !window.ArSearch) return;
        var words = uniqueWords(q);
        if (!words.length) return;
        var els = Array.prototype.slice.call(
            document.querySelectorAll('.doc-snippet:not([data-loaded="1"])'), 0, 30);
        els.forEach(function (el) {
            var docPath = el.getAttribute('data-doc-path');
            var stamp = q;
            function done(html) {
                if (!document.contains(el)) return;
                if (((document.getElementById('contentBox') || {}).value || '').trim() !== stamp) return;
                el.innerHTML = html;
                el.setAttribute('data-loaded', '1');
            }
            function snippetFrom(text) {
                var ranges = window.ArSearch.findRanges(text, words);
                if (!ranges.length) return '';
                var r0 = ranges[0], R = 60;
                var start = Math.max(0, r0[0] - R), end = Math.min(text.length, r0[1] + R);
                while (start > 0 && !/\s/.test(text[start - 1])) start--;
                while (end < text.length && !/\s/.test(text[end])) end++;
                return hlHtml(text.slice(start, end), q);
            }
            if (__textCache[docPath] !== undefined) {
                var cached = __textCache[docPath];
                done(cached ? snippetFrom(cached) : '');
                return;
            }
            fetch(docPath).then(function (r) {
                if (!r.ok) throw new Error('HTTP ' + r.status);
                return r.text();
            }).then(function (html) {
                var d = new DOMParser().parseFromString(html, 'text/html');
                var a = d.querySelector('.document-content');
                var t = a ? (a.textContent || '').replace(/\s+/g, ' ').trim() : '';
                __textCache[docPath] = t;
                done(t ? snippetFrom(t) : '');
            }).catch(function () {
                __textCache[docPath] = '';
                done('');
            });
        });
    }

    function renderDocs(docs) {
        var container = document.getElementById('docsContainer');
        if (docs.length === 0) {
            container.innerHTML = '<p style="min-height:72px;">No documents found.</p>';
            return;
        }

        var popHtml = categoryOptionGroupsHtml();
        var html = '';
        docs.forEach(function (doc) {
            var isCompleted = !!(doc.completed || false);
            var isHidden = !!(doc.hidden || false);
            var link = escapeHtml(safePath(doc.html_path || ''));
            var cats = currentCategoriesFor(doc);
            var isAssigned = cats.length > 0;
            var trayId = 'cat-tray-' + escapeHtml(doc.id);

            html += '<div class="doc-item' + (isHidden ? ' hidden-doc' : '') +
                '" data-doc-id="' + escapeHtml(doc.id) +
                '" data-doc-link="' + link +
                '" role="article">' +
                '<strong>ID:</strong> ' + escapeHtml(doc.id) + ' | ' +
                '<strong>Title:</strong> ' + hlHtml(doc.title || 'N/A', activeHlQuery()) + ' | ' +
                '<strong>Author:</strong> ' + escapeHtml(doc.author || 'N/A') + '<br>' +
                ((window.__contentIds && doc.id && window.__contentIds[doc.id])
                    ? '<div class="doc-snippet" data-snippet-for="' + escapeHtml(doc.id) + '"'
                      + ' data-doc-path="' + escapeHtml(safePath(doc.html_path || '')) + '">…</div>'
                    : '') +
                '<span class="status-badge ' + (isCompleted ? 'completed-on">✓ مكتمل' : 'completed-off">○ قيد الترجمة') + '</span> ' +
                '<span class="status-badge ' + (isHidden ? 'hidden-on">Hidden' : 'hidden-off">Visible') + '</span>' +
                '<div class="cat-multi" data-doc-id="' + escapeHtml(doc.id) + '">' +
                    '<div class="doc-meta">' +
                        '<div class="cat-chips' + (isAssigned ? ' has-cats' : ' none') +
                            '" data-doc-id="' + escapeHtml(doc.id) + '" aria-live="polite">' +
                            chipsInnerHtml(doc.id, cats) +
                        '</div>' +
                        '<button type="button" class="cat-trigger" data-doc-id="' + escapeHtml(doc.id) + '" ' +
                            'aria-expanded="false" aria-controls="' + trayId + '" ' +
                            'aria-label="تعديل فئات المستند ' + escapeHtml(doc.id) + '">' +
                            '<span class="cat-trigger-text">الفئات</span>' +
                            '<span class="cat-trigger-caret" aria-hidden="true">▾</span>' +
                        '</button>' +
                        '<span class="cat-save-status" data-doc-id="' + escapeHtml(doc.id) + '" aria-live="polite"></span>' +
                        '<button type="button" class="admin-btn admin-btn-secondary" ' +
                            'data-doc-open="' + link + '" style="padding:0.3rem 0.7rem;font-size:0.88rem;">فتح</button>' +
                        '<button type="button" class="admin-btn admin-btn-primary" ' +
                            'data-update-doc="' + escapeHtml(doc.id || '') + '" style="padding:0.3rem 0.7rem;font-size:0.88rem;margin-left:0.3rem;">Update &amp; publish</button>' +
                    '</div>' +
                    '<div class="cat-tray" id="' + trayId + '" hidden data-doc-id="' + escapeHtml(doc.id) + '" ' +
                        'role="group" aria-label="اختيار فئات ' + escapeHtml(doc.id) + '">' +
                        '<div class="cat-tray-body">' + popHtml + '</div>' +
                        '<div class="cat-tray-footer">' +
                            '<button type="button" class="cat-clear" data-doc-id="' + escapeHtml(doc.id) + '">مسح الكل</button>' +
                            '<button type="button" class="cat-done" data-doc-id="' + escapeHtml(doc.id) + '">تم</button>' +
                        '</div>' +
                    '</div>' +
                '</div>' +
                '</div>';
        });
        container.innerHTML = html;
        docs.forEach(function (doc) {
            syncPopoverState(doc.id, currentCategoriesFor(doc));
        });
        fillContentSnippets();
    }

    function syncPopoverState(docId, cats) {
        var multi = document.querySelector('.cat-multi[data-doc-id="' + docId + '"]');
        var tray = multi ? multi.querySelector('.cat-tray') : null;
        if (!tray) return;
        var set = {};
        (cats || []).forEach(function (c) { set[c] = true; });
        tray.querySelectorAll('.cat-opt').forEach(function (btn) {
            var on = !!set[btn.getAttribute('data-slug')];
            btn.setAttribute('aria-checked', on ? 'true' : 'false');
            btn.classList.toggle('selected', on);
        });
    }

    function getSelectedCatsFromPopover(trayEl) {
        var cats = [];
        trayEl.querySelectorAll('.cat-opt.selected').forEach(function (btn) {
            cats.push(btn.getAttribute('data-slug'));
        });
        return cats;
    }

    document.addEventListener('click', function (e) {
        var t = e.target;
        if (!t || !t.closest) return;

        var trigger = t.closest('.cat-trigger');
        if (trigger) {
            e.preventDefault();
            e.stopPropagation();
            var multi = trigger.closest('.cat-multi');
            var tray = multi ? multi.querySelector('.cat-tray') : null;
            if (!tray) return;
            if (tray.classList.contains('open')) {
                closeCatTray(trigger);
            } else {
                openCatTray(trigger);
            }
            return;
        }

        var opt = t.closest('.cat-opt');
        if (opt) {
            e.preventDefault();
            e.stopPropagation();
            var on = opt.getAttribute('aria-checked') === 'true';
            opt.setAttribute('aria-checked', on ? 'false' : 'true');
            opt.classList.toggle('selected', !on);
            var multiO = opt.closest('.cat-multi');
            var docIdO = multiO ? multiO.getAttribute('data-doc-id') : null;
            if (docIdO) {
                var trayO = multiO.querySelector('.cat-tray');
                saveCategories(docIdO, getSelectedCatsFromPopover(trayO), trayO);
            }
            return;
        }

        var clearBtn = t.closest('.cat-clear');
        if (clearBtn) {
            e.preventDefault();
            e.stopPropagation();
            var multiC = clearBtn.closest('.cat-multi');
            var trayC = multiC ? multiC.querySelector('.cat-tray') : null;
            if (trayC) {
                trayC.querySelectorAll('.cat-opt.selected').forEach(function (b) {
                    b.setAttribute('aria-checked', 'false');
                    b.classList.remove('selected');
                });
                saveCategories(clearBtn.getAttribute('data-doc-id'), [], trayC);
            }
            return;
        }

        var doneBtn = t.closest('.cat-done');
        if (doneBtn) {
            e.preventDefault();
            e.stopPropagation();
            var multiD = doneBtn.closest('.cat-multi');
            if (multiD) {
                var trg = multiD.querySelector('.cat-trigger');
                if (trg) closeCatTray(trg);
            }
            return;
        }

        // Click outside any tray closes open trays
        if (!t.closest('.cat-tray') && !t.closest('.cat-trigger')) {
            closeAllCatPopovers(null);
        }

        var openBtn = t.closest('[data-doc-open]');
        if (openBtn) {
            e.preventDefault();
            openDoc(openBtn.getAttribute('data-doc-open'));
            return;
        }

        if (t.closest('.cat-multi, .cat-chips, .cat-save-status, .cat-badge, select, option, label, button')) {
            return;
        }

        var item = t.closest('.doc-item[data-doc-link]');
        if (item) openDoc(item.getAttribute('data-doc-link'));
    });

    document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape') {
            var openTray = document.querySelector('.cat-tray.open');
            if (openTray) {
                var owner = openTray.closest('.cat-multi');
                if (owner) {
                    var trgE = owner.querySelector('.cat-trigger');
                    if (trgE) closeCatTray(trgE);
                }
            }
            return;
        }
        if (e.key !== 'Enter' && e.key !== ' ') return;
        var t = e.target;
        if (t && t.closest && t.closest('.cat-multi, select, option, label, button, input, textarea')) return;
        var item = t && t.closest ? t.closest('.doc-item[data-doc-link]') : null;
        if (item) {
            e.preventDefault();
            openDoc(item.getAttribute('data-doc-link'));
        }
    });

    function pinAdminToolbar() {
        var bar = document.querySelector('.admin-toolbar');
        var header = document.querySelector('.site-header');
        if (!bar || !header || !header.getBoundingClientRect) {
            return;
        }
        bar.style.setProperty('--admin-toolbar-top',
            Math.ceil(header.getBoundingClientRect().height) + 'px');
    }
    window.addEventListener('resize', pinAdminToolbar);
    if (document.fonts && document.fonts.ready) {
        document.fonts.ready.then(pinAdminToolbar);
    }
    function setupSchedulePanel() {
        var dayEl = document.getElementById('schedDay');
        var timeEl = document.getElementById('schedTime');
        var btn = document.getElementById('schedSave');
        var lastEl = document.getElementById('lastDeploy');
        var nextEl = document.getElementById('nextDeploy');
        var statusEl = document.getElementById('schedStatus');
        if (!dayEl || !timeEl || !btn || btn._listenerAdded) return;
        function say(msg, cls) {
            if (!statusEl) return;
            statusEl.textContent = msg || '';
            statusEl.className = 'cat-save-status' + (cls ? ' ' + cls : '');
        }
        getApi('/api/weekly-status').then(function (result) {
            var data = result.data || {};
            if (result.status === 200 && data.ok) {
                if (lastEl) lastEl.textContent = data.last_deploy || 'unknown';
                if (nextEl) nextEl.textContent = data.task ? (data.next_run || 'scheduled') : 'not scheduled';
            }
        }).catch(function () {});
        btn._listenerAdded = true;
        btn.addEventListener('click', function () {
            say('Saving.');
            postApi('/api/weekly-schedule', { day: dayEl.value, time: timeEl.value }).then(function (result) {
                var data = result.data || {};
                if (result.status === 200 && data.ok) {
                    if (nextEl && data.next_run) nextEl.textContent = data.next_run;
                    say(data.message || 'Saved.', 'ok');
                } else {
                    say(data.message || 'Save failed.', 'err');
                }
            }).catch(function () { say('Cannot reach server.', 'err'); });
        });
    }
    function setupLiveLog() {
        var btn = document.getElementById('liveLogToggle');
        var panel = document.getElementById('liveLogPanel');
        if (!btn || !panel || btn._listenerAdded) return;
        btn._listenerAdded = true;
        btn.addEventListener('click', function () {
            var open = panel.hidden === false;
            panel.hidden = open;
            btn.setAttribute('aria-expanded', String(!open));
            if (!open) {
                pollLiveLog();
            } else {
                if (btn._pollTimer) clearInterval(btn._pollTimer);
            }
        });
        function pollLiveLog() {
            if (btn._pollTimer) clearInterval(btn._pollTimer);
            function tick() {
                if (panel.hidden !== false) {
                    if (btn._pollTimer) clearInterval(btn._pollTimer);
                    return;
                }
                window.__adminApi.getApi('/api/build-status').then(function (res) {
                    var d = (res && res.data) || {};
                    var msg = '';
                    msg += '<strong>Running:</strong> ' + (d.running ? 'Yes' : 'No') + ' | ';
                    msg += '<strong>Last result:</strong> ' + (d.last_result === true ? 'OK' : (d.last_result === false ? 'Failed' : 'None')) + ' | ';
                    msg += '<strong>Started:</strong> ' + (d.started_at || '-') + ' | ';
                    msg += '<strong>Finished:</strong> ' + (d.finished_at || '-') + '<br>';
                    if (d.last_message) {
                        msg += '<pre style="font-size:0.8rem;background:#f8f9fa;padding:0.5rem;border-radius:4px;margin-top:0.5rem;overflow:auto;max-height:200px;">' + String(d.last_message || '').replace(/</g, '&lt;').replace(/>/g, '&gt;') + '</pre>';
                    }
                    panel.innerHTML = msg || '<em>Waiting for first poll…</em>';
                }).catch(function () {
                    panel.innerHTML = '<span style="color:#dc3545;">Cannot reach server.</span>';
                });
            }
            tick();
            btn._pollTimer = setInterval(tick, 3000);
        }
    }

    function setupUpdateDocButtons() {
        document.body.addEventListener('click', function (e) {
            var btn = e.target.closest ? e.target.closest('[data-update-doc]') : null;
            if (!btn) return;
            e.preventDefault();
            e.stopPropagation();
            var docId = btn.getAttribute('data-update-doc');
            if (!docId) return;
            btn.disabled = true;
            var prevText = btn.textContent;
            btn.textContent = 'Updating…';
            window.__adminApi.postApi('/api/update-doc', { docId: docId }).then(function (res) {
                var d = (res && res.data) || {};
                if (res.status === 202 && d.ok) {
                    btn.textContent = 'Started';
                    setTimeout(function () { btn.textContent = prevText; btn.disabled = false; }, 3000);
                } else {
                    btn.textContent = 'Failed';
                    btn.disabled = false;
                }
            }).catch(function () {
                btn.textContent = 'Failed';
                btn.disabled = false;
            });
        });
    }

    document.addEventListener('DOMContentLoaded', function () {
        setupAdminTasks();
        pinAdminToolbar();
        document.getElementById('adminContent').style.display = 'block';
        setupDeployButton();
        setupChangesButton();
        setupSchedulePanel();
        loadCategories().then(function () {
            loadDocuments();
        });
        setupLiveLog();
        setupUpdateDocButtons();
    });
})();

// --- Summaries Editor ---
(function () {
    var summariesContainer = document.getElementById('summariesList');
    var filterInput = document.getElementById('summariesFilter');
    var countEl = document.getElementById('summariesCount');
    var regenAllBtn = document.getElementById('regenerateAllBtn');
    var saveAllBtn = document.getElementById('saveAllBtn');

    if (!summariesContainer) return;

    var allSummaries = [];

    function setStatus(element, message, state) {
        if (!element) return;
        element.textContent = message;
        element.className = 'save-status' + (state ? ' ' + state : '');
        element.setAttribute('role', 'status');
    }

    function isEdited(card) {
        var doc = allSummaries.find(function (item) { return String(item.id) === card.dataset.docId; });
        if (!doc) return false;
        return card.querySelector('.desc-textarea').value.trim() !== (doc.description || '').trim() ||
            card.querySelector('.ai-textarea').value.trim() !== (doc.ai_summary || '').trim();
    }

    window.__adminHasUnsavedSummaries = function () {
        return Array.from(summariesContainer.querySelectorAll('.summaries-card')).some(isEdited);
    };
    window.addEventListener('beforeunload', function (event) {
        if (!window.__adminHasUnsavedSummaries()) return;
        event.preventDefault();
        event.returnValue = '';
    });

    function escapeHtml(s) {
        return String(s == null ? '' : s)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
    }

    function safePath(p) {
        p = String(p == null ? '' : p).trim();
        if (!p) return '#';
        if (p.charAt(0) === '#') return p;
        var lower = p.toLowerCase();
        if (lower.indexOf('javascript:') === 0 ||
            lower.indexOf('data:') === 0 ||
            lower.indexOf('vbscript:') === 0) {
            return '#';
        }
        if (/^[a-z][a-z0-9+.\-]*:/i.test(p)) {
            return (/^https?:/i.test(p)) ? p : '#';
        }
        return p;
    }

    function charInfo(text, limit) {
        var val = String(text || '');
        var len = val.length;
        var cls = len > limit ? 'err' : (len > limit * 0.85 ? 'warn' : '');
        return { len: len, cls: cls, ok: len <= limit && val.trim() !== '' };
    }

    function loadSummaries() {
        window.__adminApi.getApi('/api/documents').then(function (result) {
            if (result.status !== 200 || !result.data || !result.data.ok) {
                summariesContainer.innerHTML = '<p style="color:#dc3545;">Failed to load documents.</p>';
                return;
            }
            allSummaries = result.data.documents || [];
            renderSummaries(allSummaries);
        }).catch(function () {
            summariesContainer.innerHTML = '<p style="color:#dc3545;">Network error loading documents.</p>';
        });
    }

    function updateCounter(ta, limit) {
        if (!ta) return;
        var row = ta.closest('.desc-row, .ai-row');
        var counter = row ? row.querySelector('.char-count') : null;
        if (counter) {
            var info = charInfo(ta.value, limit);
            counter.textContent = info.len + '/' + limit;
            counter.className = 'char-count' + (info.cls ? ' ' + info.cls : '');
        }
    }

    function bindCardEvents(doc) {
        var card = summariesContainer.querySelector('.summaries-card[data-doc-id="' + escapeHtml(doc.id) + '"]');
        if (!card) return;

        var descTa = card.querySelector('.desc-textarea');
        var aiTa = card.querySelector('.ai-textarea');
        if (descTa) descTa.setAttribute('aria-label', 'وصف المقال: ' + (doc.title || doc.id));
        if (aiTa) aiTa.setAttribute('aria-label', 'ملخص المقال: ' + (doc.title || doc.id));
        var announcement = card.querySelector('.save-status');
        if (announcement) announcement.setAttribute('role', 'status');
        var saveBtn = card.querySelector('.btn-save');
        var regenBtn = card.querySelector('.btn-regen');
        var clearBtn = card.querySelector('.btn-clear');
        var statusEl = card.querySelector('.save-status');

        function refreshSaveState() {
            if (!saveBtn) return;
            var dOk = !descTa || charInfo(descTa.value, 200).ok;
            var aOk = !aiTa || charInfo(aiTa.value, 400).ok;
            saveBtn.disabled = !(dOk && aOk);
            updateCounter(descTa, 200);
            updateCounter(aiTa, 400);
        }

        if (descTa) descTa.addEventListener('input', refreshSaveState);
        if (aiTa) aiTa.addEventListener('input', refreshSaveState);
        refreshSaveState();

        if (saveBtn) {
            saveBtn.addEventListener('click', function () {
                saveSummary(doc.id,
                    descTa ? descTa.value.trim() : '',
                    aiTa ? aiTa.value.trim() : '',
                    statusEl, saveBtn);
            });
        }
        if (regenBtn) {
            regenBtn.addEventListener('click', function () {
                regenerateSummary(doc, regenBtn, aiTa);
            });
        }
        if (clearBtn) {
            clearBtn.addEventListener('click', function () {
                if (!confirm('مسح ملخص الذكاء الاصطناعي لهذا المقال؟')) return;
                clearSummary(doc.id, aiTa, statusEl);
            });
        }
    }

    function renderSummaries(docs) {
        if (!docs.length) {
            summariesContainer.innerHTML = '<p style="text-align:center;color:var(--text-muted);">لا توجد مستندات.</p>';
            if (countEl) countEl.textContent = '0';
            return;
        }
        var html = '';
        docs.forEach(function (doc) {
            var desc = doc.description || '';
            var ai = doc.ai_summary || '';
            var htmlPath = escapeHtml(safePath(doc.html_path || '#'));

            html += '<div class="summaries-card" data-doc-id="' + escapeHtml(doc.id) + '">';
            html += '<header>';
            html += '<span class="card-title">' + escapeHtml(doc.title || 'بدون عنوان') + '</span>';
            html += '<span class="card-author">' + escapeHtml(doc.author || 'غير معروف') + '</span>';
            html += '<span class="card-id">' + escapeHtml(doc.id) + '</span>';
            html += '<div class="card-status">';
            html += '<span class="status-badge ' + (doc.completed ? 'completed-on' : 'completed-off') + '">' + (doc.completed ? '✓ مكتمل' : '○ قيد الترجمة') + '</span>';
            html += '<span class="status-badge ' + (doc.hidden ? 'hidden-on' : 'hidden-off') + '">' + (doc.hidden ? 'مخفي' : 'مرئي') + '</span>';
            html += '</div>';
            html += '</header>';

            html += '<div class="desc-row">';
            html += '<span class="desc-label">الوصف (الجملة الأولى) <span class="char-count">0/200</span></span>';
            html += '<textarea class="desc-textarea" maxlength="200" rows="2" placeholder="الجملة الأولى من المقال...">' + escapeHtml(desc) + '</textarea>';
            html += '</div>';

            html += '<div class="ai-row">';
            html += '<span class="desc-label">ملخص الذكاء الاصطناعي <span class="char-count">0/400</span></span>';
            html += '<textarea class="ai-textarea" maxlength="400" rows="4" placeholder="اكتب أو أعد توليد ملخص الذكاء الاصطناعي...">' + escapeHtml(ai) + '</textarea>';
            html += '</div>';

            html += '<div class="card-actions">';
            html += '<button type="button" class="admin-btn btn-save" disabled>حفظ</button>';
            html += '<button type="button" class="admin-btn btn-regen" data-doc-path="' + htmlPath + '">إعادة توليد بالذكاء</button>';
            html += '<button type="button" class="admin-btn btn-clear">مسح الملخص</button>';
            html += '<span class="save-status"></span>';
            html += '</div>';
            html += '</div>';
        });
        summariesContainer.innerHTML = html;

        if (countEl) countEl.textContent = docs.length + ' مستند';
        if (regenAllBtn) {
            regenAllBtn.style.display = docs.some(function (d) { return !d.ai_summary; }) ? 'inline-block' : 'none';
        }

        docs.forEach(bindCardEvents);
    }

    function filterSummaries() {
        var q = (filterInput ? filterInput.value : '').trim().toLowerCase();
        var visible = 0;
        summariesContainer.querySelectorAll('.summaries-card').forEach(function (card) {
            var title = card.querySelector('.card-title').textContent;
            var author = card.querySelector('.card-author').textContent;
            card.hidden = (title + ' ' + author).toLowerCase().indexOf(q) === -1;
            if (!card.hidden) visible++;
        });
        if (countEl) countEl.textContent = visible + ' مستند';
    }

    function saveSummary(docId, description, aiSummary, statusEl, saveBtn) {
        if (statusEl) { statusEl.textContent = 'جاري الحفظ...'; statusEl.className = 'save-status'; }
        if (saveBtn) saveBtn.disabled = true;

        window.__adminApi.postApi('/api/summaries', { docId: docId, description: description, ai_summary: aiSummary }).then(function (result) {
            if (result.status === 200 && result.data && result.data.ok) {
                if (statusEl) { statusEl.textContent = 'تم الحفظ ✓'; statusEl.className = 'save-status ok'; }
                var doc = allSummaries.find(function (d) { return String(d.id) === String(docId); });
                if (doc) {
                    doc.description = description;
                    if (aiSummary) doc.ai_summary = aiSummary;
                    else if ('ai_summary' in doc) doc.ai_summary = '';
                }
            } else {
                var msg = (result.data && result.data.message) || 'فشل الحفظ';
                if (statusEl) { statusEl.textContent = msg; statusEl.className = 'save-status err'; }
            }
            if (saveBtn) saveBtn.disabled = false;
        }).catch(function () {
            if (statusEl) { statusEl.textContent = 'تعذر الاتصال بالخادم'; statusEl.className = 'save-status err'; }
            if (saveBtn) saveBtn.disabled = false;
        });
    }

    function regenerateSummary(doc, btn, ta) {
        if (!btn || !ta) return;
        btn.disabled = true;
        var oldText = btn.textContent;
        btn.textContent = 'جاري التوليد...';

        window.__adminApi.postApi('/api/ai-summarize', { docId: doc.id }).then(function (result) {
            if (result.status === 200 && result.data && result.data.ok) {
                ta.value = result.data.summary || '';
                ta.dispatchEvent(new Event('input', { bubbles: true }));
            } else {
                var msg = (result.data && result.data.message) || 'فشل التوليد';
                alert('فشل التوليد: ' + msg);
            }
        }).catch(function () {
            alert('تعذر الاتصال بالخادم');
        }).finally(function () {
            btn.disabled = false;
            btn.textContent = oldText;
        });
    }

    function clearSummary(docId, ta, statusEl) {
        if (ta) {
            ta.value = '';
            ta.dispatchEvent(new Event('input', { bubbles: true }));
        }
        saveSummary(docId, '', '', statusEl, null);
    }

    if (filterInput) {
        var filterTimer = null;
        filterInput.addEventListener('input', function () {
            clearTimeout(filterTimer);
            filterTimer = setTimeout(filterSummaries, 150);
        });
    }

    if (regenAllBtn) {
        regenAllBtn.addEventListener('click', function () {
            if (!confirm('توليد ملخصات لجميع المقالات التي لا تملك ملخصاً؟ قد يستغرق وقتاً.')) return;
            var missing = allSummaries.filter(function (d) { return !d.ai_summary; });
            if (!missing.length) return;
            var i = 0;
            regenAllBtn.disabled = true;
            regenAllBtn.textContent = 'جاري التوليد...';
            function processNext() {
                if (i >= missing.length) {
                    regenAllBtn.disabled = false;
                    regenAllBtn.textContent = 'توليد كل الناقص';
                    return;
                }
                regenAllBtn.textContent = 'توليد ' + (i + 1) + '/' + missing.length;
                var doc = missing[i];
                var card = summariesContainer.querySelector('.summaries-card[data-doc-id="' + escapeHtml(doc.id) + '"]');
                var btn = card ? card.querySelector('.btn-regen') : null;
                var ta = card ? card.querySelector('.ai-textarea') : null;
                regenerateSummary(doc, btn, ta);
                i++;
                setTimeout(processNext, 3000);
            }
            processNext();
        });
    }

    var saveAllBtn = document.getElementById('saveAllBtn');
    if (saveAllBtn) {
        saveAllBtn.addEventListener('click', function () {
            if (!confirm('حفظ جميع التعديلات؟ هذا سيحفظ كل مقالة تم تعديلها.')) return;

            saveAllBtn.disabled = true;
            saveAllBtn.textContent = 'حفظ الكل...';

            var toSave = [];
            if (summariesContainer) {
                var cards = summariesContainer.querySelectorAll('.summaries-card');
                cards.forEach(function (card) {
                    if (!isEdited(card)) return;
                    var docId = card.getAttribute('data-doc-id');
                    var descTa = card.querySelector('.desc-textarea');
                    var aiTa = card.querySelector('.ai-textarea');
                    if (!descTa && !aiTa) return;

                    var description = descTa ? descTa.value.trim() : '';
                    var aiSummary = aiTa ? aiTa.value.trim() : '';

                    var descOk = description.match(/[.?!…]$/) !== null || description === '';
                    var aiOk = aiSummary.match(/[.?!…]$/) !== null || aiSummary === '';

                    if (!descOk || !aiOk) {
                        setStatus(card.querySelector('.save-status'), 'أكمل الجملة بعلامة ترقيم قبل الحفظ.', 'err');
                        return;
                    }

                    var statusEl = card.querySelector('.save-status');
                    var saveBtn = card.querySelector('.btn-save');
                    if (!saveBtn) return;

                    toSave.push({
                        docId: docId,
                        description: description,
                        aiSummary: aiSummary,
                        statusEl: statusEl,
                        saveBtn: saveBtn
                    });
                });
            }

            function processNext(i) {
                if (i >= toSave.length) {
                    saveAllBtn.disabled = false;
                    saveAllBtn.textContent = 'حفظ الكل';
                    loadSummaries();
                    return;
                }

                var item = toSave[i];
                var statusEl = item.statusEl;
                var saveBtn = item.saveBtn;

                setStatus(statusEl, 'حفظ...', '');
                saveBtn.disabled = true;

                window.__adminApi.postApi('/api/summaries', {
                    docId: item.docId,
                    description: item.description,
                    ai_summary: item.aiSummary
                }).then(function (result) {
                    if (result.status === 200 && result.data && result.data.ok) {
                        setStatus(statusEl, 'تم الحفظ ✓', 'ok');
                        var doc = allSummaries.find(function (d) { return String(d.id) === String(item.docId); });
                        if (doc) {
                            doc.description = item.description;
                            if (item.aiSummary) doc.ai_summary = item.aiSummary;
                            else if ('ai_summary' in doc) doc.ai_summary = '';
                        }
                    } else {
                        var msg = (result.data && result.data.message) || 'فشل الحفظ';
                        setStatus(statusEl, msg, 'err');
                    }
                    saveBtn.disabled = false;
                }).catch(function () {
                    setStatus(statusEl, 'تعذر الاتصال بالخادم', 'err');
                    saveBtn.disabled = false;
                }).finally(function () {
                    setTimeout(function () {
                        processNext(i + 1);
                    }, 300);
                });
            }

            if (toSave.length) {
                processNext(0);
            } else {
                saveAllBtn.disabled = false;
                saveAllBtn.textContent = 'حفظ الكل';
                alert('لا توجد تعديلات محفوظة لحفظها.');
            }
        });
    }

    function init() {
        loadSummaries();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();

// --- Publish HTML pages kept in author folders (author folder -> /studies/) ---
(function () {
    var listEl = document.getElementById('publishList');
    if (!listEl) return;

    var refreshBtn = document.getElementById('publishRefresh');
    var statusEl = document.getElementById('publishStatus');
    var sourcePathEl = document.getElementById('publishSourcePath');

    var items = [];
    var busy = false;

    function escapeHtml(s) {
        return String(s == null ? '' : s)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
    }

    function setStatus(html, cls) {
        if (!statusEl) return;
        statusEl.innerHTML = html || '';
        statusEl.className = 'pub-status' + (cls ? ' ' + cls : '');
    }

    function fmtSize(bytes) {
        var n = Number(bytes) || 0;
        if (n < 1024) return n + ' B';
        if (n < 1024 * 1024) return (n / 1024).toFixed(0) + ' KB';
        return (n / (1024 * 1024)).toFixed(1) + ' MB';
    }

    function fmtDate(ts) {
        try {
            return new Date(Number(ts) * 1000).toLocaleString('ar', {
                year: 'numeric', month: 'short', day: 'numeric',
                hour: '2-digit', minute: '2-digit'
            });
        } catch (e) {
            return '';
        }
    }

    function badges(item) {
        var out = '';
        if (item.hidden) {
            out += '<span class="pub-badge hidden">مخفي — لن يُنشر</span>';
        }
        out += item.published
            ? '<span class="pub-badge done">منشورة</span>'
            : '<span class="pub-badge new">جديدة</span>';
        out += item.completed
            ? '<span class="pub-badge done">تم</span>'
            : '<span class="pub-badge draft">غير مكتمل</span>';
        return out;
    }

    function rowHtml(item) {
        var meta = [item.author, item.folders, item.filename].filter(Boolean).join(' · ');
        return '' +
            '<div class="pub-item' + (item.published ? ' is-published' : '') +
            '" data-rel="' + escapeHtml(item.rel) + '">' +
                '<div class="pub-main">' +
                    '<span class="pub-title">' + escapeHtml(item.title || item.filename) + badges(item) + '</span>' +
                    '<span class="pub-meta">' + escapeHtml(meta) + ' — ' +
                        escapeHtml(fmtSize(item.size)) + ' — ' + escapeHtml(fmtDate(item.mtime)) + '</span>' +
                '</div>' +
                '<div class="pub-actions">' +
                    '<button type="button" class="admin-btn admin-btn-primary" data-pub-action="publish"' +
                        (item.hidden ? ' disabled title="ملف داخل مجلد مخفي"' : '') + '>' +
                        (item.published ? 'تحديث' : 'نشر') + '</button>' +
                    (item.published && item.published_url
                        ? '<a class="admin-btn admin-btn-secondary" style="text-decoration:none;display:inline-block;"' +
                          ' target="_blank" rel="noopener noreferrer" href="/' + escapeHtml(item.published_url) + '">فتح</a>'
                        : '') +
                '</div>' +
                '<details class="pub-options">' +
                    '<summary>خيارات (العنوان، الوصف، الرابط، التصنيفات)</summary>' +
                    '<div class="pub-fields">' +
                        '<label>العنوان<input data-field="title" value="' + escapeHtml(item.title) + '"></label>' +
                        '<label>الرابط (slug)<input data-field="slug" value="' + escapeHtml(item.slug) + '"></label>' +
                        '<label>المؤلف<input data-field="author" value="' + escapeHtml(item.author) + '"></label>' +
                        '<label class="pub-field-wide">التصنيفات (مفصولة بفاصلة)<input data-field="categories" value="' + escapeHtml((item.published_categories || []).join(', ')) + '" placeholder="mazamir, faith-life"></label>' +
                        '<label class="pub-field-wide">الوصف (حتى ٢٠٠ حرف)<input data-field="description" maxlength="200" value="' + escapeHtml(item.description) + '"></label>' +
                    '</div>' +
                '</details>' +
            '</div>';
    }

    function render() {
        if (!items.length) {
            listEl.innerHTML = '<p class="pub-empty">لا توجد ملفات <code>.html</code> في مجلدات المؤلفين. ' +
                'ضع الصفحة في مجلد المؤلف (المفضّل داخل <code>تم</code>) ثم اضغط «تحديث القائمة».</p>';
            return;
        }
        listEl.innerHTML = items.map(rowHtml).join('');
    }

    function visibleItems() {
        return items.length;
    }

    function load() {
        listEl.innerHTML = '<p class="pub-empty">جارٍ البحث عن ملفات HTML…</p>';
        window.__adminApi.getApi('/api/html-sources').then(function (result) {
            var data = result.data || {};
            if (result.status !== 200 || !data.ok) {
                listEl.innerHTML = '<p class="pub-empty" style="color:#dc3545;">' +
                    escapeHtml(data.message || 'تعذر قراءة مجلد المصادر.') + '</p>';
                return;
            }
            items = data.items || [];
            if (sourcePathEl) sourcePathEl.textContent = 'مجلد المصادر: ' + (data.sourceDir || '');
            render();
            if (refreshBtn) {
                refreshBtn.textContent = 'تحديث القائمة (' + visibleItems() + ')';
            }
        }).catch(function () {
            listEl.innerHTML = '<p class="pub-empty" style="color:#dc3545;">' +
                'تعذر الاتصال بالخادم المحلي.</p>';
        });
    }

    function fieldValue(row, name) {
        var input = row.querySelector('input[data-field="' + name + '"]');
        return input ? input.value.trim() : '';
    }

    function publish(row, button) {
        if (busy) return;
        busy = true;
        var rel = row.getAttribute('data-rel');
        var wasPublished = row.classList.contains('is-published');
        var label = button.textContent;
        button.disabled = true;
        button.textContent = 'جارٍ النشر…';
        setStatus('جارٍ استيراد الصفحة ونشرها…', 'busy');

        var categories = fieldValue(row, 'categories')
            .split(',')
            .map(function (s) { return s.trim(); })
            .filter(Boolean);

        window.__adminApi.postApi('/api/publish-html', {
            file: rel,
            author: fieldValue(row, 'author'),
            title: fieldValue(row, 'title'),
            description: fieldValue(row, 'description'),
            slug: fieldValue(row, 'slug'),
            categories: categories
        }).then(function (result) {
            var data = result.data || {};
            if (result.status === 200 && data.ok) {
                var url = data.url || ('/' + (data.html_path || ''));
                setStatus(
                    'نُشرت الصفحة ✓ ' +
                    '<a href="' + escapeHtml(url) + '" target="_blank" rel="noopener noreferrer">افتحها</a>' +
                    (data.build_started
                        ? ' — يجري بناء الموقع الآن، ثم اضغط «Deploy to GitHub» للنشر.'
                        : ' — سيُبنى الموقع بعد انتهاء البناء الجاري، ثم اضغط «Deploy to GitHub».'),
                    'ok'
                );
                load();
            } else {
                setStatus(escapeHtml(data.message || 'فشل النشر.'), 'err');
                button.disabled = false;
                button.textContent = wasPublished ? 'تحديث' : 'نشر';
            }
        }).catch(function () {
            setStatus('تعذر الاتصال بالخادم المحلي.', 'err');
            button.disabled = false;
            button.textContent = wasPublished ? 'تحديث' : 'نشر';
        }).finally(function () {
            busy = false;
            if (button.isConnected) button.textContent = label;
        });
    }

    listEl.addEventListener('click', function (e) {
        var btn = e.target.closest ? e.target.closest('button[data-pub-action="publish"]') : null;
        if (!btn) return;
        var row = btn.closest('.pub-item');
        if (row) publish(row, btn);
    });

    if (refreshBtn) {
        refreshBtn.addEventListener('click', function () {
            if (busy) return;
            load();
        });
    }

    function init() {
        load();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
