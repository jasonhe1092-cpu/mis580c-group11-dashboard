// Google-Finance-style range measuring on the "Home value history" chart:
// press and drag across the line -> shaded range, end dots and a badge with % / $ change and the period.
(function () {
  var S = null;                                           // active drag: {host, gd, x0, x1}

  function fmtMoney(v) {
    var a = Math.abs(v), s = v < 0 ? "-" : "";
    if (a >= 1e6) return s + "$" + (a / 1e6).toFixed(2) + "M";
    if (a >= 1e4) return s + "$" + Math.round(a / 1e3).toLocaleString() + "K";
    return s + "$" + Math.round(a).toLocaleString();
  }
  function fmtDate(ms) {
    return new Date(ms).toLocaleDateString("en-US", { month: "short", year: "numeric", timeZone: "UTC" });
  }
  function fmtSpan(ms) {
    var m = Math.round(ms / (1000 * 3600 * 24 * 30.44));
    var y = Math.floor(m / 12), r = m % 12;
    return (y ? y + (y === 1 ? " yr" : " yrs") : "") + (y && r ? " " : "") + (r ? r + " mo" : (y ? "" : "0 mo"));
  }
  function mainTrace(gd) {                                // the selected area's line (filled), not the grey comparison
    var d = gd._fullData || gd.data || [];                // _fullData holds decoded arrays (Plotly may ship them as binary)
    for (var i = d.length - 1; i >= 0; i--) if (d[i].fill === "tozeroy") return d[i];
    for (var j = d.length - 1; j >= 0; j--) if (d[j].hoverinfo !== "skip") return d[j];   // skip marker / label layers
    return d[d.length - 1];
  }
  function parentTrace(gd) {                              // the grey comparison line (state, county or U.S.), if there is one
    var d = gd._fullData || gd.data || [], m = mainTrace(gd);
    for (var i = 0; i < d.length; i++) {
      var t = d[i];
      if (t === m || t.hoverinfo === "skip" || !t.x || t.x.length < 2 || t.visible === false) continue;
      if (t.mode && t.mode.indexOf("lines") < 0) continue;      // marker / label layers
      return t;
    }
    return null;
  }
  function points(gd, tr) {
    var t = tr || mainTrace(gd), xa = gd._fullLayout.xaxis, out = [];
    if (!t || !t.x) return out;
    for (var i = 0; i < t.x.length; i++) {
      var y = t.y[i];
      if (y === null || y === undefined || isNaN(y)) continue;
      out.push({ l: xa.d2l(t.x[i]), y: +y });
    }
    return out;
  }
  function nearest(pts, l) {
    var best = 0, bd = Infinity;
    for (var i = 0; i < pts.length; i++) { var d = Math.abs(pts[i].l - l); if (d < bd) { bd = d; best = i; } }
    return pts[best];
  }
  function layer(host) {
    var o = host.querySelector(".measure");
    if (!o) {
      o = document.createElement("div"); o.className = "measure";
      o.innerHTML = '<div class="m-shade"></div><div class="m-line m-a"></div><div class="m-line m-b"></div>' +
                    '<div class="m-dot m-a"></div><div class="m-dot m-b"></div><div class="m-badge"></div>';
      host.appendChild(o);
    }
    return o;
  }
  function clear(host) { var o = host && host.querySelector(".measure"); if (o) o.remove(); }

  function draw() {
    var gd = S.gd, xa = gd._fullLayout.xaxis, ya = gd._fullLayout.yaxis;
    var pts = points(gd); if (pts.length < 2) return;
    var a = nearest(pts, xa.p2l(Math.min(S.x0, S.x1))), b = nearest(pts, xa.p2l(Math.max(S.x0, S.x1)));
    var o = layer(S.host), off = gd.getBoundingClientRect(), hb = S.host.getBoundingClientRect();
    var dx = off.left - hb.left + xa._offset, dy = off.top - hb.top + ya._offset;
    var pa = xa.l2p(a.l) + dx, pb = xa.l2p(b.l) + dx;
    var up = b.y >= a.y, pct = (b.y / a.y - 1) * 100;
    o.className = "measure " + (up ? "m-up" : "m-down") + (a === b ? " m-single" : "");
    var sh = o.querySelector(".m-shade");
    sh.style.left = pa + "px"; sh.style.width = Math.max(pb - pa, 1) + "px"; sh.style.top = dy + "px"; sh.style.height = ya._length + "px";
    [["m-a", pa, a], ["m-b", pb, b]].forEach(function (z) {
      var ln = o.querySelector(".m-line." + z[0]), dt = o.querySelector(".m-dot." + z[0]);
      ln.style.left = z[1] + "px"; ln.style.top = dy + "px"; ln.style.height = ya._length + "px";
      dt.style.left = z[1] + "px"; dt.style.top = (ya.l2p(z[2].y) + dy) + "px";
    });
    var badge = o.querySelector(".m-badge");
    var mt = mainTrace(gd), name = (mt && mt.name) || "";
    // the parent line (e.g. New York behind Broome County), read at the same two dates
    var pt = parentTrace(gd), pa_ = null, pb_ = null, pname = pt ? String(pt.name || "").split(",")[0] : "";   // "Broome County, New York" -> "Broome County"
    if (pt) {
      var pp = points(gd, pt), TOL = 1000 * 3600 * 24 * 46;  // within ~1.5 months of the chosen dates
      if (pp.length) {
        var na = nearest(pp, a.l), nb = nearest(pp, b.l);
        if (Math.abs(na.l - a.l) <= TOL && Math.abs(nb.l - b.l) <= TOL && na.y > 0) { pa_ = na; pb_ = nb; }
      }
    }
    var head = name ? '<span class="m-name">' + name + '</span>' : "";
    if (a === b) {
      badge.innerHTML = head + '<b>' + fmtMoney(a.y) + '</b><span>' + fmtDate(a.l) + '</span>' +
        (pa_ ? '<span class="m-par">' + pname + ': ' + fmtMoney(pa_.y) + '</span>' : "");
    } else {
      var html = head + '<b>' + (up ? "▲ " : "▼ ") + Math.abs(pct).toFixed(1) + '%</b>' +
        '<b class="m-abs">' + (up ? "+" : "") + fmtMoney(b.y - a.y) + '</b>' +
        '<span>' + fmtMoney(a.y) + ' → ' + fmtMoney(b.y) + '</span>' +
        '<span>' + fmtDate(a.l) + ' – ' + fmtDate(b.l) + ' · ' + fmtSpan(b.l - a.l) + '</span>';
      if (pa_ && pa_ !== pb_) {
        var ppct = (pb_.y / pa_.y - 1) * 100, gap = pct - ppct, more = gap >= 0;
        html += '<span class="m-par">' + pname + ': ' + (ppct >= 0 ? "▲ " : "▼ ") + Math.abs(ppct).toFixed(1) + '% (' +
                fmtMoney(pa_.y) + ' → ' + fmtMoney(pb_.y) + ')</span>' +
                '<span class="m-vs ' + (more ? "m-vs-up" : "m-vs-down") + '">' + (more ? "▲ " : "▼ ") +
                Math.abs(gap).toFixed(1) + ' pts ' + (more ? "more" : "less") + ' than ' + pname + '</span>';
      }
      badge.innerHTML = html;
    }
    var mid = (pa + pb) / 2, w = badge.offsetWidth || 260;
    badge.style.left = Math.min(Math.max(mid - w / 2, 4), hb.width - w - 4) + "px";
    badge.style.top = Math.max(dy - 6, 0) + "px";
  }

  function plotX(e, gd) {
    var xa = gd._fullLayout.xaxis, r = gd.getBoundingClientRect();
    return Math.min(Math.max(e.clientX - r.left - xa._offset, 0), xa._length);
  }

  document.addEventListener("mousedown", function (e) {
    if (e.button !== 0) return;
    var host = e.target.closest && e.target.closest("[id$='-hist']");
    if (!host) return;
    var gd = host.querySelector(".js-plotly-plot");
    if (!gd || !gd._fullLayout || !gd._fullLayout.xaxis) return;
    var xa = gd._fullLayout.xaxis, ya = gd._fullLayout.yaxis, r = gd.getBoundingClientRect();
    var px = e.clientX - r.left - xa._offset, py = e.clientY - r.top - ya._offset;
    if (px < 0 || px > xa._length || py < 0 || py > ya._length) return;   // only inside the plot area
    e.preventDefault();
    clear(host);
    S = { host: host, gd: gd, x0: px, x1: px, moved: false };
    host.classList.add("measuring");
  }, true);

  document.addEventListener("mousemove", function (e) {
    if (!S) return;
    S.x1 = plotX(e, S.gd);
    if (Math.abs(S.x1 - S.x0) > 3) S.moved = true;
    if (S.moved) draw();
  });

  document.addEventListener("mouseup", function () {
    if (!S) return;
    S.host.classList.remove("measuring");
    if (!S.moved) clear(S.host);                          // a plain click clears the measurement
    S = null;
  });
})();
