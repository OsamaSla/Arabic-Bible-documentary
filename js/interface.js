/* Small shared enhancements; content and navigation work without them. */
(function () {
    'use strict';
    function init() {
        document.querySelectorAll('.filter-btn').forEach(function (button) {
            button.setAttribute('aria-pressed', String(button.classList.contains('active')));
            button.addEventListener('click', function () {
                var group = button.parentElement;
                group.querySelectorAll('.filter-btn').forEach(function (item) {
                    item.setAttribute('aria-pressed', String(item === button));
                });
            });
        });
        var article = document.querySelector('article.document-content');
        if (article) {
            var progress = document.createElement('div');
            progress.className = 'ui-reading-progress';
            progress.setAttribute('aria-hidden', 'true');
            document.body.appendChild(progress);
            var queued = false;
            function update() {
                queued = false;
                var bounds = article.getBoundingClientRect();
                var fraction = Math.min(1, Math.max(0, -bounds.top / Math.max(1, bounds.height - innerHeight)));
                progress.style.transform = 'scaleX(' + fraction + ')';
            }
            window.addEventListener('scroll', function () {
                if (!queued) { queued = true; requestAnimationFrame(update); }
            }, { passive: true });
            window.addEventListener('resize', update);
            update();
        }
        var modal = document.getElementById('rxModal');
        if (modal) {
            document.addEventListener('keydown', function (event) {
                if (event.key !== 'Tab' || !modal.classList.contains('is-open')) return;
                var controls = Array.from(modal.querySelectorAll('a[href], button:not(:disabled)')).filter(function (el) { return el.getClientRects().length; });
                var first = controls[0], last = controls[controls.length - 1];
                if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
                else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
            });
        }
    }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
    else init();
})();
