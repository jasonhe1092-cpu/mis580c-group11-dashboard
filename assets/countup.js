// Stat-card numbers count up to their new value whenever they change (page load, new place, slider, time-lapse).
// Only the first number in each card value is animated; text like "Hawaii" or "n/a" is left alone.
(function () {
    if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    var SEL = ".ban .val, .cval";
    var DUR = 550;
    var last = new WeakMap();      // element -> last number shown, so the next change counts from there
    var wrote = new WeakMap();     // element -> text we wrote ourselves (ignore our own mutations)
    var timers = new WeakMap();

    function parse(s) {
        var m = s.match(/-?\d[\d,]*(\.\d+)?/);
        if (!m) return null;
        return { at: m.index, raw: m[0], v: parseFloat(m[0].replace(/,/g, "")),
                 dec: (m[0].split(".")[1] || "").length, comma: m[0].indexOf(",") >= 0 };
    }
    function fmt(v, p) {
        var s = Math.abs(v).toFixed(p.dec);
        if (p.comma) { var a = s.split("."); a[0] = a[0].replace(/\B(?=(\d{3})+(?!\d))/g, ","); s = a.join("."); }
        return (v < 0 ? "-" : "") + s;
    }
    function firstNumberNode(el) {
        var w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT, null), n;
        while ((n = w.nextNode())) if (/\d/.test(n.nodeValue)) return n;
        return null;
    }
    function run(el) {
        var node = firstNumberNode(el);
        if (!node) { last.delete(el); return; }
        var text = node.nodeValue, p = parse(text);
        if (!p) return;
        var from = last.has(el) ? last.get(el) : 0;
        last.set(el, p.v);
        if (from === p.v) return;
        var before = text.slice(0, p.at), after = text.slice(p.at + p.raw.length);
        var t0 = performance.now();
        if (timers.get(el)) cancelAnimationFrame(timers.get(el));
        var first = before + fmt(from, p) + after;     // show the starting number right away (no flash of the final one)
        wrote.set(el, first); node.nodeValue = first;
        function step(now) {
            if (!node.isConnected) return;
            var k = Math.min(1, (now - t0) / DUR), e = 1 - Math.pow(1 - k, 3);   // ease-out
            var out = k < 1 ? before + fmt(from + (p.v - from) * e, p) + after : text;
            wrote.set(el, out);
            node.nodeValue = out;
            if (k < 1) timers.set(el, requestAnimationFrame(step));
        }
        timers.set(el, requestAnimationFrame(step));
    }
    function check(el) {
        var node = firstNumberNode(el);
        if (node && wrote.get(el) === node.nodeValue) return;   // our own frame
        run(el);
    }
    new MutationObserver(function (muts) {
        var seen = new Set();
        muts.forEach(function (m) {
            var t = m.target.nodeType === 3 ? m.target.parentElement : m.target;
            var el = t && t.closest && t.closest(SEL);
            if (!el && m.addedNodes) m.addedNodes.forEach(function (n) {
                if (n.nodeType === 1) n.querySelectorAll && n.querySelectorAll(SEL).forEach(function (x) { seen.add(x); });
            });
            if (el) seen.add(el);
        });
        seen.forEach(check);
    }).observe(document.documentElement, { childList: true, subtree: true, characterData: true });
})();
