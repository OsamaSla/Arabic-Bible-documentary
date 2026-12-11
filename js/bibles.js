/**
 * Bible book & chapter navigator enhancements (bibles.html).
 * Progressive enhancement only: the page is fully usable without JS
 * (details elements toggle natively, anchors navigate to sections).
 * Adds: hash -> panel opening, book search, testament tabs.
 */
(function () {
    'use strict';

    var panels = Array.prototype.slice.call(document.querySelectorAll('.book-panel'));
    var cards = Array.prototype.slice.call(document.querySelectorAll('.bible-book'));
    var stickyHeadEarly = document.querySelector('.book-sticky-head');
    if (!panels.length && !cards.length && !stickyHeadEarly) {
        return;
    }

    var filterInput = document.getElementById('bibleFilter');
    var emptyMsg = document.getElementById('bibleEmpty');
    var tabs = Array.prototype.slice.call(
        document.querySelectorAll('.bibles-tabs .filter-btn')
    );
    var state = { testament: 'all', query: '' };

    function openHashTarget(moveFocus) {
        var hash = window.location.hash || '';
        if (hash.length < 2 || hash.indexOf('#book-') !== 0) {
            return;
        }
        var id = decodeURIComponent(hash.slice(1));
        var target = document.getElementById(id);
        if (!target) {
            // #book-x-ch-99 with no such chapter -> fall back to the book panel
            id = id.replace(/-ch-\d+$/, '');
            target = document.getElementById(id);
        }
        if (!target) {
            return;
        }
        var panel = target.classList.contains('book-panel')
            ? target
            : (target.closest ? target.closest('.book-panel') : null);
        if (panel && !panel.open) {
            panel.open = true;
        }
        if (target !== panel && target.scrollIntoView) {
            target.scrollIntoView({ block: 'start' });
        }
        if (moveFocus && panel) {
            var summary = panel.querySelector('summary');
            if (summary && summary.focus) {
                summary.focus({ preventScroll: true });
            }
        }
    }

    function applyFilters() {
        var query = state.query;
        var testament = state.testament;
        var visibleCards = 0;
        var visiblePanels = 0;

        cards.forEach(function (card) {
            var okT = testament === 'all' ||
                card.getAttribute('data-testament') === testament;
            var name = (card.getAttribute('data-name') || '').toLowerCase();
            var okQ = !query || name.indexOf(query) !== -1;
            var show = okT && okQ;
            card.hidden = !show;
            if (show) {
                visibleCards += 1;
            }
        });

        panels.forEach(function (panel) {
            var okT = testament === 'all' ||
                panel.getAttribute('data-testament') === testament;
            var summary = panel.querySelector('summary');
            var name = (summary ? summary.textContent : '').toLowerCase();
            var okQ = !query || name.indexOf(query) !== -1;
            var show = okT && okQ;
            panel.hidden = !show;
            if (show) {
                visiblePanels += 1;
            }
        });

        Array.prototype.forEach.call(
            document.querySelectorAll('.bible-books-section'),
            function (section) {
                section.hidden = !section.querySelector('.bible-book:not([hidden])');
            }
        );

        var panelsSection = document.querySelector('.bible-panels-section');
        if (panelsSection) {
            panelsSection.hidden = visiblePanels === 0;
        }
        if (emptyMsg) {
            emptyMsg.hidden = visibleCards === 0 && visiblePanels === 0;
        }
    }

    if (filterInput) {
        filterInput.addEventListener('input', function () {
            state.query = filterInput.value.trim().toLowerCase();
            applyFilters();
        });
    }

    tabs.forEach(function (tab) {
        tab.addEventListener('click', function () {
            state.testament = tab.getAttribute('data-filter') || 'all';
            tabs.forEach(function (other) {
                var active = other === tab;
                other.classList.toggle('active', active);
                other.setAttribute('aria-pressed', active ? 'true' : 'false');
            });
            applyFilters();
        });
    });

    window.addEventListener('hashchange', function () {
        openHashTarget(true);
    });

    document.addEventListener('DOMContentLoaded', function () {
        pinFilterOffset();
        openHashTarget(false);
    });
    if (document.readyState !== 'loading') {
        pinFilterOffset();
        openHashTarget(false);
    }

    /* Floating filter bar: dock exactly under the sticky site header.
       CSS fallback --bibles-filter-top applies until measured (no-JS safe). */
    var filterBar = document.querySelector('.bibles-filter');
    var stickyHead = document.querySelector('.book-sticky-head');

    /* A pinned book header that is taller than the free screen (Psalms on a
       phone = 25 rows) would sit on top of the whole page while scrolling.
       Stick it only when it leaves room for what it navigates. */
    function syncStickyHead() {
        if (!stickyHead) {
            return;
        }
        var header = document.querySelector('.site-header');
        var headerH = (header && header.getBoundingClientRect)
            ? header.getBoundingClientRect().height : 0;
        var headH = stickyHead.offsetHeight;
        var room = window.innerHeight - headerH;
        var tall = headH > Math.max(200, room * 0.5);
        stickyHead.classList.toggle('is-static', tall);
        var stuck = window.getComputedStyle
            ? window.getComputedStyle(stickyHead).position === 'sticky'
            : !tall;
        var offset = Math.round(headerH + (stuck ? headH : 0) + 12);
        document.documentElement.style.setProperty(
            '--book-anchor-offset', offset + 'px');
    }

    function pinFilterOffset() {
        if (!filterBar && !stickyHead) {
            return;
        }
        var header = document.querySelector('.site-header');
        if (!header || !header.getBoundingClientRect) {
            return;
        }
        var top = Math.ceil(header.getBoundingClientRect().height) + 'px';
        if (filterBar) {
            filterBar.style.setProperty('--bibles-filter-top',
                top);
        }
        if (stickyHead) {
            stickyHead.style.setProperty('--bibles-filter-top', top);
        }
        syncStickyHead();
    }
    pinFilterOffset();
    window.addEventListener('resize', pinFilterOffset);
    if (document.fonts && document.fonts.ready) {
        document.fonts.ready.then(pinFilterOffset);
    }
})();
