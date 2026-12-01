// Light / dark mode toggle, remembered between visits. Dark is the default on a first visit.
(function () {
  var KEY = "zhd-theme";                                  // new key, so older saved "light" choices don't override the default
  function label() {
    var b = document.getElementById("theme-btn");
    if (!b) return;
    var t = document.documentElement.classList.contains("dark") ? "Light mode" : "Dark mode";
    if (b.textContent !== t) b.textContent = t;
  }
  function apply(mode) { document.documentElement.classList.toggle("dark", mode === "dark"); label(); }
  var saved = "dark";
  try { saved = localStorage.getItem(KEY) || "dark"; } catch (e) {}
  apply(saved);
  document.addEventListener("click", function (e) {
    if (!e.target.closest("#theme-btn")) return;
    var next = document.documentElement.classList.contains("dark") ? "light" : "dark";
    try { localStorage.setItem(KEY, next); } catch (e) {}
    apply(next);
  });
  var tries = 0, iv = setInterval(function () { label(); if (document.getElementById("theme-btn") || ++tries > 40) clearInterval(iv); }, 150);
})();
