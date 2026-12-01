// Keyboard control for the search autocomplete: ↑/↓ move, Enter/Tab pick, Esc closes; click outside closes.
(function () {
  function items(bar) { return bar ? [].slice.call(bar.querySelectorAll(".aclist .acitem")) : []; }
  function open(bar) { var l = bar && bar.querySelector(".aclist"); return l && l.style.display !== "none" && items(bar).length; }
  function setActive(list, i) {
    list.forEach(function (el, k) { el.classList.toggle("active", k === i); });
    if (list[i]) list[i].scrollIntoView({ block: "nearest" });
  }
  document.addEventListener("keydown", function (e) {
    if (e.target.tagName !== "INPUT" || !e.target.closest(".sbox")) return;   // Dash wraps the input; match the field itself
    var bar = e.target.closest(".searchbar");
    if (!open(bar)) return;
    var list = items(bar), i = list.findIndex(function (el) { return el.classList.contains("active"); });
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      i = e.key === "ArrowDown" ? (i + 1) % list.length : (i <= 0 ? list.length - 1 : i - 1);
      setActive(list, i);
    } else if ((e.key === "Enter" && i >= 0) || e.key === "Tab") {
      e.preventDefault(); e.stopPropagation();          // pick the highlighted (or, for Tab, the top) suggestion
      (list[i >= 0 ? i : 0]).click();
    } else if (e.key === "Escape") {
      bar.querySelector(".aclist").style.display = "none";
    }
  }, true);
  document.addEventListener("mouseover", function (e) {
    var it = e.target.closest && e.target.closest(".acitem");
    if (it) { var list = items(it.closest(".searchbar")); setActive(list, list.indexOf(it)); }
  });
  document.addEventListener("mousedown", function (e) {
    document.querySelectorAll(".searchbar").forEach(function (bar) {
      if (!bar.contains(e.target)) {
        var l = bar.querySelector(".aclist"), m = bar.querySelector(".smsg");
        if (l) l.style.display = "none"; if (m) m.style.display = "none";
      }
    });
  });
})();
