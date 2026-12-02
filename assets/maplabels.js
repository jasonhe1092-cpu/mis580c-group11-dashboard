// Zoom-aware map labels for the Home Values and Rentals maps.
// The server sends every candidate label (hidden ones have empty text; customdata = [text, area in sq. degrees, shown]).
// When the map is zoomed in, labels grow with the zoom and hidden ones appear once their shape is large enough on screen
// and they don't overlap a label already placed. Back at the normal zoom, the server's original labels return.
(function () {
    var strip = function (s) { return String(s).replace(/<[^>]+>/g, ""); };

    function update(gd) {
        var fl = gd._fullLayout, geo = fl && fl.geo, sub = geo && geo._subplot;
        if (!sub || !sub.projection || !gd.data) return;
        var pr = sub.projection, k = (geo.projection && geo.projection.scale) || 1;
        var idx = [], cands = [];
        gd.data.forEach(function (t, i) {
            if (!t.meta || !t.meta.maplabel || !t.customdata) return;
            idx.push(i);
            var cd = (gd.calcdata && gd.calcdata[i]) || [];
            t.customdata.forEach(function (c, j) {
                var ll = t.lon ? [t.lon[j], t.lat[j]] : (cd[j] && cd[j].lonlat);
                cands.push({ i: i, j: j, text: c[0], area: c[1], show0: c[2], ll: ll, base: t.meta.maplabel });
            });
        });
        if (!idx.length) return;
        var c = geo.center || {};
        var sig = [k.toFixed(3), (c.lon || 0).toFixed(3), (c.lat || 0).toFixed(3), cands.length,
                   cands[0].text, cands[cands.length - 1].text].join("|");
        if (gd._mlSig === sig) return;                 // nothing changed (also stops restyle -> afterplot loops)
        gd._mlSig = sig;

        var zoomed = k > 1.05, grow = zoomed ? Math.min(Math.sqrt(k), 2.2) : 1;
        var vis = {};
        if (!zoomed) {
            cands.forEach(function (q) { vis[q.i + ":" + q.j] = q.show0; });
        } else {
            var a = pr([c.lon, c.lat]), b = pr([c.lon + 1, c.lat]);
            var pxdeg = a && b ? Math.hypot(b[0] - a[0], b[1] - a[1]) : 10;
            var placed = [];
            cands.slice().sort(function (p, q) { return (q.show0 - p.show0) || (q.area - p.area); }).forEach(function (q) {
                var key = q.i + ":" + q.j;
                vis[key] = false;
                if (!q.ll) return;
                var p = pr(q.ll);
                if (!p || isNaN(p[0])) return;
                var lines = String(q.text).split("<br>").map(strip), size = q.base * grow;
                var w = Math.max.apply(null, lines.map(function (s) { return s.length; })) * size * 0.62 + 4;
                var h = lines.length * size * 1.15 + 2;
                if (!q.show0 && q.area * pxdeg * pxdeg < w * h * 0.6) return;     // shape still too small on screen
                for (var n = 0; n < placed.length; n++) {
                    var o = placed[n];
                    if (Math.abs(p[0] - o[0]) < (w + o[2]) / 2 && Math.abs(p[1] - o[1]) < (h + o[3]) / 2) return;
                }
                placed.push([p[0], p[1], w, h]);
                vis[key] = true;
            });
        }
        var texts = idx.map(function (i) {
            return gd.data[i].customdata.map(function (cd, j) { return vis[i + ":" + j] ? cd[0] : ""; });
        });
        var sizes = idx.map(function (i) { return gd.data[i].meta.maplabel * grow; });
        window.Plotly.restyle(gd, { text: texts, "textfont.size": sizes }, idx);
    }

    // Price tags: when the map shows values (trace meta.pill), draw a rounded white tag behind each label.
    function pills(gd) {
        gd.querySelectorAll(".mlpill").forEach(function (r) { r.remove(); });
        gd.querySelectorAll("g.trace").forEach(function (g) {
            var d = g.__data__, t = d && d[0] && d[0].trace;
            if (!t || !t.meta || !t.meta.pill) return;
            g.querySelectorAll("text").forEach(function (tx) {
                if (!tx.textContent || !tx.textContent.trim()) return;
                tx.classList.add("mltxt");
                var bb;
                try { bb = tx.getBBox(); } catch (e) { return; }
                if (!bb || !bb.width) return;
                var r = document.createElementNS("http://www.w3.org/2000/svg", "rect");
                var px = 5, py = 2;
                r.setAttribute("class", "mlpill");
                r.setAttribute("x", bb.x - px); r.setAttribute("y", bb.y - py);
                r.setAttribute("width", bb.width + 2 * px); r.setAttribute("height", bb.height + 2 * py);
                r.setAttribute("rx", Math.min(8, (bb.height + 2 * py) / 2));
                if (tx.getAttribute("transform")) r.setAttribute("transform", tx.getAttribute("transform"));   // same spot as the label
                tx.parentNode.insertBefore(r, tx);
            });
        });
    }

    function syncPills(gd) {                    // redraw the tags, then drop the observer records our own changes made
        pills(gd);
        if (gd._mlObs) gd._mlObs.takeRecords();
    }
    function schedule(gd) {                     // at most once per animation frame
        if (gd._mlPend) return;
        gd._mlPend = true;
        window.requestAnimationFrame(function () { gd._mlPend = false; syncPills(gd); });
    }

    function bind() {
        document.querySelectorAll("[id$='-map'] .js-plotly-plot").forEach(function (gd) {
            if (gd._mlBound || !gd.on) return;
            gd._mlBound = true;
            var later = function () { window.requestAnimationFrame(function () { update(gd); syncPills(gd); }); };
            gd.on("plotly_relayout", later);
            gd.on("plotly_afterplot", later);
            // Keep the price tags glued to their labels: whenever Plotly moves or redraws the label text
            // (zoom, pan, re-render), redraw the tags on the next frame. Our own tag changes are ignored.
            var obs = new MutationObserver(function (muts) {
                for (var i = 0; i < muts.length; i++) {
                    var m = muts[i], t = m.target;
                    if (t.classList && t.classList.contains("mlpill")) continue;
                    if (m.type === "childList") {
                        var nodes = Array.prototype.slice.call(m.addedNodes).concat(Array.prototype.slice.call(m.removedNodes));
                        if (nodes.length && nodes.every(function (n) { return n.classList && n.classList.contains("mlpill"); })) continue;
                    }
                    schedule(gd); return;
                }
            });
            obs.observe(gd, { subtree: true, childList: true, attributes: true, attributeFilter: ["transform", "x", "y"] });
            gd._mlObs = obs;
        });
    }
    setInterval(bind, 800);
})();
